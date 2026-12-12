"""Verify one continuous listing or supply a conservative restart point."""
from datetime import datetime

from policy.model import require
from .evidence import read


FIXED = ("start", "end", "base", "size", "mode", "order", "partition_by", "cap",
         "snapshot", "total")
# Only these failures can be resolved by an independent set of child scans.
SPLITTABLE = {"cap_reached", "no_terminal", "short_count"}


def order_key(row, order):
    instant = datetime.fromisoformat(row["issued"])
    seconds = instant.toordinal() * 86400 + instant.hour * 3600 + instant.minute * 60 + instant.second
    return (-seconds if order == "newest" else seconds, row["id"])


def _resume(panel, checkpoint, pages, warnings):
    first = pages[0]
    result = dict(from_page=first["base"], tested=False, evidence=None)
    if checkpoint is None:
        return result
    result["claimed"] = checkpoint["page"]
    # Treat the claimed page as uncertain. Require a later independent read
    # of an earlier boundary in an otherwise continuous prefix.
    observed = pages[-1]["source"]["observed_at"]
    for capture in checkpoint["tests"]:
        test = read(panel, capture)
        require(test["source"]["observed_at"] > observed, "Stale boundary test")
        observed = test["source"]["observed_at"]
        index = test["number"] - first["base"]
        require(0 <= index < len(pages) and test["number"] < checkpoint["page"],
                "Test outside checkpoint prefix")
        original = pages[index]["source"]
        if test["source"]["sha256"] != original["sha256"]:
            warnings.add("boundary_changed")
        if not warnings - SPLITTABLE and test["number"] >= result["from_page"]:
            result.update(from_page=test["number"], tested=True,
                          evidence=dict(original=original, repeat=test["source"]))
    if warnings - SPLITTABLE:
        result.update(from_page=first["base"], tested=False, evidence=None)
    warnings.add("uncertain_checkpoint")
    return result


def _loop(page, first, fingerprints, outgoing):
    if page["mode"] == "cursor" and fingerprints and (
            page["number"] == first["base"] or page["fingerprint"] == first["fingerprint"]):
        return "cursor_reset"
    if page["fingerprint"] in fingerprints:
        return "repeated_page"
    if page["next_sha256"] and page["next_sha256"] in outgoing:
        return "token_loop"


def scan(panel, captures, checkpoint=None):
    require(captures, "A scan needs page evidence")
    pages, warnings = [], set()
    fingerprints, outgoing = set(), set()
    seen, repeated = {}, set()
    stop = loop_digest = prior_key = None
    for offset, capture in enumerate(captures):
        page = read(panel, capture)
        pages.append(page)
        first = pages[0]
        if offset:
            last = pages[-2]
            require(page["source"]["observed_at"] >= last["source"]["observed_at"],
                    "Nonchronological scan")
            if last["terminal"]:
                warnings.add("after_terminal")
            if not last["actual"]:
                warnings.add("empty_intermediate")
            for key in FIXED:
                if page[key] != first[key]:
                    warnings.add("changed_" + key)
        if page["number"] != first["base"] + offset:
            warnings.add("page_discontinuity")
        if page["status"] != "all":
            warnings.add("limited_status")
        if page["actual"] > first["size"]:
            warnings.add("size_exceeded")
        if not page["terminal"] and not page["actual"]:
            warnings.add("empty_intermediate")
        if page["mode"] == "cursor":
            expected = pages[-2]["next_sha256"] if offset else None
            if page["token_sha256"] != expected or (page["next_sha256"] is None) != page["terminal"]:
                warnings.add("broken_cursor")

        stop = _loop(page, first, fingerprints, outgoing)
        if stop:
            warnings.add(stop)
            if stop == "token_loop":
                loop_digest = page["next_sha256"]
            break
        fingerprints.add(page["fingerprint"])
        if page["next_sha256"]:
            outgoing.add(page["next_sha256"])
        for row in page["observations"]:
            key = order_key(row, first["order"])
            if prior_key is not None and key < prior_key:
                warnings.add("order_reversal")
            prior_key = key
            if row["id"] in seen:
                repeated.add(row["id"])
                warnings.add("duplicate_id")
            else:
                seen[row["id"]] = row

    total = first["total"]["value"]
    if first["total"]["precision"] != "exact":
        warnings.add("inexact_total")
    if first["snapshot"] is None:
        warnings.add("unknown_snapshot")
    if not pages[-1]["terminal"]:
        warnings.add("no_terminal")
    short = None if total is None else max(0, total - len(seen))
    if short:
        warnings.add("short_count")
        if not seen:
            warnings.add("empty_result_conflict")
    if first["total"]["precision"] == "exact" and len(seen) > total:
        warnings.add("excess_count")
    cap = first["cap"]
    if cap is None:
        warnings.add("unknown_cap")
    physical = sum(p["actual"] for p in pages)
    capped = isinstance(cap, int) and max(total or 0, physical) >= cap
    if capped:
        warnings.add("cap_reached")
        if physical > cap:
            warnings.add("cap_exceeded")

    restart = _resume(panel, checkpoint, pages, warnings)
    receipt = None
    if not warnings:
        receipt = [dict(number=p["number"], first=p["first"], last=p["last"],
                        fingerprint=p["fingerprint"], sha256=p["source"]["sha256"])
                   for p in pages]
    return dict({key: first[key] for key in FIXED}, pages=pages, complete=not warnings,
                receipt=receipt, distinct=len(seen), shortfall=short, duplicate_ids=sorted(repeated),
                capped=capped, status_coverage="limited" if "limited_status" in warnings else "all",
                stop=stop, unprocessed=len(captures) - len(pages), loop_sha256=loop_digest,
                resume=restart if warnings else None, warnings=sorted(warnings))
