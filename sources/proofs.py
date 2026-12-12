"""Independent checks on synthetic graph projections, prior reads and broken inputs."""

from copy import deepcopy
from hashlib import sha256
import json

from . import evaluate
from .fixtures import fixture


# Each list is complete and ordered. Each object specifies the fields under test.
FACTS = {
    1: dict(edges=[dict(id="gazette", role="notice", scope="central", publisher="union-press"),
                   dict(id="auction", role="submission", scope="central", publisher="union-exchange")]),
    2: dict(edges=[dict(id="estuary", publisher="delta-state", url="https://delta.example/open"),
                   dict(id="hills", publisher="ridge-state", url="https://ridge.example/open")],
            adapters=[dict(family="table-v3", channels=["estuary", "hills"])]),
    3: dict(edges=[dict(id="tracks", scope="sector", sector="rail", status="verified",
                        evidence=dict(source="Rail procurement circular 6")),
                   dict(id="general", scope="central")]),
    4: dict(edges=[dict(buyer="grid-psu", publisher="grid-psu", scope="buyer", role="notice",
                        status="verified")], orphans=[]),
    5: dict(edges=[dict(id="district-live", role="notice", scope="district"),
                   dict(id="district-past", role="archive", scope="district",
                        relation="archive_of", related_to="district-live")]),
    6: dict(edges=[dict(id="river-board", publisher="river", status="verified"),
                   dict(role="referral", publisher="morning-paper", issuer="  नदी  परिषद / Works  Division  ",
                        relation="refers_to", related_to="river-board", status="discovery")]),
    7: dict(edges=[dict(role="export", url="https://census.example/tenders.csv", cadence="monthly")]),
    8: dict(edges=[dict(role="syndication", status="approved_syndication", contract_id="TS-273",
                        evidence=dict(kind="licensed"))]),
    9: dict(edges=[dict(landing="https://roads.example/", url="https://portal.example/roads/current")]),
    10: dict(edges=[dict(id="invitations", role="notice", status="verified")], orphans=[]),
    11: dict(edges=[dict(role="notice", url="https://grid.example/bids"),
                    dict(role="amendment", url="https://grid.example/addenda")]),
    12: dict(edges=[dict(id="open", role="notice", url="https://canal.example/tenders"),
                    dict(id="results", role="award", url="https://canal.example/contracts")]),
    13: dict(edges=[dict(id="tenders", role="notice"),
                    dict(id="closed", role="archive", relation="archive_of", related_to="tenders")]),
    14: dict(edges=[dict(id="estimates", role="notice"), dict(
        role="attachment", host="files.docks.example", relation="hosted_for", related_to="estimates",
        evidence=dict(source="Approved file host in dock notice 16"))]),
    15: dict(edges=[dict(id="works", publisher="falls", scope="district"), dict(
        role="submission", publisher="ridge-state", scope="state", url="https://ridge.example/bid",
        relation="instructions_for", related_to="works", evidence=dict(source="Falls district NIT 17", page=4))]),
    16: dict(edges=[dict(id="original", role="notice", invitation="LAB-61"),
                    dict(role="mirror", relation="mirror_of", related_to="original", invitation="LAB-61")]),
    17: dict(adapters=[dict(family="notice-grid-2", channels=["coast", "plains"])],
             edges=[dict(publisher="coast-state"), dict(publisher="plain-state")]),
    18: dict(edges=[dict(url="https://shared.example/tenders", publisher="drainage", tenant="water"),
                    dict(url="https://shared.example/tenders", publisher="lighting", tenant="power")]),
    19: dict(edges=[dict(id="tip", status="discovery", confidence="low")], orphans=["library"],
             candidates=[dict(buyer="library", channels=["tip"], reason="official_evidence_required")]),
    20: dict(edges=[dict(evidence=dict(source="Mill board capture", observed_at="2026-08-06T00:14:35Z")),
                    dict(evidence=dict(source="Mill amendment capture", observed_at="2026-08-06T21:39:01Z"))]),
    21: dict(previous="v1", edges=[
        dict(id="old", url="https://old.example/open", status="verified"),
        dict(id="successor", url="https://new.example/open", relation="redirects_from",
             related_to="old", status="verified", evidence=dict(source="Sewer board domain transfer"))]),
    22: dict(previous="v1", edges=[
        dict(id="legacy", role="archive", status="verified", url="https://legacy.example/archive"),
        dict(id="replacement", role="notice", status="verified", url="https://airport.example/new",
             relation="migrates_from", related_to="legacy")]),
    23: dict(orphans=["works", "textiles"], edges=[dict(buyer="foundry", role="notice"),
                                                  dict(buyer="works", role="submission")]),
    24: dict(candidates=[dict(buyer="market", role="notice", url="https://market.example/special",
                              due=True, channels=["first", "repeat"])]),
    25: dict(edges=[dict(id="listing", status="discovery", confidence="low"),
                    dict(id="confirmation", status="verified", confidence="high",
                         evidence=dict(kind="official", source="Crafts board circular 52"))],
             candidates=[], orphans=[], onboarded=False, fetch_allowed=False),
    26: dict(revision="v2", previous="v1",
             history=[dict(id="v1", added=["calls"], previous=None, demoted=[]),
                      dict(id="v2", added=["awards"], previous="v1", demoted=[])],
             edges=[dict(id="calls", role="notice"), dict(id="awards", role="award")]),
}

# The earlier graph is read from the same complete edition chain.
PRIOR = {
    21: dict(edges=[dict(id="old", url="https://old.example/open", status="verified")]),
    22: dict(edges=[dict(id="legacy", role="archive", url="https://legacy.example/archive")]),
    24: dict(edges=[dict(id="known", role="notice")], candidates=[]),
    25: dict(edges=[dict(id="listing", status="discovery", evidence=dict(kind="third_party"))],
             candidates=[dict(channels=["listing"], reason="official_evidence_required")],
             orphans=["crafts"], onboarded=False, fetch_allowed=False),
    26: dict(edges=[dict(id="calls", role="notice")],
             history=[dict(id="v1", added=["calls"], previous=None, demoted=[])]),
}


def _check(value, expected, path="decision"):
    if type(value) is not type(expected):
        raise AssertionError(f"Wrong type at {path}")
    if isinstance(expected, list):
        if len(value) != len(expected):
            raise AssertionError(f"{path} expected {len(expected)} entries, got {len(value)}")
        for i, item in enumerate(expected):
            _check(value[i], item, f"{path}.{i}")
    elif isinstance(expected, dict):
        for key, item in expected.items():
            if key not in value:
                raise AssertionError(f"Missing {path}.{key}")
            _check(value[key], item, f"{path}.{key}")
    elif value != expected:
        raise AssertionError(f"{path} expected {expected!r}, got {value!r}")


def verify(number, decision):
    """Check independent expectations and the original provenance of every edge."""
    panel = fixture(number)
    _check(decision, FACTS[number])
    edges = [edge for edition in panel["editions"] for edge in edition["edges"]]
    _check(decision, dict(edges=edges, buyers=panel["buyers"], revision=panel["editions"][-1]["id"],
                          onboarded=False, fetch_allowed=False))


# Remove just the targeted field or row while leaving its observation intact.
OMIT = {
    4: ("edges", 0, "role"), 5: ("edges", 1), 7: ("edges", 0, "cadence"),
    8: ("edges", 0, "status"), 9: ("edges", 0, "landing"), 10: ("edges", 0, "role"),
    11: ("edges", 1), 13: ("edges", 1, "related_to"), 16: ("edges", 1, "related_to"),
    19: ("edges", 0, "confidence"), 22: ("edges", 0), 23: ("orphans", 1),
}
MERGE = {1, 2, 12, 18}
DETACH = {3: "tracks", 14: "plans", 15: "state-bids", 20: "updates", 25: "confirmation"}
DUPLICATE = {17: "adapters", 24: "candidates"}


def corrupt(number, decision):
    """Damage an emitted copy or rerun the evaluator with a specific broken binding."""
    if number in OMIT or number in DUPLICATE or number == 6:
        report = deepcopy(decision)
        if number in OMIT:
            node = report
            *steps, last = OMIT[number]
            for key in steps:
                node = node[key]
            del node[last]
        elif number == 6:
            ad = report["edges"][1]
            ad["issuer"] = " ".join(ad["issuer"].split())
        else:
            rows = report[DUPLICATE[number]]
            rows.append(deepcopy(rows[0]))
        return report

    panel = fixture(number)
    editions = panel["editions"]
    if number in MERGE:
        first, second = editions[0]["edges"]
        first["evidence"]["source"] += " + " + second["evidence"]["source"]
        editions[0]["edges"] = [first]
        return evaluate(panel)
    if number in DETACH:
        edge = next(edge for edition in editions for edge in edition["edges"] if edge["id"] == DETACH[number])
        del edge["evidence"]["source"]
    elif number == 21:
        del editions[1]["edges"][0]["related_to"]
    elif number == 26:
        del editions[1]["previous"]
    else:
        raise ValueError("Missing discovery mutation")
    try:
        if number in (21, 26):
            evaluate(panel, revision="v1")
        return evaluate(panel)
    except ValueError as exc:
        return {"rejected": str(exc)}


def _freeze(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def prove(number):
    panel = fixture(number)
    frozen = _freeze(panel)
    decision = evaluate(panel)
    verify(number, decision)
    mutant = corrupt(number, decision)
    try:
        verify(number, mutant)
    except AssertionError as exc:
        detected = str(exc)
        if "rejected" in mutant:
            change = (f"Detached citation on {DETACH[number]}" if number in DETACH
                      else "Removed predecessor before historical read")
            detected = f"{change} rejected ({mutant['rejected']})"
    else:
        raise AssertionError(f"Undetected discovery mutation in case {number}")

    pocket = number if number <= 17 else number - 1
    report = dict(case=f"P004.{number:02}", pocket=f"C004.{pocket:02}", kind="synthetic",
                  fixture=panel, input_sha256=sha256(frozen.encode()).hexdigest(),
                  expected=deepcopy(FACTS[number]), decision=decision, mutation_detected=detected,
                  replay="pass", result="pass")
    if number in PRIOR:
        earlier = evaluate(panel, revision="v1")
        expected = dict(PRIOR[number], revision="v1", previous=None)
        _check(earlier, expected)
        _check(earlier, dict(edges=panel["editions"][0]["edges"], onboarded=False, fetch_allowed=False))
        if _freeze(earlier) != _freeze(evaluate(json.loads(frozen), revision="v1")):
            raise AssertionError("Prior revision did not replay")
        report["historical"] = dict(expected=deepcopy(expected), decision=earlier, replay="pass")
    if _freeze(panel) != frozen or _freeze(evaluate(json.loads(frozen))) != _freeze(decision):
        raise AssertionError("Discovery changed its input or failed replay")
    return report
