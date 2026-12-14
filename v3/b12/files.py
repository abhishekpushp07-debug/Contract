"""B12 group 3 controls: link fingerprints, second-file classes, APCRDA tables, Krishna archive and sealed requests."""
import re
from datetime import datetime

from v3.b12.common import IST, Rejected, at as clock, sha, stamp

CLAUSE = re.compile(r"^Clause (\S+): (.*)$", re.M)


def clauses(body):
    """B12 Operative clauses of a synthetic file; metadata lines never count as content."""
    return dict(CLAUSE.findall(body.decode("utf-8")))


def _compare(first, second):
    if sha(first) == sha(second):
        return "identical-content", []
    a, b = clauses(first), clauses(second)
    changed = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
    return ("operative-revision" if changed else "same-clauses"), changed


def fingerprint(observations):
    """B12.11 Hash every permitted link response; compare clauses only when the bytes differ."""
    records, tenders, events = [], {}, []
    for obs in observations:
        records.append({"url": obs["url"], "role": obs["role"], "portal_id": obs["portal_id"],
                        "sha256": sha(obs["body"]), "size": len(obs["body"])})
        tenders.setdefault(obs["portal_id"], []).append(obs)
    out = {}
    for pid, group in sorted(tenders.items()):
        base = [o for o in group if o["role"] == "invitation"]
        if len(base) != 1:
            raise Rejected("one-invitation-required", portal_id=pid, found=len(base))
        rows = []
        for other in (o for o in group if o["role"] != "invitation"):
            relation, changed = _compare(base[0]["body"], other["body"])
            rows.append({"url": other["url"], "relation": relation, "changed": changed})
            before, after = clauses(base[0]["body"]), clauses(other["body"])
            events += [{"portal_id": pid, "url": other["url"], "clause": c, "from": before.get(c), "to": after.get(c)}
                       for c in changed]
        out[pid] = {"urls": sorted(o["url"] for o in group), "seconds": rows}
    return {"observations": records, "tenders": out, "events": events}


AMOUNT = re.compile(r"^₹\s*([0-9][0-9,]*)$")


def estimate(raw):
    """B12.12 A displayed amount is kept raw; zero or an unreadable figure is undisclosed, never a known estimate."""
    match = AMOUNT.match(raw.strip())
    value = int(match.group(1).replace(",", "")) if match else None
    return {"raw": raw, "value": value if value else None, "state": "known" if value else "not-disclosed"}


def classify_second_file(sheet, cover, first, second):
    """B12.12 Recover the portal reference from the details sheet, then classify the second file by its clauses."""
    if sheet["work_ref"] != cover["work_ref"]:
        raise Rejected("work-reference-mismatch", sheet=sheet["doc"], cover=cover["doc"])
    relation, changed = _compare(first, second)
    return {"portal_id": sheet["portal_id"], "work_ref": sheet["work_ref"], "checked_against": cover["doc"],
            "first": sha(first), "second": sha(second), "relation": relation, "changed": changed,
            "amendment": relation == "operative-revision", "estimate": estimate(sheet["estimate"])}


AWARD_WORDS = ("award", "result", "successful")
AWARD_COLUMNS = {"successful bidder", "awarded to", "l1 bidder", "agreement date", "contract value"}
CLOSE_COLUMNS = {"bid submission end", "last date", "closing date"}


def classify_tables(page, as_of):
    """B12.13 Classify each table by its nearest heading and its column labels before any row becomes an invitation."""
    heading, tables, open_ids = None, {}, []
    for block in page:
        if block["kind"] == "heading":
            heading = block["text"]
            continue
        cols = [c.casefold() for c in block["columns"]]
        signals = sorted({"heading:award" for w in AWARD_WORDS if heading and w in heading.casefold()}
                         | {"column:" + c for c in cols if c in AWARD_COLUMNS})
        close = [c for c in cols if c in CLOSE_COLUMNS]
        kind = "results" if signals else ("invitations" if close else "unclassified")
        tables[block["id"]] = {"heading": heading, "kind": kind, "rows": len(block["rows"]), "signals": signals}
        if kind == "invitations":
            at = cols.index(close[0])
            open_ids += [r[0] for r in block["rows"] if r[at] >= as_of]
    return {"tables": tables, "open": sorted(open_ids),
            "result_rows": sum(t["rows"] for t in tables.values() if t["kind"] == "results")}


def reconcile_archive(known, current, pages, copies):
    """B12.14 Record archive page bounds and match issuer copies by window; absence from the current view cancels nothing."""
    bounds, matches, uncopied, archived = [], {}, 0, set()
    for page in pages:
        bounds.append({"page": page["page"], "from": page["from"], "to": page["to"], "first": page["ids"][0],
                       "last": page["ids"][-1], "count": len(page["ids"])})
        for tid in page["ids"]:
            archived.add(tid)
            copy = copies.get(tid)
            if copy is None:
                uncopied += 1
                continue
            inside = page["from"] <= copy["date"] <= page["to"]
            matches[tid] = {"page": page["page"], "copy": copy["doc"], "state": "matched" if inside else "outside-window"}
    notices = {tid: dict(row, current="listed" if tid in current else "absent-from-current",
                         archived=tid in archived) for tid, row in sorted(known.items())}
    return {"current_view": "empty" if not current else "listed", "pages": bounds, "page_count": len(bounds),
            "matches": dict(sorted(matches.items())), "uncopied": uncopied, "notices": notices,
            "cancelled": sorted(t for t, r in notices.items() if r["state"] in ("cancelled", "withdrawn")),
            "new_current": sorted(set(current) - set(known))}


SEALED = {"recipient": re.compile(r"^To: (.+)$", re.M), "delivery": re.compile(r"^(Sealed .+)$", re.M),
          "cutoff": re.compile(r"^Last date and time: (.+)$", re.M), "issued": re.compile(r"^Date: (.+)$", re.M)}


def sealed_requests(requests, as_of):
    """B12.15 Read recipient, sealed delivery rule and cutoff; an earlier-year request is an archive control only."""
    now = clock(as_of)
    out = {}
    for req in requests:
        found = {k: rx.search(req["text"]) for k, rx in SEALED.items()}
        missing = sorted(k for k, m in found.items() if m is None)
        if missing:
            raise Rejected("sealed-field-missing", request=req["id"], fields=missing)
        issued = datetime.strptime(found["issued"].group(1).strip(), "%d/%m/%Y").date()
        cutoff = datetime.strptime(found["cutoff"].group(1).strip(), "%d/%m/%Y %I:%M %p").replace(tzinfo=IST)
        archive = issued.year < now.year or cutoff < now
        flags = ["listed-current-but-archive"] if archive and req["listed_in"] == "current" else []
        out[req["id"]] = {"recipient": found["recipient"].group(1).strip(), "delivery": found["delivery"].group(1),
                          "cutoff": stamp(cutoff), "issued": issued.isoformat(),
                          "class": "archive-control" if archive else "current", "flags": flags}
    return {"requests": out, "current": sorted(k for k, v in out.items() if v["class"] == "current"),
            "archive": sorted(k for k, v in out.items() if v["class"] == "archive-control")}


def second_links(observations, sheet, cover, first, second):
    """B12-3 Review identical, metadata-only and clause-changed second links; only clause changes become events."""
    prints = fingerprint(observations)
    other = classify_second_file(sheet, cover, first, second)
    relations = {"%s|%s" % (pid, row["url"]): row["relation"]
                 for pid, t in prints["tenders"].items() for row in t["seconds"]}
    relations[sheet["portal_id"] + "|second-file"] = other["relation"]
    events = prints["events"] + [{"portal_id": other["portal_id"], "url": "second-file", "clause": c}
                                 for c in other["changed"]]
    return {"observations": len(prints["observations"]) + 2, "relations": relations, "events": events}
