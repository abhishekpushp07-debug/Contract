"""B30 exit (offline): 13 direct chains with two-way comparisons, 36 audits, buyer gaps, trial versus approval, rollback."""
from . import contract, fieldaudit
from .records import Store

COMPARISONS = ("official_first", "vendor_first")


def family_chain(pid, chain):
    """B30-exit A priority passes only with direct invitation and amendment evidence and both comparisons done."""
    missing = []
    if not chain.get("invitation"):
        missing.append("direct-invitation")
    if not chain.get("events", {}).get("amendment"):
        missing.append("direct-amendment")
    missing += ["%s-comparison" % c.replace("_", "-") for c in COMPARISONS if chain.get("comparison", {}).get(c) != "done"]
    return {"priority": pid, "status": "pass" if not missing else "fail", "missing": missing}


def rollback_rehearsal(path, fx):
    """B30-exit Roll the candidate back to the preceding accepted edition and mark the source stale."""
    store = Store(path)
    for scan in fx["editions"]:
        store.commit_scan(scan)
    before = store.restore_prior(fx["rollback_source"])
    done = store.rollback(fx["rollback_source"], fx["rollback_at"], "candidate-withdrawn")
    served = store.edition(store.cursor(fx["rollback_source"])["edition_id"])
    return {"served": done["served"], "state": done["state"], "reproduced": served["notices"] == before["notices"],
            "stale": store.source_states()}


def run(fx, path):
    """B30-exit Keep the limited trial edition apart from full approval until every chain, audit and gap is closed."""
    families = {pid: family_chain(pid, fx["chains"].get(pid, {})) for pid in sorted(fieldaudit.PRIORITIES)}
    rotation = fieldaudit.freeze_rotation(fx["reference"], fx["primaries"], fx["draws"], fx["blockers"], fx["seed"])
    scheduled = [r["code"] for r in rotation["rotation"]]
    unaudited = sorted(c for c in scheduled if fx["audits"].get(c) not in ("audited", "audited-local"))
    open_gaps = sorted(g["buyer"] for g in fx["gaps"] if g["status"] != "reconciled")
    acceptance = fieldaudit.scoped_acceptance(fx["decisions"], fx["snapshot"])
    trial = contract.group_check(fx["trial"])
    named = (["family:%s:%s" % (pid, m) for pid, f in families.items() for m in f["missing"]]
             + ["jurisdiction-unaudited:" + c for c in unaudited] + ["buyer-gap-open:" + b for b in open_gaps]
             + ["acceptance:" + r for r in acceptance["reasons"]])
    return {"families": {pid: f["status"] for pid, f in families.items()},
            "jurisdictions": {"scheduled": len(scheduled), "audited": len(scheduled) - len(unaudited),
                              "unaudited": unaudited, "blocked_primary": rotation["blocked"]},
            "gaps": {"named": len(fx["gaps"]), "open": open_gaps},
            "trial_edition": {"id": trial["served"], "records": trial["records"], "withheld": trial["withheld"],
                              "label": "limited-trial", "counts_as_approval": False},
            "named_gaps": named, "full_approval": "eligible-offline" if not named else "withheld",
            "approval_recorded": False, "deployment": "none", "rollback": rollback_rehearsal(path, fx)}
