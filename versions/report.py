"""Build one private history per reviewed logical attachment."""
from datetime import datetime
import json

from budget.model import code, fields
from identity.model import encode, key, MAX_INPUT
from lots.model import bounded
from policy.model import require
from validators.metadata import utc
from .changes import compare
from .evidence import load, amendments


def _support(observation):
    return {k: observation[k] for k in ("ref", "transfer_id", "binding", "review_sha256",
                                         "coordinate", "citation", "page_sha256")}


def _timeline(record, named=()):
    items = record["observations"]
    items.sort(key=lambda o: (datetime.fromisoformat(o["captured_at"]), o["ref"]))
    assertions = sorted((o for o in items if o["assertion"]),
                        key=lambda o: (o["assertion"]["sequence"], o["ref"] not in named, o["ref"]))
    chronology, versions, by_label = [], {}, {}
    warnings, revisions, changes = [], [], []
    for item in items:
        value = item["digest"]
        reason = item["inspection"].get("reason")
        if reason:
            warnings.append(dict(ref=item["ref"], reason=reason))
        if item["authority"] == "mirror":
            warnings.append(dict(ref=item["ref"], reason="mirror_not_authoritative"))
        elif not item["assertion"] and "revised" in (
                item["text"] + " " + item["printed_name"]).casefold().split():
            warnings.append(dict(ref=item["ref"], reason="provisional_supersession"))
        elif not item["assertion"] and versions and value not in versions:
            warnings.append(dict(ref=item["ref"], reason="unannounced_bytes"))
        chronology.append(dict(ref=item["ref"], captured_at=item["captured_at"], digest=value))
        version = versions.setdefault(value, dict(digest=value, first_capture=item["captured_at"],
                                     references=[], amendment_ids=[]))
        version["references"].append(item["ref"])
        if "amendment" in item:
            version["amendment_ids"].append(item["amendment"]["id"])

    # Order publisher assertions by explicit sequence and verify every edge.
    # Neither capture times nor locator names establish a predecessor.
    conflict = False
    ancestors, labels = {}, {}
    last = None
    for item in assertions:
        claim = item["assertion"]
        value = item["digest"]
        previous = claim["predecessor"]
        if previous is not None:
            require(previous in by_label, "Unknown or reversed predecessor")
        label = claim["label"]
        if label in by_label:
            earlier = by_label[label]
            if earlier["assertion"] == claim and earlier["digest"] == value:
                labels[label].setdefault("corroboration", []).append(_support(item))
            else:
                conflict = True
                warnings.append(dict(ref=item["ref"], reason="competing_issuer_label"))
            continue
        if last and (previous != last["assertion"]["label"]
                     or last["assertion"]["sequence"] == claim["sequence"]):
            conflict = True
        prior = by_label.get(previous)
        lineage = ancestors.get(previous, set())
        event = dict(**claim, digest=value, evidence=_support(item),
                     prior_digest=prior["digest"] if prior else None,
                     rollback=bool(prior and value != prior["digest"] and value in lineage))
        if "amendment" in item:
            event["order"] = item["amendment"]
        if prior:
            changes.append(compare(prior, item))
        revisions.append(event)
        by_label[label] = item
        labels[label] = event
        ancestors[label] = lineage | {value}
        last = item

    if last:
        for item in items:
            if item["authority"] == "official" and not item["assertion"]:
                # An unannounced substitution, including restoration of earlier
                # bytes, needs its own review before we can name a current file.
                if item["digest"] != last["digest"]:
                    conflict = True
    current = None
    if conflict or (not last and len(versions) > 1):
        status = "conflict"
        warnings.append(dict(reason="current_version_conflict"))
    elif not last:
        status = "unknown"
        warnings.append(dict(reason="issuer_evidence_required"))
    else:
        status = "selected"
        current = dict(label=last["assertion"]["label"], digest=last["digest"],
                       evidence=_support(last), amendment=last.get("amendment"))
    record.update(versions=list(versions.values()), chronology=chronology, revisions=revisions,
                  changes=changes, current=current, status=status, warnings=warnings)


def _audit(records, request):
    fields(request, "record_id ref digest predecessor")
    record, = [r for r in records if r["record_id"] == request["record_id"]]
    revision, = [r for r in record["revisions"] if r["digest"] == request["digest"]
                 and any(e["ref"] == request["ref"]
                         for e in [r["evidence"], *r.get("corroboration", [])])]
    require(not any(w["reason"] == "competing_issuer_label" for w in record["warnings"]),
            "Ambiguous predecessor")
    label = request["predecessor"]
    require(label and revision["predecessor"] == label, "Detached predecessor")
    previous, = [r for r in record["revisions"] if r["label"] == label
                 and r["digest"] == revision["prior_digest"]]
    return dict(record_id=record["record_id"], requested_from=request["ref"],
                label=label, digest=previous["digest"], evidence=previous["evidence"])


def _intents(records, watchers):
    by_id = {r["record_id"]: r for r in records}
    result = {}
    for watch in watchers:
        fields(watch, "id record_id")
        actor = code(watch["id"])
        target = watch["record_id"]
        record = by_id[target]
        if not record["current"]:
            continue
        revision = record["revisions"][-1]
        if revision["prior_digest"] and revision["prior_digest"] != revision["digest"]:
            intent = key("revision", actor, target, revision["label"], revision["digest"])
            result[intent] = dict(intent_id=intent, record_id=target, watcher=actor,
                                  label=revision["label"], digest=revision["digest"], sent=False)
    return list(result.values())


def _run(panel):
    fields(panel, "as_of observations", "watchers orders audit reads")
    now = panel["as_of"]
    utc(now)
    entries = {}
    for row in bounded(panel["observations"], "observations", 32):
        prior = entries.setdefault(row["source"]["id"], row)
        require(encode(prior) == encode(row), "Conflicting reference")
    require(0 < len(entries) <= 8, "Invalid observation count")
    reads = bounded(panel.get("reads", []), "reads", 16)
    groups, downloads, deliveries = load(entries.values(), reads, now)
    named = amendments(panel, groups)
    for group in groups:
        _timeline(group, named)
    audit = [_audit(groups, request) for request in bounded(panel.get("audit", []), "audit", 16)]
    intents = _intents(groups, bounded(panel.get("watchers", []), "watchers", 64))
    return dict(as_of=now, records=groups, audit=audit, downloads=downloads, intents=intents,
                network_started=False, publication_allowed=False), deliveries


def choose(panel, *, deliver=None):
    """Replay validated observations. Send approved bytes only to a trusted offline callback."""
    require(deliver is None or callable(deliver), "Invalid delivery callback")
    try:
        raw = encode(panel).encode()
        require(len(raw) <= MAX_INPUT, "Oversized timeline")
        report, deliveries = _run(json.loads(raw))
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, AssertionError,
            RecursionError, OverflowError, OSError):
        raise ValueError("Invalid document version evidence or request") from None
    if deliver is not None:
        for ref, body in deliveries:
            deliver(ref, body)
    return report


def validate(panel, report):
    """Rebuild from evidence, checking type, membership and order at every path."""
    def check(left, right, path):
        require(type(left) is type(right), "Altered " + path)
        if isinstance(left, dict):
            for k, value in left.items():
                require(k in right, "Altered " + path + "." + k)
                check(value, right[k], path + "." + k)
            require(left.keys() == right.keys(), "Altered " + path)
        elif isinstance(left, list):
            require(len(left) == len(right), "Altered " + path)
            for i, value in enumerate(left):
                check(value, right[i], path + "." + str(i))
        else:
            require(left == right, "Altered " + path)
    check(choose(panel), report, "report")
    return True


def historical_read(panel, report, request):
    """Follow a predecessor on an independently checked saved timeline."""
    validate(panel, report)
    return _audit(report["records"], request)


def lookup(panel, record_id):
    """Replay before returning the complete history of one exact logical file."""
    matches = [r for r in choose(panel)["records"] if r["record_id"] == record_id]
    require(len(matches) == 1, "Unknown record")
    return matches[0]
