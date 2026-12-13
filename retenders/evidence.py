"""Project independent calls from scoped, fully cited issuer extracts."""
from base64 import b64decode
from datetime import datetime
from hashlib import sha256
import re

from dedup import adjudicate
from identity.model import MAX_INPUT, encode, key
from lots.model import bounded, plain
from network.rules import identifier
from policy.model import fields, require
from rounds import trace


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def _known(value):
    plain(value, 256)
    require(any(ch.isalnum() for ch in value) and value.casefold() not in {
        "unknown", "n/a", "na", "none", "nil", "null", "pending", "tbd", "not available",
    }, "Unusable identity or scope")
    return value


def _extract(delivery):
    """Require a complete reviewed line-oriented capture, including any negative qualifiers."""
    fields(delivery, "profile record envelope kind observation")
    obs = delivery["observation"]
    require(isinstance(obs, dict) and isinstance(obs.get("body_b64"), str), "Missing capture")
    items = bounded(obs.get("fields"), "fields", 24)
    lines = []
    for item in items:
        fields(item, "name raw kind")
        identifier(item["name"])
        require(item["kind"] == "text", "Use the lot schedule for dates")
        lines.append(item["name"] + " = " + plain(item["raw"], 2048))
    body = b64decode(obs["body_b64"], validate=True)
    require(body == "\n".join(lines).encode(), "Fields differ from complete capture")
    facts = {item["name"]: item["raw"] for item in items}
    require(len(facts) == len(items) and {"portal_id", "reference", "round", "financial_year",
            "title"} <= facts.keys(), "Expected a unique printed identity")
    require("extra_predecessor" not in facts, "Use one explicit lot mapping format")
    for name in ("portal_id", "reference", "round", "extra_division", "extra_district"):
        if name in facts:
            _known(facts[name])
    for name in ("extra_package", "extra_lot"):
        require(facts.get(name, "all") == "all", "Expected whole invitation")
    return facts


def _register(panel):
    invites = bounded(panel["invitations"], "invitations", 16)
    notices, inputs = {}, {}
    for invite in invites:
        fields(invite, "delivery events")
        delivery = invite["delivery"]
        facts = _extract(delivery)
        require(delivery["kind"] == "detail", "Need founding detail")
        name = facts["portal_id"]
        require(name not in inputs, "Ambiguous portal ID")
        events = bounded(invite["events"], "events", 1)
        require(events, "Missing schedule")
        event = events[0]
        fields(event, "id scope predecessor issued_on add expected evidence", "documents estimate emd")
        bounded(event["add"], "lots", 64)
        bounded(event.get("documents", []), "documents", 64)
        fields(event["evidence"], "url sha256 observed_at access")
        expected = digest({k: v for k, v in event.items() if k != "evidence"})
        require(event["evidence"]["sha256"] == expected, "Schedule digest mismatch")
        local = key("issuer", name)
        notices[local] = [delivery]
        inputs[name] = (local, facts)
    current = _known(panel["current"])
    require(current in inputs, "No current notice")
    originals = trace({k: panel[k] for k in ("invitations", "orders", "as_of", "known_at")})
    rows = {r["tender_id"]: r for r in originals["rounds"]}
    require(len(rows) == len(inputs), "Provide only visible invitations")
    mirrors = {}
    for delivery in bounded(panel.get("syndication", []), "syndication", 24):
        copy = _extract(delivery)
        require(delivery["kind"] in ("listing", "detail") and copy == inputs[current][1],
                "Syndication differs from original")
        local = key("mirror", delivery)
        mirrors[local] = delivery
    notices.update({name: [value] for name, value in mirrors.items()})
    files = panel.get("files", {})
    require(isinstance(files, dict) and files.keys() <= inputs.keys(), "Detached document")
    bound = {inputs[name][0]: data for name, data in files.items()}
    if current in files:
        bound.update({name: files[current] for name in mirrors})
    require(all(isinstance(v, str) for v in bound.values()) and
            sum(map(len, bound.values())) <= MAX_INPUT, "Excessive attachment expansion")
    result = adjudicate(dict(notices=notices, files=bound))
    target = inputs[current][0]
    for group in result["groups"]:
        if target in group:
            require(set(group) == {target, *mirrors}, "Unbound syndication or duplicate invitation")
        else:
            require(len(group) == 1, "Two register entries are aliases")
    sources = {name: data["observations"][0] for name, data in result["sources"].items()}
    return inputs, rows, sources, sorted(mirrors), originals["warnings"] + result["warnings"]


def _terms(lot, state, issued):
    extra = lot["extra"] or {}
    times = [lot["deadline"]] if lot["deadline"] else []
    if "prior_closes" in extra:
        prior = extra["prior_closes"].split(" -> ")
        require(times and len(prior) <= 16, "Missing final deadline or excessive extensions")
        times = prior + times
    for value in times:
        require(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(?::[0-9]{2})?", value)
                and value[:10] >= issued, "Invalid schedule time")
    closes = list(map(datetime.fromisoformat, times))
    require(all(a < b for a, b in zip(closes, closes[1:])), "Invalid extension history")
    measure = None
    if {"item", "unit", "quantity"}.intersection(extra):
        require({"item", "unit", "quantity"} <= extra.keys()
                and re.fullmatch("[1-9][0-9]{0,11}", extra["quantity"]), "Invalid measured work")
        measure = dict(item=_known(extra["item"]), unit=_known(extra["unit"]),
                       quantity=int(extra["quantity"]))
    return dict(lot_id=lot["lot_id"], label=lot["label"], status=state["status"],
                title=lot["title"], worksites=lot["worksites"], opening=lot["opening"],
                estimate_inr=lot["estimate"], specification=lot["specification"],
                eligibility=lot["eligibility"], sublots=lot["sublots"],
                deadline_history=times, emd_inr=lot["emd"], award=extra.get("award"),
                measure=measure, citation=lot["history"][0]["citation"], extra=extra)


def _record(row, event, facts):
    tree = row["register"]
    parent = tree["parent"]
    first = row["timeline"][0]
    issued = first["effective_at"]
    require(first["observation_id"] == event["observation_id"], "Detached register")
    require(facts.get("extra_issued", issued) == issued, "Contradictory issue date")
    costs = facts.get("extra_fee_inr")
    if costs is not None:
        require(re.fullmatch(r"0|[1-9][0-9]{0,14}", costs), "Expected whole INR")
    lots = {lot["id"]: _terms(lot, row["lots"][lot["id"]], issued) for lot in tree["lots"]}
    if "extra_file_sha256" in facts:
        require(len(tree["documents"]) == 1, "A fingerprint needs a single named file")
        tree["documents"][0]["sha256"] = facts["extra_file_sha256"]
    require(issued <= event["metadata"]["observed_at"][:10] and
            issued <= tree["evidence"][first["id"]]["observed_at"][:10], "Premature capture")
    return dict(portal_id=facts["portal_id"], tender_id=row["tender_id"], title=parent["title"],
                reference=parent["scope"]["reference"], financial_year=parent["financial_year"],
                wording=row["round"], issued_on=issued, profile=parent["profile"],
                division=facts.get("extra_division"), district=facts.get("extra_district"),
                fee_inr=int(costs) if costs is not None else None, emd_inr=parent["emd"],
                estimate_inr=parent["estimate"],
                observation_id=event["observation_id"], source=event["metadata"], fields=event["fields"],
                schedule=tree["evidence"][first["id"]], orders=row["timeline"][1:],
                lots=lots, documents=tree["documents"], predecessors=[], successors=[])


def prepare(panel):
    inputs, rows, sources, mirrors, warnings = _register(panel)
    records, by_id = {}, {}
    for name, (local, facts) in sorted(inputs.items()):
        event = sources[local]
        row = by_id[name] = rows[event["tender_id"]]
        records[name] = _record(row, event, facts)
        warnings.extend(dict(portal_id=name, **w) for w in row["register"]["warnings"])
    current = records[panel["current"]]
    postings = []
    for local in mirrors:
        event = sources[local]
        require(current["issued_on"] <= event["metadata"]["observed_at"][:10] and
                max(event["profile"]["evidence"]["observed_at"], event["metadata"]["processed_at"])
                <= panel["known_at"], "Mirror outside the observation window")
        postings.append(dict(observation_id=event["observation_id"], profile=event["profile"],
                             source=event["metadata"]))
    return records, by_id, postings, warnings
