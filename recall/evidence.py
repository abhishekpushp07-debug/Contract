"""Validation of independent, scoped notice registers and audit boundaries."""
from datetime import datetime, timedelta
import re

from policy.model import fields, require
from registry.model import distinct, instant, items, key, label
from sampling import draw, open_holdout
from sampling.design import IST, digest, number


def _printed(value):
    require(type(value) is str and 1 <= len(value) <= 128 and value.strip() == value
            and value.isprintable() and any(c.isalnum() for c in value)
            and not any(x in value.casefold() for x in ("//", "?", "@", "=", "bearer ")),
            "Invalid printed identifier or title")
    return value


def identity(obj, selected, sources):
    fields(obj, "unit office year round id")
    uid = obj["unit"]
    require(type(uid) is str and uid in selected, "Identity outside selection")
    sid = uid.split("@")[0]
    require(obj["office"] in sources[sid]["buyers"], "Office outside source")
    return uid, obj["office"], key(obj["year"]), key(obj["round"]), _printed(obj["id"])


def tender(k):
    """Detect identity reuse across days within this tenant's audit."""
    return (k[0].split("@")[0], *k[1:])


def selection(truth):
    fields(truth, "frame seed origin unit registers", "links omissions exclusions holdout")
    require(truth["origin"] == "official_register" and truth["unit"] == "tender",
            "Use independent publisher records at tender level")
    frame, seed = truth["frame"], truth["seed"]
    plan = draw(frame, seed)
    sources = {s["id"]: s for s in plan["frame"]["directory"]["sources"]}
    selected = plan["selected_ids"]
    if "holdout" in truth:
        holdout = truth["holdout"]
        fields(holdout, "commitment opened_at custodian")
        key(holdout["custodian"])
        require(instant(holdout["opened_at"]) >= instant(plan["frame"]["window"]["end"]),
                "Premature release")
        selected = open_holdout(frame, seed, holdout["commitment"])
    require(0 < len(selected) <= 512, "Expected 1 to 512 selected publisher-days")
    return plan, sources, set(selected)


def registers(truth, sources, selected):
    records, proofs, seen, citations = {}, {}, set(), set()
    for register in items(truth["registers"], 512):
        fields(register, "unit frame_sha256 route reference saved_at reviewer complete "
                         "confirmed_count notices sha256")
        uid = register["unit"]
        require(type(uid) is str and uid in selected and uid not in proofs, "Unexpected register")
        sid, day = uid.split("@")
        source = sources[sid]
        require(register["frame_sha256"] == truth["frame"]["frame_sha256"]
                and register["route"] == source["route"] and register["complete"] is True,
                "Incomplete or unrelated register")
        require(register["sha256"] == digest({k: v for k, v in register.items() if k != "sha256"}),
                "Register changed")
        key(register["reviewer"])
        citations.add(key(register["reference"]))
        saved = instant(register["saved_at"])
        start = datetime.fromisoformat(day).replace(tzinfo=IST)
        require(saved >= start + timedelta(days=1)
                and (source["until"] is None or saved.astimezone(IST).date().isoformat() <= source["until"]),
                "Register clock outside audit")
        rows = items(register["notices"], 2048)
        require(number(register["confirmed_count"], 0, 2048) == len(rows), "Unverified count")
        for row in rows:
            fields(row, "identity issued_at title lots status proof citation", "reason closing_at signature")
            k = identity(row["identity"], selected, sources)
            require(k[0] == uid and tender(k) not in seen, "Conflicting or repeated tender")
            seen.add(tender(k))
            require(instant(row["issued_at"]).astimezone(IST).date().isoformat() == day,
                    "Issue date outside register")
            if row.get("closing_at") is not None:
                require(instant(row["issued_at"]) < instant(row["closing_at"]), "Invalid closing time")
            _printed(row["title"])
            distinct(row["lots"], 128, _printed)
            require(row["proof"] in ("listing", "signed_notice"), "Unsupported proof")
            if row["proof"] == "signed_notice":
                attestation = row.get("signature")
                fields(attestation, "signed_sha256 reviewer checked_at")
                key(attestation["reviewer"])
                value = attestation["signed_sha256"]
                require(type(value) is str and re.fullmatch("[0-9a-f]{64}", value)
                        and instant(attestation["checked_at"]) >= saved, "Invalid signature review")
            else:
                require("signature" not in row, "Unexpected signature review")
            citations.add(key(row["citation"]))
            require(row["status"] in ("eligible", "ambiguous", "excluded"), "Unknown status")
            if row["status"] != "eligible":
                key(row.get("reason"))
            else:
                require("reason" not in row, "Invalid exclusion")
            records[k] = row
        proofs[uid] = {k: v for k, v in register.items() if k != "notices"}
    require(set(proofs) == selected, "Missing selected register")
    return records, proofs, citations


def aliases(truth, records, sources, selected):
    """Admit only disjoint, directly reviewed cross-portal pairs."""
    linked, used = {}, set()
    for link in items(truth.get("links", []), 512):
        fields(link, "primary alternate citation reviewer decision")
        require(link["decision"] == "link", "Unapproved cross-post")
        key(link["citation"])
        key(link["reviewer"])
        first, second = (identity(link[k], selected, sources) for k in ("primary", "alternate"))
        require(first in records and second in records and first not in used and second not in used,
                "Missing or multiply linked cross-post")
        require(first[0].split("@")[0] != second[0].split("@")[0] and first[1:4] == second[1:4]
                and records[first]["status"] == records[second]["status"] == "eligible"
                and records[first]["lots"] == records[second]["lots"], "Conflicting cross-post")
        linked[second] = first
        used.update((first, second))
    return linked


def boundaries(truth, selected, sources):
    absent = set()
    for row in items(truth.get("omissions", []), 512):
        fields(row, "source level state citation")
        sid = key(row["source"])
        require(sid not in sources and sid not in absent, "Expected a source absent from the frame")
        absent.add(sid)
        key(row["citation"])
        label(row["state"])
        require(row["level"] in ("central", "state", "district", "municipal", "rural", "department"),
                "Invalid omitted level")
    for row in items(truth.get("exclusions", []), 512):
        fields(row, "unit resource reason citation")
        require(type(row["unit"]) is str and row["unit"] in selected and row["resource"] == "document",
                "Only separate document exclusions")
        key(row["reason"])
        key(row["citation"])


def check_blind(truth, observed, records, plan, sources):
    if "holdout" not in truth:
        require("blind" not in observed, "No sealed sample")
        return None
    require("previous" not in observed, "Holdout is for one frozen version")
    holdout = truth["holdout"]
    blind = observed.get("blind")
    fields(blind, "locked_at used_to_tune prior_identities training_complete reference")
    key(blind["reference"])
    require(blind["used_to_tune"] is False and blind["training_complete"] is True
            and instant(blind["locked_at"]) < instant(holdout["opened_at"]) <= instant(observed["as_of"]),
            "Holdout not isolated")
    development = set(plan["selected_ids"])
    prior = {tender(identity(obj, development, sources)) for obj in items(blind["prior_identities"], 2048)}
    require(prior.isdisjoint(tender(k) for k in records), "Known tender in holdout")
    return dict(partition="holdout", commitment=holdout["commitment"], opened_at=holdout["opened_at"],
                locked_at=blind["locked_at"], training_reference=blind["reference"],
                declared_prior_tenders=len(prior), used_to_tune=False, independence_verified=False)
