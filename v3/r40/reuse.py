"""R40 cross-checks through existing offline modules (auditflow, indexing, recovery); nothing here sends or fetches."""
from auditflow import replay
from auditflow.fixtures import DUE, REVISED, event, stream
from indexing import archive_revision, index_projection
from recovery import restore
from recovery.fixtures import panel as recovery_panel

from .core import digest


def auditflow_replay(duplicate=False):
    """R40-1 Existing lifecycle replay: a duplicated change event keeps one intent per (event, watch) and sends nothing."""
    s = stream(event(1), event(2, DUE, REVISED, previous="C1"))
    s["watches"] = [{"id": "Q-A", "notice": "M9", "lot": "A"}, {"id": "Q-B", "notice": "M9"}]
    if duplicate:
        s["events"].append(s["events"][1])
    r = replay(s)
    per_watch = {}
    for m in r["matches"]:
        per_watch[m["watch"]] = per_watch.get(m["watch"], 0) + 1
    return {"duplicates": r["duplicates"], "intents": len(r["matches"]),
            "distinct_intents": len({m["intent_id"] for m in r["matches"]}), "per_watch": per_watch,
            "external_sends": r["external_sends"]}


def archive_edition(revision):
    """R40.17 Archive revision of lot 02 from the checked-in public sample, reduced to the fields an edition compares."""
    r = archive_revision("bsbccl-nit04-2026", "02", revision)
    return {"tender": r["tender_id"], "lot": r["lot"], "revision": r["revision"], "deadline": r["deadline"],
            "revision_id": f"{r['tender_id']}/{r['lot']}@r{r['revision']}"}


def indexing_rebuild(order=(3, 2)):
    """R40.18 Existing versioned index: an older revision folded after a newer one is stale, not current."""
    out = index_projection({"revisions": [archive_revision("bsbccl-nit04-2026", "02", v) for v in order]})
    return {"writes": [[w["revision"], w["status"]] for w in out["writes"]],
            "documents": [[d["lot"], d["revision"], d["deadline"]] for d in out["documents"]]}


def recovery_drill():
    """R40-4 Existing recovery rehearsal: restored alert queue has no duplicate deliveries and no production sends."""
    d = restore(recovery_panel())
    return {"signed_off": d["drill_signed_off"], "duplicate_deliveries": d["dispatch"]["duplicate_deliveries"],
            "production_sends": d["production_sends"], "resume_keys": len(d["resume_keys"]),
            "versions": d["versions"], "digest": digest(d)}
