"""Independent manifest entries, explicit revision chains and offline file checks."""
from datetime import datetime, timezone
from hashlib import sha256
import re

from attachments import locator
from budget.model import fields, number
from documents.classify import LABELS
from inspection.archive import _safe
from inspection.limits import Hold
from inspection.report import _kind
from policy.model import require
from registry.model import items, key, label
from rights.schema import canonical_origin
from transfers.stream import unpack
from validators.metadata import stamp, utc


FORMATS = {"pdf": "pdf", "xlsx": "workbook", "zip": "zip"}
ROLES = {**LABELS, "standard bid contract booklet": "sbd", "priced schedule": "boq",
         "annexure": "annexure", "archive": "archive"}


def role(title):
    text = " ".join(label(title).casefold().split())
    if re.fullmatch(r"(drawing|annexure) [a-z0-9]{1,20}", text):
        text = text.split()[0]
    return ROLES.get(text, "unknown").upper()


def fingerprint(value):
    require(type(value) is str and re.fullmatch("[a-f0-9]{64}", value), "Invalid SHA-256")
    return value


def expiry(value):
    require(type(value) is str and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(Z|[+-](?:0[0-9]|1[0-4]):[0-5][0-9])",
        value) and not value.endswith("-00:00"), "Missing time zone")
    instant = datetime.fromisoformat(value)
    require(abs(instant.utcoffset().total_seconds()) <= 14 * 3600, "Invalid time zone")
    return stamp(instant.astimezone(timezone.utc))


def _declarations(doc):
    if "sha256" in doc:
        fingerprint(doc["sha256"])
    if "bytes" in doc:
        number(doc["bytes"], 2**40)


def _format(name):
    return FORMATS.get(name.rpartition(".")[-1].lower()) if "." in name else None


def _index(entries):
    names, ids = set(), set()
    require(items(entries, 100), "No archive index")
    for entry in entries:
        fields(entry, "id label critical path", "bytes sha256")
        path = entry["path"]
        require(type(path) is str and len(path) <= 256 and _safe(path) and not path.endswith("/")
                and re.fullmatch(r"[A-Za-z0-9._ /-]+", path) and path.casefold() not in names
                and key(entry["id"]) not in ids and type(entry["critical"]) is bool,
                "Invalid or ambiguous member")
        names.add(path.casefold())
        ids.add(entry["id"])
        role(entry["label"])
        _declarations(entry)


def current(doc, origin, observed, now):
    """Read one explicitly ordered replacement chain. Never infer order from names."""
    fields(doc, "id label critical versions")
    key(doc["id"])
    role(doc["label"])
    require(type(doc["critical"]) is bool and items(doc["versions"], 16), "Invalid document")
    chain = {}
    previous = chosen = None
    for version in doc["versions"]:
        fields(version, "version replaces effective_at name url access link mirror",
               "sha256 bytes expires_at removed members gate")
        tag = version["version"]
        if tag is None:
            require(len(doc["versions"]) == 1, "Unknown version in replacement chain")
        else:
            key(tag)
        effective = utc(version["effective_at"])
        require(tag not in chain and version["replaces"] == previous
                and (not chain or effective > utc(chain[previous]["effective_at"])),
                "Ambiguous replacements")
        key(version["name"])
        if version["url"] is not None:
            require(canonical_origin(version["url"]) == origin and len(version["url"]) <= 512,
                    "Document outside issuer origin")
        require(version["access"] in ("public", "gated", "unknown") and
                version["link"] in ("allow", "deny", "unknown"), "Unsupported access")
        if "gate" in version:
            require(version["access"] == "gated" and version["gate"] in ("login", "fee", "unknown"),
                    "Unsupported gate")
        grant = version["mirror"]
        if grant is not None:
            fields(grant, "effect reference since until sha256")
            key(grant["reference"])
            fingerprint(grant["sha256"])
            require(grant["effect"] in ("allow", "deny", "unknown") and
                    utc(grant["since"]) < utc(grant["until"]), "Invalid mirror review")
        _declarations(version)
        if "expires_at" in version:
            require(utc(expiry(version["expires_at"])) > effective, "Expiry before revision")
        if "removed" in version:
            removal = version["removed"]
            fields(removal, "reference at")
            key(removal["reference"])
            require(effective <= utc(removal["at"]) <= now, "Invalid removal evidence")
        if "members" in version:
            require(_format(version["name"]) == "zip", "Member index without ZIP")
            _index(version["members"])
        chain[tag] = version
        previous = tag
        if effective <= now:
            chosen = version
    require(chosen and utc(doc["versions"][0]["effective_at"]) <= observed, "No active revision")
    return chosen, chain


def check_record(row, now):
    fields(row, "tender_id lot id version url", "source copy issue")
    if row["version"] is not None:
        key(row["version"])
    if row["url"] is not None:
        canonical_origin(row["url"])
    for route in ("source", "copy"):
        if route in row:
            attempt = row[route]
            fields(attempt, "checked_at reference status", "body_b64")
            key(attempt["reference"])
            number(attempt["status"], 599, minimum=100)
            require(utc(attempt["checked_at"]) <= now, "Future check")
            if "body_b64" in attempt:
                require(attempt["status"] == 200, "Unexpected bytes")
                unpack(attempt["body_b64"], 524288)
    if "issue" in row:
        issue = row["issue"]
        fields(issue, "reference opened_at scheduled_at")
        key(issue["reference"])
        opened = utc(issue["opened_at"])
        require(opened <= now and (issue["scheduled_at"] is None or
                                  opened <= utc(issue["scheduled_at"])), "Invalid issue")


def _mismatches(record, length, digest):
    if "bytes" in record and record["bytes"] != length:
        yield "length_mismatch"
    if "sha256" in record and record["sha256"] != digest:
        yield "hash_mismatch_investigate"


def _members(version, archive, parent):
    by_path = {row["path"]: row for row in archive.get("members", []) if row["state"] != "directory"}
    result = []
    for entry in version.get("members", []):
        row = by_path.pop(entry["path"], None)
        errors = []
        if not row:
            errors.append("member_missing")
        elif row["state"] != "available" or not row["verified"]:
            errors.extend(row["warnings"] or ["member_held"])
        else:
            errors.extend(_mismatches(entry, row["size"], row["sha256"]))
            if row["kind"] != _format(entry["path"]) or row["kind"] == "zip" or row["warnings"]:
                errors.append("member_format_held")
        result.append(dict(id=entry["id"], path=entry["path"], label=entry["label"], role=role(entry["label"]),
                           critical=entry["critical"], parent=parent, version=version["version"],
                           ordinal=row and row["ordinal"], sha256=row and row.get("sha256"),
                           parent_sha256=row and row["parent_sha256"], present=not errors, reasons=errors))
    return result, len(by_path)


def _inspect(job, body, attempt, version, parent):
    # Use the existing bounded member/OOXML/PDF reader on the saved bytes only.
    parsed = dict(reference=attempt["reference"], sha256=attempt["sha256"], warnings=[])
    try:
        job._identify(parsed, body, 0, True)
    except Hold as exc:
        parsed["warnings"].append(exc.reason)
    kind = parsed.get("kind")
    attempt["kind"] = kind
    reasons = attempt["reasons"]
    if kind == "html":
        reasons.append("non_document_response")
    if kind != _format(version["name"]) or kind is None:
        reasons.append("format_mismatch")
    if kind != "zip" or "archive" not in parsed:
        reasons.extend(parsed["warnings"])
        return
    archive = parsed["archive"]
    if "members" not in version:
        reasons.append("unknown_archive_index")
    elif archive["collisions"]:
        reasons.append("ambiguous_archive_paths")
    elif not reasons:
        members, extra = _members(version, archive, parent)
        attempt.update(members=members, unlisted_members=extra)
        if extra:
            reasons.append("unlisted_members")
        if any(not m["present"] for m in members):
            reasons.append("member_gap")
    reasons.extend(archive["warnings"])
    reasons.extend(parsed["warnings"])


def _assess(job, version, row, route, as_of, parent):
    check = row.get(route)
    reasons = []
    attempt = dict(available=False, reasons=reasons)
    if not check:
        reasons.append("not_observed")
        return attempt
    attempt.update({name: check[name] for name in ("reference", "checked_at", "status")})
    if version["access"] != "public":
        reasons.append(version["access"] + "_access")
    if version["version"] is None:
        reasons.append("unknown_version")
    if version["replaces"] is not None and "sha256" not in version:
        reasons.append("unverified_replacement")
    if check["checked_at"] != as_of:
        reasons.append("stale_check")
    if route == "source":
        if not version["url"] or version["link"] != "allow":
            reasons.append("link_not_approved")
        if "removed" in version:
            reasons.append("upstream_unavailable")
        if "expires_at" in version and expiry(version["expires_at"]) <= as_of:
            reasons.append("expired")
    else:
        grant = version["mirror"]
        if not grant or grant["effect"] != "allow" or not grant["since"] <= as_of < grant["until"]:
            reasons.append("mirror_not_current")
    if check["status"] != 200:
        reasons.append("link_failed" if route == "source" else "copy_failed")
    elif "body_b64" not in check:
        reasons.append("unverified_response")
    if reasons:
        return attempt
    body = unpack(check["body_b64"], 524288)
    digest = sha256(body).hexdigest()
    attempt.update(sha256=digest, bytes=len(body))
    reasons.extend(_mismatches(version, len(body), digest))
    if route == "copy" and grant["sha256"] != digest:
        reasons.append("outside_mirror_review")
    if not reasons:
        _inspect(job, body, attempt, version, parent)
    elif _kind(body) == "html":
        attempt["kind"] = "html"
        reasons.extend(["non_document_response", "format_mismatch"])
    attempt["available"] = not reasons
    return attempt


def evaluate(job, doc, version, row, as_of):
    source, copy = (_assess(job, version, row, mode, as_of, doc["id"]) for mode in ("source", "copy"))
    # Without an official digest, contradictory observations cannot establish currency.
    if (not version.get("sha256") and source.get("sha256") and copy.get("sha256")
            and source["sha256"] != copy["sha256"]):
        for attempt in (source, copy):
            attempt["available"] = False
            attempt["reasons"].append("conflicting_bytes")
            attempt.pop("members", None)
    access = version["access"]
    basis = "source" if source["available"] else "copy" if copy["available"] else None
    best = max((source, copy), key=lambda a: (a["available"], sum(m["present"] for m in a.get("members", []))))
    members = best["members"] if "members" in best else _members(version, {}, doc["id"])[0]
    member_basis = "source" if best is source else "copy"
    members = [dict(member, basis=member_basis if member["present"] else None) for member in members]
    reasons = []
    if access != "public":
        reasons.append(access + "_access")
    if version["version"] is None:
        reasons.append("unknown_version")
    if not basis:
        if "removed" in version:
            reasons.append("upstream_unavailable")
        if not row and access == "public":
            reasons.append("missing_current")
        reasons.extend(dict.fromkeys(reason for a in (source, copy) for reason in a["reasons"]
                                     if reason != "not_observed" and reason not in reasons))
        if not reasons:
            reasons.append("not_observed")
    result = dict(id=doc["id"], label=doc["label"], role=role(doc["label"]), critical=doc["critical"],
                  version=version["version"], replaces=version["replaces"], effective_at=version["effective_at"],
                  name=version["name"], access=access, gate=version.get("gate"),
                  link_review=version["link"], mirror_review=version["mirror"],
                  locator=locator(version["url"]) if version["url"] else None,
                  declared_bytes=version.get("bytes"), declared_sha256=version.get("sha256"),
                  expires_at=version.get("expires_at"), removed=version.get("removed"),
                  source=source, copy=copy, basis=basis, present=bool(basis), reasons=reasons, members=members)
    if "expires_at" in version:
        result["expiry_utc"] = expiry(version["expires_at"])
    if "issue" in row:
        issue = row["issue"]
        closed = bool(basis and version["effective_at"] <= issue["opened_at"] < as_of
                      and version.get("sha256") == best["sha256"])
        result["remediation"] = dict(issue, closed=closed, verified_sha256=best["sha256"] if closed else None,
                                     verified_at=as_of if closed else None,
                                     evidence=best["reference"] if closed else None)
    return result
