"""Offline public events. One tenant, one pseudonymous recipient and one route per panel."""
from datetime import datetime, time, timedelta, timezone
import re

from identity.model import key
from indexing.model import bounded, integer, string, tokens
from policy.model import fields, require, rows
from validators.metadata import utc, stamp


KINDS = ("notice", "revision", "submission", "opening", "boq_available", "cancelled", "category")


def _id(value):
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", string(value, 128)), "Invalid identifier")
    return value


def _ids(value, limit=32, minimum=1):
    values = rows(value, "IDs")
    require(minimum <= len(values) <= limit, "Invalid count")
    result = sorted(_id(v) for v in values)
    require(len(set(result)) == len(values), "Duplicate ID")
    return result


def _at(value):
    result = utc(value)
    require(1900 <= result.year <= 9900, "Unsupported date")
    return result


def _clock(value):
    require(re.fullmatch(r"[0-9]{2}:[0-9]{2}", string(value, 5)), "Expected local HH:MM")
    return time.fromisoformat(value)


def _normalize(query, version):
    fields(query, "", "tender lot sites category keyword min_lakh min_rupees unknown")
    require(query and ("lot" not in query or "tender" in query), "Specify a watch scope")
    result = {}
    for name in ("tender", "lot"):
        if name in query:
            result[name] = _id(query[name])
    if "category" in query:
        result["category"] = string(query["category"], 96)
    if "sites" in query:
        result["sites"] = _ids(query["sites"])
    if "keyword" in query:
        result["keyword"] = " ".join(tokens(string(query["keyword"], 160)))
        require(result["keyword"], "Empty keyword")
    if "min_lakh" in query or "min_rupees" in query:
        require(not ("min_lakh" in query and "min_rupees" in query), "Ambiguous amount")
        result["min_rupees"] = (integer(query["min_lakh"], 0, 99_999_999) * 100_000
                                if "min_lakh" in query else integer(query["min_rupees"], 0))
        result["unknown"] = query.get("unknown", "exclude" if version == 1 else "include")
        require(result["unknown"] in ("exclude", "include"), "Invalid unknown policy")
    else:
        require("unknown" not in query, "Expected an amount bound")
    return result


def _rule(rule):
    fields(rule, "tenant sources subscriber watch label revision since version filters kinds paused route")
    for name in ("tenant", "subscriber", "watch"):
        _id(rule[name])
    string(rule["label"], 96)
    integer(rule["revision"])
    version = integer(rule["version"], 1, 2)
    _at(rule["since"])
    require(type(rule["paused"]) is bool, "Invalid pause flag")
    kinds = _ids(rule["kinds"])
    require(set(kinds).issubset(KINDS), "Unknown event kind")
    route = rule["route"]
    fields(route, "channel consent_at offset", "revoked_at invalid_at digest quiet")
    require(route["channel"] in ("local", "email", "sms"), "Unknown route")
    integer(route["offset"], -720, 840)
    consent = _at(route["consent_at"])
    for name in ("revoked_at", "invalid_at"):
        if name in route:
            require(consent <= _at(route[name]), "Invalid route history")
    if "digest" in route:
        _clock(route["digest"])
    if "quiet" in route:
        pair = rows(route["quiet"], "quiet")
        require(len(pair) == 2 and _clock(pair[0]) != _clock(pair[1]), "Invalid quiet hours")
    return dict(rule, sources=_ids(rule["sources"]), filters=_normalize(rule["filters"], version), kinds=kinds)


def _snapshot(row):
    fields(row, "title sites categories estimate", "issuer_site submission opening cancelled boq")
    string(row["title"], 512)
    if "issuer_site" in row:
        _id(row["issuer_site"])
    if row["estimate"] is not None:
        integer(row["estimate"], 0)
    for name in ("submission", "opening"):
        if row.get(name) is not None:
            _at(row[name])
    for name in ("cancelled", "boq"):
        require(name not in row or type(row[name]) is bool, "Expected Boolean evidence")
    categories = sorted(string(v, 96) for v in rows(row["categories"], "categories"))
    require(len(categories) == len(set(categories)) <= 32, "Invalid categories")
    return dict(row, sites=_ids(row["sites"], minimum=0), categories=categories)


def _event(event, rule):
    fields(event, "tenant source evidence access origin tender lot at before after")
    require(event["access"] == "public" and event["tenant"] == rule["tenant"]
            and event["source"] in rule["sources"], "Outside approved public scope")
    for name in ("tender", "lot", "evidence"):
        _id(event[name])
    require(event["origin"] in ("publication", "repair"), "Unknown origin")
    _at(event["at"])
    return dict(event, before=None if event["before"] is None else _snapshot(event["before"]),
                after=_snapshot(event["after"]))


def _changes(before, after):
    if before is None:
        return ["notice"], []
    changed = sorted(name for name in after.keys() | before.keys()
                     if before.get(name) != after.get(name) and name != "issuer_site")
    kinds = ["revision"] if changed else []
    if before.get("cancelled") is False and after.get("cancelled") is True:
        kinds.append("cancelled")
    if before.get("boq") is False and after.get("boq") is True:
        kinds.append("boq_available")
    for name in ("submission", "opening"):
        if name in changed and before.get(name) and after.get(name) and not after.get("cancelled"):
            kinds.append(name)
    if set(after["categories"]) - set(before["categories"]):
        kinds.append("category")
    return kinds, changed


def _reason(filters, event):
    lot = event["after"]
    reasons = {}
    for name, value in filters.items():
        if name == "sites":
            matches = sorted(set(value).intersection(lot["sites"]))
            if not matches:
                return None
            reasons["worksites"] = matches
        elif name == "category":
            if value not in lot["categories"]:
                return None
            reasons[name] = value
        elif name == "keyword":
            if not set(value.split()).issubset(tokens(lot["title"])):
                return None
            reasons[name] = value
        elif name == "min_rupees":
            estimate = lot["estimate"]
            if (filters["unknown"] == "exclude" if estimate is None else estimate < value):
                return None
            reasons.update(min_rupees=value, estimate=estimate, unknown=filters["unknown"])
        elif name in ("lot", "tender"):
            if event[name] != value:
                return None
            reasons[name] = value
    return reasons


def _due(route, instant):
    zone = timezone(timedelta(minutes=route["offset"]))
    local = instant.astimezone(zone)
    due = local
    holds = []
    if "digest" in route:
        due = datetime.combine(local.date(), _clock(route["digest"]), zone)
        if due < local:
            due += timedelta(days=1)
        holds.append("digest")
    if "quiet" in route:
        start, end = map(_clock, route["quiet"])
        point = due.time()
        if (start <= point < end if start < end else point >= start or point < end):
            due = datetime.combine(due.date(), end, zone) + timedelta(days=int(point >= end))
            holds.append("quiet")
    return dict(local_day=local.date().isoformat(), due_local=due.isoformat(),
                due_at=stamp(due.astimezone(timezone.utc)), holds=holds)


def _blocked(route, at):
    if at < route["consent_at"]:
        return "no_consent"
    for key_, status in (("revoked_at", "unsubscribed"), ("invalid_at", "expired")):
        if key_ in route and route[key_] <= at:
            return status
    return None


def _match(rule, event):
    kinds, changed = _changes(event["before"], event["after"])
    result = dict(watch=rule["watch"], revision=rule["revision"], tender=event["tender"], lot=event["lot"],
                  at=event["at"], source=event["source"], evidence=event["evidence"], kinds=kinds,
                  changed=changed, matched=False)
    reason = _reason(rule["filters"], event)
    selected = sorted(set(rule["kinds"]).intersection(kinds))
    category = rule["filters"].get("category")
    if "category" in selected and category in event["before"]["categories"]:
        selected.remove("category")
    if event["origin"] == "repair":
        status = "repair"
    elif event["at"] < rule["since"]:
        status = "before_watch"
    elif rule["paused"]:
        status = "paused"
    elif not kinds:
        status = "no_change"
    elif not selected:
        status = "event_excluded"
    elif not reason:
        status = "filter_excluded"
    elif blocked := _blocked(rule["route"], event["at"]):
        status = blocked
    else:
        result.update(matched=True, reason=reason, selected=selected, **_due(rule["route"], _at(event["at"])))
        status = "matched"
    return dict(result, status=status)


def evaluate(rule, public_event):
    """Decide one eligible watch revision against one public lot transition."""
    bounded([rule, public_event])
    parsed = _rule(rule)
    return _match(parsed, _event(public_event, parsed))


def _rates(metrics):
    fields(metrics, "start end recipients opt_outs")
    start, end = _at(metrics["start"]), _at(metrics["end"])
    require(start < end, "Invalid period")
    recipients = set(_ids(metrics["recipients"], 2048))
    opted = set()
    for item in rows(metrics["opt_outs"], "opt_outs"):
        fields(item, "recipient at")
        require(_id(item["recipient"]) in recipients, "Opt-out outside cohort")
        if start <= _at(item["at"]) < end:
            opted.add(item["recipient"])
    return dict(start=metrics["start"], end=metrics["end"], recipients=len(recipients),
                opt_outs=len(opted), rate=f"{len(opted)}/{len(recipients)}")


def replay(panel):
    """Reconcile mirrored events and dated watch revisions, then recheck route status."""
    bounded(panel)
    fields(panel, "rules events as_of", "preview metrics delete")
    now = panel["as_of"]
    _at(now)
    preview = panel.get("preview", False)
    require(type(preview) is bool, "Invalid preview")
    rules = [_rule(r) for r in rows(panel["rules"], "rules")]
    require(1 <= len(rules) <= 64, "Invalid rule count")
    base = rules[0]
    histories = {}
    for rule in rules:
        require(all(rule[k] == base[k] for k in ("tenant", "subscriber", "sources", "route")),
                "Split tenant, subscriber or route policies into separate panels")
        require(rule["since"] <= now, "Future watch")
        histories.setdefault(rule["watch"], []).append(rule)
    for versions in histories.values():
        versions.sort(key=lambda r: r["since"])
        require(all(a["since"] < b["since"] and a["revision"] < b["revision"]
                    for a, b in zip(versions, versions[1:])), "Conflicting watch history")
    if "delete" in panel:
        require(not preview and _id(panel["delete"]) in histories, "Invalid deletion")
        del histories[panel["delete"]]
    events = rows(panel["events"], "events")
    require(len(events) <= 1024 and len(histories) * len(events) <= 4096, "Too many comparisons")
    route = base["route"]
    state = _blocked(route, now)
    report = dict(scope={k: base[k] for k in ("tenant", "subscriber", "sources")},
                  watches=[v[-1] for v in histories.values()], decisions=[], alerts=[], preview=preview,
                  as_of=now, route=state or "active", retries=0, outgoing=0,
                  warning="Offline comparison of caller evidence only. No publisher verification or delivery.")
    if "metrics" in panel:
        report["metrics"] = _rates(panel["metrics"])
    groups = {}
    for row in events:
        event = _event(row, base)
        require(event["at"] <= now, "Future change")
        identity = (event["tender"], event["lot"], event["at"])
        group = groups.setdefault(identity, dict(event=event, sources=[]))
        require(all(group["event"][k] == event[k] for k in ("before", "after", "origin")),
                "Conflicting observations of one lot transition")
        evidence = dict(source=event["source"], evidence=event["evidence"])
        if evidence not in group["sources"]:
            group["sources"].append(evidence)
    hits = 0
    last = {}
    for (tender, lot, at), group in sorted(groups.items()):
        sources = sorted(group["sources"], key=lambda s: (s["source"], s["evidence"]))
        event = dict(group["event"], **sources[0])
        before, after = event["before"], event["after"]
        if event["origin"] != "repair":
            require(last.get((tender, lot), before) == before, "Broken lot history or repeated first notice")
            last[tender, lot] = after
        matches = []
        for versions in histories.values():
            active = next((r for r in reversed(versions) if r["since"] <= at), versions[0])
            decision = evaluate(active, event)
            report["decisions"].append(decision)
            if decision["matched"]:
                if state or versions[-1]["paused"]:
                    decision["status"] = state or "paused"
                else:
                    matches.append(decision)
        if not matches:
            continue
        hits += 1
        if preview:
            continue
        first = matches[0]
        # Identity excludes watch and source. Distinct lots or effective instants never coalesce.
        alert_id = key("alert", base["tenant"], base["subscriber"], route["channel"], tender, lot, at)
        changes = {k: {"from": before.get(k), "to": after.get(k)} for k in first["changed"]}
        report["alerts"].append(dict(
            id=alert_id, tender=tender, lot=lot, at=at, channel=route["channel"], sources=sources,
            changes=changes, kinds=first["kinds"], due_at=first["due_at"], due_local=first["due_local"],
            local_day=first["local_day"], holds=first["holds"], status="pending" if first["due_at"] > now else "ready",
            matches=[{k: m[k] for k in ("watch", "revision", "reason", "selected")} for m in matches]))
    report["match_count"] = hits
    return report
