"""Project a private lot index, then produce any permitted ZIP in memory."""
from datetime import timedelta
from hashlib import sha256
from io import BytesIO
import json
import re
from unicodedata import normalize
from urllib.parse import urlsplit
from zipfile import ZipFile, ZipInfo

from availability import diagnose
from budget.model import digest
from identity.model import MAX_INPUT, encode, key
from policy.model import require
from rights import evaluate
from validators.metadata import stamp, utc
from .evidence import select


def _rights(snapshots, resource, at, captured):
    """Check the exact resource. A grant now cannot repair an earlier lapse."""
    def ask(clock, actions):
        questions = [dict(id=a, action=a, resource=resource["id"], at=clock) for a in actions]
        report = evaluate(dict(resources=[resource], snapshots=snapshots, requests=questions))
        return {r["action"]: r for r in report["decisions"]}

    resource = dict(resource)
    if captured:
        old = ask(captured, ["mirror"])["mirror"]
        if old["status"] == "allow":
            resource["copy"] = dict(id=resource["id"], captured_at=captured,
                                    snapshot=old["snapshot"], rule=old["active"][0])
    decisions = ask(at, ["metadata", "display_title", "link", "mirror"])
    result = {k: {field: row[field] for field in ("snapshot", "status", "reason", "active")}
              for k, row in decisions.items()}
    # Cap the archive at the next applicable change, even if an evaluator
    # might independently approve a new build after that transition.
    boundaries = []
    path = urlsplit(resource["url"]).path
    for snapshot in snapshots:
        boundaries.append(snapshot["observed_at"])
        for rule in snapshot["rules"]:
            if (rule["class"] == resource["class"] and rule["owner"] == resource["owner"]
                    and (path == rule["path"] or rule["path"].endswith("/") and path.startswith(rule["path"]))
                    and rule["action"] in ("display_title", "metadata", "retain", "mirror", "retrieve")):
                boundaries.extend([rule["start"], rule["end"], rule.get("withdrawn_at")])
                if captured and "days" in rule:
                    boundaries.append(stamp(utc(captured) + timedelta(days=rule["days"])))
    result["expires_at"] = min((t for t in boundaries if t and t > at), default=None)
    result["local"] = bool(decisions["mirror"]["manifest"]["local_url"])
    return result


def _access(panel, doc, register, title, file, at):
    identity = register["identity"]
    first = doc["references"][0]["evidence"]["source_id"]
    resource = {"id": doc["document_id"], "title": title, "class": doc["role"] or "unknown",
                "owner": identity["buyer"], "url": doc["url"] or register["sources"][first]["url"]}
    item = file and file["item"]
    checks = [_rights(panel["terms"]["snapshots"], resource, at, item and item["captured_at"])]
    if item:
        checks.append(_rights(file["source"]["policy"]["snapshots"], resource, at, item["captured_at"]))

    def allowed(action):
        return all(layer[action]["status"] == "allow" for layer in checks)

    display = bool(doc["role"] and doc["role"] != "external"
                   and allowed("metadata") and allowed("display_title"))
    eligible = bool(display and item and file["body"] and all(c["local"] for c in checks)
                    and at < file["source"]["transfer"]["grant"]["expires"]
                    and (not item["rights"]["limit"] or at < item["rights"]["limit"]))
    limits = [layer["expires_at"] for layer in checks]
    if item:
        limits.extend([file["source"]["transfer"]["grant"]["expires"], item["rights"]["limit"]])
    return dict(checked_at=at, display=display, link=display and allowed("link"),
                expires_at=min((t for t in limits if t), default=None), eligible=eligible, checks=checks)


def _filename(ordinal, original):
    """Never resolve a path supplied by a publisher. The ordinal survives folding."""
    value = normalize("NFKC", original)
    stem, _, suffix = value.rpartition(".")
    slug = re.sub("[^a-zA-Z0-9]+", "-", stem).strip("-").lower()[:56] or "document"
    require(suffix.lower() in ("pdf", "xlsx"), "Unsupported bundle file")
    return f"item-{ordinal:03}-{slug}.{suffix.lower()}"


def _bundle(approved):
    if not approved:
        return None, None
    stream = BytesIO()
    members, seen = [], set()
    with ZipFile(stream, "w") as archive:
        for row, data in approved:
            path = row["member"]
            require(path.casefold() not in seen and sha256(data).hexdigest() == row["sha256"],
                    "Incorrect member")
            seen.add(path.casefold())
            entry = ZipInfo(path)
            entry.create_system = 3
            entry.external_attr = 0o100600 << 16
            archive.writestr(entry, data)
            members.append(dict(document_id=row["document_id"], member=path,
                                sha256=row["sha256"], bytes=len(data)))
    raw = stream.getvalue()
    expires_at = min(row["delivery"]["expires_at"] for row, _ in approved)
    return dict(members=members, sha256=sha256(raw).hexdigest(), bytes=len(raw), expires_at=expires_at,
                cache_control="private, no-store"), raw


def _references(register, doc, display):
    rows = []
    for ref in doc["references"]:
        place = ref["evidence"]
        source = register["sources"][place["source_id"]]
        point = dict(reference_id=ref["reference_id"], source_sha256=source["sha256"])
        if display:
            point.update(kind=source["kind"], observed_at=source["observed_at"],
                         coordinate={k: v for k, v in place.items() if k != "citation"})
        rows.append(point)
    return rows


def _role(classified):
    declared = classified["manifest_role"]
    expected = {"amendment": "corrigendum", "clarification": "pre_bid_minutes",
                "work_item": "specification"}.get(declared, declared)
    matches = [e for e in classified["evidence"] if e["role"] == expected and not e.get("candidate")]
    role = expected if matches else declared
    meeting = next((e["meeting_at"] for e in matches if "meeting_at" in e), None)
    return role, meeting, bool(matches and not classified["needs_review"])


def _row(panel, snap, entry, index, read):
    historical = read["historical"]
    did = entry["document_id"]
    register, pub = snap["register"], snap["pub"]
    doc = snap["roles"][did]
    file = snap["files"].get(did)
    item = file and file["item"]
    record = file and file["record"]
    current = record and record["current"]
    source_name = next((r["filename"] for r in doc["references"] if r["filename"]), None)
    label = next((r["label"] for r in doc["references"] if r["label"]), None)
    if item:
        source_name = item["printed_name"]
    title = label or source_name or doc["manifest_role"] or "Unknown"
    target = dict(doc, role=doc["manifest_role"])
    before, after = [_access(panel, target, register, title, file, panel[k])
                     for k in ("generated_at", "delivery_at")]
    display = before["display"] and after["display"]
    role, meeting, supported = _role(doc)
    valid = bool(current and supported and file["inspected"]["eligible"] and entry["verified"])
    verified_at_generation = valid and pub["revision"] == read["generation_revision"]
    verified_current = valid and not historical
    for check, verified in ((before, verified_at_generation), (after, verified_current)):
        if read["superseded_at"]:
            check["expires_at"] = min(read["superseded_at"], check["expires_at"] or read["superseded_at"])
        check["eligible"] = verified and check["eligible"]
    candidate = before["eligible"]
    after["eligible"] = (candidate and after["eligible"] and
                         panel["delivery_at"] < before["expires_at"])
    mirror = after["eligible"]
    link = None
    can_link = entry["reason"] == "link_only" or valid
    before["link"] = before["link"] and can_link and pub["revision"] == read["generation_revision"]
    after["link"] = before["link"] and after["link"] and not historical
    if after["link"]:
        link = entry["route"]["url"]
    if not display:
        access = "restricted"
    elif entry["reason"] in ("superseded", "withdrawn", "lot_withdrawn"):
        access = entry["reason"]
    elif entry["reason"] in ("missing", "unverified", "temporary_failure", "verification_failed",
                             "placeholder", "unsupported_link"):
        access = "unavailable"
    elif historical:
        access = "historical"
    elif mirror:
        access = "mirrored"
    elif link:
        access = "official_source"
    elif entry["verified"] and not valid:
        access = "review"
    else:
        access = "restricted"
    warnings = list(doc["warnings"])
    if entry["verified"] and not valid:
        warnings.append("current_copy_requires_review")
    if not display:
        warnings.append("display_withheld")
    if candidate and not mirror:
        warnings.append("bundle_access_expired")
    if file:
        warnings.extend(w["reason"] for w in record["warnings"])
        if file["inspected"]:
            warnings.extend(file["inspected"]["warnings"])
    row = dict(document_id=did, revision_id=doc["revision_id"], lot_id=doc["lot_id"], lot=doc["lot"],
               publication_revision=pub["revision"], references=_references(register, doc, display),
               role=role if display else None, issuer_role=doc["manifest_role"] if display else None,
               title=title if display else None, source_name=source_name if display else None,
               meeting_at=meeting if display else None, access=access, official_url=link,
               availability=entry["reason"], requirement=entry["requirement"], last_check=entry["last_check"],
               route=entry["route"]["kind"] if display and not historical
               and (link or entry["route"]["kind"] != "official_link") else None,
               verified_retrieved=bool(doc["last_success_at"]), verified_in_snapshot=valid,
               verified_at_generation=verified_at_generation, verified_current=verified_current,
               version_status=record["status"] if record else "unknown",
               version=current["label"] if current and display else None,
               captured_at=item["captured_at"] if item and display else None,
               correction=file["correction"] if file and display else None,
               inspection=file["inspected"] if file and display else None,
               evidence=current["evidence"] if current and display else None,
               sha256=current["digest"] if mirror else None,
               member=_filename(index, item["name"]) if mirror else None,
               generation=before, delivery=after, warnings=warnings)
    history = []
    if record and display and current:
        observed = {o["ref"]: o for o in record["observations"]}
        for rev in record["revisions"][:-1]:
            old = observed[rev["evidence"]["ref"]]
            # The predecessor may have a different URL or narrower rights.
            source = file["sources"][old["ref"]]
            old_target = dict(target, url=source["url"])
            prior = dict(item=old, source=source, body=None)
            if not all(_access(panel, old_target, register, old["printed_name"], prior, panel[k])["display"]
                       for k in ("generated_at", "delivery_at")):
                continue
            history.append(dict(document_id=did, lot=doc["lot"], role=role, version=rev["label"],
                                source_name=old["printed_name"],
                                captured_at=old["captured_at"], reference=old["transfer_id"],
                                access="historical", superseded_by=current["label"]))
    return row, history, file["body"] if mirror else None


def _lot(panel, snap, local, read):
    pub, register = snap["pub"], snap["register"]
    manifest = dict(pub["manifest"], select=local)
    tender = dict(manifest=manifest)
    if any(d["lot"] == local and d["url"] and d["role"] and d["role"] != "external"
           for d in register["documents"]):
        tender["terms"] = panel["terms"]
    at = panel["delivery_at"]
    availability = diagnose(dict(start=stamp(utc(at) - timedelta(days=1)), end=at,
                                 attempt_cap=3, open_bonus=1, tenders=[tender]))
    status, = availability["tenders"]
    current, history, approved, missing = [], [], [], []
    for i, entry in enumerate(availability["documents"], 1):
        row, prior, data = _row(panel, snap, entry, i, read)
        if row["availability"] in ("superseded", "withdrawn", "lot_withdrawn"):
            history.append(row)
            continue
        history.extend(prior)
        current.append(row)
        if data:
            approved.append((row, data))
        if entry["reason"] in ("missing", "unverified", "temporary_failure",
                               "verification_failed", "placeholder", "unsupported_link"):
            missing.append(dict(document_id=row["document_id"], lot=local, role=row["role"],
                                title=row["title"], reason=entry["reason"], sha256=None,
                                requirement=row["requirement"], references=row["references"]))
    active = {row["document_id"]: row for row in current}
    # Check the issuer's original identity even if either display grant
    # is absent. A redacted title has no bearing on the legal relationship.
    for row in current:
        file = snap["files"].get(row["document_id"])
        if not file or not file["correction"]:
            continue
        binding = file["correction"]
        correction = active[binding["document_id"]]
        source = snap["roles"][binding["document_id"]]
        require(source["manifest_role"] == "amendment"
                and source["lot_id"] == row["lot_id"] == correction["lot_id"]
                and source["revision_id"] == binding["revision_id"] == correction["revision_id"]
                and row["publication_revision"] == binding["publication_revision"]
                == correction["publication_revision"], "Correction outside current pack")
        if row["correction"] and not (correction["generation"]["display"]
                                      and correction["delivery"]["display"]):
            row["correction"] = {k: binding[k] for k in
                                 ("document_id", "revision_id", "publication_revision")}
    bundle, data = _bundle(approved)
    pack_id = key("pack", pub["sha256"], status["lot_id"])
    return dict(pack_id=pack_id, lot=local, lot_id=status["lot_id"], lot_state=status["state"],
                current=current, history=history, missing=missing, bundle=bundle,
                warnings=availability["warnings"]), data


def _build(panel):
    snapshot, read = select(panel)
    pub, register = snapshot["pub"], snapshot["register"]
    packs, deliveries = [], []
    for lot in panel["request"]["lots"]:
        pack, data = _lot(panel, snapshot, lot, read)
        packs.append(pack)
        if data:
            deliveries.append((pack["pack_id"], data))
    header = dict(scope=register["scope"], identity=register["identity"], qualifiers=register["qualifiers"],
                  aliases=panel["request"]["aliases"], revision=pub["revision"], sha256=pub["sha256"],
                  citation=pub["citation"], published_at=pub["published_at"], effective_at=pub["effective_at"],
                  started_at=panel["started_at"], generated_at=panel["generated_at"],
                  delivery_at=panel["delivery_at"], terms_sha256=digest(panel["terms"]), **read)
    return dict(header=header, packs=packs, publication_allowed=False, network_started=False), deliveries


def build(panel, *, deliver=None):
    """Send only fully checked archives to a trusted offline (pack_id, bytes) callback."""
    require(deliver is None or callable(deliver), "Invalid delivery callback")
    try:
        raw = encode(panel).encode()
        require(len(raw) <= MAX_INPUT, "Oversized pack")
        result, deliveries = _build(json.loads(raw))
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, AssertionError,
            RecursionError, OverflowError, OSError):
        raise ValueError("Invalid contractor pack evidence or request") from None
    if deliver is not None:
        for pack_id, data in deliveries:
            deliver(pack_id, data)
    return result


def validate(panel, report):
    """Compare all typed fields to a reconstruction before trusting a saved report."""
    def check(expected, actual, path):
        require(type(expected) is type(actual), "Incorrect " + path)
        if isinstance(expected, dict):
            for name, value in expected.items():
                child = path + "." + name
                require(name in actual, "Incorrect " + child)
                check(value, actual[name], child)
            require(expected.keys() == actual.keys(), "Incorrect " + path)
        elif isinstance(expected, list):
            require(len(expected) == len(actual), "Incorrect " + path)
            for i, value in enumerate(expected):
                check(value, actual[i], path + "." + str(i))
        else:
            require(expected == actual, "Incorrect " + path)
    check(build(panel), report, "report")
    return True
