"""Check independent expected facts, deterministic replay and targeted controls."""
from copy import deepcopy
from hashlib import sha256
import json

from .checks import BOARD, DISTRICT, FACTS, mutate
from .fixtures import fixture
from .inspection import inspect


def _citation(page):
    return dict(kind="official", source="Sample district directory", page=page,
                observed_at="2026-05-01T09:00:00Z")


_EXPECTED = {
    1: {"notices.url": "https://valley.example/north/notices/",
        "notices.citation": _citation(2), "notices.label": "Notices",
        "notices.page": 1, "notices.ordinal": 2, "pages.0.evidence": _citation(1),
        "pages.0.url": "https://valley.example/north/", "pages.0.tenant": "north",
        "pages.0.sha256": "d859e59ad1ddcfb15501c212a474e91ad395f93afe4e9112d86eac8ca028bf12",
        "tender": None, "archive": None},
    2: {"tender.url": "https://valley.example/north/notices/works/",
        "tender.citation": _citation(2), "tender.label": "Tenders",
        "tender.page": 2, "tender.ordinal": 2, "notices.target_page": 2,
        "pages.1.url": "https://valley.example/north/notices/",
        "pages.1.anchors.0.label": "Recruitment", "pages.1.anchors.2.label": "Recruitment results",
        "pages.1.sha256": "96a01d71e9b51fbc27355989c2de72c38252a082a75b8023c00d06bd690ac586",
        "archive": None},
    3: {"archive.items.0.title": "पुस्तकालय की मरम्मत",
        "archive.items.0.end_date": "2026-03-22", "archive.items.0.expired": True,
        "archive.items.0.page": 3, "archive.items.0.table": 1, "archive.items.0.row": 2,
        "archive.items.0.fields.3.raw": "22/03/2026",
        "archive.items.1.title": "Public hall lighting",
        "archive.items.1.end_date": "2026-04-17", "archive.items.1.expired": True,
        "archive.items.1.page": 3, "archive.items.1.table": 1, "archive.items.1.row": 3,
        "archive.items.1.fields.1.raw": "Supply & fitting",
        "archive.url": "https://valley.example/north/past-notices/works/",
        "archive.citation": _citation(1), "archive.label": "Archive",
        "archive.page": 2, "archive.ordinal": 1, "archive.target_page": 3,
        "pages.2.sha256": "b432d4b62e91669f1eb9f17c519d2db052f7517abec6643ace305ad160607e12",
        "notices.label": "सूचनाएं", "notices.url": None,
        "tender.label": "निविदाएं", "tender.parent": 1, "tender.target_page": 2},
}
_OMIT = {1: "notices", 2: "tender", 3: "archive.items"}


def _json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


class Mismatch(AssertionError):
    """A named expected fact was missing or contradicted."""


def verify(n, report):
    if n <= 3:
        expected = dict(_EXPECTED[n], status="parsed", warnings=[], coverage=None,
                        fetch_allowed=False, publish_allowed=False)
    else:
        expected = dict(FACTS[n], status="parsed", coverage=None, fetch_allowed=False, publish_allowed=False)
        expected.update({BOARD + "channel": "district", BOARD + "source_key": DISTRICT})
        if n != 14:
            expected[BOARD + "warnings"] = []
    for path, value in expected.items():
        item = report
        try:
            for part in path.split("."):
                if part == "length" and isinstance(item, list):
                    item = len(item)
                else:
                    item = item[int(part)] if part.isdigit() else item[part]
        except (KeyError, IndexError, TypeError) as exc:
            raise Mismatch(path) from exc
        if _json(item) != _json(value):
            raise Mismatch(path)
    if n == 3 and len(report["archive"]["items"]) != 2:
        raise Mismatch("archive.items")
    return deepcopy(expected)


def prove(n):
    panel = fixture(n)
    encoded = _json(panel)
    decision = inspect(panel)
    expected = verify(n, decision)
    baseline = _json(decision)
    if _json(inspect(json.loads(encoded))) != baseline:
        raise AssertionError("Replay changed the decision")
    if n <= 3:
        damaged = deepcopy(decision)
        action = "Removed " + _OMIT[n]
        if n == 3:
            del damaged["archive"]["items"]
        else:
            del damaged[_OMIT[n]]
    else:
        damaged, action = mutate(n, panel, decision)
    try:
        verify(n, damaged)
    except Mismatch as failure:
        if str(failure) != next(iter(expected)):
            raise AssertionError("Unrelated control failure") from failure
        if _json(panel) != encoded or _json(decision) != baseline:
            raise AssertionError("Source or baseline changed")
        return dict(case=f"P026.{n:02}", pocket=f"C026.{n - int(n > 6):02}", kind="synthetic",
                    fixture=panel, input_sha256=sha256(encoded.encode()).hexdigest(),
                    decision=decision, expected=expected, mutation_detected=action,
                    rejected_field=str(failure), replay="pass", result="pass")
    raise AssertionError("Mutation escaped validation")
