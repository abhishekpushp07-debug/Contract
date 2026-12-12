"""Controlled separation of two similarly named authorities and their offices."""

from copy import deepcopy
from hashlib import sha256
import json

from .registry import evaluate


def example():
    # The names are real. The identifiers and office relationships are fictional.
    buyers = [
        {"id": "B1", "name": "National Law School of India University", "evidence": "example/register/1"},
        {"id": "B2", "name": "National Law Institute University", "evidence": "example/register/2"},
    ]
    offices = [
        {"id": "W1", "buyer_id": "B1", "name": "Works Division", "evidence": "example/orders/1"},
        {"id": "W2", "buyer_id": "B1", "name": "Works Division", "evidence": "example/orders/2"},
        {"id": "W3", "buyer_id": "B2", "name": "Works Division", "evidence": "example/orders/3"},
    ]
    observations = [
        {"id": "N" + office["id"][1:], "printed_name": office["name"], "office_id": office["id"],
         "source": "example/notice/" + office["id"]} for office in offices
    ]
    return {"legal_buyers": buyers, "offices": offices, "observations": observations}


def _ensure(test, message):
    if not test:
        raise AssertionError(message)


def verify(decision):
    """Reject a name-only merge even if the totals and raw observations survive."""
    panel = example()
    _ensure(decision["legal_buyers"] == panel["legal_buyers"], "Missing or changed legal identities")
    _ensure(decision["offices"] == panel["offices"], "Missing or changed office references")
    expected = [("N1", "W1", "B1"), ("N2", "W2", "B1"), ("N3", "W3", "B2")]
    actual = [(row["observation"]["id"], row["office_id"], row["buyer_id"]) for row in decision["results"]]
    _ensure(actual == expected, "Incorrect notice ownership")
    _ensure(all(row["status"] == "resolved" for row in decision["results"]), "Expected resolved offices")
    _ensure([row["observation"] for row in decision["results"]] == panel["observations"],
            "Notice wording or evidence changed")


def run():
    fixture = example()
    frozen = json.dumps(fixture, ensure_ascii=False, sort_keys=True, allow_nan=False)
    decision = evaluate(fixture)
    verify(decision)

    # Removing parent references must not cause same-label offices to be combined.
    unsupported = deepcopy(fixture)
    for office in unsupported["offices"]:
        del office["buyer_id"]
    withheld = evaluate(unsupported)
    _ensure(not withheld["legal_buyers"] and not withheld["offices"] and len(withheld["results"]) == 3
            and all(row["status"] == "unresolved" and row["buyer_id"] is None
                    and row["office_id"] is None for row in withheld["results"]),
            "A missing parent link was inferred")

    forced = deepcopy(unsupported)
    for office in forced["offices"]:
        office["buyer_id"] = "B1"
    try:
        verify(evaluate(forced))
    except AssertionError as exc:
        detected = str(exc)
    else:
        raise AssertionError("A forced office merge went undetected")
    _ensure(fixture == json.loads(frozen) and evaluate(json.loads(frozen)) == decision, "Exit replay failed")
    return {"scope": "Controlled example. Offices, notices, links and identifiers are synthetic.",
            "fixture": fixture, "input_sha256": sha256(frozen.encode()).hexdigest(), "decision": decision,
            "missing_references": withheld, "mutation_detected": detected, "result": "pass", "replay": "pass"}
