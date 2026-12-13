"""Independent projection checks, destructive controls on copies and JSON replay."""
from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from policy.model import require

from .fixtures import fixture
from .oracle import EXPECTED, mutate, verify
from .projection import audit, compare, project, refresh


def replay(data):
    """Evaluate a single saved example, including any additional time or order probes."""
    at = data["as_of"]
    if "audit" in data:
        return audit(project(events, at) for events in data["audit"])
    events = data["events"]
    if "permutations" in data:
        records = events["records"]
        return dict(views=[project(dict(events, records=[records[i] for i in order]), at)
                           for order in data["permutations"]])
    if "other" in data:
        prior, other = (project(data[key], at) for key in ("previous", "other"))
        index = {view["parent"]: view for view in (prior, other)}
        patch = refresh(index, events, at)
        updated = dict(index)
        updated[patch["replacement"]["parent"]] = patch["replacement"]
        return dict(recomputed=[updated[key]["scope"]["reference"] for key in patch["recomputed"]],
                    changes=patch["changes"], replacement=patch["replacement"],
                    preserved=[view["scope"]["reference"] for key, view in updated.items()
                               if view is index[key]])
    decision = project(events, at)
    if "previous" in data:
        old = project(data["previous"], at)
        return dict(V1=old, V2=decision, delta=compare(old, decision))
    if "next_as_of" in data:
        return dict(now=decision, then=project(events, data["next_as_of"]))
    if "requested_at" in data:
        return dict(snapshot=decision, latest=project(events, data["requested_at"]))
    return decision


def prove(n):
    data = fixture(n)
    payload = encode(data).encode()
    report = replay(data)
    verify(n, report)
    broken = deepcopy(report)
    reason = mutate(n, broken)
    try:
        verify(n, broken)
    except ValueError as exc:
        require(str(exc) == reason, "Wrong timeline control")
    else:
        raise AssertionError("Undetected projection change")
    rerun = replay(json.loads(payload))
    verify(n, rerun)
    require(encode(report) == encode(rerun), "Timeline replay drift")
    return dict(case=f"P069.{n:02}", pocket=f"C069.{n - (n > 3):02}",
                input_sha256=sha256(payload).hexdigest(), fixture=data, expected=deepcopy(EXPECTED[n]),
                decision=report, mutation_detected=reason, result="pass", replay="pass")
