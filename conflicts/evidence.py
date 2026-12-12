"""Collect field assertions for one verified invitation, retaining their evidence."""
import re

from amendment import apply, changes_for, extract_digest
from amendment.extract import day
from lifecycle.window import instant
from lots.model import bounded, code, plain
from network.rules import identifier
from policy.model import fields, require
from rights.schema import canonical_origin
from validators.metadata import utc


NAMES = ("deadline", "opening", "emd", "estimate", "specification", "eligibility", "boq")
ROLES = ("issuer_notice", "issuer_detail", "official_mirror", "portal_listing",
         "syndicated", "executing_agency")


def claim_digest(claim, source):
    """Pin the reviewed source assignment as well as the field transcription."""
    return extract_digest(dict(source=source, claim={
        k: v for k, v in claim.items() if k != "extract_sha256"}))


def _validate_value(name, value):
    if name == "boq":
        require(len(canonical_origin(value)) + 1 < len(value) <= 2048, "Invalid file URL")
    elif name in ("deadline", "opening"):
        instant(value, "issuer_local", allow_day=True)
    elif name in ("emd", "estimate"):
        require(re.fullmatch(r"[A-Z]{3} [0-9]{1,15}(?:\.[0-9]{1,2})?", plain(value)),
                "Expected currency and an exact amount")
    else:
        plain(value, 2048)


def _approved_orders(entries, known_at):
    orders, signatures = [], {}
    for entry in bounded(entries, "orders", 32):
        fields(entry, "id document signature processed_at")
        if utc(entry["processed_at"]) > utc(known_at):
            continue
        eid = entry["id"]
        identifier(eid)
        require(eid not in signatures, "Duplicate order")
        doc, signature = entry["document"], entry["signature"]
        fields(doc, "text binding receipt tender_id extract_sha256")
        fields(doc["receipt"], "sha256 observed_at url access")
        fields(signature, "signer citation sha256 verified_at")
        identifier(signature["signer"])
        plain(signature["citation"])
        require(signature["sha256"] == doc["receipt"]["sha256"] and
                utc(doc["receipt"]["observed_at"]) <= utc(signature["verified_at"])
                <= utc(entry["processed_at"]), "Detached approval")
        orders.append({k: v for k, v in entry.items() if k != "signature"})
        signatures[eid] = signature
    return orders, signatures


def _register(panel):
    orders, signatures = _approved_orders(panel["orders"], panel["known_at"])
    # C035 checks the C031 identity, per-lot history, and C034 deadline chains.
    report = apply(dict(invitations=[panel["invitation"]], rows=orders,
                        known_at=panel["known_at"], as_of=panel["as_of"]))
    require(not report["review_required"], "Review invitation or orders first")
    invitation, = report["invitations"]
    tree = invitation["tree"]
    require(len(tree["lots"]) <= 16, "Too many lots")
    parent = tree["parent"]
    scope = parent["scope"]
    records = {row["id"]: row for row in report["candidates"]}
    require(all(row["status"] == "applied" for row in records.values()),
            "Supply only approved changes")
    founding = parent["event"]
    base = tree["evidence"][founding]
    base_known = max(parent["evidence"]["processed_at"], parent["profile"]["evidence"]["observed_at"],
                     base["observed_at"])
    require(all(row["document"]["receipt"]["sha256"] != base["sha256"]
                for row in records.values()), "Reused founding document")
    files = {doc["id"]: doc["url"] for doc in tree["documents"]}
    groups = {}
    for lot in tree["lots"]:
        local = lot["id"]
        require(lot["status"] == "active", "Withdrawn lot")
        groups[local] = {}
        first = lot["history"][0]
        initial = first["after"]
        for name in NAMES:
            value = initial.get(name)
            if name == "boq":
                selection = initial.get("extra", {}).get("current_boq")
                if selection:
                    value = files[selection]
            if value is None:
                continue
            if name in ("emd", "estimate"):
                value = f"INR {value}"
            receipt = {key: base[key] for key in ("url", "sha256", "observed_at", "access")}
            groups[local][name] = [dict(
                id=founding, source=scope["source_key"], role="issuer_notice", value=value,
                issued_on=first["issued_on"], effective_on=first["issued_on"], processed_at=base_known,
                receipt=receipt, citation=first["citation"], predecessor=None, competent=True,
                extra=initial.get("extra", {}))]
        for change in changes_for(report, scope["tender_id"], local):
            name, eid, value = change["field"], change["event"], change["after"]
            row = records[eid]
            if name == "emd":
                value = f'{change["currency"]} {value}'
            if name == "boq":
                value = change["url"]
            groups[local][name].append(dict(
                id=eid, source=scope["source_key"], role="signed_amendment",
                value=value, issued_on=row["issued_on"], effective_on=row["effective_on"],
                processed_at=row["processed_at"], receipt=row["document"]["receipt"],
                citation=change["evidence"]["citation"], clause=change["clause"], raw=change["raw"],
                signature=signatures[eid], order_kind=row["kind"], native=row["native"],
                sequence=row["sequence"], extract_sha256=row["document"]["extract_sha256"],
                predecessor=change["prior_event"], competent=True))
    return tree, groups, invitation["windows"]


def _route(url, binding):
    """A shared URL may return different bytes for each reviewed tenant and selector."""
    return url, binding["tenant"], binding["selector"]


def _sources(entries, buyer, groups):
    result, routes = {}, set()
    for entry in bounded(entries, "sources", 64):
        fields(entry, "id buyer tenant selector role url citation reviewed_at mandate lots")
        for name in ("id", "buyer", "tenant", "selector"):
            identifier(entry[name])
        url = entry["url"]
        require(len(canonical_origin(url)) + 1 < len(url) <= 2048, "Invalid source URL")
        plain(entry["citation"])
        utc(entry["reviewed_at"])
        require(entry["role"] in ROLES, "Unknown role")
        lots = bounded(entry["lots"], "source lots", 16)
        require(lots and all(code(lot) in groups for lot in lots)
                and len(set(lots)) == len(lots), "Unknown or repeated source lot")
        mandate = bounded(entry["mandate"], "fields", len(NAMES))
        require(all(item in NAMES for item in mandate) and len(set(mandate)) == len(mandate),
                "Unknown or repeated mandate")
        if mandate:
            require(entry["buyer"] == buyer and entry["role"] not in ("syndicated", "executing_agency"),
                    "Unsupported grant of authority")
        route = _route(url, entry)
        require(entry["id"] not in result and route not in routes, "Conflicting source")
        routes.add(route)
        result[entry["id"]] = entry
    return result


def _claim(item, source, parent):
    fields(item, "id source receipt scope lot field value citation issued_on effective_on "
           "processed_at extract_sha256", "published_on extra file_sha256")
    fields(item["receipt"], "url observed_at sha256 access")
    receipt = item["receipt"]
    require(item["scope"] == parent["scope"], "Wrong invitation")
    require(code(item["lot"]) in source["lots"], "Wrong source lot")
    require(receipt["url"] == source["url"] and receipt["access"] == "official_link_only",
            "Unsupported link or access")
    require(re.fullmatch(r"[a-f0-9]{64}", plain(receipt["sha256"], 64)), "Missing digest")
    require(max(utc(source["reviewed_at"]), utc(receipt["observed_at"])) <= utc(item["processed_at"]),
            "Premature processing")
    require(day(item["issued_on"]) <= day(item["effective_on"]), "Reversed issuer dates")
    if "published_on" in item:
        day(item["published_on"])
    plain(item["citation"])
    extra = item.get("extra", {})
    require(isinstance(extra, dict) and len(extra) <= 16, "Invalid extras")
    for key, raw in extra.items():
        identifier(key)
        plain(raw)
    name = item["field"]
    require(name in NAMES, "Unsupported field")
    _validate_value(name, item["value"])
    if "file_sha256" in item:
        require(name == "boq" and re.fullmatch(r"[a-f0-9]{64}", plain(item["file_sha256"], 64)),
                "Invalid BOQ file digest")
    require(item["extract_sha256"] == claim_digest(item, source), "Changed source or claim")
    return dict(item, role=source["role"], competent=name in source["mandate"], predecessor=None)


def collect(panel):
    tree, groups, windows = _register(panel)
    parent = tree["parent"]
    sources = _sources(panel["sources"], parent["profile"]["buyer"], groups)
    require(parent["scope"]["source_key"] not in sources, "Reserved issuer key")
    seen = set(tree["evidence"])
    receipts, locators, used = {}, {}, {}
    for receipt in tree["evidence"].values():
        position = _route(receipt["url"], parent["profile"]), receipt["observed_at"]
        require(position not in receipts, "Duplicate issuer receipt")
        receipts[position] = receipt["sha256"]
    for item in bounded(panel["claims"], "claims", 128):
        require(isinstance(item, dict), "Expected an observation")
        if utc(item.get("processed_at")) > utc(panel["known_at"]):
            continue
        identifier(item.get("id"))
        identifier(item.get("source"))
        source = sources.get(item["source"])
        require(source and item["id"] not in seen, "Unknown source or duplicate event")
        seen.add(item["id"])
        row = _claim(item, source, parent)
        local = code(row["lot"])
        require(local in groups, "Unknown lot")
        receipt = row["receipt"]
        position = _route(receipt["url"], source), receipt["observed_at"]
        require(receipts.setdefault(position, receipt["sha256"]) == receipt["sha256"],
                "Conflicting receipts")
        locator = (row["source"], receipt["sha256"], row["citation"], local, row["field"])
        fact = (row["value"], row["issued_on"], row["effective_on"], row.get("file_sha256"))
        require(locators.setdefault(locator, fact) == fact, "Conflicting extract at one citation")
        if row["effective_on"] <= panel["as_of"][:10]:
            groups[local].setdefault(row["field"], []).append(row)
            used[item["source"]] = source
    return tree, groups, windows, used
