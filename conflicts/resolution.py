"""Compare one field within an exact issuer, invitation and lot."""
from copy import deepcopy
from decimal import Decimal
import json

from identity.model import encode, MAX_INPUT
from lifecycle.window import instant
from lots.model import bounded, code, plain
from network.rules import identifier
from policy.model import fields, require
from provenance import parse_time
from validators.metadata import utc

from .evidence import collect, NAMES


RANK = {"signed_amendment": 4, "issuer_notice": 3, "issuer_detail": 2,
        "portal_listing": 1, "official_mirror": 1}
TIMES = ("deadline", "opening")
MONEY = ("estimate", "emd")


def _comparison(name, raw):
    if name in MONEY:
        return raw[:3], Decimal(raw[4:])
    if name in TIMES:
        return instant(raw, "issuer_local", allow_day=True)
    return raw


def _ranked(rows, name):
    # The only edges come from verified C035 changes to this exact field.
    # Recheck them for historical reads and knowledge cuts through the chain.
    superseded = set()
    indexed = {item["id"]: item for item in rows}
    for row in rows:
        require("value" in row, "Missing assertion value")
        if row["role"] == "signed_amendment":
            prior = row.get("predecessor")
            require(prior in indexed and prior not in superseded, "Broken field predecessor")
            superseded.add(prior)
    compared = []
    for item in sorted(rows, key=lambda v: (v["effective_on"], v["id"])):
        rank = RANK[item["role"]] if item["competent"] else 0
        if item["id"] in superseded:
            status = "superseded"
        elif not rank:
            status = "outside_mandate"
        else:
            status = "eligible"
        compared.append(dict(item, rank=rank, status=status))
    eligible = [row for row in compared if row["status"] == "eligible"]
    highest = max((row["rank"] for row in eligible), default=0)
    best = [row for row in eligible if row["rank"] == highest]
    values = {_comparison(name, row["value"]) for row in best}
    return compared, eligible, best, values


def _choose(rows, scope, name, panel):
    compared, eligible, best, values = _ranked(rows, name)
    policy = panel["policy"]
    # V2 requires a notice for every field. V1 accepted a competent detail
    # page for dates and wording. Mirrors never establish a fact alone.
    minimum = 3 if policy == "v2" or name in (*MONEY, "boq") else 2
    warnings = []
    if any(r["status"] == "outside_mandate" for r in compared):
        warnings.append("outside_mandate")
    # A stable URL can serve different files. Where supplied, compare BOQ
    # file digests separately from the digest of the page citing the file.
    def different_files(candidates):
        return name == "boq" and len({r["file_sha256"] for r in candidates if "file_sha256" in r}) > 1

    if len({_comparison(name, r["value"]) for r in eligible}) > 1 or different_files(eligible):
        warnings.append("conflicting_claims")
    if name in MONEY and len({r["value"][:3] for r in eligible}) > 1:
        warnings.append("currency_conflict")
    if not best or best[0]["rank"] < minimum:
        basis = "insufficient_authority"
    elif len(values) > 1 or different_files(best):
        basis = "unverified_supersession" if name == "boq" else "equal_authority"
    elif name in MONEY and best[0]["value"][:3] not in ("INR", "USD", "GBP", "EUR"):
        basis = "unreviewed_currency"
    else:
        basis = "explicit_amendment" if best[0]["role"] == "signed_amendment" else "field_authority"
    chosen = best[0] if basis in ("explicit_amendment", "field_authority") else None
    reason = dict(basis=basis, scope=scope, field=name, minimum_rank=minimum,
                  contenders=[r["id"] for r in best])
    state, value, clock, evidence = "unresolved", None, None, None
    if chosen:
        value = chosen["value"]
        reason.update(clause=chosen.get("clause"), citation=chosen["citation"],
                      predecessor=chosen["predecessor"])
        evidence = dict(id=chosen["id"], source=chosen["source"],
                        receipt=chosen["receipt"], citation=chosen["citation"])
        state = "resolved"
        if name in TIMES:
            clock = parse_time(value, default_zone=panel.get("timezone"))
            if clock["reason"]:
                warnings.append(clock["reason"])
                state = "partial"
    else:
        warnings.append(basis)
    alert = (name == "deadline" and state == "resolved"
             and instant(value, "issuer_local") > instant(panel["as_of"], "issuer_local")
             and clock["utc"] > panel["known_at"])
    return dict(state=state, value=value, primary=evidence, reason=reason, policy=policy,
                clock=clock, comparison=compared, warnings=warnings, notes=[], preference=None,
                definitive_alert_eligible=alert, disputes=[])


def _target(lots, item):
    local, name = code(item["lot"]), item["field"]
    require(local in lots and name in NAMES and name in lots[local]["fields"], "Unbound review")
    if "scope" in item:
        require(item["scope"] == {k: v for k, v in lots[local]["scope"].items()
                                  if k not in ("lot", "lot_id")}, "Wrong review scope")
    return lots[local]["fields"][name]


def _notes(entries, lots, panel):
    seen = set()
    for item in bounded(entries, "notes", 64):
        fields(item, "id scope lot field author recorded_at text claim sha256", "expires_at")
        if utc(item["recorded_at"]) > utc(panel["known_at"]):
            continue
        for name in ("id", "author", "claim"):
            identifier(item[name])
        require(item["id"] not in seen, "Duplicate note")
        seen.add(item["id"])
        plain(item["text"])
        target = _target(lots, item)
        row = next((r for r in target["comparison"] if r["id"] == item["claim"]), None)
        require(row and row["rank"] >= 3 and row["processed_at"] <= item["recorded_at"]
                and item["sha256"] == row["receipt"]["sha256"], "Detached note")
        note = dict(item, url=row["receipt"]["url"], citation=row["citation"])
        if "expires_at" in item:
            require(utc(item["expires_at"]) > utc(item["recorded_at"]), "Empty preference")
            if item["expires_at"] <= panel["known_at"]:
                note["status"] = "expired"
            elif (target["reason"]["basis"] != "equal_authority"
                  or row["id"] not in target["reason"]["contenders"]):
                note["status"] = "inapplicable"
            else:
                require(target["preference"] is None, "Competing manual preferences")
                note["status"] = "active"
                target["preference"] = dict(note=item["id"], claim=row["id"], value=row["value"],
                                            expires_at=item["expires_at"])
        target["notes"].append(note)
        target["notes"].sort(key=lambda n: (n["recorded_at"], n["id"]))


def _disputes(entries, lots, panel):
    """Measure reviewed UTC workflow events at the requested issuer projection."""
    seen = set()
    for item in bounded(entries, "disputes", 32):
        fields(item, "id scope author lot field opened_at resolved_at processed_at winner contested")
        if utc(item["processed_at"]) > utc(panel["known_at"]):
            continue
        for name in ("id", "author", "winner"):
            identifier(item[name])
        require(item["id"] not in seen, "Duplicate dispute")
        seen.add(item["id"])
        opened, resolved = utc(item["opened_at"]), utc(item["resolved_at"])
        require(opened < resolved <= utc(item["processed_at"]), "Reversed review clocks")
        target = _target(lots, item)
        reason, rows = target["reason"], target["comparison"]

        def at(when):
            return _choose([r for r in rows if r["processed_at"] <= when],
                           reason["scope"], item["field"], panel)

        before, after = at(item["opened_at"]), at(item["resolved_at"])
        require(before["reason"]["basis"] in ("equal_authority", "unverified_supersession")
                and item["contested"] == before["reason"]["contenders"], "Unverified opening")
        require(after["state"] == "resolved" and after["primary"]["id"] == item["winner"],
                "Unverified resolution")
        target["disputes"].append(dict(item, duration_seconds=int((resolved - opened).total_seconds())))
        target["disputes"].sort(key=lambda d: (d["opened_at"], d["id"]))


def resolve(panel):
    """Fold reviewed evidence. No publication, network or notification side effects."""
    fields(panel, "invitation orders sources claims policy as_of known_at", "timezone notes disputes")
    frozen = encode(panel).encode()
    require(len(frozen) <= MAX_INPUT, "Panel too large")
    panel = json.loads(frozen)
    require(panel["policy"] in ("v1", "v2"), "Unknown decision policy")
    utc(panel["known_at"])
    instant(panel["as_of"], "issuer_local")
    if "timezone" in panel:
        zone = panel["timezone"]
        fields(zone, "name evidence")
        require(isinstance(zone["evidence"], dict) and
                utc(zone["evidence"].get("observed_at")) <= utc(panel["known_at"]),
                "Unavailable zone citation")
        parse_time("", default_zone=zone)
    tree, groups, windows, sources = collect(panel)
    parent = tree["parent"]
    lots = {}
    warnings = []
    for lot in tree["lots"]:
        local = lot["id"]
        scope = dict(parent["scope"], lot=local, lot_id=lot["lot_id"])
        decisions = {k: _choose(rows, scope, k, panel) for k, rows in sorted(groups[local].items())}
        lots[local] = dict(scope=scope, fields=decisions, issuer_schedule=windows[local])
        for name, decision in decisions.items():
            warnings.extend(dict(lot=local, field=name, code=w) for w in decision["warnings"])
        if "deadline" not in decisions:
            warnings.append(dict(lot=local, field="deadline", code="no_claim"))
    _notes(panel.get("notes", []), lots, panel)
    _disputes(panel.get("disputes", []), lots, panel)
    result = dict(as_of=panel["as_of"], known_at=panel["known_at"], policy=panel["policy"],
                  scope=parent["scope"], issuer=parent["profile"], identity=parent["observation_id"],
                  sources=sources, lots=lots, warnings=warnings, register_warnings=tree["warnings"],
                  review_required=bool(warnings or tree["warnings"]), fetch_allowed=False,
                  publication_allowed=False, download_allowed=False, notifications_sent=0)
    return json.loads(encode(result))


def read(report, tender_id, lot, field):
    """Retrieve a detached versioned comparison for a single lot."""
    require(report["scope"]["tender_id"] == tender_id, "Wrong invitation")
    target = _target(report["lots"], dict(lot=lot, field=field))
    scope = target["reason"]["scope"]
    require(scope == report["lots"][lot]["scope"] and scope["lot"] == lot
            and scope["tender_id"] == tender_id and target["reason"]["field"] == field,
            "Wrong selection scope")
    _ranked(target["comparison"], field)
    return deepcopy(target)


def audit(panel, report, lot, field):
    """Check a proposed selection against a fresh projection and all cited claims."""
    expected = resolve(panel)
    tender = expected["scope"]["tender_id"]
    actual = read(report, tender, lot, field)
    verified = read(expected, tender, lot, field)
    require(actual["primary"] == verified["primary"], "Detached primary citation")
    require(actual["notes"] == verified["notes"], "Detached operator citation")
    require(actual["comparison"] == verified["comparison"], "Detached comparison evidence")
    require(encode(report) == encode(expected), "Selection differs from evidence")
    return verified
