"""Derive review candidates from bounded offline observations."""
from datetime import datetime
import json

from budget.model import fields, digest
from identity.model import encode, key, MAX_INPUT
from lots.model import bounded, plain, code
from policy.model import require
from validators.metadata import utc
from versions import choose
from .captures import scan


def _files(data, result):
    fields(data, "as_of observations", "orders")
    require(data["as_of"] == result["as_of"], "Different file cutoff")
    records = choose(data)["records"]
    result["files"] = records
    for record in records:
        last, locations, seen = None, {}, set()
        for obs in record["observations"]:
            if obs["authority"] != "official":
                continue
            if last and last["digest"] != obs["digest"]:
                require(datetime.fromisoformat(last["captured_at"]) <
                        datetime.fromisoformat(obs["captured_at"]), "Simultaneous file conflict")
            # A second URL may serve an existing version. Prefer comparing
            # an exact URL to its own earlier issuer observation.
            previous = locations.get(obs["url_sha256"], last if obs["digest"] not in seen else None)
            if previous and previous["digest"] != obs["digest"]:
                record_id = record["record_id"]
                result["candidates"].append(dict(
                    id=key("candidate", record_id, previous["transfer_id"], obs["transfer_id"]),
                    identity=record["scope"], trigger="file_hash", status="review", applied=False,
                    same_url=previous["url_sha256"] == obs["url_sha256"],
                    record_id=record_id, before_sha256=previous["digest"], after_sha256=obs["digest"],
                    observations=[previous["ref"], obs["ref"]]))
            last = locations[obs["url_sha256"]] = obs
            seen.add(obs["digest"])


def _index(manifest):
    return {e["name"]: e["url"] for e in (manifest or {}).get("entries", [])}


def _manifest_content(manifest):
    # A label maps to one resolved file. Positions and ordinals belong to
    # each capture, while list extent and destinations affect agreement.
    if manifest is None:
        return None
    return manifest["extent"], _index(manifest)


def _spacing(text):
    return " ".join(text.split())


def _changes(old, new, result):
    changes = []
    ref = new["reference"]
    if old["title"] != new["title"]:
        changes.append(dict(trigger="title", before=old["title"], after=new["title"]))
    if old["body"] != new["body"]:
        if not old["body"] or not new["body"]:
            result["warnings"].append(dict(reason="incomplete_body", reference=ref))
        else:
            change = dict(trigger="body_hash", before=old["body_sha256"], after=new["body_sha256"])
            if _spacing(old["body"]) == _spacing(new["body"]):
                result["cosmetic"].append(dict(change, before_ref=old["reference"], after_ref=ref))
            else:
                changes.append(change)
    for field in ("label", "changed_by"):
        if new[field] and old[field] != new[field]:
            changes.append(dict(trigger=field, before=old[field], after=new[field]))
        elif old[field] and not new[field]:
            result["warnings"].append(dict(reason="missing_" + field, reference=ref))
    if old["board"] and old["board"]["listing"]["row"] != new["board"]["listing"]["row"]:
        changes.append(dict(trigger="order_link", before=old["board"]["listing"]["row"],
                            after=new["board"]["listing"]["row"]))
    before, after = old["manifest"], new["manifest"]
    if before and after:
        prior, current = _index(before), _index(after)
        added = [n for n in current if n not in prior] if before["extent"] == "complete" else []
        missing = [n for n in prior if n not in current] if after["extent"] == "complete" else []
        moved = [n for n in current if n in prior and current[n] != prior[n]]
        if added or missing or moved:
            changes.append(dict(trigger="manifest", added=added, missing=missing, moved=moved))
        if before["extent"] != "complete" or after["extent"] != "complete":
            result["warnings"].append(dict(reason="partial_manifest_comparison", reference=ref))
    elif before or after:
        result["warnings"].append(dict(reason="missing_manifest_comparison", reference=ref))
    return changes


def _job(result, row, action, **why):
    parent = dict(row["identity"], native=None)
    result["queue"].append(dict(action=action, target=parent, reference=row["reference"],
                                sent=False, **why))


def _clock_order(row):
    # Prefer a contemporaneous daily appearance to the archive. Never let
    # input order or a designated syndication primary select the clock.
    return row["first_seen"], row["channel"] == "archive", row["acquired_at"], row["reference"]


def _discovery(row, first):
    """All clocks for this discovery come from the one supporting capture."""
    archived = row["channel"] == "archive"
    initial = first["reference"] == row["reference"]
    late = archived and initial and row["age_seconds"] is not None and row["age_seconds"] >= 86400
    return dict(first_seen=first["first_seen"], first_seen_reference=first["reference"],
                discovery_reference=row["reference"], discovery_channel=row["channel"],
                discovered_at=row["first_seen"], published_at=row["published_at"],
                visible_at=row["visible_at"], acquired_at=row["acquired_at"],
                lag_seconds=row["lag_seconds"], age_seconds=row["age_seconds"],
                discovery="late_backfill" if late else "archive" if archived else "observed")


def _inspect(group, prior, known_parents, result):
    ordered = sorted(group, key=_clock_order)
    first = min([*prior.values(), *ordered], key=_clock_order)
    latest = max(prior.values(), key=_clock_order, default=None)
    changes = []
    missing = []
    evidence = None
    if ordered[0]["identity"]["native"] and not prior:
        evidence = ordered[0]
        changes.append(dict(trigger="new_id", current=evidence["reference"]))
    for observed in ordered:
        # A row may first appear on a second tab after its ID is known. Use
        # its own previous version if available, otherwise the last known one.
        old = prior.get(observed["channel"], latest)
        if old:
            for change in _changes(old, observed, result):
                evidence = evidence or observed
                changes.append(dict(change, previous=old["reference"], current=observed["reference"]))
                if change["trigger"] == "changed_by":
                    _job(result, observed, "inspect")
        for component in observed["required"]:
            if component not in _index(observed["manifest"]) and component not in missing:
                missing.append(component)
                _job(result, observed, "retry", component=component)
        if observed["manifest"] and observed["manifest"]["extent"] == "partial":
            result["warnings"].append(dict(reason="partial_manifest", reference=observed["reference"]))
    if not evidence:
        return
    ident = evidence["identity"]
    if ident["native"] and key("event", dict(ident, native=None)) not in known_parents:
        _job(result, evidence, "check_parent")
    reason = changes[0]["trigger"]
    ticket = key("candidate", evidence["event_id"], None if reason == "new_id" else changes)
    result["candidates"].append(dict(
        id=ticket, identity=ident, trigger=reason, changes=changes,
        observations=[r["reference"] for r in ordered], label=evidence["label"],
        applied=False, lifecycle_action=None, status="incomplete" if missing else "review",
        missing=missing, **_discovery(evidence, first)))


def _combine(links, result, rows):
    """Only an explicit, cited match between two current issuer rows can coalesce."""
    used = set()
    for link in bounded(links, "syndications", 64):
        fields(link, "primary secondary citation")
        plain(link["citation"], 256)
        pair = []
        for ref in (link["primary"], link["secondary"]):
            require(ref not in used, "Repeated syndication")
            used.add(ref)
            candidate, = [c for c in result["candidates"] if c["observations"] == [ref]]
            require(candidate["trigger"] == "new_id", "Expected two new correction rows")
            pair.append(candidate)
        primary, secondary = pair
        a, b = rows[link["primary"]], rows[link["secondary"]]
        require(a["identity"]["source_key"] != b["identity"]["source_key"] and
                all(a["identity"][k] == b["identity"][k] for k in
                    ("buyer", "tenant", "selector", "tender", "lot", "native"))
                and a["published_at"] and a["body"]
                and _manifest_content(a["manifest"]) == _manifest_content(b["manifest"])
                and all(a[k] == b[k] for k in ("published_at", "title", "body", "label",
                                               "required", "channel")),
                "Unsupported syndication match")
        primary["observations"].extend(secondary["observations"])
        primary["syndication"] = link
        first = min((a, b), key=_clock_order)
        primary.update(_discovery(first, first))
        primary["changes"][0]["current"] = first["reference"]
        result["candidates"].remove(secondary)


def _follow_up(data, result, scopes, parents):
    watched = set()
    for watch in bounded(data.get("watches", []), "watches", 128):
        fields(watch, "source_key tender lot active")
        scope = scopes[watch["source_key"]]
        require(type(watch["active"]) is bool, "Invalid watch")
        lot = watch["lot"]
        identity = dict(scope, tender=code(watch["tender"]), lot=code(lot) if lot is not None else None,
                        native=None)
        target = key("event", identity)
        require(target not in watched, "Repeated watch")
        watched.add(target)
        if watch["active"]:
            require(target in parents, "Unbound active watch")
            _job(result, parents[target], "recheck")
    for gap in bounded(data.get("outages", []), "outages", 128):
        fields(gap, "source_key start end citation")
        plain(gap["citation"], 256)
        start, end = utc(gap["start"]), utc(gap["end"])
        require(start < end <= utc(data["as_of"]), "Invalid outage")
        scope = scopes[gap["source_key"]]
        for trace in result["checks"]:
            for view in (trace["previous"], trace["current"]):
                if view and view["cursor"]["scope"] == scope:
                    require(all(not start <= utc(p["source"]["observed_at"]) < end
                                for p in view["pages"]), "Capture during outage")
        result["outages"].append(dict(gap, scope=scope, duration_seconds=int((end - start).total_seconds()),
                                      amendments_during_outage=None))


def _collect(data):
    fields(data, "as_of scans", "files syndications watches outages")
    cutoff = utc(data["as_of"])
    require(bounded(data["scans"], "scans", 16) or "files" in data, "Missing captures")
    result = dict(as_of=data["as_of"], checks=[], candidates=[], cosmetic=[], queue=[],
                  files=[], external=[], reconciliation=[], outages=[], warnings=[],
                  deleted_blobs=[], coverage_certified=False, network_started=False, publication_allowed=False)
    scopes, streams, previous, current, parents, rows = {}, set(), {}, {}, {}, {}
    paths, previous_end, current_start = {}, {}, {}
    count = 0
    for item in data["scans"]:
        trace, scope, old, new = scan(item, cutoff)
        source_key, channel = scope["source_key"], trace["channel"]
        require(scopes.setdefault(source_key, scope) == scope and (source_key, channel) not in streams,
                "Conflicting channel or scope")
        streams.add((source_key, channel))
        for phase in ("previous", "current"):
            if trace[phase]:
                for page in trace[phase]["pages"]:
                    count += len(page["rows"])
                    require(count <= 1024, "Too many panel rows")
                    source = page["source"]
                    route = source_key, source["url"]
                    require(paths.setdefault(route, channel) == channel, "Reused route across channels")
                    if phase == "previous":
                        previous_end[source_key] = max(source["processed_at"], previous_end.get(source_key, ""))
                    else:
                        start = source["observed_at"]
                        current_start[source_key] = min(start, current_start.get(source_key, start))
        result["checks"].append(trace)
        if channel == "newspaper":
            for row in new.values():
                result["external"].append(dict(reference=row["reference"], citation=row["body"],
                                               identity=row["identity"], authoritative=False))
            continue
        for event, row in old.items():
            previous.setdefault(event, {})[channel] = row
            if not row["identity"]["native"]:
                parents[event] = row
        for event, row in new.items():
            current.setdefault(event, []).append(row)
            require(row["reference"] not in rows, "Reused observation across channels")
            rows[row["reference"]] = row
            if not row["identity"]["native"]:
                if (trace["previous"] and event not in old and row["published_at"]
                        and row["published_at"] < trace["previous"]["cursor"]["timestamp"]):
                    _job(result, row, "inspect", reason="late_insertion", page=row["page"])
                parents[event] = row
        if old and not trace["overlap"]:
            result["warnings"].append(dict(reason="no_boundary_overlap", channel=channel, scope=scope))

    require(all(end < current_start[scope] for scope, end in previous_end.items()),
            "Overlapping scan windows")
    for event, group in current.items():
        if len(group) > 1:
            facts = {(r["title"], r["body"], r["published_at"], r["label"]) for r in group}
            if len(facts) != 1:
                result["warnings"].append(dict(reason="inconsistent_sources", event_id=event))
        daily_present = any(r["channel"] == "corrections" for r in group)
        for row in group:
            if (row["channel"] == "archive" and not daily_present and
                    (row["identity"]["source_key"], "corrections") in streams):
                result["reconciliation"].append(dict(identity=row["identity"], reason="missing_from_daily",
                                                      reference=row["reference"]))
        _inspect(group, previous.get(event, {}), parents, result)
    _combine(data.get("syndications", []), result, rows)
    _follow_up(data, result, scopes, parents)
    if "files" in data:
        _files(data["files"], result)
    return result


def discover_amendments(observation):
    """Return a private decision from one JSON-compatible evidence panel."""
    try:
        raw = encode(observation).encode()
        require(len(raw) <= MAX_INPUT, "Oversized observation")
        return _collect(json.loads(raw))
    except (KeyError, IndexError, TypeError, AttributeError, RecursionError, OverflowError,
            AssertionError, OSError) as exc:
        raise ValueError("Invalid amendment evidence") from exc


def validate(observation, decision):
    """Compare a saved result against a fresh projection, section by section."""
    expected = discover_amendments(observation)
    require(isinstance(decision, dict) and decision.keys() == expected.keys(), "Changed report sections")
    for section, value in expected.items():
        require(digest(value) == digest(decision[section]), "Changed " + section)
    return True
