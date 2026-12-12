"""Exercise an hourly plan without deriving any publication clock from it."""
from copy import deepcopy
from hashlib import sha256
import json

from . import simulate
from .fixtures import at
from .trace import encode


def scenario():
    return dict(source=dict(buyer="jetty", source_id="gazette", tenant="coast"), op="calendar",
                inputs=dict(host="quay.example", hourly_cap=4, start=at("10:00"), end=at("11:00"),
                            interval_minutes=15, observations=[
                                dict(id="one", published=at("10:00"), visible_at=[at("10:12")]),
                                dict(id="two", published=at("10:12"), visible_at=[at("10:18")]),
                                dict(id="three", published=at("10:15"), visible_at=[at("10:23")]),
                                dict(id="four", published=at("10:22"), visible_at=[at("10:27")]),
                                dict(id="undetermined", published="2026-06-01", visible_at=[])]))


def _check(hm, arrivals):
    time = f"2026-06-01T{hm}:00Z"
    return dict(due_at=time, start=time, queue_minutes=0, arrivals=arrivals)


def _reading(release, seen, minutes):
    return dict(precision="minute", published=f"2026-06-01T{release}:00Z",
                first_visible=f"2026-06-01T{seen}:00Z", publication_lag_minutes=minutes)


EXPECTED = dict(interval_minutes=15, host="quay.example", hourly_cap=4, peak_hourly=4,
                checks=[_check("10:00", []), _check("10:15", ["one"]),
                        _check("10:30", ["four", "three", "two"]), _check("10:45", [])],
                observations=dict(one=_reading("10:00", "10:12", 12), two=_reading("10:12", "10:18", 6),
                                  three=_reading("10:15", "10:23", 8), four=_reading("10:22", "10:27", 5),
                                  undetermined=dict(precision="day", published="2026-06-01",
                                                    first_visible=None, publication_lag_minutes=None)))


def check_phase():
    panel = scenario()
    raw = encode(panel)
    decision = simulate(panel)
    if encode(decision["result"]) != encode(EXPECTED) or encode(panel) != raw:
        raise AssertionError("Unexpected hourly simulation")
    if encode(simulate(json.loads(raw))) != encode(decision):
        raise AssertionError("Hourly simulation changed on replay")
    altered = deepcopy(panel)
    daily = altered["inputs"]["observations"][-1]
    daily["visible_at"] = [daily["published"] + "T00:00:00Z"]
    mutant = simulate(altered)["result"]
    if encode(mutant) == encode(EXPECTED):
        raise AssertionError("Undetected day-to-minute substitution")
    return dict(fixture=panel, input_sha256=sha256(raw).hexdigest(), expected=deepcopy(EXPECTED),
                decision=decision, replay="pass", result="pass",
                mutation_detected="Assigned midnight visibility to a date-only release")
