"""Append and verify scoped, content-addressed field observations."""

from base64 import b64decode
from datetime import date
from hashlib import sha256
import re

from access.checks import array, bounded, code, integer, keys, time
from identity.model import encode, key
from network.rules import identifier
from policy.model import require
from provenance import explain
from revisions.model import digest
from rights.schema import canonical_origin


def scope_check(scope):
    keys(scope, "tenant source source_key selector origin tender_id lot")
    for name in ("tenant", "source"):
        code(scope[name])
    for name in ("source_key", "selector", "tender_id", "lot"):
        identifier(scope[name])
    require(canonical_origin(scope["origin"]) == scope["origin"], "Expected a static origin")


def observation_id(scope, observation):
    """An acquisition identity is independent of processing, retries and key order."""
    bounded([scope, observation])
    scope_check(scope)
    require(type(observation) is dict and type(observation.get("body_b64")) is str,
            "Missing original bytes")
    require(observation.get("source_key") == scope["source_key"] and
            canonical_origin(observation.get("url")) == scope["origin"], "Source mismatch")
    time(observation.get("observed_at"))
    raw = b64decode(observation["body_b64"], validate=True)
    return key("obs", scope, observation["url"], observation["observed_at"], sha256(raw).hexdigest())


def _envelope(event, parent):
    return dict(event=event, parent=parent, sha256=digest([parent, event]))


def verify(rows):
    """Check append order, prior hashes and duplicate identities. Return first bad index."""
    seen = {}
    parent = None
    for number, row in enumerate(rows, 1):
        keys(row, "event parent sha256")
        event = row["event"]
        if row != _envelope(event, parent) or event["revision"] != number:
            return number
        oid = observation_id(event["scope"], event["observation"])
        if oid in seen:
            return number
        seen[oid] = number
        parent = row["sha256"]
    return None


def append(rows, event):
    """Return a new prefix. A byte-for-byte logical retry has no effect."""
    from copy import deepcopy
    bounded([rows, event])
    array(rows, 128)
    require(verify(rows) is None, "Broken prefix")
    oid = observation_id(event["scope"], event["observation"])
    for row in rows:
        prior = row["event"]
        require(prior["scope"] == event["scope"], "Wrong stream")
        if observation_id(prior["scope"], prior["observation"]) == oid:
            require(encode(prior) == encode(event), "Append a correction")
            return deepcopy(rows)
    require(len(rows) < 128 and event["revision"] == len(rows) + 1, "Append a correction")
    require("error" not in decode(event), "Invalid evidence locator")
    if rows:
        require(rows[-1]["event"]["shown_at"] < event["shown_at"], "Reversed display time")
    return deepcopy(rows + [_envelope(event, rows[-1]["sha256"] if rows else None)])


def _release(label):
    require(type(label) is str and re.fullmatch(r"[A-Za-z0-9_.+-]{1,64}", label)
            and label.lower() not in {"latest", "ai", "unknown", "current"}, "Unversioned release")


def _review(review, fields):
    keys(review, "actor case reason field")
    code(review["actor"])
    code(review["case"])
    name = review["field"]
    require(type(name) is str and name in fields and review["reason"] in
            ("issuer-correction", "transcription-error", "verified-reading"), "Unexplained override")
    return dict(review, evidence=fields[name]["pointer"])


def _value(name, fact):
    raw = fact["raw"]
    if name in ("deadline", "published"):
        require("source_time" in fact and fact["source_time"]["precision"] and
                fact["source_time"]["reason"] in (None, "missing_date", "missing_time",
                                                 "missing_timezone", "missing_year"),
                "Invalid time assertion")
    else:
        require("source_time" not in fact, "Unexpected time")
        if name in ("emd", "rate"):
            require(re.fullmatch(r"[0-9]{1,15}(?:\.[0-9]{1,4})?", raw), "Expected amount")
        else:
            require(name == "status" and raw in ("open", "closed", "awarded", "withdrawn"),
                    "Unsupported assertion")
    return raw


def decode(event):
    """Verify a C019 extraction and its one-based plain-text page/paragraph index."""
    keys(event, "scope revision observation adapter release page_count paragraphs shown_at",
         "review signature policy retention restricted")
    scope = event["scope"]
    capture = event["observation"]
    oid = observation_id(scope, capture)
    number = integer(event["revision"], 1, 128)
    require(capture.get("sequence") == number and "event" not in capture, "Wrong sequence")
    require(array(capture.get("fields"), 5), "No field")
    history = explain(dict(record_id=scope["tender_id"], observations=[capture]))["fields"]
    for k in ("observed_at", "fetched_at", "processed_at"):
        time(capture[k])
    require(time(event["shown_at"]) >= time(capture["processed_at"]), "Premature display")
    manifest = event["release"]
    keys(manifest, "parser schema rules")
    for tag in (event["adapter"], capture["parser_version"], capture["normalization_version"],
                *manifest.values()):
        _release(tag)
    body = b64decode(capture["body_b64"], validate=True)
    pages = body.decode("utf-8").split("\f")
    count = integer(event["page_count"], 1, 1024)
    require(count == len(pages), "Page inventory differs")
    paragraphs = event["paragraphs"]
    require(type(paragraphs) is dict and paragraphs.keys() == history.keys(), "Missing locator")
    sha = sha256(body).hexdigest()
    result = dict(observation_id=oid, revision=number, tender_id=scope["tender_id"],
                  lot=scope["lot"], shown_at=event["shown_at"],
                  observed_at=capture["observed_at"], fetched_at=capture["fetched_at"],
                  processed_at=capture["processed_at"], url=capture["url"], sha256=sha,
                  bytes=len(body), pages=count, adapter=event["adapter"],
                  parser=capture["parser_version"], normalization=capture["normalization_version"],
                  release=manifest, fields={})
    for name, series in sorted(history.items()):
        fact, = series["observations"]
        value = _value(name, fact)
        page = fact["evidence"].get("page")
        para = integer(paragraphs[name], 1, 100000)
        require("cell" not in fact["evidence"] and type(page) is int, "Expected a page locator")
        lines = pages[page - 1].split("\n") if 1 <= page <= count else []
        if para > len(lines) or lines[para - 1] != name + " = " + value:
            return dict(error="broken-locator", revision=number, field=name,
                        page=page, paragraph=para, page_count=count)
        pointer = dict(sha256=sha, page=page, paragraph=para)
        result["fields"][name] = dict(value=value, pointer=pointer, time=fact.get("source_time"))
    if "review" in event:
        result["review"] = _review(event["review"], result["fields"])
    if "signature" in event:
        signature = event["signature"]
        keys(signature, "signer sha256 page")
        code(signature["signer"])
        integer(signature["page"], 1, count)
        require(signature["sha256"] == sha, "Unbound signature assertion")
        result["reported_signature"] = signature
    if "policy" in event:
        rule = event["policy"]
        keys(rule, "rule effective_on resource mode")
        code(rule["rule"])
        require(rule["resource"] == "drawing" and rule["mode"] in ("link-only", "withhold")
                and date.fromisoformat(rule["effective_on"]).isoformat() == rule["effective_on"]
                and rule["effective_on"] <= event["shown_at"][:10], "Unclear source restriction")
        result["policy"] = dict(rule, mirror_allowed=False)
    if "retention" in event:
        intent = event["retention"]
        keys(intent, "hold requested")
        require(type(intent["hold"]) is bool and intent["requested"] == "delete", "Unknown retention")
        result["retention"] = dict(intent, outcome="blocked" if intent["hold"] else "needs-review")
    if "restricted" in event:
        hidden = event["restricted"]
        keys(hidden, "", "contact attachment_token private_url")
        require(all(type(v) is str and len(v) <= 512 for v in hidden.values()), "Invalid placeholder")
    return result
