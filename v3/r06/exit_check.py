"""R06 exit: an independent second checkout reproduces the release; private-only parts are accounted separately."""
import json
from pathlib import Path

from v3.r06 import recovery_signoff as S
from v3.r06 import remote as M

SYNTHETIC = True
V3 = Path(__file__).resolve().parents[1]


def reproduce_release(record, remote, target):
    """Second checkout: exact remote commit by full ID, then a fresh fetch whose tree equals the approved tree."""
    read = M.read_back(M.ls_remote(remote, record["branch"]), record["branch"], record["commit"])
    if read["decision"] != "exact-match":
        return {"decision": "blocked", "reason": read["reason"]}
    fetched = M.fresh_fetch(remote, record["branch"], record["commit"], record["tree"], target)
    return {"decision": fetched["decision"], "commit": record["commit"], "tree": fetched.get("tree"),
            "problems": fetched["problems"]}


def account_private(components, evidence, restricted):
    """Each private-only component needs its own restricted receipt; the public clone never stands in for one."""
    out = {}
    for name, checkpoint in sorted(components.items()):
        mine = [e for e in evidence if e.get("component") == name]
        out[name] = S.verify_private_recovery(mine, restricted, checkpoint)["decision"]
    return out


def read_prerequisites(root=V3):
    status = {}
    for phase in ("R04", "R05"):
        found = "not-started"
        for path in sorted((Path(root) / phase.lower()).glob("pockets*.json")):
            data = json.loads(path.read_text())
            if data.get("exit", {}).get("id") == phase + "-exit":
                found = data["exit"].get("status", "not-started")
        status[phase + "-exit"] = found
    return status


def exit_status(public, private, prerequisites, release_rights, reviewer=None):
    """Field-pending unless every outside input is present; a failed public reproduction is a fail."""
    if public["decision"] != "reproduced":
        return {"status": "fail", "missing": [], "reason": public.get("reason") or public.get("problems")}
    missing = [f"{k}:{v}" for k, v in sorted(prerequisites.items()) if v != "offline-pass"]
    if not release_rights:
        missing.append("release-rights")
    missing += [f"private:{k}" for k, v in sorted(private.items()) if v != "private-recovery-verified"]
    if not reviewer:
        missing.append("independent-reviewer")
    return {"status": "field-pending" if missing else "offline-pass", "missing": missing}
