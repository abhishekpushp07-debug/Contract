"""Synthetic notices, independent hierarchy checks and damaged projections."""

from copy import deepcopy
from hashlib import sha256
import json

from .registry import evaluate


def fixture(number):
    buyers = [
        dict(id="U1", name="Example Hill University", evidence="charters/1"),
        dict(id="U2", name="Example Hills University", evidence="charters/2"),
    ]
    offices = [
        dict(id="east", name="Works Division", buyer_id="U1", evidence="orders/1/east"),
        dict(id="west", name="Works Division", buyer_id="U1", evidence="orders/1/west"),
        dict(id="branch", name="Works Division", buyer_id="U2", evidence="orders/2/branch"),
    ]
    if number == 1:
        observations = [
            dict(id="N1", office_id="east", printed_name="Works Division", source="notices/1"),
            dict(id="N2", office_id="west", printed_name="  निर्माण प्रभाग  ", source="notices/2"),
        ]
    elif number == 2:
        observations = [
            dict(id="N3", office_id="branch", printed_name="Works Division", source="notices/3"),
        ]
    else:
        raise ValueError("Unknown buyer case")
    return dict(legal_buyers=buyers, offices=offices, observations=observations)


FACTS = {
    1: dict(legal_buyer_ids=["U1"], office_parents=[["east", "U1"], ["west", "U1"]],
            notice_links=[["N1", "east", "U1"], ["N2", "west", "U1"]]),
    2: dict(legal_buyer_ids=["U2"], office_parents=[["branch", "U2"]],
            notice_links=[["N3", "branch", "U2"]]),
}


def verify(number, decision):
    """Check ordered IDs, including cardinality, separately from the resolver."""
    facts = dict(
        legal_buyer_ids=[b["id"] for b in decision["legal_buyers"]],
        office_parents=[[o["id"], o.get("buyer_id")] for o in decision["offices"]],
        notice_links=[[r["observation"]["id"], r["office_id"], r["buyer_id"]]
                      for r in decision["results"]],
    )
    for key, expected in FACTS[number].items():
        if facts[key] != expected:
            raise AssertionError(f"{key} expected {expected!r}, got {facts[key]!r}")
    source = fixture(number)
    for table in ("legal_buyers", "offices"):
        if any(row not in source[table] for row in decision[table]):
            raise AssertionError(f"Changed {table} evidence")
    results = decision["results"]
    if any(r["status"] != "resolved" for r in results) or (
        [r["observation"] for r in results] != source["observations"]
    ):
        raise AssertionError("Unresolved or changed notice")


def corrupt(number, decision):
    report = deepcopy(decision)
    if number == 1:
        # Replay an observation into a projection that mistakenly emits a second buyer.
        report["results"].append(deepcopy(report["results"][0]))
        report["legal_buyers"].append(deepcopy(report["legal_buyers"][0]))
    elif number == 2:
        del report["offices"][0]["buyer_id"]
    else:
        raise ValueError("Unknown buyer mutation")
    return report


def prove(number):
    if 3 <= number <= 26:
        from .acceptance import prove as prove_registry

        report = prove_registry(number)
        if number == 26:
            from .exit_check import run
            report["phase_check"] = run()
        return report
    panel = fixture(number)
    frozen = json.dumps(panel, ensure_ascii=False, sort_keys=True, allow_nan=False)
    decision = evaluate(panel)
    verify(number, decision)
    mutant = corrupt(number, decision)
    try:
        verify(number, mutant)
    except AssertionError as exc:
        detected = str(exc)
    else:
        raise AssertionError(f"Undetected buyer mutation in case {number}")
    if panel != json.loads(frozen) or evaluate(json.loads(frozen)) != decision:
        raise AssertionError("Input changed or replay did not reproduce the decision")
    return dict(case=f"P003.{number:02}", pocket=f"C003.{number:02}", kind="synthetic",
                fixture=panel, input_sha256=sha256(frozen.encode()).hexdigest(),
                expected=deepcopy(FACTS[number]), decision=decision, mutation_detected=detected,
                replay="pass", result="pass")
