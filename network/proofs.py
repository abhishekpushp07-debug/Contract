"""Independent expectations, replays and deliberately broken local decisions."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from unittest.mock import patch

from .fixtures import fixture
from .policy import parse
from .rules import quarantine
from .simulation import decide


_PORTAL = "https://bids.example/public/lot-12"
_FILE = "https://cdn.example/files/boq"
_DENIED = "unlisted.example"
_PUBLIC = "93.184.216.34"
_FILE_HASH = "00d6b1c8d681b0d4e7631c30d77de0fc20ac12bbfc1948027859d57a5b31a9ac"

# Case => reason, number of writes observed by the receiving side, additional facts.
_EXPECT = {
    1: ("scheme", 0, {"lookups": []}),
    2: ("userinfo", 0, {"lookups": []}),
    3: ("received", 1, {"wire.0.host": "bids.example", "connections.0.server_name": "bids.example"}),
    4: ("received", 1, {"effective_url": _PORTAL, "connections.0.port": 443}),
    5: ("path", 0, {"lookups": []}),
    6: ("url_length", 0, {"lookups": []}),
    7: ("destination_review", 0, {"denied_host": _DENIED, "lookups": []}),
    8: ("address", 0, {"connections": [], "lookups": ["bids.example"]}),
    9: ("egress", 0, {"connections": [], "lookups": ["bids.example"]}),
    10: ("destination_review", 1, {"lookups": ["bids.example"], "denied_host": _DENIED}),
    11: ("redirect_limit", 4, {"effective_url": "https://bids.example/public/3"}),
    12: ("downgrade", 1, {"lookups": ["bids.example"], "connections.0.port": 443}),
    13: ("tls", 0, {"connections.0.verified_tls": True, "lookups": ["bids.example"]}),
    14: ("connect_timeout", 0, {"elapsed_ms": 5001, "closed": 1}),
    15: ("read_timeout", 1, {"elapsed_ms": 2001, "closed": 1}),
    16: ("total_timeout", 1, {"elapsed_ms": 6400, "closed": 1}),
    17: ("received", 2, {"wire.0.authenticated": True, "wire.1.authenticated": False,
                         "wire.1.host": "cdn.example"}),
    18: ("received", 1, {"wire.0.agent": "Tender/1 (ops@bids.example)"}),
    19: ("received", 1, {"connections.0.ip": _PUBLIC, "lookups": ["bids.example"]}),
    20: ("received", 2, {"effective_url": _FILE + "?[redacted]", "wire.1.query": True}),
    21: ("dns", 0, {"lookups": ["bids.example"], "connections": []}),
    22: ("http_status", 1, {"requests.0.url": _PORTAL + "?[redacted]", "wire.0.query": True,
                            "requests.0.status": 403, "effective_url": _PORTAL + "?[redacted]"}),
    23: ("redirect_loop", 2, {"lookups": ["bids.example"]*2}),
    24: ("received", 2, {"sha256": _FILE_HASH, "effective_url": _FILE,
                         "wire.1.host": "cdn.example", "requests.1.grant": "documents"}),
    25: ("destination_review", 1, {"denied_host": _DENIED, "lookups": ["bids.example"]}),
    26: ("destination_review", 0, {"denied_host": "cdn.example", "revision": "r2",
                                   "policy_sha256": "a3a36514ff4c622fa6dfb514bcfc57381ff401db660422bd4b118ff874eeefb1",
                                   "prior.reason": "received", "prior.revision": "r1",
                                   "change.quarantine": ["boq"]}),
}

_REVERSE = {
    1: "Treated the non-web scheme as HTTPS",
    2: "Ignored the embedded username",
    5: "Granted the sibling directory",
    12: "Allowed the HTTPS downgrade",
    25: "Granted the unlisted redirect host",
}
_OMIT = {
    3: "wire.0.host", 4: "effective_url", 6: "reason", 7: "reason", 8: "reason",
    9: "connections", 10: "wire", 11: "reason", 13: "reason", 14: "closed",
    15: "complete", 16: "reason", 18: "wire.0.agent", 19: "connections.0.ip",
    21: "reason", 22: "requests.0.url", 23: "reason", 24: "sha256", 26: "revision",
}
_REPLACE = {17: "wire.1.authenticated", 20: "effective_url"}


def _freeze(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


def exercise(panel):
    trial = panel["trial"]
    if "proxy" in panel:
        with patch.dict(os.environ, HTTPS_PROXY=panel["proxy"]):
            return decide(trial)
    result = decide(trial)
    if "previous" in panel:
        result["prior"] = decide(dict(trial, policy=panel["previous"]))
        result["change"] = quarantine(panel["previous"], trial["policy"], panel["queued"])
    return result


def _parent(data, path):
    *steps, key = path.split(".")
    for step in steps:
        data = data[int(step)] if step.isdigit() else data[step]
    return data, key


def verify(n, decision):
    reason, writes, facts = _EXPECT[n]
    expected = dict(facts, reason=reason, complete=reason == "received",
                    received_bytes=3 if reason == "received" else 0)
    try:
        for path, value in expected.items():
            obj, key = _parent(decision, path)
            if _freeze(obj[key]) != _freeze(value):
                raise AssertionError(f"Unexpected network observation at {path}")
        if (len(decision["wire"]) != writes or len(decision["requests"]) != writes
                or "SYNTHETIC-" in _freeze(decision)):
            raise AssertionError("Unexpected dispatch or sensitive evidence")
    except (KeyError, IndexError, TypeError) as exc:
        raise AssertionError("Missing network observation") from exc
    return dict(expected, writes=writes)


def corrupt(n, panel, decision):
    if n in (1, 2, 12):
        # Emulate an erroneous parser on the very same simulated operator request.
        def broken(raw, limit, previous):
            if n == 1:
                raw = raw.replace("ftp:", "https:")
            if n == 2:
                raw = raw.replace("synthetic-reader@", "")
            return parse(raw, limit, None if n == 12 else previous)

        with patch("network.transfer.parse", broken):
            damaged = exercise(panel)
    elif n in (5, 25):
        trial = deepcopy(panel["trial"])
        if n == 5:
            trial["policy"]["grants"][0]["path"] = "/public-other/"
        else:
            trial["policy"]["grants"][1]["origin"] = "https://unlisted.example"
            trial["dns"][_DENIED] = trial["dns"]["cdn.example"]
        damaged = decide(trial)
    else:
        damaged = deepcopy(decision)
        path = _REPLACE.get(n) or _OMIT[n]
        obj, key = _parent(damaged, path)
        if n in _REPLACE:
            obj[key] = ""
            return damaged, f"Emptied {path}"
        del obj[key]
        return damaged, f"Omitted {path}"
    if not damaged["complete"]:
        raise AssertionError("The reversing control failed to change the governing decision")
    return damaged, _REVERSE[n]


def prove(n):
    panel = fixture(n)
    frozen = _freeze(panel)
    decision = exercise(panel)
    expected = verify(n, decision)
    if _freeze(panel) != frozen or _freeze(exercise(json.loads(frozen))) != _freeze(decision):
        raise AssertionError("Changed input or failed network replay")
    mutant, change = corrupt(n, json.loads(frozen), decision)
    try:
        verify(n, mutant)
    except AssertionError:
        return dict(kind="synthetic", case=f"P014.{n:02}", pocket=f"C014.{n - (n > 24):02}",
                    fixture=panel, input_sha256=sha256(frozen.encode()).hexdigest(),
                    expected=expected, decision=decision, replay="pass",
                    mutation_detected=change, result="pass")
    raise AssertionError("Undetected network mutation")
