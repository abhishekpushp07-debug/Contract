"""Rehearse a failed listing refresh from two local captures without contacting an issuer."""
from copy import deepcopy
from hashlib import sha256
import json
import re

from .engine import moment, require, summarize


def _digest(rows):
    payload = json.dumps(rows, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()
    return sha256(payload).hexdigest()


def apply_failure(records, success, failure):
    """A failure updates only source health. Preserve each prior invitation clock."""
    require(success["result"] == "success" and failure["result"] == "failed"
            and moment(success["at"]) < moment(failure["at"]))
    require(len({r["id"] for r in records}) == len(records) == success["retainedCount"])
    require(all(moment(r["checked"]) <= moment(success["at"]) for r in records))
    health = summarize([success, failure], moment(failure["at"]))
    return {**health, "records": deepcopy(records)}


def verify(records, success, failure, outcome):
    if (outcome["records"] != records or outcome["result"] != "failed"
            or outcome["httpStatus"] != failure["status"] or outcome["lastAttempt"] != failure["at"]
            or outcome["lastSuccess"] != success["at"] or outcome["retainedCount"] != len(records)):
        raise AssertionError("Lost invitation checks or failed refresh")


def rehearse(directory, source, listing, explorer, requests):
    """Use an exact approved landing page plus the successful body identity."""
    require(any(s.source_id == source and s.check_scope == "listing" and s.proof
                and s.official == listing for s in directory.scopes.values()))
    visits = sorted((r for r in requests if r["url"] == listing and r["kind"] == "resource"),
                    key=lambda r: moment(r["at"]))
    require(len(visits) >= 2)
    prior, later = visits[-2:]
    require(prior["status"] == 200 and type(later["status"]) is int and 400 <= later["status"] <= 599)
    require(re.fullmatch("[a-f0-9]{64}", prior["sha256"]))
    before = []
    for row in explorer["notices"]:
        if row["collector_id"] != source:
            continue
        require(type(row.get("primary_type")) is str and row["primary_type"].strip())
        if row["primary_type"] != "invitation":
            continue
        require(row["source_url"] == listing and row["source_body_sha256"] == prior["sha256"])
        require(type(row["id"]) is str and row["id"].strip())
        before.append(dict(id=row["id"], checked=row["last_checked"]))
    require(before)
    before.sort(key=lambda row: row["id"])
    success = dict(at=prior["at"], result="success", status=200, retainedCount=len(before))
    failure = dict(at=later["at"], result="failed", status=later["status"])
    inputs = deepcopy((before, success, failure))
    after = apply_failure(before, success, failure)
    verify(*inputs, after)
    if apply_failure(*inputs) != after or inputs != (before, success, failure):
        raise AssertionError("Nonrepeatable refresh")
    controls = []
    for name in ("cleared", "redated", "failure hidden"):
        damaged = deepcopy(after)
        if name == "cleared":
            damaged["records"].clear()
        elif name == "redated":
            damaged["records"][0]["checked"] = failure["at"]
        else:
            damaged["result"] = "success"
        try:
            verify(*inputs, damaged)
        except AssertionError:
            controls.append(name)
        else:
            raise AssertionError("Missed refresh mutation")
    return dict(source=source, before=before, after=after, before_sha256=_digest(before),
                after_sha256=_digest(after["records"]), mutations_detected=controls, replay="pass")
