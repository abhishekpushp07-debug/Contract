"""Rebuild a private, lot-scoped inventory from saved evidence. No workers run."""
from datetime import datetime, timedelta
from hashlib import sha256
import json

from budget.model import fields, number
from identity.model import MAX_INPUT, encode, key
from inspection import inspect_document
from inspection.report import _kind, _mime
from locators import resolve
from lots.model import bounded, plain
from manifest import discover
from policy.model import require
from transfers import verify
from transfers.stream import CAP, _blocks, unpack
from validators.metadata import stamp, utc

from .detect import detect
from .packages import inspect_package

READERS = {"original", "pdf", "ocr", "workbook", "legacy_workbook", "archive",
           "image", "text", "cad_review", "review"}
MAX_MEMBER = 20_000_000
MAX_FILES = 8
EXTRA = {
    "png": (("png",), ("image/png",)),
    "ole_workbook": (("xls",), ("application/vnd.ms-excel",)),
    "text": (("txt",), ("text/plain",)),
}


def _reviews(items):
    result = {}
    for item in bounded(items, "reader reviews", MAX_FILES):
        fields(item, "binding transfer_reference sha256 readers citation valid_from expires")
        readers = bounded(item["readers"], "readers", len(READERS))
        require(readers and len(set(readers)) == len(readers) and set(readers) <= READERS,
                "Invalid reader")
        plain(item["citation"], 256)
        require(utc(item["valid_from"]) < utc(item["expires"]), "Invalid review period")
        require(item["binding"] not in result, "Duplicate review")
        result[item["binding"]] = item
    return result


def _evidence(panel, now, cap):
    transfer = panel["transfer"]
    grant = transfer["grant"]
    require(grant["metadata"] is True and utc(grant["valid_from"]) <= now < utc(grant["expires"]),
            "Metadata unavailable")
    last_step = transfer["steps"][-1]
    saved = last_step["response"]
    finished = utc(last_step["at"]) + timedelta(milliseconds=number(saved["end_ms"], 3600000, minimum=0))
    require(finished <= now, "Unavailable transfer")
    receipt = verify(transfer)
    latest = receipt["attempts"][-1]
    if not saved["chunks"]:
        # A failed zero-byte 200 has no C046 representation or reusable copy.
        fields(panel, "transfer name", "declared_mime")
        plain(panel["name"], 512)
        require(receipt["state"] == "failed" and latest["status"] == 200 and
                latest["access"] == "private" and latest["reason"] == "empty" and
                latest["expected_bytes"] == latest["read_bytes"] == 0 and
                latest["expected_sha256"] == sha256(b"").hexdigest(), "Invalid empty attempt")
        mime = next((_mime(v) for name, v in saved["headers"].items() if name.lower() == "content-type"), None)
        return dict(binding=receipt["binding"], grant_id=receipt["grant_id"], route=receipt["route"],
                    transfer_reference=None, transfer_mime=mime, finished_at=stamp(finished), status=200,
                    file=dict(name=panel["name"], declared_mime=_mime(panel["declared_mime"])
                              if "declared_mime" in panel else mime, state="empty",
                              sha256=None, bytes=0, warnings=["empty"])), None
    require(receipt["state"] == "verified" and receipt["manifest"], "Unavailable transfer")
    entry = receipt["manifest"][-1]
    require(latest["reference"] == entry["reference"] and latest["access"] == "private"
            and latest["streaming_sha256"] == entry["sha256"], "Unbound transfer")
    if "body_b64" in panel:
        data = unpack(panel["body_b64"], CAP)
    else:
        require(latest["status"] == 200, "Resumed object needs whole saved bytes")
        data = b"".join(chunk for _, chunk in _blocks(saved["chunks"]))
    require(len(data) == entry["bytes"] and sha256(data).hexdigest() == entry["sha256"], "Mismatched source")
    report = inspect_package(panel, receipt, data, cap) if _kind(data) == "zip" else inspect_document(panel)
    report.update(status=saved["status"], finished_at=stamp(finished))
    return report, data


def _permissions(review, report, now):
    if review is None:
        return [], "missing_review"
    require(report["transfer_reference"] and review["transfer_reference"] == report["transfer_reference"]
            and review["sha256"] == report["original_sha256"], "Review for different bytes")
    if not utc(review["valid_from"]) <= now < utc(review["expires"]):
        return [], "inactive_review"
    return review["readers"], "current"


def _warnings(node, kind):
    # C046 reports "unknown" for the three additional signatures.
    if kind not in EXTRA:
        return list(node["warnings"])
    suffixes, types = EXTRA[kind]
    warnings = []
    suffix = node["name"].rpartition(".")[-1].casefold() if "." in node["name"] else ""
    if suffix and suffix != "bin" and suffix not in suffixes:
        warnings.append("extension_mismatch")
    if node["declared_mime"].casefold() not in ("application/octet-stream", *types):
        warnings.append("mime_mismatch")
    return warnings


def _tasks(route, budget):
    reader = route["reader"]
    if reader == "pdf":
        for field, operation in (("text_pages", "pdf"), ("ocr_pages", "ocr"), ("uncertain_pages", "review")):
            pages = route[field]
            for index in range(0, len(pages), budget):
                yield operation, pages[index:index+budget]
    elif reader:
        yield reader, []


def _plan(report, doc, data, detector, review, amendment, now, limits):
    node = report["file"]
    allowed, rights = _permissions(review, report, now)
    if data is None:
        decision = dict(kind=None, sha256=None, state="empty", reader=None, reason="empty_response")
    else:
        decision = detect(data, report, detector, allowed)
    decision_id = key("routing", detector, report["binding"], report["transfer_reference"],
                      report["finished_at"], report.get("limits"), limits)
    decision.update(decision_id=decision_id, document_id=doc["document_id"], detector=detector,
                    binding=report["binding"], transfer_reference=report["transfer_reference"],
                    name=node["name"], bytes=node["bytes"], declared_mime=node["declared_mime"],
                    warnings=_warnings(node, decision["kind"]), reader_review=rights,
                    original_accessible="original" in allowed, preview_available=False,
                    missing_permissions=[], job_ids=[])
    archived = any("archived" in r["label"].casefold().split() for r in doc["references"] if r["label"])
    large = node["bytes"] > limits["large_bytes"]
    priority = ("low" if large or archived else "high" if doc["role"] == "nit" and amendment else "normal")
    jobs = []
    for reader, pages in _tasks(decision, limits["page_budget"]):
        if reader not in allowed:
            if reader not in decision["missing_permissions"]:
                decision["missing_permissions"].append(reader)
            continue
        job_id = key("job", decision_id, reader, pages, review)
        decision["job_ids"].append(job_id)
        jobs.append(dict(job_id=job_id, decision_id=decision_id, document_id=doc["document_id"],
                         name=node["name"], state="queued", reader=reader, pages=pages,
                         mode="offline", large=large, archived=archived, amendment=amendment,
                         priority=priority, review_id=key("review", review)))
    return decision, jobs


def _reconcile(output, entries, reviews, now):
    jobs = {row["job_id"]: row for row in output["jobs"]}
    require(len(jobs) == len(output["jobs"]), "Duplicate work")
    by_id = {row["decision_id"]: row for row in output["decisions"]}
    observations = {row["binding"]: row for row in output["observations"]}
    for item in bounded(entries, "terminal jobs", len(jobs)):
        fields(item, "job_id outcome citation at")
        job = jobs[item["job_id"]]
        require(job["state"] == "queued" and item["outcome"] in ("done", "failed"), "Bad terminal state")
        binding = by_id[job["decision_id"]]["binding"]
        review = reviews[binding]
        at = utc(item["at"])
        source = observations[binding]
        require(max(datetime.fromisoformat(source["captured_at"]), datetime.fromisoformat(source["finished_at"]),
                    utc(review["valid_from"])) <= at <= now, "Receipt out of order")
        job.update(state=item["outcome"], citation=plain(item["citation"], 256), at=item["at"])
    output["jobs"].sort(key=lambda j: ("high", "normal", "low").index(j["priority"]))
    for doc in output["inventory"]:
        reasons = set()
        if not doc["decision_ids"]:
            reasons.add("missing_copy")
        for identifier in doc["decision_ids"]:
            route = by_id[identifier]
            if route["missing_permissions"]:
                reasons.add("reader_not_permitted")
            if not route["reader"] or route["state"] == "uncertain":
                reasons.add(route["reason"])
            for job_id in route["job_ids"]:
                state = jobs[job_id]["state"]
                if state != "done":
                    reasons.add(state)
        doc.update(state="open" if reasons else "done")
        if reasons:
            output["open_items"].append(dict(document_id=doc["document_id"], name=doc["name"],
                                             reasons=sorted(reasons)))
    output["complete"] = not output["open_items"]


def _route(file, manifest):
    fields(manifest, "checklist as_of", "also grants detectors terminal page_budget large_bytes member_bytes")
    now = utc(manifest["as_of"])
    files = [file, *bounded(manifest.get("also", []), "additional files", MAX_FILES-1)]
    reviews = _reviews(manifest.get("grants", []))
    versions = bounded(manifest.get("detectors", ["B"]), "detectors", 2)
    require(versions and len(set(versions)) == len(versions) and set(versions) <= {"A", "B"},
            "Unknown release")
    limits = dict(page_budget=number(manifest.get("page_budget", 10), 256),
                  large_bytes=number(manifest.get("large_bytes", 1_000_000), CAP),
                  member_bytes=number(manifest.get("member_bytes", MAX_MEMBER), MAX_MEMBER))
    lot = file["transfer"]["locator"]["lot"]
    checklist = discover(manifest["checklist"], select=lot)
    for source in checklist["sources"].values():
        for clock in ("observed_at", "fetched_at", "processed_at"):
            if clock in source:
                require(utc(source[clock]) <= now, "Future source")
    for doc in checklist["documents"]:
        if doc["review"]:
            require(utc(doc["review"]["observed_at"]) <= now, "Future review")
        if doc["last_attempt"]:
            require(utc(doc["last_attempt"]["at"]) <= now, "Future attempt")
    docs = {doc["document_id"]: doc for doc in checklist["documents"] if not doc["superseded_by"]}
    output = dict(as_of=manifest["as_of"], scope=checklist["scope"], identity=checklist["identity"],
                  lot=lot, qualifiers=checklist["qualifiers"], sources=checklist["sources"],
                  limits=limits, warnings=checklist["warnings"],
                  reader_grants=[dict(r, review_id=key("review", r)) for r in reviews.values()],
                  artifacts=[], observations=[], decisions=[], jobs=[], open_items=[],
                  access="private", network_started=False, fetch_allowed=False, download_allowed=False,
                  publication_allowed=False, extraction_allowed=False, workers_started=False)
    inventory = {}
    for identifier, doc in docs.items():
        ref = doc["references"][0]
        inventory[identifier] = dict(document_id=identifier, name=ref["filename"] or ref["label"],
                                     revision_id=doc["revision_id"], references=doc["references"],
                                     access=doc["access"], role=doc["role"], lot_id=doc["lot_id"],
                                     checklist_state=doc["state"], review=doc["review"],
                                     official_route=doc["route"], decision_ids=[])
    output["inventory"] = list(inventory.values())
    artifacts, seen_bindings, seen_panels = {}, {}, set()
    for panel in files:
        locator = panel["transfer"]["locator"]
        require(encode(locator["manifest"]) == encode(manifest["checklist"]) and locator["lot"] == lot,
                "Wrong lot or checklist")
        fingerprint = key("observation", panel)
        if fingerprint in seen_panels:
            continue
        seen_panels.add(fingerprint)
        report, data = _evidence(panel, now, limits["member_bytes"])
        scope = report["route"]["scope"]
        doc = docs[scope["document_id"]]
        require(all(scope[k] == doc[k] for k in ("role", "lot_id", "revision_id", "access")) and
                scope["source_key"] == checklist["identity"]["source_key"] and
                scope["tender_id"] == checklist["scope"]["tender_id"] and
                scope["access"] == "reviewed_copy", "Unbound reference")
        node = report["file"]
        binding = report["binding"]
        output["observations"].append(dict(report, observation_id=fingerprint))
        if data is not None:
            digest = node["sha256"]
            obj = artifacts.setdefault(digest, dict(sha256=digest, bytes=node["bytes"],
                                                     display_names=[], observations=[]))
            names = [node["name"], *(r["filename"] for r in doc["references"] if r["filename"])]
            for name in names:
                if name not in obj["display_names"]:
                    obj["display_names"].append(name)
            obj["observations"].append(fingerprint)
        # Multiple supplied labels for one unchanged receipt share its work.
        record_key = key("record", {k: v for k, v in panel.items() if k not in ("name", "declared_mime")})
        if binding in seen_bindings:
            require(seen_bindings[binding] == record_key, "Conflicting transfer")
            continue
        seen_bindings[binding] = record_key
        entry = inventory[doc["document_id"]]
        if not entry["decision_ids"]:
            entry["name"] = node["name"]
        amendment = resolve(locator)["pages"][-1]["amendment"] if doc["role"] == "nit" else None
        for detector in versions:
            decision, jobs = _plan(report, doc, data, detector, reviews.get(binding), amendment, now, limits)
            entry["decision_ids"].append(decision["decision_id"])
            output["decisions"].append(decision)
            output["jobs"].extend(jobs)
    require(reviews.keys() <= seen_bindings.keys(), "Unbound permissions")
    output["artifacts"] = list(artifacts.values())
    _reconcile(output, manifest.get("terminal", []), reviews, now)
    return output


def classify(file, manifest):
    """Classify a saved C046 input against a scoped checklist and routing controls."""
    try:
        raw = encode(dict(file=file, manifest=manifest)).encode()
        require(len(raw) <= MAX_INPUT, "Input too large")
        return _route(**json.loads(raw))
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError,
            RecursionError, AssertionError, OSError):
        pass
    raise ValueError("Invalid offline routing evidence")


def replay(panel):
    fields(panel, "file manifest")
    return classify(panel["file"], panel["manifest"])


def validate(file, manifest, decision):
    """Reconstruct every field, rejecting type changes and unrecognized additions."""
    def check(left, right, path):
        require(type(left) is type(right), "Incorrect " + path)
        if isinstance(left, dict):
            for name, value in left.items():
                require(name in right, "Incorrect " + path + "." + name)
                check(value, right[name], path + "." + name)
            require(len(left) == len(right), "Incorrect " + path)
        elif isinstance(left, list):
            require(len(left) == len(right), "Incorrect " + path)
            for i, (a, b) in enumerate(zip(left, right)):
                check(a, b, path + "." + str(i))
        else:
            require(left == right, "Incorrect " + path)
    check(classify(file, manifest), decision, "report")
    return True
