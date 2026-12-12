"""Check each scope, its deliberate defect and a second independent fold."""
from copy import deepcopy
from hashlib import sha256

from identity.model import encode
from .fixtures import fixture
from .oracle import EXPECTED, verify
from .tree import inspect


# Each control must trip the named assertion, never merely raise any exception.
FAILURE = (
    None, "schedules", "serial", "group", "package", "roman", "lots", "parents",
    "parents", "title", "worksites", "estimates", "emd", "deadlines", "shared",
    "boq", "forms", "combined", "order", "first_revision", "statuses", "names",
    "estimate", "tenders", "selected", "Broken lot predecessor", "missing",
)


def _mutate(n, example, report):
    panel = example["panel"]
    base = panel["events"][0]
    lots = report["lots"]
    if n == 1:
        base["add"][0]["label"] = "Schedule A-B"
        base["add"].pop()
        return inspect(panel)
    if n == 2:
        lots[0]["id"] = str(int(lots[0]["id"]))
    elif n in (3, 4):
        wrong = inspect(panel, select=lots[1]["id"])
        lots[0]["id"] = wrong["lots"][0]["id"]
    elif n == 5:
        lots[0]["label"] = "Schedule 2"
    elif n in (6, 23):
        unrelated = inspect(example["sibling"])
        lots.extend(unrelated["lots"])
        report["documents"].extend(unrelated["documents"])
        for field in ("tenders", "lots", "items"):
            report["totals"][field] += unrelated["totals"][field]
    elif n == 7:
        lots.append(deepcopy(lots[-1]))
    elif n == 8:
        del lots[1]["sublots"][0]["parent"]
    elif n in (9, 10, 11, 12, 19, 21):
        target, other, field = {
            9: (1, 0, "title"), 10: (0, 1, "worksites"), 11: (0, 3, "estimate"),
            12: (0, 1, "emd"), 19: (6, 0, "history"), 21: (0, 1, "history"),
        }[n]
        sibling = inspect(panel, select=lots[other]["id"])
        lots[target][field] = sibling["lots"][0][field]
    elif n == 13:
        base["add"][1]["deadline"] = base["add"][0]["deadline"]
        return inspect(panel)
    elif n == 14:
        report["parent"]["documents"].remove("notice")
    elif n == 15:
        # Drop the target restriction and reproject the BOQ as shared.
        del report["documents"][0]["lot"]
        for sibling in lots[:2]:
            sibling["documents"].append("rates")
            sibling["available_documents"].append("rates")
    elif n == 16:
        first, second, third = base["documents"]
        first["citation"] += " and " + second["citation"]
        base["documents"] = [first, third]
        return inspect(panel)
    elif n == 17:
        report["combined"].clear()
    elif n == 18:
        lots.sort(key=lambda row: row["id"])
    elif n == 20:
        del lots[0]["status"]
    elif n == 22:
        del report["totals"]["estimate"]
    elif n == 24:
        del panel["select"]
        return inspect(panel)
    elif n == 25:
        del lots[2]["history"][-1]["predecessor"]
    elif n == 26:
        report["completeness"].update(missing=[], complete=True)
        lots.append(dict(lots[-1], id="M-3", title="Default package"))
    else:
        raise ValueError("Missing control")
    return report


def prove(n):
    example = fixture(n)
    good = inspect(deepcopy(example["panel"]))
    verify(n, good)
    mutant = _mutate(n, deepcopy(example), deepcopy(good))
    reason = FAILURE[n] if n == 25 else f"Mismatch in {FAILURE[n]}"
    try:
        verify(n, mutant)
    except (AssertionError, ValueError) as error:
        if str(error) != reason or type(error) is not (ValueError if n == 25 else AssertionError):
            raise
    else:
        raise AssertionError("Undetected mutation")
    replay = inspect(deepcopy(example["panel"]))
    verify(n, replay)
    if encode(replay) != encode(good):
        raise AssertionError("Replay changed")
    return dict(case=f"P033.{n:02}", pocket=f"C033.{n-int(n > 14):02}",
                input_sha256=sha256(encode(example).encode()).hexdigest(),
                fixture=example, expected=deepcopy(EXPECTED[n]), decision=good,
                mutation_detected=reason, result="pass", replay="pass")
