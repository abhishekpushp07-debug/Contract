"""Require the exact failure for each independent negative control."""
from copy import deepcopy
from hashlib import sha256

from identity.model import encode

from .fixtures import fixture, seal
from .oracle import EXPECTED, verify
from .projection import apply


def _alter(n, report):
    candidates = report["candidates"]
    row = candidates[-1]
    invite = report["invitations"][0]
    lots = {item["id"]: item for item in invite["tree"]["lots"]}
    lot = lots["2"]
    if n == 1:
        candidates.append(deepcopy(row))
        return "Incorrect candidates"
    if n == 2:
        row["native"] = "Corr-2"
        return "Incorrect native"
    if n in (3, 20):
        del row["document"]["receipt"]
        return "Incorrect cited"
    if n in (4, 21, 23):
        del row["review"]
        return "Incorrect conflict" if n == 21 else "Incorrect review"
    if n == 6:
        row["sequence"] = ""
        return "Incorrect sequence"
    if n == 8:
        del row["document"]
        return "Incorrect attachment, linked"
    if n == 9:
        del lot["deadline"]
        return "Incorrect deadline"
    if n in (11, 18):
        del row["changes"][0]["evidence"]
        return "Incorrect cited"
    if n == 12:
        del row["changes"][0]["evidence"]["citation"]
        return "Incorrect clause"
    if n == 13:
        row["changes"][0]["before"] = ""
        return "Incorrect old"
    if n == 14:
        del lot["extra"]["current_boq"]
        return "Incorrect current, url"
    if n == 15:
        del row["changes"]
        return "Incorrect fields"
    if n == 16:
        del lot["history"][-1]["predecessor"]
        return "Broken lot predecessor"
    if n == 17:
        del row["changes"][0]["event"]
        return "Incorrect amendment, linked"
    if n == 19:
        del invite["current_sources"]["2"]["deadline"]
        return "Incorrect current"
    if n == 22:
        lots["1"]["deadline"] = ""
        return "Incorrect siblings, intact"
    if n == 24:
        del row["summary"]
        return "Incorrect summary"
    if n == 25:
        del lot["emd"]
        return "Incorrect lots"
    raise ValueError("Unknown example")


def _defect(n, panel):
    entry = panel["rows"][-1]
    doc = entry["document"]
    text = doc["text"]
    if n == 7:
        text = text.replace("2026-06-10", doc["receipt"]["observed_at"][:10])
        entry["listing"]["effective_on"] = doc["receipt"]["observed_at"][:10]
        entry["listing"] = seal(**entry["listing"])
        wanted = "Incorrect issued"
    elif n == 10:
        text = text.replace("T16:00", "T" + entry["processed_at"][11:16])
        wanted = "Incorrect opening"
    else:
        entry["listing"]["receipt"]["observed_at"] = entry["processed_at"]
        entry["listing"] = seal(**entry["listing"])
        return "Incorrect minutes, delay_seconds, received"
    doc["text"] = text
    entry["document"] = seal(**doc)
    return wanted


def _control(n, source, decision):
    args = {}
    if n == 5:
        def unscoped(report, tender_id, lot):
            return [change for event in report["candidates"]
                    if event["scope"]["tender_id"] == tender_id for change in event["changes"]]
        args["lookup"] = unscoped
        action, wanted, altered = "ignored lot in sibling lookup", "Incorrect sibling", decision
    elif n in (7, 10, 26):
        panel = deepcopy(source)
        wanted = _defect(n, panel)
        altered = apply(panel)
        action = {7: "merged issue and receipt dates",
                  10: "used processing time for opening", 26: "used processing time for detection"}[n]
    else:
        altered = deepcopy(decision)
        wanted = _alter(n, altered)
        action = "altered decision"
    try:
        verify(n, altered, **args)
    except (AssertionError, ValueError) as error:
        if str(error) != wanted:
            raise
        return action + " (" + wanted + ")"
    raise AssertionError("Negative control escaped")


def prove(n):
    source = fixture(n)
    digest = sha256(encode(source).encode()).hexdigest()
    decision = apply(deepcopy(source))
    verify(n, decision)
    detected = _control(n, source, decision)
    replay = deepcopy(source)
    replay["rows"].reverse()
    second = apply(replay)
    verify(n, second)
    if encode(decision) != encode(second):
        raise AssertionError("Unstable replay")
    return dict(case=f"P035.{n:02}", pocket=f"C035.{n - int(n > 16):02}",
                fixture=source, input_sha256=digest, expected=EXPECTED[n], decision=decision,
                mutation_detected=detected, replay="pass", result="pass")
