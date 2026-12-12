"""Run a normal read, an independent assertion, one targeted defect and a fresh read."""
from base64 import b64decode, b64encode
from copy import deepcopy
from hashlib import sha256

from identity.model import encode

from .fixtures import fixture
from .oracle import EXPECTED, verify
from .projection import project


def _replace(observation, name, value):
    item, = [f for f in observation["fields"] if f["name"] == name]
    body = b64decode(observation["body_b64"]).replace(item["raw"].encode(), value.encode())
    observation["body_b64"] = b64encode(body).decode()
    item["raw"] = value


def _input_defect(n, panel):
    deliveries = panel["deliveries"]
    obs = deliveries[-1]["observation"]
    if n in (4, 7):
        obs["fields"] = [f for f in obs["fields"] if f["name"] != "extra_predecessor"]
        return "Missing extension predecessor" if n == 4 else "Missing retender predecessor"
    if n in (8, 24):
        field = "extra_signed_award" if n == 8 else "extra_assertion"
        literal, = [f["raw"] for f in obs["fields"] if f["name"] == field]
        body = b64decode(obs["body_b64"]).replace(literal.encode(), b"")
        obs["body_b64"] = b64encode(body).decode()
        return "Missing literal in response"
    if n == 10:
        panel["as_of"] = obs["processed_at"]
        return "Incorrect status, at"
    if n == 11:
        _replace(obs, "extra_effective_at", obs["processed_at"])
        return "Incorrect effective"
    if n == 19:
        _replace(obs, "extra_assertion", "Submission desk closed and technical bids opened")
        del deliveries[1]
        return "Incorrect milestones"
    raise ValueError("Unknown example")


def _output_defect(n, report):
    events = report["timeline"]
    last = events[-1]
    lot = report["rounds"][-1]["lots"]["N"]
    if n == 1:
        events.clear()
        return "Incorrect events, notice"
    if n == 2:
        events.pop(1)
        return "Incorrect milestones"
    if n == 3:
        del last["assertion"]
        return "Incorrect clarification"
    if n == 5:
        del lot["explanation"][0]["evidence"]
        return "Incorrect cited"
    if n == 6:
        del last["scope"]
        return "Incorrect scope"
    if n == 9:
        last["native_state"] = "under_review"
        return "Incorrect native"
    if n == 12:
        del last["observed_at"]
        return "Incorrect first_seen"
    if n == 13:
        events.pop()
        return "Incorrect ids, ties"
    if n == 14:
        del last["supersedes"]
        return "Incorrect supersedes"
    if n == 15:
        last["predecessor"] = ""
        return "Incorrect corrects"
    if n == 16:
        events.append(deepcopy(last))
        return "Incorrect amendments"
    if n == 17:
        events[1]["deadline"] = ""
        return "Incorrect revisions"
    if n == 18:
        del lot["reopened"]
        return "Incorrect reopened"
    if n == 20:
        lot["award"] = dict(amount="INR 0")
        return "Incorrect award"
    if n == 21:
        lot["status"] = "open"
        return "Incorrect status"
    if n == 22:
        del lot["origin"]
        return "Incorrect origin"
    if n == 23:
        lot["explanation"].pop()
        return "Incorrect support"
    if n == 25:
        del lot["deadline_chain"]
        return "Incorrect chain"
    if n == 26:
        del lot["discrepancies"][0]["other"]["source_id"]
        return "Incorrect conflict"
    raise ValueError("Unknown example")


def _control(n, source, decision):
    if n in (4, 7, 8, 10, 11, 19, 24):
        changed = deepcopy(source)
        expected = _input_defect(n, changed)
        try:
            verify(n, project(changed))
        except (ValueError, AssertionError) as error:
            if str(error) == expected:
                change = {
                    4: "removed deadline predecessor",
                    7: "removed previous round",
                    8: "detached signed order from the cited response",
                    10: "evaluated expiry at processing time",
                    11: "replaced effective time with processing time",
                    19: "combined closing and opening",
                    24: "detached current statement from the cited response",
                }
                return change[n] + " (" + expected + ")"
            raise
    else:
        changed = deepcopy(decision)
        expected = _output_defect(n, changed)
        try:
            verify(n, changed)
        except AssertionError as error:
            if str(error) == expected:
                return "altered projection: " + expected
            raise
    raise AssertionError("Defect was not detected")


def prove(n):
    source = fixture(n)
    digest = sha256(encode(source).encode()).hexdigest()
    decision = project(deepcopy(source))
    verify(n, decision)
    mutation = _control(n, source, decision)
    replay = deepcopy(source)
    if n in (13, 25):
        replay["deliveries"].reverse()
    second = project(replay)
    verify(n, second)
    if encode(decision) != encode(second):
        raise AssertionError("Unstable replay")
    return dict(case=f"P034.{n:02}", pocket=f"C034.{n - int(n > 11):02}",
                fixture=source, input_sha256=digest, expected=EXPECTED[n], decision=decision,
                mutation_detected=mutation, replay="pass", result="pass")
