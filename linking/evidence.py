"""Bind reviewed order extracts to one C061 discovery and complete C033 trees."""
from datetime import date, timedelta
import json
import re

from adapter.cli import _unique
from amendments import discover_amendments
from budget.model import digest
from identity.model import encode, key
from lots import inspect
from lots.model import bounded, code, plain, validate_facts
from network.rules import identifier
from policy.model import fields, require
from rights.schema import canonical_origin
from validators.metadata import utc


def local_day(at):
    """Use the India civil date for issuer day comparisons only."""
    return (utc(at) + timedelta(minutes=330)).date().isoformat()


def literal(value):
    raw = plain(value, 256)
    require(any(c.isalnum() for c in raw) and raw.casefold() not in
            ("unknown", "none", "null", "na", "n/a", "nil", "pending", "tbd", "not available"),
            "Unknown identifier")
    return raw


def _claim(item, identity):
    fields(item, "lots", "reference portal_id href worksheet alias division financial_year round package")
    lots = bounded(item["lots"], "targets", 32)
    require(lots and len(set(map(code, lots))) == len(lots), "Expected distinct printed lot codes")
    for name in ("reference", "division", "financial_year", "round"):
        if name in item:
            literal(item[name])
    if "package" in item:
        require(len(lots) == 1 and item["package"] == item["reference"] + "/" + lots[0],
                "Conflicting package suffix")
    if "portal_id" in item:
        code(item["portal_id"])
    if "href" in item:
        require(len(item["href"]) <= 2048 and canonical_origin(item["href"]) == identity["origin"],
                "Untrusted parent hyperlink")
    if "worksheet" in item:
        cell = item["worksheet"]
        fields(cell, "sheet cell value sha256 filename")
        plain(cell["sheet"], 128)
        plain(cell["filename"], 256)
        require(re.fullmatch("[A-Z]{1,3}[1-9][0-9]{0,6}", cell["cell"])
                and re.fullmatch("[a-f0-9]{64}", cell["sha256"]), "Invalid BOQ evidence")
        code(cell["value"])
    if "alias" in item:
        edge = item["alias"]
        fields(edge, "source_id origin source_key portal_id citation")
        identifier(edge["source_id"])
        code(edge["portal_id"])
        plain(edge["citation"])
        require("portal_id" in item and "href" not in item and "worksheet" not in item
                and edge["source_id"] != identity["source_id"]
                and canonical_origin(edge["origin"]) == edge["origin"]
                and re.fullmatch("src-[0-9a-f]{64}", edge["source_key"]),
                "Expected a cited cross-portal mapping")


def _extract(row):
    body = json.loads(row["body"], object_pairs_hook=_unique)
    fields(body, "issued_on citation parents key_kind", "payload deadline")
    plain(body["citation"])
    issued = body["issued_on"]
    # C061 normalizes every known register clock to UTC. Visibility may be
    # the earliest evidence even when the publisher omitted publication.
    clocks = (row["published_at"], row["visible_at"], row["first_seen"])
    earliest = min(stamp for stamp in clocks if stamp is not None)
    require(date.fromisoformat(issued).isoformat() == issued
            and issued <= local_day(earliest), "Invalid order date")
    identity = row["identity"]
    claims = bounded(body["parents"], "references", 8)
    require(claims, "Missing order scope")
    for claim in claims:
        _claim(claim, identity)
        if "href" in claim:
            require(row["manifest"] and any(entry["url"] == claim["href"]
                    for entry in row["manifest"]["entries"]), "Missing parent anchor")
    if identity["lot"] is not None:
        require(all(c["lots"] == [identity["lot"]] for c in claims), "Conflicting register lot")
    kind = body["key_kind"]
    if kind == "docket":
        require(identity["tender"] == identity["native"], "Unbound docket")
    else:
        require(len(claims) == 1 and kind in ("portal_id", "reference", "worksheet"),
                "Ambiguous register key")
        printed = claims[0][kind]
        require(identity["tender"] == (printed["value"] if kind == "worksheet" else printed),
                "Conflicting register ID")
    if "deadline" in body:
        change = body["deadline"]
        fields(change, "before after")
        for value in change.values():
            validate_facts(dict(deadline=value))
        require(change["before"] != change["after"], "Empty change")
    require(isinstance(body.get("payload", {}), dict), "Expected a JSON payload")
    encode(body).encode()  # Reject nonfinite numbers and invalid Unicode in nested JSON.
    return body


def read_order(amendment):
    fields(amendment, "discovery id body_sha256", "steps audit")
    discovery = discover_amendments(amendment["discovery"])
    candidate, = [c for c in discovery["candidates"] if c["id"] == amendment["id"]]
    require(candidate["trigger"] == "new_id" and candidate["status"] == "review"
            and len(candidate["observations"]) == 1, "Need one complete new register order")
    page, row = next((p, r) for check in discovery["checks"] for p in check["current"]["pages"]
                     for r in p["rows"] if r["reference"] == candidate["discovery_reference"])
    require(row["body"] and row["body_sha256"] == amendment["body_sha256"]
            and row["board"] and row["identity"] == candidate["identity"],
            "Unbound order extract")
    body = _extract(row)
    body.setdefault("payload", {})
    return dict(id=candidate["id"], identity=row["identity"], event_id=row["event_id"],
                body_sha256=row["body_sha256"], observation=row, source=page["source"],
                discovered_at=candidate["discovered_at"], discovery_warnings=discovery["warnings"],
                **body)


def parent_key(notice):
    """Distinguish different founding observations even if a buyer reused a number."""
    return key("parent", notice["delivery"], notice["events"][0])


def invitation(notice):
    fields(notice, "delivery events")
    tree = inspect(notice)
    require(tree["completeness"]["complete"] is True, "Incomplete invitation")
    info = tree["parent"]
    source = info["profile"]
    observation = info["evidence"]
    require(source["evidence"]["observed_at"] <= observation["observed_at"], "Late directory citation")
    for receipt in tree["evidence"].values():
        require(receipt["issued_on"] <= local_day(receipt["observed_at"]), "Future issuer event")
    values = {field["name"]: field["raw"] for field in notice["delivery"]["observation"]["fields"]}
    for name in ("reference", "extra_division", "round"):
        if name in values:
            literal(values[name])
    if "portal_id" in values:
        code(values["portal_id"])
    issue = tree["evidence"][info["event"]]
    known = max(observation["processed_at"], *(r["observed_at"] for r in tree["evidence"].values()))
    return dict(parent=parent_key(notice), scope=info["scope"], title=info["title"],
                reference=info["scope"]["reference"], financial_year=info["financial_year"],
                round=info["round"], division=values.get("extra_division"), portal_id=values.get("portal_id"),
                profile=source, observation=observation, observation_id=info["observation_id"],
                issue=issue, last_issue=notice["events"][-1]["issued_on"], available_at=known, input_sha256=digest(notice), warnings=tree["warnings"],
                lots={lot["id"]: dict(lot_id=lot["lot_id"], status=lot["status"],
                                      created=lot["history"][0]["issued_on"],
                                      citation=lot["history"][0]["citation"],
                                      latest=lot["history"][-1]["event"], deadline=lot["deadline"])
                      for lot in tree["lots"]})
