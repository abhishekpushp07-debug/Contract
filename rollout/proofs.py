"""Check independently specified facts in the emitted CSV, then try to break them."""

import csv
from hashlib import sha256
from io import StringIO
import json

from .engine import UnlinkedRevision, rank
from .expected import expected
from .fixtures import fixture
from .report import render
from .sample import freeze


OMIT = {
    1: "new_count", 2: "overlap_ids", 3: "new_amendments", 7: "maintenance", 8: "maintenance",
    9: "holds", 11: "language_cost", 12: "demand", 13: "buyer_gaps", 14: "buyer_gaps",
    15: "sector_percent", 16: "score", 17: "uncertainty", 18: "holds", 19: "buyer_reach",
    20: "credited_amendments", 21: "dependency_groups", 22: "pilot", 23: "omitted_regions",
    24: "review_due", 25: "deferred",
}


def _rows(data):
    return list(csv.DictReader(StringIO(data.decode(), newline=""), strict=True))


def verify(number, data):
    facts = expected(number)
    observations = _rows(data)
    if len(facts) != len(observations):
        raise AssertionError("Unexpected row count")
    for row, required in zip(observations, facts):
        for key, value in required.items():
            actual = row.get(key)
            if value is None:
                same = actual == ""
            elif isinstance(value, str):
                same = actual == value
            else:
                same = bool(actual) and freeze(json.loads(actual)) == freeze(value)
            if not same:
                raise AssertionError(key)


def _reject(number, data, index, field, value, description):
    observations = _rows(data)
    columns = list(observations[0])
    observations[index][field] = value
    buffer = StringIO(newline="")
    writer = csv.DictWriter(buffer, columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(observations)
    try:
        verify(number, buffer.getvalue().encode())
    except AssertionError as error:
        if str(error) == field:
            return description
        raise
    raise AssertionError("CSV mutation escaped verification")


def _control(number, frozen, data):
    if number in (10, 26):
        detached = json.loads(frozen)
        del detached["revisions"][-1]["predecessor"]
        try:
            rank(detached)
        except UnlinkedRevision:
            return "Rejected a historical read after removing the last predecessor"
        raise AssertionError("Unlinked history accepted")
    if number == 4:
        notices = json.loads(frozen)["revisions"][0]["candidates"][0]["notices"]
        # Re-run the package lookup keyed only by parent. Each sibling
        # overwrites the previous one when the lot code is ignored.
        by_parent = {item["id"]: lot for item in notices for lot in item["lots"]}
        density = len(by_parent) / len(notices)
        return _reject(number, data, 0, "lots_per_invitation", density,
                       "Collapsed sibling packages by omitting the lot ID")
    if number in (5, 6):
        metric = "document_access" if number == 5 else "district_yield"
        numerator = _rows(data)[0][metric].split("/")[0]
        return _reject(number, data, 0, metric, f"{numerator}/{numerator}",
                       f"Used only successful observations as the denominator for {metric}")
    field = OMIT[number]
    return _reject(number, data, 0, field, "", f"Removed {field} from the first priority record")


def prove(number):
    panel = fixture(number)
    frozen = freeze(panel)
    decision = rank(panel)
    data = render(decision)
    verify(number, data)
    control = _control(number, frozen, data)
    report = dict(kind="synthetic", case=f"P008.{number:02}", pocket=f"C008.{max(1, number - 1):02}",
                  fixture=panel, input_sha256=sha256(frozen.encode()).hexdigest(), decision=decision,
                  expected=expected(number), csv_sha256=sha256(data).hexdigest(), mutation_detected=control)
    if number == 26:
        mirror = panel["revisions"][0]["candidates"][0]
        report["phase_check"] = _reject(number, data, 2, "new_count", len(mirror["notices"]),
                                         "Credited every mirrored row to the municipal source")
    replay_panel = json.loads(frozen)
    replay = rank(replay_panel)
    if (freeze(panel) != frozen or freeze(replay_panel) != frozen
            or freeze(decision) != freeze(replay) or data != render(replay)):
        raise AssertionError("Input or replay changed")
    return dict(report, replay="pass", result="pass")
