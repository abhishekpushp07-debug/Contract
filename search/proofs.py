"""Independent search assertions and deliberate counterexamples."""
from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from policy.model import require
from .examples import fixture
from .metrics import benchmark
from .query import query


def replay(data):
    filters = data["filters"]
    page = query(filters)
    if "benchmark" in data:
        page["benchmark"] = benchmark(filters, data["benchmark"])
    if data.get("reload"):
        saved = encode(page["filters"])
        page["reloaded"] = query(dict(json.loads(saved), revisions=filters["revisions"]))
    if "before_next" in data:
        changed = dict(filters, revisions=filters["revisions"] + data["before_next"])
        page["second"] = query(changed, json.loads(encode(page["next"])))
        page["fresh"] = query(changed)
    return page


EXPECTED = {
    1: {"references": ["NIT/55-3"], "items.0.match": "exact"},
    2: {"references": ["Order/B"], "items.0.evidence.0.text": "Approach road repairs"},
    3: {"references": ["Order/B"], "items.0.evidence.0.terms": ["drainage"]},
    4: {"references": ["NIT-76"], "items.0.match": "exact"},
    5: {"references": ["ST/2", "ST/1"], "items.0.evidence.0.field": "worksite",
        "items.0.sites.0.name": "Gaya", "items.1.evidence.1.field": "issuer",
        "items.1.evidence.1.text": "Patna", "items.1.sites": []},
    6: {"references": ["Order/A"], "items.0.sites.0.state": "state:BR"},
    7: {"sorted_references": ["R/1", "R/2", "R/3"], "localities": ["East", "Lake", "North"]},
    8: {"references": ["CT/2"], "items.0.sites.0.precision": "city"},
    9: {"items.0.matching_lots": ["B"], "items.0.lot": "B", "matching_lots": 1,
        "facets.category": {"electrical": 1}},
    10: {"deadlines": ["2026-05-30T14:00", "2026-05-30T14:59"]},
    11: {"prices": [4900000], "facets.value": {"known": 1}, "omitted_unknown_lots": 1},
    12: {"prices": [4900000, None], "facets.value": {"known": 1, "unknown": 1},
         "omitted_unknown_lots": 0},
    13: {"facets.access": {"link_only": 1}, "items.0.files.0.role": "SBD",
         "items.0.files.0.downloadable": False, "download_allowed": False},
    14: {"references": ["Order/X"], "total": 1, "sites": ["state:BR/district:A", "state:BR/district:B"]},
    15: {"items.1.boost": None, "references": ["Order/C3", "Order/A"],
         "items.0.boost.reason": "recent_material_amendment", "items.0.boost.citation": "Change C3 page 2",
         "items.0.score": 10, "items.1.score": 7},
    16: {"items.0.lifecycle": "closed", "references": ["Order/A"], "mode": "archive", "live": False},
    17: {"reloaded.filters.include_unknown": False, "same_on_reload": True, "prices": [4900000, 5100000]},
    18: {"page_ids": [["A", "B"], ["C", "D"]], "second_tied": True, "stable": True},
    19: {"page_ids": [["A", "B"], ["C", "D"]], "fresh.items.0.tender_id": "New", "stable": True,
         "second.total": 4, "fresh.total": 5},
    20: {"items.0.evidence.0.text": "Provide 8 copper elbows for each outlet.",
         "items.0.evidence.0.document": "Bill-v1", "items.0.evidence.0.page": 5,
         "items.0.evidence.0.field": "passage"},
    21: {"benchmark.value": 2/6, "benchmark.numerator": 2, "benchmark.denominator": 6,
         "benchmark.metric": "zero_result_rate"},
    22: {"benchmark.value": 0.8, "benchmark.denominator": 5, "judgements": [True]*4 + [False],
         "benchmark.metric": "precision_at_five"},
    23: {"benchmark.value": 0.9, "benchmark.numerator": 9, "benchmark.denominator": 10,
         "benchmark.metric": "first_page_exact_recall", "benchmark.sample.9.found": False},
    24: {"items.0.match": "approximate", "items.0.exact": False, "references": ["NIT-117"]},
    25: {"profile": "r3", "filters.profile": "r3"},
    26: {"total": 2, "matching_lots": 3, "facets.category": {"civil": 1, "electrical": 2, "road": 1},
         "count_basis.total": "unique_tenders", "count_basis.facets": "matching_lots_per_label",
         "count_basis.overlapping": True},
}


def _fact(page, key):
    items = page["items"]
    if key in ("references", "sorted_references"):
        refs = [h["reference"] for h in items]
        return sorted(refs) if key == "sorted_references" else refs
    if key == "deadlines":
        return [h["deadline"] for h in items]
    if key == "prices":
        return [h["estimate_inr"] for h in items]
    if key == "sites":
        return [s["district"] for s in items[0]["sites"]]
    if key == "localities":
        return sorted(h["sites"][0]["name"] for h in items)
    if key == "same_on_reload":
        return page["reloaded"] == {k: v for k, v in page.items() if k != "reloaded"}
    if key == "page_ids":
        return [[h["tender_id"] for h in p["items"]] for p in (page, page["second"])]
    if key == "second_tied":
        return [x["issued"] for x in page["second"]["items"]] == ["2026-05-08T12:00"] * 2
    if key == "stable":
        return page["snapshot"] == page["second"]["snapshot"] and page["second"]["next"] is None
    if key == "judgements":
        return [r["relevant"] for r in page["benchmark"]["sample"]]
    for part in key.split("."):
        page = page[int(part)] if type(page) is list else page[part]
    return page


def verify(n, decision):
    for key, expected in EXPECTED[n].items():
        try:
            actual = _fact(decision, key)
        except (TypeError, KeyError, IndexError) as exc:
            raise ValueError("Incorrect " + key) from exc
        require(encode(actual) == encode(expected), "Incorrect " + key)


def _mutate(n, page, filters):
    items = page["items"]
    # Pull real distractors from the same corpus with the targeted restriction removed.
    if n in (1, 2, 3, 6, 7, 8, 10, 11):
        omit = {1: "q", 2: "q", 3: "q", 6: "state", 7: "district", 8: "city",
                10: "close_before", 11: "max_inr"}[n]
        other = query({k: v for k, v in filters.items() if k != omit})
        if n == 1:
            items.insert(0, other["items"][0])
        elif n == 2:
            page["items"] = other["items"][:1]
        elif n == 11:
            items.append(other["items"][1])
        else:
            page["items"] = other["items"]
        return {7: "sorted_references", 10: "deadlines", 11: "prices"}.get(n, "references")
    if n == 4:
        page.update(items=[], total=0)
        return "references"
    if n == 5:
        items.reverse()
        return "references"
    if n == 9:
        items[0]["matching_lots"] = ["A", "B"]
        return "items.0.matching_lots"
    if n == 12:
        items[1]["estimate_inr"] = 0
        return "prices"
    if n == 13:
        page["facets"]["access"] = {"downloadable": 1}
        return "facets.access"
    if n == 14:
        items.append(deepcopy(items[0]))
        page["total"] = 2
        return "references"
    if n == 15:
        items[1].update(boost=dict(reason="routine_fetch", points=3), score=10)
        return "items.1.boost"
    if n == 16:
        items[0]["lifecycle"] = "open"
        return "items.0.lifecycle"
    if n == 17:
        page["reloaded"] = query({k: v for k, v in filters.items() if k != "include_unknown"})
        return "reloaded.filters.include_unknown"
    if n == 18:
        page["second"]["items"].reverse()
        return "page_ids"
    if n == 19:
        page["second"]["items"][0] = items[-1]
        return "page_ids"
    if n == 20:
        items[0]["evidence"] = [dict(field="title", text=items[0]["title"])]
        return "items.0.evidence.0.text"
    if n in (21, 22, 23):
        score = page["benchmark"]
        if n == 21:
            score.update(value=0.0, numerator=0)
        elif n == 22:
            score["value"] = float(score["sample"][0]["relevant"])
        else:
            score.update(value=1.0, numerator=10)
        return "benchmark.value"
    if n == 24:
        items[0].update(match="exact", exact=True)
        return "items.0.match"
    if n == 25:
        page["profile"] = "latest"
        return "profile"
    if n == 26:
        page["total"] = sum(page["facets"]["category"].values())
        return "total"
    raise ValueError("Unknown mutation")


def prove(n):
    data = fixture(n)
    payload = encode(data).encode()
    decision = replay(data)
    verify(n, decision)
    wrong = deepcopy(decision)
    field = _mutate(n, wrong, data["filters"])
    try:
        verify(n, wrong)
    except ValueError as error:
        require(str(error) == "Incorrect " + field, "Unexpected negative control")
    else:
        raise AssertionError("Search defect was not detected")
    again = replay(json.loads(payload))
    verify(n, again)
    require(encode(again) == encode(decision), "Search replay drift")
    return dict(case=f"P075.{n:02}", pocket=f"C075.{n-(n>18):02}", fixture=data,
                input_sha256=sha256(payload).hexdigest(), decision=decision, expected=deepcopy(EXPECTED[n]),
                result="pass", replay="pass", mutation_detected="Incorrect " + field)
