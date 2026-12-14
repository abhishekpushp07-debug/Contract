"""R05 group 5 controls: measure recovery time, data loss and equivalence."""
import re
from datetime import datetime, timezone

from v3.r05.common import Rejected, digest

MARKS = ("install_start", "install_end", "service_start", "first_lookup_ok")


# R05.21 -------------------------------------------------------------------
def recovery_times(marks):
    """R05.21 Split monotonic marks into dependency and working-service elapsed times."""
    missing = [m for m in MARKS if m not in marks]
    if missing:
        raise Rejected("missing_mark", missing)
    values = [marks[m] for m in MARKS]
    if any(b < a for a, b in zip(values, values[1:])):
        raise Rejected("non_monotonic")
    return {"dependency_s": round(marks["install_end"] - marks["install_start"], 3),
            "service_s": round(marks["first_lookup_ok"] - marks["install_end"], 3),
            "startup_to_lookup_s": round(marks["first_lookup_ok"] - marks["service_start"], 3),
            "total_s": round(marks["first_lookup_ok"] - marks["install_start"], 3)}


# R05.22 -------------------------------------------------------------------
def utc(value):
    moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        raise Rejected("naive_timestamp", value)
    return moment.astimezone(timezone.utc)


def observation_gaps(observations, cutoffs):
    """R05.22 Latest recovered observation per source in UTC against its recorded cutoff."""
    latest = {}
    for obs in observations:
        when = utc(obs["observed"])
        if obs["source"] not in latest or when > latest[obs["source"]]:
            latest[obs["source"]] = when
    out = {}
    for source in sorted(cutoffs):
        cutoff = utc(cutoffs[source])
        if source not in latest:
            out[source] = {"latest": None, "gap_s": None, "lost": True}
            continue
        gap = (cutoff - latest[source]).total_seconds()
        out[source] = {"latest": latest[source].strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
                       "gap_s": gap, "lost": gap > 0}
    return out


# R05.23 -------------------------------------------------------------------
def api_triples(body):
    """R05.23 Ordered (id, deadline, status) triples from a list or detail API body."""
    items = body.get("items") if isinstance(body, dict) and "items" in body else [body]
    triples = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        lots = item.get("lots")
        if isinstance(lots, list) and lots:
            for lot in lots:
                triples.append([str(item.get("id")) + "/" + str(lot.get("id")),
                                lot.get("deadline"), lot.get("status", "")])
        else:
            triples.append([str(item.get("id")), item.get("deadline"), item.get("status", "")])
    return triples


def compare_runs(first, second):
    """R05.23 Compare per-request ordered triples between two restored instances."""
    mismatches = []
    for request in sorted(set(first) | set(second)):
        a, b = first.get(request), second.get(request)
        if a is None or b is None:
            mismatches.append({"request": request, "reason": "request_missing"})
            continue
        if len(a) != len(b):
            mismatches.append({"request": request, "reason": "length_differs"})
            continue
        for x, y in zip(a, b):
            if list(x) != list(y):
                mismatches.append({"request": request, "id": x[0], "first": list(x), "second": list(y),
                                   "reason": "triple_differs"})
    return {"ok": not mismatches, "requests": len(set(first) | set(second)), "mismatches": mismatches}


# R05.24 -------------------------------------------------------------------
SENSITIVE_FLAG = re.compile(r"^--?(token|password|passwd|secret|key|auth|cookie)(=.*)?$", re.I)
SENSITIVE_ASSIGN = re.compile(r"^([A-Za-z_]*(TOKEN|PASSWORD|SECRET|KEY|AUTH)[A-Za-z_]*)=.*$", re.I)


def redact(argv):
    """R05.24 Replace sensitive argument values with a fixed marker."""
    out, hide_next = [], False
    for arg in argv:
        if hide_next:
            out.append("[redacted]")
            hide_next = False
            continue
        m = SENSITIVE_FLAG.match(arg)
        if m:
            if m.group(2):
                out.append(arg.split("=", 1)[0] + "=[redacted]")
            else:
                out.append(arg)
                hide_next = True
            continue
        a = SENSITIVE_ASSIGN.match(arg)
        out.append(a.group(1) + "=[redacted]" if a else arg)
    return out


class ManualLog:
    """R05.24 Append-only log of manual recovery interventions."""

    def __init__(self):
        self.entries = []

    def record(self, step_id, component, trigger, outcome, argv):
        entry = {"step": step_id, "component": component, "trigger": trigger,
                 "outcome": outcome, "argv": redact(list(argv))}
        if any(e["step"] == step_id for e in self.entries):
            raise Rejected("duplicate_step", step_id)
        self.entries.append(entry)
        return entry

    def validate(self):
        problems = []
        for e in self.entries:
            if not (e["component"] or "").strip():
                problems.append({"step": e["step"], "reason": "missing_component"})
            if not (e["trigger"] or "").strip():
                problems.append({"step": e["step"], "reason": "missing_reason"})
        return {"ok": not problems, "problems": problems, "entries": len(self.entries),
                "digest": digest(self.entries)}


# R05.25 -------------------------------------------------------------------
def execute_runbook(runbook, operator, commands, inputs):
    """R05.25 Run written steps with documented commands only; aliases are never resolved."""
    state = {"records": [], "log": []}
    implicit = []
    for number, step in enumerate(runbook["steps"], 1):
        name = step["run"]
        if name not in commands:
            if name in operator.get("aliases", {}):
                implicit.append(name)
            raise Rejected("undocumented_command", {"step": number, "command": name,
                                                    "implicit_alias": name in operator.get("aliases", {})})
        commands[name](state, inputs, **step.get("with", {}))
        state["log"].append(name)
    canonical = sorted(digest(r) for r in state["records"])
    return {"records": len(state["records"]), "records_digest": digest(canonical),
            "steps": state["log"], "implicit_aliases": implicit}


# R05-5 --------------------------------------------------------------------
def integrity_after_boot(boot_ok, gaps, expected_history, recovered_history):
    """R05-5 A booted service still fails integrity when any history is missing."""
    lost_sources = sorted(s for s, g in gaps.items() if g["lost"])
    missing = sorted(set(expected_history) - set(recovered_history))
    ok = bool(boot_ok) and not lost_sources and not missing
    return {"ok": ok, "boot_ok": bool(boot_ok), "lost_sources": lost_sources,
            "missing_history": missing}
