"""Project independent, explicitly linked milestone chains from reviewed observations."""
from collections import defaultdict
from datetime import datetime, timedelta
import json

from identity.model import encode, key, MAX_INPUT
from policy.model import require
from provenance import parse_time
from validators.metadata import stamp, utc

from .evidence import collect, register
from .readings import ROLES


def _entry(change, order, link):
    issue = None if change["cell"].get("undated") else order["issued_on"]
    return dict(change, order=order["native"], issued_on=issue,
                association=link["association_id"], discovered_at=order["discovered_at"],
                reviewed_at=order["review"]["at"], commit=order["commit"])


def _base(report):
    fact = report["fields"].get("deadline")
    claims = fact["comparison"] if fact else []
    initial = next((item for item in claims if item["role"] == "issuer_notice"), None)
    if initial is None:
        return None, claims
    require(fact["primary"]["id"] == initial["id"], "Unverified register deadline")
    entry = dict(role="submission_close", order=initial["id"], issued_on=initial["issued_on"],
                 reading=fact["clock"], citation=initial["citation"], receipt=initial["receipt"],
                 reviewed_at=initial["processed_at"], commit=None, replaces=None)
    return entry, [c for c in claims if c is not initial]


def _revision(row, history):
    prior = history[-1] if history else None
    old = prior["reading"] if prior else row["stated_previous"]
    new = row["reading"]
    if prior:
        require(prior["issued_on"] <= row["issued_on"], "Reversed issuer order")
        if row["stated_previous"]:
            require(row["stated_previous"]["raw"] == old["raw"], "Stale prior value")
    if row["cell"].get("revoke"):
        require(len(history) >= 2 and new["raw"] == history[-2]["reading"]["raw"]
                and old["raw"] != new["raw"], "Unsupported restoration")
        row["correction"] = dict(revoked=prior["order"], restored=history[-2]["order"],
                                 withdrawn_value=old["raw"])
    late = row["discovered_at"] > old["utc"] if old and old["utc"] else None
    delta, basis, urgent = None, None, None
    if old and old["utc"] and new["utc"]:
        delta = int((utc(new["utc"]) - utc(old["utc"])).total_seconds())
        basis = "utc"
    elif old and new["reason"] == old["reason"] == "missing_timezone":
        def local(reading):
            return datetime.fromisoformat(reading["date"] + "T" + reading["time"])
        delta = int((local(new) - local(old)).total_seconds())
        basis = "issuer_wall_clock"
    elif (old and old["date"] and new["date"] and old["date"] != new["date"]
          and old["reason"] == new["reason"] == "missing_time"
          and old["zone_text"] == new["zone_text"]):
        urgent = new["date"] < old["date"]
        basis = "issuer_day"
    row.update(previous=old, delta_seconds=delta, delta_basis=basis,
               delta_minutes=delta // 60 if delta is not None and delta % 60 == 0 else None,
               urgent=delta < 0 if delta is not None else urgent, late_discovery=late)


def _fold(initial, rows):
    """Use only field-specific replacement edges. Preserve every contender on a tie."""
    chain = [initial] if initial else []
    slot = dict(history=chain, original=initial, effective=None, pending=[], unresolved=[],
                state="absent", warnings=[])
    rows.sort(key=lambda r: (r["order"], r["cell"]["label"], r["cell"]["value"]))
    by_id = defaultdict(list)
    for row in rows:
        by_id[row["order"]].append(row)
    conditions = [row for row in rows if "condition" in row["cell"]]
    activation = {}
    for row in rows:
        if "activates" in row["cell"]:
            ref = row["cell"]["activates"]
            require(len(by_id[ref]) == 1 and ref not in activation, "Unknown or repeated activation")
            pending = by_id[ref][0]
            require("condition" in pending["cell"] and row["issued_on"] >= pending["issued_on"]
                    and row["replaces"] == pending["replaces"]
                    and row["reading"]["raw"] == pending["reading"]["raw"],
                    "Activation differs from the conditional order")
            activation[ref] = row["order"]
    slot["pending"] = [r for r in conditions if r["order"] not in activation]
    if slot["pending"]:
        slot["warnings"].append("awaiting_activation")
    contenders = [r for r in rows if "condition" not in r["cell"]]
    head = initial["order"] if initial else None
    while contenders:
        candidates = [r for r in contenders if r["replaces"] == head]
        if (len(candidates) != 1 or candidates[0]["cell"].get("undated")
                or len(by_id[candidates[0]["order"]]) != 1):
            reason = "unresolved_order" if (not candidates or any(
                r["cell"].get("undated") for r in contenders)) else "conflict"
            slot.update(state=reason, unresolved=contenders)
            slot["warnings"].append(reason)
            return slot
        row, = candidates
        _revision(row, chain)
        chain.append(row)
        contenders.remove(row)
        head = row["order"]
    for row in conditions:
        require(row["replaces"] == head or row["order"] in activation, "Stale conditional proposal")
        if row["stated_previous"]:
            target = next((r for r in chain if r["order"] == row["replaces"]), None)
            require(target and row["stated_previous"]["raw"] == target["reading"]["raw"],
                    "Stale conditional value")
    if chain:
        last = chain[-1]
        reading = last["reading"]
        state = "resolved" if reading["utc"] else "partial"
        if reading["reason"] == "not_announced":
            state = "unknown"
        slot.update(effective=dict(reading, order=last["order"]), state=state)
        if reading["reason"]:
            slot["warnings"].append(reading["reason"])
        if last.get("late_discovery"):
            slot["warnings"].append("late_discovery")
        if last.get("urgent"):
            slot["warnings"].append("earlier_cutoff")
    return slot


def _effects(lot, event):
    """Return only local intents for a supported, persisted submission revision."""
    slot = lot["submission_close"]
    chain = slot["history"]
    effective = slot["effective"]
    lot.update(status="unknown", intents=[], reminders=[])
    if not effective or not effective["utc"]:
        return
    now = parse_time(event["as_of"], default_zone=event.get("timezone"))["utc"]
    if not now:
        return
    end = effective["utc"]
    origin = slot["original"]
    initial = origin["reading"]["utc"] if origin else None
    if now >= end:
        lot["status"] = "closed"
    elif initial and initial <= now:
        lot["status"] = "active_under_extension"
    else:
        lot["status"] = "active"
    latest = chain[-1]
    committed = latest["commit"] and all(row["commit"] for row in chain if "cell" in row)
    if len(chain) > 1 and committed:
        times = [r["commit"]["at"] for r in chain if r.get("commit")]
        require(times == sorted(times), "Reversed commit chain")
        if latest["delta_seconds"] and times[-1] <= now:
            lot["intents"].append(dict(
                id=key("alert", lot["scope"], latest["order"], latest["association"]),
                kind="correction" if "correction" in latest else "amendment",
                order=latest["order"], commit=latest["commit"]["id"], after=latest["commit"]["at"],
                late_discovery=latest["late_discovery"], urgent=latest["urgent"]))
    if "reminder_minutes" in event and (latest is origin or (committed and latest["commit"]["at"] <= now)):
        for row in chain:
            if row["reading"]["utc"]:
                due = utc(row["reading"]["utc"]) - timedelta(minutes=event["reminder_minutes"])
                cutoff = max(utc(now), utc(event["known_at"]))
                state = "invalidated" if row is not latest else ("scheduled" if due > cutoff else "elapsed")
                lot["reminders"].append(dict(order=row["order"], at=stamp(due), state=state))


def _project(event):
    parent, base = register(event)
    orders, deferred = collect(event, parent)
    grouped = defaultdict(list)
    for order in orders.values():
        for link in order["links"]:
            for change in order["changes"]:
                grouped[link["lot"], change["role"]].append(_entry(change, order, link))
    lots, warnings = {}, []
    for code, report in base["lots"].items():
        original, comparisons = _base(report)
        lot = dict(scope=report["scope"], comparisons=comparisons)
        for role in ROLES:
            lot[role] = _fold(original if role == "submission_close" else None, grouped[code, role])
        close = lot["submission_close"]["effective"]
        if close and any(c["value"] != close["raw"] for c in comparisons):
            lot["submission_close"]["warnings"].append("secondary_disagreement")
        for kind in ("technical_opening", "financial_opening"):
            opening = lot[kind]["effective"]
            if close and close["utc"] and opening and opening["utc"] and opening["utc"] < close["utc"]:
                lot[kind]["warnings"].append("opening_before_close")
                lot[kind].update(effective=None, state="chronology_conflict")
        _effects(lot, event)
        lots[code] = lot
        warnings.extend(dict(lot=code, field=role, code=w) for role in ROLES for w in lot[role]["warnings"])
    return dict(scope=base["scope"], parent=parent["parent"], issuer=base["issuer"],
                as_of=event["as_of"], known_at=event["known_at"], policy=base["policy"],
                orders=orders, deferred=deferred, lots=lots, warnings=warnings,
                comparison_sources=base["sources"], register_warnings=base["register_warnings"] + base["warnings"],
                notifications_sent=0, fetch_allowed=False, download_allowed=False,
                publication_allowed=False, coverage_certified=False)


def apply_schedule_change(event):
    """Replay one JSON schedule panel. No persistence, publication or delivery."""
    try:
        raw = encode(event).encode()
        require(len(raw) <= MAX_INPUT, "Oversize schedule")
        return json.loads(encode(_project(json.loads(raw))))
    except (TypeError, KeyError, AttributeError, IndexError, StopIteration, RecursionError,
            OverflowError, AssertionError, OSError) as exc:
        raise ValueError("Invalid schedule panel") from exc


def validate(event, report):
    expected = apply_schedule_change(event)
    require(isinstance(report, dict) and report.keys() == expected.keys(), "Changed report sections")
    for field in expected:
        require(encode(report[field]) == encode(expected[field]), "Changed " + field)
    return True
