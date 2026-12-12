"""Check synthetic lookup decisions independently of the authority resolver."""

from copy import deepcopy
from hashlib import sha256
import json

from .fixtures import fixture
from .registry import evaluate


# Paths into the public result. Missing keys (even those expected to be null)
# are failures. IDs and ordered lists are asserted independently of the input.
FIRST = "results.0."
SECOND = "results.1."
HINDI = "  आदर्श नगर  जल संसाधन विभाग  "
FACTS = {
    3: {"legal_buyers.0.category": "local_body", FIRST + "buyer_id": "town"},
    4: {FIRST + "path": ["ministry", "dept", "wing"], FIRST + "buyer_id": "dept",
        "ancestors.0.id": "ministry", "ancestors.0.evidence": "charters/ministry"},
    5: {"legal_buyers.0.id": "grid", "legal_buyers.1.id": "solar",
        "legal_buyers.0.parent_id": "group", "legal_buyers.1.parent_id": "group",
        FIRST + "path": ["group", "grid", "lines"], SECOND + "path": ["group", "solar", "cells"]},
    6: {FIRST + "office_id": "r1", SECOND + "office_id": "r2",
        "offices.0.buyer_id": "roads", "offices.1.buyer_id": "roads"},
    7: {"offices.0.buyer_id": "district", FIRST + "path": ["district", "poll"]},
    8: {"legal_buyers.0.subtype": "nagar_panchayat", "legal_buyers.1.subtype": "municipal_corporation",
        FIRST + "buyer_id": "lake", SECOND + "buyer_id": "hill"},
    9: {FIRST + "candidate_office_ids": ["east"], SECOND + "candidate_office_ids": ["west"],
        FIRST + "buyer_id": "pool", SECOND + "buyer_id": "peak",
        "portal_accounts.0.evidence": "feeds/red", "portal_accounts.1.evidence": "feeds/blue"},
    10: {FIRST + "official_names.0.name": HINDI, FIRST + "observation.printed_name": HINDI,
         FIRST + "official_names.0.language": "hi", FIRST + "buyer_id": "water"},
    11: {FIRST + "office_id": "east", SECOND + "office_id": "west",
         "results.2.reason": "missing_state", "results.2.office_id": None,
         "results.2.candidate_office_ids": ["east", "west"]},
    12: {FIRST + "buyer_id": "water", SECOND + "buyer_id": "water",
         FIRST + "official_names.0.name": HINDI,
         SECOND + "official_names.1.name": "Example Water Department"},
    13: {FIRST + "observation.printed_name": "Example Irrigation Department",
         FIRST + "official_names.0.name": "Example Irrigation Department",
         FIRST + "official_names.0.valid_to": "2026-04-01",
         SECOND + "official_names.0.name": "Example Water Department",
         SECOND + "official_names.0.valid_from": "2026-04-01",
         FIRST + "buyer_id": "water", SECOND + "buyer_id": "water"},
    14: {"successors.0.successor_id": "up", "successors.1.successor_id": "down",
         FIRST + "buyer_id": "old", FIRST + "observation.printed_name": "Example River Board"},
    15: {FIRST + "candidate_office_ids": ["north", "south", "central"],
         FIRST + "reason": "ambiguous_office", FIRST + "office_id": None,
         SECOND + "office_id": "south", SECOND + "buyer_id": "rail"},
    16: {FIRST + "observation.raw_unit": "  नगर परिषद / निर्माण  विभाग / शाखा  ",
         FIRST + "office_id": "works"},
    17: {FIRST + "roles": dict(agent_id="agency", beneficiary_id="city"), FIRST + "buyer_id": "agency"},
    18: {FIRST + "roles": dict(owner_id="city", executor_id="agency"), FIRST + "buyer_id": "agency"},
    19: {FIRST + "evidence": dict(source="notices/call", page=2), FIRST + "office_id": "works"},
    20: {FIRST + "reason": "ambiguous_office", FIRST + "candidate_office_ids": ["east", "west"],
         FIRST + "office_id": None, FIRST + "buyer_id": None, "offices": [], "legal_buyers": []},
    21: {"merge_review.0.status": "rejected", "merge_review.0.reason": "different_registrations",
         "legal_buyers.0.registration_id": "R1", "legal_buyers.1.registration_id": "R2",
         FIRST + "buyer_id": "a", SECOND + "buyer_id": "b"},
    22: {"merge_review.0.status": "held", "merge_review.0.reason": "approval_required",
         "merge_review.0.evidence": "file/M", FIRST + "buyer_id": "a", SECOND + "buyer_id": "b"},
    23: {FIRST + "buyer_id": "canal", FIRST + "office_id": "dam",
         "legal_buyers.0.deactivated_on": "2026-05-01", "offices.0.deactivated_on": "2026-05-01",
         SECOND + "reason": "inactive_office", SECOND + "buyer_id": None},
    24: {"rejected": "Hierarchy cycle"},
    25: {"reconciliation": [dict(printed_name="Division 4", office_id="d4",
                                 reason="unknown_office", notice_ids=["n1", "n2", "n3"])],
         "legal_buyers": [], "offices": []},
    26: {"coverage": dict(legal_buyer_ids=["roads"], office_ids=["r1", "r2"]),
         FIRST + "office_id": "r1", SECOND + "office_id": "r2", "results.2.office_id": "r1"},
}


def _field(node, key):
    return int(key) if isinstance(node, list) else key


def verify(number, decision):
    if number == 24 and "results" in decision:
        raise AssertionError("Partial publication of a cyclic hierarchy")
    for path, expected in FACTS[number].items():
        value = decision
        try:
            for key in path.split("."):
                value = value[_field(value, key)]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise AssertionError(f"Missing {path}") from exc
        if value != expected or type(value) is not type(expected):
            raise AssertionError(f"{path} expected {expected!r}, got {value!r}")
    if number == 24:
        if decision != FACTS[number]:
            raise AssertionError("Partial publication of a cyclic hierarchy")
        return
    source = fixture(number)
    results = decision["results"]
    if [r["observation"] for r in results] != source["observations"]:
        raise AssertionError("Changed or omitted notice")
    for table in ("official_names", "successors", "portal_accounts", "abbreviations"):
        if source.get(table) != decision.get(table):
            raise AssertionError(f"Changed {table} evidence")
    for table, field in (("legal_buyers", "buyer_id"), ("offices", "office_id")):
        linked = list(dict.fromkeys(r[field] for r in results if r[field] is not None))
        if [row["id"] for row in decision[table]] != linked:
            raise AssertionError(f"Incomplete or duplicate {table}")
        if any(row not in source[table] for row in decision[table]):
            raise AssertionError(f"Changed {table} evidence")
    for row in results:
        if row["status"] == "unresolved":
            if row["office_id"] is not None or row["buyer_id"] is not None or not row.get("reason"):
                raise AssertionError("Invalid unresolved notice")
        elif row["status"] != "resolved" or not any(
            o["id"] == row["office_id"] and o["buyer_id"] == row["buyer_id"] for o in source["offices"]
        ):
            raise AssertionError("Unsupported issuer link")


def _run(panel):
    try:
        return evaluate(panel)
    except ValueError as exc:
        return {"rejected": str(exc)}


# Drop one fact without altering its source.
OMIT = {
    3: "legal_buyers.0.category", 4: FIRST + "path.1", 11: "results.2.reason",
    12: SECOND + "buyer_id", 13: FIRST + "observation.printed_name", 14: "successors.1",
    16: FIRST + "observation.raw_unit", 18: FIRST + "roles.owner_id", 20: FIRST + "reason",
    22: "merge_review.0.status", 23: FIRST + "buyer_id", 25: "reconciliation.0",
}


def corrupt(number, decision):
    """Damage a projection, reverse a fresh decision or rerun a damaged registry."""
    if number in OMIT:
        report = deepcopy(decision)
        node = report
        *steps, last = OMIT[number].split(".")
        for key in steps:
            node = node[_field(node, key)]
        del node[_field(node, last)]
        return report
    if number in (7, 10):
        report = deepcopy(decision)
        if number == 7:
            report["offices"][0]["buyer_id"] = ""
        else:
            title = report["results"][0]["official_names"][0]
            title["name"] = " ".join(title["name"].split())
        return report

    panel = fixture(number)
    if number in (5, 8):
        panel["legal_buyers"].pop()
        panel["offices"][1]["buyer_id"] = panel["offices"][0]["buyer_id"]
    elif number in (6, 26):
        panel["offices"].pop()
        panel["observations"][1]["office_id"] = panel["offices"][0]["id"]
    elif number == 9:
        del panel["portal_accounts"][1]["evidence"]
    elif number == 15:
        del panel["observations"][1]["office_id"]
    elif number == 17:
        panel["observations"][0]["beneficiary_id"] = panel["observations"][0]["agent_id"]
    elif number == 19:
        del panel["observations"][0]["page"]
    elif number in (21, 24):
        from ._operator_controls import reversed_lookup

        return reversed_lookup(number, panel)
    else:
        raise ValueError("Unknown buyer mutation")
    return _run(panel)


def prove(number):
    panel = fixture(number)
    frozen = json.dumps(panel, ensure_ascii=False, sort_keys=True, allow_nan=False)
    decision = _run(panel)
    verify(number, decision)
    mutant = corrupt(number, decision)
    try:
        verify(number, mutant)
    except AssertionError as exc:
        detected = str(exc)
        if "rejected" in mutant:
            detected += f" (registry rejected change: {mutant['rejected']})"
    else:
        raise AssertionError(f"Undetected buyer mutation in case {number}")
    if panel != json.loads(frozen) or _run(json.loads(frozen)) != decision:
        raise AssertionError("Input changed or replay did not reproduce the decision")
    pocket = number if number <= 21 else number - 1
    return dict(case=f"P003.{number:02}", pocket=f"C003.{pocket:02}", kind="synthetic",
                fixture=panel, input_sha256=sha256(frozen.encode()).hexdigest(),
                expected=deepcopy(FACTS[number]), decision=decision, mutation_detected=detected,
                replay="pass", result="pass")
