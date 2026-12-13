"""Offline as-of projections. Assignment time is independent of the historical query."""

from copy import deepcopy
from datetime import timedelta

from access import authorize
from access.checks import array, bounded, code, integer, keys, time
from policy.model import require
from revisions.model import digest

from .journal import append, decode, scope_check, verify


def _access(panel):
    scope = panel["scope"]
    scope_check(scope)
    actor, request = panel["actor"], panel["request"]
    keys(request, "at mode", "grant terms head")
    now = time(request["at"])
    require(now >= time(panel["at"]), "Future view")
    target = dict(tenant=scope["tenant"], source=scope["source"], at=request["at"])
    if request["mode"] == "public":
        keys(request, "at mode terms head")
        terms = request["terms"]
        check = authorize(actor, "notice.read", dict(target, id=scope["tender_id"], kind="notice",
                                                    details=dict(terms=terms)))
        if check["allowed"] and terms["origin"] != scope["origin"]:
            return False, "wrong-origin"
        return check["allowed"], check["reason"]
    keys(request, "at mode", "grant")
    require(request["mode"] == "internal", "Unknown export mode")
    # C087 checks the active access-reviewer assignment. It has no audit-export
    # action. A separate short-lived, independently approved export is mandatory.
    target.update(id=scope["source"], kind="policy", details=dict(actions=["actions.inventory"]))
    role = authorize(actor, "actions.inventory", target)
    if not role["allowed"]:
        return False, role["reason"]
    if request.get("grant") is None:
        return False, "missing-export-grant"
    grant = request["grant"]
    keys(grant, "scope actor approver action start end head", "revoked_at")
    start, end = time(grant["start"]), time(grant["end"])
    require(start < end <= start + timedelta(days=1), "Invalid export window")
    if (grant["scope"] != scope or code(grant["actor"]) != actor["id"]
            or code(grant["approver"]) == actor["id"] or grant["action"] != "audit.export"):
        return False, "wrong-export-grant"
    if not start <= now < end or ("revoked_at" in grant and time(grant["revoked_at"]) <= now):
        return False, "inactive-export-grant"
    return True, "granted"


def _diagnose(panel, history, effective):
    details = panel.get("monitor", {})
    keys(details, "", "changes defects storage sample")
    output = {}
    seen = set()
    missing = []
    for change in array(details.get("changes", [])):
        keys(change, "impact revision at")
        rev = integer(change["revision"], 1, 100000)
        require(code(change["impact"]) not in seen, "Repeated impact")
        seen.add(change["impact"])
        if time(change["at"]) <= time(panel["at"]) and not any(
                h["revision"] == rev and h["shown_at"] == change["at"] for h in history):
            missing.append(change["impact"])
    if "changes" in details:
        output["changes"] = dict(alert=bool(missing), missing=missing)
    if "defects" in details:
        defects = []
        ids = set()
        for defect in array(details["defects"]):
            keys(defect, "id opened resolved")
            require(code(defect["id"]) not in ids, "Duplicate defect")
            ids.add(defect["id"])
            start = time(defect["opened"])
            end = None if defect["resolved"] is None else time(defect["resolved"])
            require(end is None or end >= start, "Invalid resolution time")
            if start <= time(panel["at"]) and (end is None or end > time(panel["at"])):
                defects.append(defect["id"])
        output["unresolved"] = dict(scope=panel["scope"], count=len(defects), ids=sorted(defects))
    if "storage" in details:
        start, end = array(details["storage"], 2)
        for row in (start, end):
            keys(row, "at bytes")
            integer(row["bytes"], 0, 2**63 - 1)
        require(time(start["at"]) < time(end["at"]) <= time(panel["at"]), "Invalid meter window")
        output["storage"] = dict(start=start, end=end, growth_bytes=end["bytes"] - start["bytes"])
    if "sample" in details:
        sample = details["sample"]
        keys(sample, "reviewer revision deadline page paragraph sha256")
        code(sample["reviewer"])
        integer(sample["revision"], 1, 128)
        integer(sample["page"], 1, 1024)
        integer(sample["paragraph"], 1, 100000)
        source = effective.get("deadline")
        if source is None:
            output["reconstruction"] = dict(matches=False, independent=False,
                                            published=None, effective_revision=None)
        else:
            signed = source.get("reported_signature")
            deadline = source["fields"]["deadline"]
            review = source.get("review", {})
            independent = review.get("field") == "deadline" and review["actor"] != sample["reviewer"]
            matches = bool(independent and signed and sample["deadline"] == deadline["value"]
                           and sample["revision"] == source["revision"] and sample["page"] == signed["page"]
                           and all(sample[k] == deadline["pointer"][k] for k in ("page", "paragraph", "sha256")))
            output["reconstruction"] = dict(matches=matches, independent=independent,
                                            published=deadline["value"], effective_revision=source["revision"])
    return output


def _private(panel, trace):
    rows = []
    for row in array(panel["records"], 256):
        keys(row, "event parent sha256")
        event = row["event"]
        require(type(event) is dict, "Invalid event")
        scope_check(event.get("scope"))
        if event["scope"] == panel["scope"]:
            rows.append(row)
    require(array(rows, 128), "Unknown stream")
    broken = verify(rows)
    public = panel["request"]["mode"] == "public"
    pin = panel["request"]["head"] if public else panel["request"]["grant"]["head"]
    if not broken and rows[-1]["sha256"] != pin:
        broken = len(rows)
    if broken:
        return dict(status="broken-chain", at_record=broken, trace=trace)
    if public and any(panel["request"]["terms"]["resource"]["url"] != row["event"]["observation"]["url"]
                      for row in rows):
        return dict(status="denied", trace=dict(trace, allowed=False, reason="wrong-notice"))
    # Retain the whole event behind each field. Omission carries evidence
    # forward, while any new assertion replaces it, even for the same value.
    history, effective, earlier = [], {}, None
    for envelope in rows:
        raw = envelope["event"]
        time(raw["shown_at"])
        require(earlier is None or earlier < raw["shown_at"], "Non-chronological journal")
        earlier = raw["shown_at"]
        if earlier > panel["at"]:
            continue
        event = decode(raw)
        if "error" in event:
            return dict(status=event["error"], locator=None if public else event, trace=trace)
        updates = {}
        for name, fact in event["fields"].items():
            if name in effective:
                old = effective[name]["fields"][name]
                if old["value"] != fact["value"]:
                    updates[name] = dict(before=old, after=fact)
            effective[name] = event
        if "review" in event and event["review"]["reason"] != "verified-reading":
            require(event["review"]["field"] in updates, "Review did not correct the cited field")
        history.append(dict(event, changes=updates, chain=envelope["sha256"]))
    if not any(h["observation_id"] == panel["observation_id"] for h in history):
        return dict(status="unknown-observation", trace=trace)
    values = {k: source["fields"][k]["value"] for k, source in effective.items()}
    view = dict(tender_id=panel["scope"]["tender_id"], lot=panel["scope"]["lot"],
                revision=history[-1]["revision"], fields=values)
    attempts = []
    for event in array(panel.get("attempts", []), 8):
        rev = integer(event["revision"], 1, len(history))
        require(event["scope"] == panel["scope"], "Cross-stream attempt")
        try:
            after = append(rows[:rev], event)
        except ValueError as error:
            if str(error) != "Append a correction":
                raise
            attempts.append(dict(revision=rev, result="rewrite-blocked"))
        else:
            require(after == rows[:rev], "Unexpected write")
            attempts.append(dict(revision=rev, result="retry", observation_id=history[rev-1]["observation_id"]))
    monitor = _diagnose(panel, history, effective)
    if monitor.get("changes", {}).get("alert"):
        return dict(status="incomplete", trace=trace, monitor={} if public else monitor)
    if public:
        # A constrained preview of approved notice metadata. Never project a
        # private row or reuse the internal report as a public response.
        view["fields"] = {k: v for k, v in values.items() if k in ("deadline", "status")}
        return dict(status="preview", snapshot=view)
    return dict(status="reconstructed", trace=trace, scope=panel["scope"], as_of=panel["at"],
                history=history, snapshot=view, monitor=monitor, attempts=attempts,
                projection_sha256=digest([panel["scope"], history, view]),
                warnings=["Offline review of supplied records only", "Issuer and signatures unverified"])


def reconstruct(observation_id, at, *, panel=None):
    """Use the built-in public archive or a caller's trusted private context."""
    bounded([observation_id, at])
    time(at)
    require(type(observation_id) is str and len(observation_id) <= 128, "Bad observation id")
    if panel is None:
        from .archive import historical
        return historical(observation_id, at)
    bounded(panel)
    keys(panel, "scope actor request records", "monitor attempts")
    data = dict(deepcopy(panel), observation_id=observation_id, at=at)
    allowed, reason = _access(data)
    trace = dict(action="audit.export" if data["request"]["mode"] == "internal" else "notice.read",
                 allowed=allowed, reason=reason, at=data["request"]["at"])
    if data["request"]["mode"] == "internal":
        trace.update(actor=data["actor"]["id"], scope=data["scope"])
    if not allowed:
        return dict(status="denied", trace=trace)
    return _private(data, trace)


def replay(panel):
    """Replay the same caller contract as the command-line tool."""
    bounded(panel)
    keys(panel, "observation_id at", "context")
    if "context" in panel:
        require(type(panel["context"]) is dict, "Expected a private context")
    return reconstruct(panel["observation_id"], panel["at"], panel=panel.get("context"))
