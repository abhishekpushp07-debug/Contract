"""Independent acceptance facts about the fictional register."""
from identity import history
from identity.model import encode
from .adjudicator import decision_history

_A = "sources.a.observations.0.fields."
_B = "sources.b.observations.0.fields."
_PAIR = "comparisons.0."
_EDGE = _PAIR + "decisive.0."
_WEAK = _PAIR + "weak."
_SPLIT = [["a"], ["b"]]
_JOIN = [["a", "b"]]
_NAMED = "6d845316b47e12b40589a70ba7c3a2bba5ef96a890945739b9ab1f8139e27f4b"
_BID = "GEM/2026/B/000321"
_SPACED = "GEM / 2026 / B / 000321"

FACTS = {
    1: {_EDGE+"origin.evidence.sha256": "cbef83135b16837cff17dd4b98aa7095ee3c12c36850ea29e312f1743fdb8889",
        _A+"extra_target_bid.raw": _SPACED, _EDGE+"lookup": _BID, "candidates.a": ["b"]},
    2: {_PAIR+"conflicts": ["issuer"], "sources.a.observations.0.profile.buyer": "water",
        "sources.b.observations.0.profile.buyer": "water2"},
    3: {_PAIR+"conflicts": ["financial_year"], _A+"reference.raw": "NIT/07",
        _B+"reference.raw": "NIT/07", "groups": _SPLIT},
    4: {_EDGE+"origin.evidence.sha256": _NAMED, _EDGE+"reason": "named_bid",
        _EDGE+"destination.raw": _BID, _EDGE+"tenant": "public", _EDGE+"source_id": "gem"},
    5: {_EDGE+"destination.evidence.sha256": "76781b6e6e20a14204ff59f9c8dd44add7e3a659d59ec2feea1960b5681ec3ca",
        _EDGE+"reason": "official_url", _EDGE+"origin.raw": "https://works.example/public/b",
        _EDGE+"destination.evidence.url": "https://works.example/public/b"},
    6: {_PAIR+"conflicts": ["extra_package", "reference"], _A+"extra_package.raw": "02",
        _B+"extra_package.raw": "03"},
    7: {"groups": _SPLIT, _PAIR+"conflicts": ["extra_lot"], "candidates": {"a": [], "b": []}},
    8: {_WEAK+"same_city": False, _PAIR+"holds": ["same_city_conflict"], _WEAK+"title_jaccard": 1.0},
    9: {_PAIR+"confidence": "low", _WEAK+"same_category": False,
        _PAIR+"holds": ["same_category_conflict"], _EDGE+"reason": "reference"},
    10: {_WEAK+"compatible_dates": False, _WEAK+"issue_gap_days": 11, "tolerance_days": 5},
    11: {_WEAK+"equivalent_amount": False, _WEAK+"same_currency": False,
         _A+"extra_amount.raw": "100000", _B+"extra_amount.raw": "100000"},
    12: {_WEAK+"same_file": True, _PAIR+"decisive": [], "groups": _SPLIT,
         _A+"extra_file_sha256.raw": "3944c403f2fddb880d1d02a547009ec8404b37909213f71e9c64ca1a78ffa8aa"},
    13: {_A+"title.evidence.sha256": "1a8ce45434416ba5aa6ad3f634b4f69432289f3c85f76422f6588bf19307f281",
         _WEAK+"title_jaccard": 0.666667, _PAIR+"decisive": []},
    14: {_PAIR+"weak.title_jaccard": 0.666667, _EDGE+"lookup": _BID, _EDGE+"reason": "named_bid"},
    15: {_PAIR+"conflicts": ["issuer"], "groups": _SPLIT},
    16: {_PAIR+"conflicts": ["extra_lot"], "groups": _SPLIT},
    17: {"groups": _SPLIT, "candidates": {"a": [], "b": []},
         _A+"financial_year.raw": "2025-26", _B+"financial_year.raw": "2026-27"},
    18: {"candidates": {"a": ["b"], "b": ["a"], "c": []}, "groups": [["a","b"], ["c"]],
         "#comparisons": 1, _EDGE+"lookup": "NIT/07"},
    19: {"groups": _JOIN, _PAIR+"confidence": "high", _PAIR+"conflicts": [],
         _EDGE+"lookup": _BID, _PAIR+"holds": []},
    20: {"review_queue": _JOIN, "groups": _SPLIT, _PAIR+"decisive": [],
         _WEAK+"compatible_dates": True, _WEAK+"title_jaccard": 1.0},
    21: {"decisions.1.kind": "reject", "decisions.2.kind": "repeat",
         "decisions.2.outcome": "reject", "#decisions": 3, "groups": _SPLIT, "review_queue": []},
    22: {_EDGE+"origin.evidence.sha256": _NAMED, _EDGE+"origin.field": "extra_target_bid",
         _EDGE+"signature_review.signed_sha256": _NAMED, _EDGE+"signature_review.operator": "reviewer9"},
    23: {_A+"extra_target_bid.raw": _SPACED, _B+"portal_id.raw": _BID, "groups": _JOIN,
         "#sources.a.observations": 2, "#sources.b.observations": 1,
         "sources.a.observations.1.fields.title.raw": "Bridge restoration, revised"},
    24: {"watch_records": {"north": ["a"], "south": ["b"]}, "groups": _SPLIT,
         "decisions.0.outcome": "link", "decisions.1.kind": "reverse",
         "decisions.1.watch_changes": {"north": dict(before=["a","b"], after=["a"]),
                                      "south": dict(before=["a","b"], after=["b"])}},
    25: {"groups": _SPLIT, _PAIR+"conflicts": ["reference"], _WEAK+"title_jaccard": 1.0,
         _A+"reference.raw": "NIT-11", _B+"reference.raw": "NIT-12"},
    26: {"audit.percent": 1.0, "audit.false_links": 1, "audit.reviewed": 100,
         "#audit.findings": 100, "#groups": 100, "#sources": 200, "audit.findings.17.correct": False},
}


def check(number, report):
    expected = dict(FACTS[number])
    status = ("link" if number in (1,4,5,14,18,19,22,23,26) else
              "review" if number in (8,9,10,11,12,13,20) else "reject")
    expected[_PAIR+"effective"] = status
    if number < 26 and number != 18:
        expected.setdefault("groups", _JOIN if status == "link" else _SPLIT)
    for path, value in expected.items():
        obj = report
        try:
            for part in path.removeprefix("#").split("."):
                obj = obj[int(part)] if part.isdigit() else obj[part]
        except (IndexError, KeyError):
            raise AssertionError("Missing " + path) from None
        actual = len(obj) if path.startswith("#") else obj
        if encode(actual) != encode(value):
            raise AssertionError("Incorrect " + path)
    for row in report["comparisons"]:
        decision_history(report, row["pair"])
    for source in report["sources"].values():
        history(source, source["records"][0]["tender_id"])
    if number == 25:
        ids = {s["records"][0]["tender_id"] for s in report["sources"].values()}
        if len(ids) != 2:
            raise AssertionError("Lost distinct identity chains")
    return expected
