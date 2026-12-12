"""One host, with independent tenant circuits keyed by onboarding identity."""
from datetime import timedelta
from hashlib import sha256

from budget.model import code, fields, number
from cadence.core import source_key
from policy.model import require, rows
from sources.graph import _host
from validators.metadata import MIMES, stamp, utc


DEFAULTS = dict(attempts=3, elapsed_seconds=3600, minimum_seconds=30, base_seconds=5,
                jitter_seconds=15, threshold=3, open_seconds=60, per_minute=30)


def initial(panel):
    fields(panel, "host jobs steps seed", "policy maintenance previous_starts")
    host = panel["host"]
    require(isinstance(host, str) and _host(f"https://{host}/") == host, "Use a lowercase host")
    policy = panel.get("policy", {})
    fields(policy, "", " ".join(DEFAULTS))
    limits = {**DEFAULTS, **policy}
    for key, value in limits.items():
        number(value, 2**31 - 1, minimum=0 if key == "jitter_seconds" else 1)
    jobs = {}
    require(isinstance(panel["jobs"], dict) and panel["jobs"], "Expected jobs")
    for key, spec in panel["jobs"].items():
        fields(spec, "source file mime", "last_good stable_entry entry_permitted owner")
        require(isinstance(spec["mime"], str) and spec["mime"] in MIMES, "Unsupported MIME")
        if "last_good" in spec:
            code(spec["last_good"])
        if "stable_entry" in spec or "entry_permitted" in spec:
            entry = spec.get("stable_entry")
            require(_host(entry) == host and "%" not in entry and "//" not in entry[8:]
                    and type(spec.get("entry_permitted")) is bool, "Invalid stable entry")
        jobs[code(key)] = dict(source_key=source_key(spec["source"]), file=code(spec["file"]),
                               owner=code(spec.get("owner", "scheduler")), mime=spec["mime"],
                               entry_permitted=spec.get("entry_permitted", False),
                               stable_entry=spec.get("stable_entry"), current=spec.get("last_good"),
                               state="ready", history=[], due=None, deadline=None)
    windows = rows(panel.get("maintenance", []), "maintenance")
    for window in windows:
        fields(window, "start end evidence")
        code(window["evidence"])
        require(utc(window["start"]) < utc(window["end"]), "Invalid maintenance interval")
    prior = rows(panel.get("previous_starts", []), "previous_starts")
    for i, value in enumerate(prior):
        utc(value)
        if i:
            require(prior[i-1] <= value, "Unordered starts")
        if i >= limits["per_minute"]:
            require(utc(value) - utc(prior[i-limits["per_minute"]]) >= timedelta(minutes=1),
                    "Prior usage exceeds the rate limit")
    require(rows(panel["steps"], "steps"), "Missing steps")
    return dict(host=host, seed=code(panel["seed"]), jobs=jobs, limits=limits, maintenance=windows,
                starts=list(prior), clock=prior[-1] if prior else None, circuits={}, approvals=[])


def backoff(state, key, number, now, result):
    limits = state["limits"]
    token = f'{state["seed"]}/{key}/{number}'.encode()
    jitter = int.from_bytes(sha256(token).digest()) % (limits["jitter_seconds"] + 1)
    base = min(2**31, limits["base_seconds"] * 2**min(number - 1, 31))
    floor = max(now + timedelta(seconds=max(limits["minimum_seconds"], base)),
                utc(result["server_until"]) if "server_until" in result else now,
                *(utc(w["end"]) for w in result.get("maintenance", [])))
    return stamp(floor + timedelta(seconds=jitter)), jitter


def scopes(job):
    return ("host", job["source_key"])


def eligibility(state, job, now):
    """Evaluate all constraints before granting a probe or consuming capacity."""
    if job["state"] not in ("ready", "waiting", "resubmitted"):
        return job["state"]
    if job["deadline"] and now >= utc(job["deadline"]):
        return "elapsed"
    if job["due"] and now < utc(job["due"]):
        return "cooling"
    if any(utc(w["start"]) <= now < utc(w["end"]) for w in state["maintenance"]):
        return "maintenance"
    for scope in scopes(job):
        circuit = state["circuits"].get(scope, {})
        if circuit.get("probe"):
            return "probe_running"
        if circuit.get("until") and now < utc(circuit["until"]):
            return "circuit" if circuit["open"] else "cooling"
    cap = state["limits"]["per_minute"]
    if len(state["starts"]) >= cap and now - utc(state["starts"][-cap]) < timedelta(minutes=1):
        return "rate"
    return None


def update_circuits(state, job, run, now, result):
    """An old in-flight success cannot close a circuit opened by a later failure."""
    circuits = state["circuits"]
    limits = state["limits"]
    failed = "host" if result.get("scope") == "host" else job["source_key"]
    changes = {}
    for scope in scopes(job):
        circuit = circuits.setdefault(scope, dict(failures=0, open=False, until=None, probe=None))
        probe = scope in run["probes"]
        if probe:
            circuit["probe"] = None
            # Another in-flight failure may have extended this pause after probe admission.
            if result["outcome"] == "valid" and run["observed_failures"][scope] != circuit["failures"]:
                continue
        if result["outcome"] == "valid" and (probe or not circuit["open"]):
            if probe:
                changes[scope] = "closed"
                circuit.update(open=False, until=None)
            circuit["failures"] = 0
        elif probe or (result["transient"] and scope == failed):
            circuit["failures"] += 1
            until = circuit["until"] or stamp(now)
            if result.get("status") in (429, 503) or "server_until" in result:
                until = max(until, stamp(now + timedelta(seconds=limits["minimum_seconds"])),
                            result.get("server_until", ""), *(w["end"] for w in result.get("maintenance", [])))
            if probe or circuit["failures"] >= limits["threshold"]:
                circuit["open"] = True
                until = max(until, stamp(now + timedelta(seconds=limits["open_seconds"])))
                changes[scope] = "opened"
            circuit["until"] = until
    return changes
