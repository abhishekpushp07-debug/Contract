"""Bind attachment hashes to reviewed captures and an optional replacement order."""
from datetime import date
import re

import ingestion
import linking
import lots
import versions
from budget.model import digest, fields
from lots.model import bounded, plain
from policy.model import require


def packet_hash(packet):
    """Use a single file's content address, or commit to an ordered inventory."""
    files = bounded(packet["files"], "files", 8)
    require(files, "Empty inventory")
    hashes = [f["sha256"] for f in files]
    require(all(re.fullmatch("[0-9a-f]{64}", h) for h in hashes), "Missing SHA-256")
    return hashes[0] if len(files) == 1 else digest(hashes)


def _read(item):
    fields(item, "sha256 source", "regions")
    source = item["source"]
    report = ingestion.replay(source)
    require(not source["manifest"].get("also"), "Supply one reviewed copy per file")
    decision, = report["decisions"]
    observation, = report["observations"]
    require(decision["sha256"] == item["sha256"] and decision["detector"] == "B",
            "Unbound attachment or unsupported detector")
    route = observation["route"]["scope"]
    document, = [r for r in report["inventory"] if r["document_id"] == route["document_id"]]
    reference, = document["references"]
    require(route["role"] not in (None, "", "unknown", "other") and reference["label"] and reference["filename"]
            and source["file"]["name"] == reference["filename"], "Ambiguous attachment")
    citation = report["sources"][reference["evidence"]["source_id"]]
    require(citation["evidence"]["kind"] == "official", "Missing publication citation")
    invitation = source["manifest"]["checklist"]["invitation"]
    lot, = lots.inspect(invitation, select=route["lot"])["lots"]
    require(lot["status"] == "active" and lot["lot_id"] == route["lot_id"], "Invalid lot")
    scope = dict(report["identity"], **{k: route[k] for k in ("tender_id", "lot", "lot_id")},
                 parent=linking.parent_key(invitation), reference=report["scope"]["reference"],
                 as_of=report["as_of"])
    is_table = route["role"] == "boq" and decision["reader"] == "pdf"
    require(is_table == ("regions" in item), "Select regions only for a PDF bill")
    if is_table:
        require(bounded(item["regions"], "table regions", 12), "Missing table regions")
    blocked = None
    if decision["state"] == "encrypted":
        blocked = "encrypted"
    elif decision["reader_review"] != "current" or decision["missing_permissions"]:
        blocked = "reader_not_permitted"
    elif decision["reader"] not in (("pdf", "workbook") if route["role"] == "boq" else ("pdf",)):
        blocked = "unsupported_reader"
    elif decision.get("ocr_pages") or any(
            j["state"] == "failed" or (j["reader"] == "review" and j["state"] != "done")
            for j in report["jobs"]):
        blocked = "review_required"
    meta = dict(role=route["role"], record_id=versions.record_id(source["file"]),
                document_id=route["document_id"], revision_id=route["revision_id"],
                evidence_sha256=digest(item), transfer=decision["transfer_reference"],
                binding=decision["binding"], sha256=item["sha256"], label=reference["label"],
                filename=reference["filename"], reader=decision["reader"], blocked=blocked,
                url_sha256=observation["route"]["url_sha256"], captured_at=observation["captured_at"],
                publication=citation, reference=reference["evidence"],
                warnings=report["warnings"] + decision["warnings"])
    return scope, meta, report["inventory"]


def read(packet, pin):
    fields(packet, "files citation complete")
    require(type(packet["complete"]) is bool and plain(packet["citation"], 256)
            and packet_hash(packet) == pin, "Invalid packet digest or review")
    scope, files, listed = None, [], {}
    for item in packet["files"]:
        target, meta, inventory = _read(item)
        require(scope is None or scope == target, "Different invitation, lot or clock")
        scope = target
        files.append((meta, item))
        for doc in inventory:
            version = doc["revision_id"], doc["role"], doc["access"]
            require(listed.setdefault(doc["document_id"], version) == version, "Conflicting manifest")
    seen = {m["document_id"] for m, _ in files}
    require(len(seen) == len(files) and (not packet["complete"] or seen == listed.keys()),
            "Repeated or incomplete manifest")
    return scope, files


def order_evidence(panel, scope, old_hash, new_hash):
    if panel is None:
        return None
    report = linking.replay(panel)
    link, = report["links"]
    require(report["status"] == "linked" and "deadline" not in report
            and report["decided_at"] <= scope["as_of"]
            and all(link[k] == scope[k] for k in ("parent", "lot", "lot_id"))
            and all(report["identity"][k] == scope[k] for k in
                    ("buyer", "source_id", "source_key", "selector", "tenant")), "Wrong order scope")
    data = report["payload"]
    fields(data, "old_hash new_hash", "effective_on replaces")
    require(data["old_hash"] == old_hash and data["new_hash"] == new_hash
            and ("effective_on" in data or "replaces" in data), "Detached order")
    if "effective_on" in data:
        day = data["effective_on"]
        require(date.fromisoformat(day).isoformat() == day, "Invalid effective day")
    if "replaces" in data:
        edge = data["replaces"]
        fields(edge, "before after")
        require(plain(edge["before"]) != plain(edge["after"]), "Indistinct labels")
    return dict(association=link["association_id"], citation=report["citation"],
                issued_on=report["issued_on"], discovered_at=report["discovered_at"],
                effective_on=data.get("effective_on"), replaces=data.get("replaces"),
                body_sha256=report["body_sha256"], publication=report["source"],
                warnings=report["warnings"] + report["discovery_warnings"])


def align(old, new, order):
    """Consume explicit edges first. Do not zip by filename, hash or list position."""
    remaining = list(new)
    selected = {}
    if order and order["replaces"]:
        edge = order["replaces"]
        a, = [entry for entry in old if entry[0]["label"] == edge["before"]]
        b, = [entry for entry in new if entry[0]["label"] == edge["after"]]
        require(a[0]["role"] == b[0]["role"], "Different replacement roles")
        selected[a[0]["record_id"]] = (b, "explicit_replacement")
        remaining.remove(b)
    for meta, _ in old:
        rid = meta["record_id"]
        if rid in selected:
            continue
        match = next((f for f in remaining if f[0]["record_id"] == rid), None)
        if match:
            selected[rid] = (match, "role_and_record")
            remaining.remove(match)
    for entry in old:
        meta = entry[0]
        if meta["record_id"] in selected:
            other, reason = selected[meta["record_id"]]
            yield entry, other, reason
        else:
            candidates = [f for f in remaining if f[0]["role"] == meta["role"]]
            if candidates:
                require(len(candidates) == 1 and sum(m["role"] == meta["role"] for m, _ in old) == 1
                        and sum(m["role"] == meta["role"] for m, _ in new) == 1,
                        "Ambiguous attachment role")
                remaining.remove(candidates[0])
                yield entry, candidates[0], "unique_role"
            else:
                yield entry, None, "old_only"
    for entry in remaining:
        yield None, entry, "new_only"
