"""Run each original probe, its deliberate failure, and a fresh serialized replay."""
from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from policy.model import require
from .checks import evaluate
from .fixtures import fixture
from .oracle import EXPECTED, mutate, verify


def prove(n):
    data = fixture(n)
    raw = encode(data).encode()
    report = evaluate(data)
    verify(n, report)
    invalid = deepcopy(report)
    reason = mutate(n, invalid)
    try:
        verify(n, invalid)
    except ValueError as exc:
        require(str(exc) == reason, "Unexpected rejection")
    else:
        raise AssertionError("Negative control accepted")
    require(encode(data).encode() == raw, "Mutated input")
    repeated = evaluate(json.loads(raw))
    verify(n, repeated)
    require(encode(repeated) == encode(report), "Replay drift")
    return dict(case=f"P070.{n:02}", pocket=f"C070.{n - (n > 14):02}",
                fixture=data, input_sha256=sha256(raw).hexdigest(), expected=deepcopy(EXPECTED[n]),
                decision=report, mutation_detected=reason, replay="pass", result="pass")
