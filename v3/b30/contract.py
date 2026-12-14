"""B30 group 4 (feed contract): disclosure states, revision-linked deadlines, precision, active view and schema gate."""
import re
from datetime import datetime

from rights import evaluate  # reuse the dated permission engine for per-record metadata rights

from .common import ZONES, Rejected, digest, utc_text

APPROVED = ("ref", "title", "buyer", "deposit", "publication", "closing")
DATE_ONLY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIMED = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")
AMOUNT = re.compile(r"^\d{1,3}(,\d{2,3})*(\.\d{1,2})?$|^\d+(\.\d{1,2})?$")
REVISION = re.compile(r"^rev-[0-9a-f]{16}$")


def deposit_state(raw):
    """B30.16 Blank means unknown; a stated exemption stays exempt; a number is an amount; anything else is reviewed."""
    text = (raw or "").strip()
    if not text:
        return {"state": "unknown"}
    if "exempt" in text.casefold():
        return {"state": "exempt", "statement": text}
    if AMOUNT.match(text):
        return {"state": "amount", "value": text.replace(",", ""), "currency": "INR"}
    return {"state": "review", "statement": text}


def public_fields(record):
    """B30.16 Approved public fields with typed disclosure states; every other field stays private by name only."""
    public = {"ref": record["ref"], "title": record["title"], "buyer": record["buyer"],
              "deposit": deposit_state(record.get("emd"))}
    private = sorted(k for k in record if k not in APPROVED + ("id", "emd", "revisions", "deadlines", "zone",
                                                                 "resource", "synthetic"))
    return {"id": record["id"], "public": public, "private_fields": private}


def deadline_chain(record):
    """B30.17 Each deadline value must be carried by the revision it cites; the prior pair stays in the change log."""
    revisions = {r["id"]: r for r in record["revisions"]}
    resolved = []
    for entry in record["deadlines"]:
        cited = revisions.get(entry["cites"])
        if cited is None:
            raise Rejected("cited-revision-unknown", ref=record["ref"], cites=entry["cites"])
        if cited["closing"] != entry["value"]:
            raise Rejected("cited-revision-mismatch", ref=record["ref"], value=entry["value"], cites=entry["cites"],
                           carried=cited["closing"])
        resolved.append({"value": entry["value"], "revision": cited["id"], "evidence": cited["evidence"]})
    log = [{"from": a, "to": b} for a, b in zip(resolved, resolved[1:])]
    return {"ref": record["ref"], "current": resolved[-1], "change_log": log}


def endpoint(raw, zone):
    """B30.18 Keep day precision for date-only values; convert only timed values from the source zone."""
    if raw is None:
        return {"precision": "unknown"}
    if DATE_ONLY.match(raw):
        return {"precision": "day", "date": raw}
    if TIMED.match(raw):
        local = datetime.strptime(raw, "%Y-%m-%d %H:%M").replace(tzinfo=ZONES[zone])
        return {"precision": "minute", "local": local.isoformat(timespec="minutes"), "utc": utc_text(local)}
    raise Rejected("endpoint-unparsed", value=raw)


def endpoints(record):
    return {k: endpoint(record.get(k), record["zone"]) for k in ("publication", "closing")}


def active_view(events):
    """B30.19 Fold verified events over immutable history; an annulment at any date removes the invitation."""
    history, active, pending = {}, {}, {}
    for e in sorted(events, key=lambda e: e["seq"]):
        history.setdefault(e["invitation"], []).append(dict(e))
        if not e["verified"]:
            pending.setdefault(e["invitation"], []).append(e["seq"])
            continue
        if e["kind"] == "published":
            active[e["invitation"]] = True
        elif e["kind"] in ("annulled", "cancelled"):
            active[e["invitation"]] = False
    return {"active": sorted(k for k, v in active.items() if v),
            "history": {k: history[k] for k in sorted(history)},
            "history_digest": {k: digest(history[k]) for k in sorted(history)},
            "pending": {k: pending[k] for k in sorted(pending)}}


CONSUMER_SCHEMA = {"version": "syn-consumer/1",
                   "fields": {"id": "text", "ref": "text", "title": "text", "buyer": "text", "revision": "revision",
                              "deposit": "disclosure", "publication": "endpoint", "closing": "endpoint"}}


def _type_errors(rec, schema, known):
    errors = []
    fields = schema["fields"]
    for name in sorted(set(rec) ^ set(fields)):
        errors.append({"record": rec.get("id"), "field": name,
                       "reason": "missing" if name in fields else "unexpected"})
    for name, kind in sorted(fields.items()):
        if name not in rec:
            continue
        value = rec[name]
        if kind == "text" and not (isinstance(value, str) and value.strip()):
            errors.append({"record": rec.get("id"), "field": name, "reason": "not-text"})
        elif kind == "revision":
            if not (isinstance(value, str) and REVISION.match(value)):
                errors.append({"record": rec.get("id"), "field": name, "reason": "malformed"})
            elif value not in known:
                errors.append({"record": rec.get("id"), "field": name, "reason": "unresolved"})
        elif kind == "disclosure" and value.get("state") not in ("unknown", "exempt", "amount", "review"):
            errors.append({"record": rec.get("id"), "field": name, "reason": "bad-state"})
        elif kind == "endpoint" and value.get("precision") not in ("day", "minute", "unknown"):
            errors.append({"record": rec.get("id"), "field": name, "reason": "bad-precision"})
    return errors


def release(candidate, schema, known_revisions, served):
    """B30.20 Validate the whole candidate against the consumer schema; any error keeps the served edition."""
    if candidate["schema"] != schema["version"]:
        return {"candidate": candidate["id"], "released": False, "served": served,
                "errors": [{"record": None, "field": "schema", "reason": "version-mismatch"}]}
    errors = [e for rec in candidate["records"] for e in _type_errors(rec, schema, known_revisions)]
    return {"candidate": candidate["id"], "released": not errors, "served": served if errors else candidate["id"],
            "errors": errors}


def feed_row(record):
    """B30-4 One consumer row built from the group's controls."""
    fields = public_fields(record)["public"]
    chain = deadline_chain(record)
    ends = endpoints(record)
    return dict(fields, id=record["id"], revision=chain["current"]["revision"], publication=ends["publication"],
                closing=ends["closing"])


def group_check(fx):
    """B30-4 A missing rights decision withholds only that record; the rest validate and release together."""
    resources = [r["resource"] for r in fx["records"]]
    asks = [{"id": r["id"], "at": fx["at"], "resource": r["resource"]["id"], "action": "metadata"}
            for r in fx["records"]]
    decided = {d["id"]: d for d in evaluate({"snapshots": fx["terms"], "resources": resources,
                                             "requests": asks})["decisions"]}
    view = active_view(fx["events"])
    rows, withheld = [], []
    for r in fx["records"]:
        decision = decided[r["id"]]
        if decision["status"] != "allow":
            withheld.append({"id": r["id"], "reason": "rights-" + decision["reason"]})
        elif r["id"] not in view["active"]:
            withheld.append({"id": r["id"], "reason": "not-active"})
        else:
            rows.append(feed_row(r))
    known = {rev["id"] for r in fx["records"] for rev in r["revisions"]}
    candidate = {"id": fx["candidate_id"], "schema": CONSUMER_SCHEMA["version"], "records": rows}
    gate = release(candidate, CONSUMER_SCHEMA, known, fx["served"])
    return {"released": gate["released"], "served": gate["served"], "errors": gate["errors"],
            "records": [r["id"] for r in rows], "rows_digest": digest(rows), "withheld": withheld}
