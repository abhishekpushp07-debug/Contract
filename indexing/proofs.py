"""Check independent search facts and detect one deliberate defect per example."""
from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from policy.model import require
from .examples import fixture
from .projection import index_projection as replay


EXPECTED = {
    1: {"documents.0.estimate_inr": None, "documents.0.deadline": "2026-06-15T15:00",
        "documents.0.precision": "minute"},
    2: {"hits": [["A"], []], "documents.0.reference": "NIT/04-A"},
    3: {"results.0.0.pointers": [dict(document="SBD-v1", page=7)],
        "documents.0.passages.0.text": "Install roof drainage at all entrances"},
    4: {"documents.0.title": "civil-works", "documents.0.normalized_title": "civil works",
        "hits": [["A"], ["A"]]},
    5: {"documents.0.tokens": ["पुल", "निर्माण"], "hits": [["A"], ["A"]]},
    6: {"documents.0.tokens": ["boq", "and", "emd"], "documents.0.title": "BOQ and EMD",
        "hits": [["A"], ["A"]]},
    7: {"documents.0.locations": [dict(role="worksite", lot="A", key="state:BR/district:D12",
                                       citation="Site plan p2")], "hits": [["A"]]},
    8: {"documents.1.categories.0.category": "works", "documents.1.lot": "B",
        "documents.0.categories.0.category": "goods", "hits": [["B"]]},
    9: {"documents.0.publication": dict(local="2026-05-29T10:07", basis="Asia/Kolkata",
                                       utc="2026-05-29T04:37:00Z")},
    10: {"documents.0.deadline": "2026-06-15", "documents.0.precision": "day",
         "documents.0.deadline_utc": None},
    11: {"documents.0.files.0.downloadable": False, "documents.0.files.0.role": "SBD",
         "documents.0.files.0.access": "link_only", "documents.0.files.1.role": "BOQ",
         "documents.0.files.1.downloadable": True, "download_allowed": False},
    12: {"hits": [["B"]], "tombstones.0.lot": "A", "tombstones.0.lifecycle": "cancelled",
         "documents.0.lot": "B", "documents.0.lifecycle": "open"},
    13: {"fingerprints_equal": True, "writes.1.status": "retry", "counts.outbox": 1},
    14: {"counts.database": 0, "counts.outbox": 0, "counts.index": 0, "documents": [],
         "writes.0.status": "rolled_back"},
    15: {"documents.0.revision": 10, "documents.0.deadline": "2026-06-22T15:00",
         "writes.1.status": "stale", "writes.1.retained": 10},
    16: {"hits": [[]], "documents": [], "tombstones.0.tender_id": "T7",
         "tombstones.0.revision": 2, "tombstones.0.lifecycle": "cancelled"},
    17: {"document_count": 1, "writes.0.reason": "temporary_write_failure",
         "retried.0.attempts": 2, "retried.0.revision": 4, "retried.0.status": "indexed",
         "same_event": True, "counts.pending": 0, "counts.index": 1},
    18: {"lags": {"src-dac5aa1dc06f0138d57cc3db40d5902d51873801a689f5d772395a764ed3a96a": 720,
                  "src-4aad112e79febca1e22cd5b01773e5325aaeb6925d1477080ca52c9e46dea2d4": 60}},
    19: {"repair.touched": [2], "repair.inserted": 1, "repair.removed": 1, "shards": [0, 1, 2, 3],
         "counts.index": 4},
    20: {"alias": "initial", "replacement.serving": "initial", "replacement.switched": False,
         "replacement.missing_or_changed": 1, "document_count": 2},
    21: {"comparison.gap": 1, "comparison.database": 1200, "comparison.index": 1199,
         "comparison.missing": ["lot-1200"], "comparison.orphans": []},
    22: {"audit": ["stale_pointer", "verified"], "documents.0.passages.0.document": "SBD-v2"},
    23: {"audit": ["orphan"], "document_count": 1},
    24: {"document_count": 1, "counts.outbox": 1, "counts.index": 1,
         "statuses": ["indexed", "retry", "retry", "retry"]},
    25: {"storage.growth_gb": 0.6, "storage.growth_bytes": 600000000,
         "storage.bytes_per_added_record": 6000.0},
    26: {"repair.source": "local_database", "repair.touched": [2],
         "prior_versions": [11], "repaired_versions": [12],
         "documents.1.revision": 12, "documents.1.deadline": "2026-06-30T15:00",
         "counts.withheld": 0}
}


def _fact(result, path):
    if path == "hits":
        return [[hit["lot"] for hit in group] for group in result["results"]]
    if path == "fingerprints_equal":
        first, second = result["writes"]
        return (len(first["fingerprint"]) == 64 and
                first["fingerprint"] == second["fingerprint"] == result["documents"][0]["fingerprint"])
    if path == "document_count":
        return len(result["documents"])
    if path == "same_event":
        return result["writes"][0]["event"] == result["retried"][0]["event"]
    if path == "lags":
        return {item["source_key"]: item["seconds"] for item in result["lag"]}
    if path == "shards":
        return sorted(item["shard"] for item in result["documents"])
    if path == "statuses":
        return [w["status"] for w in result["writes"]]
    if path in ("prior_versions", "repaired_versions"):
        return list(result["repair"]["before" if path == "prior_versions" else "after"].values())
    for key in path.split("."):
        result = result[int(key)] if type(result) is list else result[key]
    return result


def verify(n, decision):
    for field, expected in EXPECTED[n].items():
        try:
            actual = _fact(decision, field)
        except (IndexError, TypeError, KeyError) as exc:
            raise ValueError("Incorrect " + field) from exc
        require(encode(actual) == encode(expected), "Incorrect " + field)


def _mutate(n, decision):
    if n in (17, 24):
        decision["documents"] *= 2 if n == 17 else 4
        return "document_count"
    if n == 3:
        decision["documents"][0]["passages"] = []
        decision["results"] = [[]]
        return "results.0.0.pointers"
    if n == 2:
        decision["documents"][0]["reference"] = ["NIT/04", "A"]
        decision["results"][0] = []
        return "hits"
    if n == 18:
        decision["lag"] = [dict(source_key="all", seconds=390)]
        return "lags"
    if n == 12:
        decision["documents"] = []
        decision["results"] = [[]]
        return "hits"
    if n == 14:
        decision["counts"]["database"] = 1
        decision["documents"] = [dict(tender_id="T7", lot="A", revision=1)]
        return "counts.database"
    if n == 23:
        decision["audit"] = ["verified"]
        decision["documents"].append(dict(lot="A", lifecycle="open", revision=1))
        return "audit"
    if n == 16:
        decision["results"] = [[dict(tender_id="T7", lot="A", lifecycle="open")]]
        return "hits"
    path, wrong = {
        1: ("documents.0.estimate_inr", 0),
        4: ("documents.0.title", "civil works"),
        5: ("documents.0.tokens", []),
        6: ("documents.0.tokens", ["bo", "and", "em"]),
        7: ("documents.0.locations", []),
        8: ("documents.1.categories.0.category", "goods"),
        9: ("documents.0.publication", dict(local="2026-06-01T00:00", basis="Asia/Kolkata",
                                           utc="2026-05-31T18:30:00Z")),
        10: ("documents.0.deadline", "2026-06-15T00:00"),
        11: ("documents.0.files.0.downloadable", True),
        13: ("writes.1.fingerprint", "0"*64),
        15: ("documents.0.revision", 9),
        19: ("repair.touched", [0, 1, 2, 3]),
        20: ("alias", "blue"),
        21: ("comparison.gap", 0),
        22: ("audit", ["verified", "verified"]),
        25: ("storage.growth_gb", 2.6),
        26: ("repair.source", "full_source_refetch"),
    }[n]
    parts = path.split(".")
    parent = decision if len(parts) == 1 else _fact(decision, ".".join(parts[:-1]))
    parent[parts[-1]] = wrong
    return "fingerprints_equal" if n == 13 else path


def prove(n):
    inputs = fixture(n)
    payload = encode(inputs).encode()
    result = replay(inputs)
    verify(n, result)
    bad = deepcopy(result)
    field = _mutate(n, bad)
    try:
        verify(n, bad)
    except ValueError as error:
        require(str(error) == "Incorrect " + field, "Unexpected control failure")
    else:
        raise AssertionError("Undetected index defect")
    again = replay(json.loads(payload))
    verify(n, again)
    require(encode(again) == encode(result), "Index replay drift")
    return dict(case=f"P074.{n:02}", pocket=f"C074.{n-(n>15):02}", fixture=inputs,
                input_sha256=sha256(payload).hexdigest(), decision=result, expected=deepcopy(EXPECTED[n]),
                result="pass", replay="pass", mutation_detected="Incorrect " + field)
