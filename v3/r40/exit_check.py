"""R40-exit offline stand-in: operating-day gate, replays, unknowns, rollback and open families on synthetic records."""
from datetime import date, timedelta
from pathlib import Path

from . import board as B
from . import drill as D
from . import evidence as E
from . import fixtures as F
from .core import Rejected, Stopped, digest
from .reuse import archive_edition
from .updates import InProductWriter, UpdateStore, deadline_pairs, reassess

AUDIT_START = "2026-11-23"  # synthetic calendar; no 14-day audit is recorded in this repository
T = F.TENDER


def _days():
    first = date.fromisoformat(AUDIT_START) + timedelta(days=E.AUDIT_DAYS)
    return [(first + timedelta(days=i)).isoformat() for i in range(E.OPERATING_DAYS)]


def _snapshots():
    def snap(verified, revision):
        e = archive_edition(revision)
        return {"verified": verified, "revisions": {f"{T}/02": [e["revision_id"], e["deadline"]]}}
    return {"E-verified": snap(True, 2), "E-newer": snap(False, 3)}


def _events():
    return [{"id": "e1", "tender": T, "kind": "notice", "sequence": 1, "lots": ["01", "02"], "deadline": F.DUE},
            {"id": "e2", "tender": T, "kind": "amendment", "sequence": 2, "lots": ["02"], "deadline": F.FIRST_EXTENSION},
            {"id": "e3", "tender": "SYN-CANAL-2026", "kind": "notice", "sequence": 1, "lots": ["A", "B"],
             "deadline": "2026-12-20T15:00"},
            {"id": "e4", "tender": "SYN-CANAL-2026", "kind": "cancellation", "sequence": 2, "lots": ["B"],
             "deadline": None}]


def _write(writer, queries, prior, revised):
    plan = reassess(queries, prior, revised)
    by_id = {q["id"]: q for q in queries}
    out = []
    for query_id in sorted({r["query"] for r in plan["reassessed"]}):
        lots = sorted({r["lot"] for r in plan["reassessed"] if r["query"] == query_id})
        pairs = deadline_pairs({"tender_id": T, "lots": lots}, prior, revised)
        out.append([query_id, writer.write(by_id[query_id], revised, pairs)])
    return out


def run(root):
    """R40-exit Offline stand-in; returns a JSON-safe record whose status stays field_pending without real days."""
    root = Path(root)
    queries = F.queries()
    rev1 = F.tender("rev-1", 1)
    rev2 = F.tender("rev-2", 2, **{"02": {"deadline": F.FIRST_EXTENSION}})
    rev3 = F.tender("rev-3", 3, **{"02": {"deadline": F.SECOND_EXTENSION}})

    # 1. The 14-day comparison and seven real operating days are not in this repository.
    try:
        E.operating_period({"start": AUDIT_START, "days": 14, "complete": False}, [], [])
        audit_gate = "recorded"
    except Rejected as exc:
        audit_gate = exc.reason
    drill_days = [{"day": d, "kind": "simulated", "evidence": "SIM-DRILL-" + d, "simulated": True} for d in _days()]
    period = E.operating_period({"start": AUDIT_START, "days": 14, "complete": True, "synthetic": True}, drill_days, [])

    # 2. Replays: the same revision delivered three times leaves one update per saved query.
    writer = InProductWriter(UpdateStore(str(root / "updates.sqlite")))
    replays = [sum(1 for _, w in _write(writer, queries, rev1, rev2) if w["created"]) for _ in range(3)]

    # 3. Unknowns: a date-only publication stays outside minute statistics; search delay still measured.
    lag = B.discovery_lag([{"id": "rev-2", "published": "2026-05-26", "discovered": "2026-12-11T21:00:27Z"},
                           {"id": "rev-1", "published": "2026-12-11T20:50:19Z", "discovered": "2026-12-11T21:00:19Z"}])
    latency = B.search_latency([{"revision": "rev-2", "at": "2026-12-11T21:00:27Z"}],
                               [{"revision": "rev-2", "at": "2026-12-11T21:06:27Z"}], {"rev-2": None})

    # 4. Rollback: pause updates (outbound delivery does not exist), restore the verified edition,
    #    rebuild the index from retained events and replay retained observations.
    writer.pause()
    during = _write(writer, queries, rev2, rev3)
    editions = D.Editions(root / "editions", _snapshots())
    refused = None
    try:
        editions.point("E-newer")
    except Rejected as exc:
        refused = exc.reason
    restored = D.restore(editions, "E-verified")
    rebuilt = D.verify_rebuild(_events(), [f"{T}/01", f"{T}/02", "SYN-CANAL-2026/A"])
    retained = [{"id": f"obs-{n}", "revision": r} for n, r in enumerate(["rev-1", "rev-2", "rev-2", "rev-3"], 1)]
    queue = D.DurableQueue(root / "queue.sqlite")
    queue.enqueue(retained)
    try:
        queue.work(batch=2, stop_after_read=2)
    except Stopped:
        queue.close()
        queue = D.DurableQueue(root / "queue.sqlite")
        queue.enqueue(retained)
    queue.work(batch=2)
    flushed = writer.resume()
    steps = {"rev-2": (rev1, rev2), "rev-3": (rev2, rev3)}  # rev-1 is the founding notice: nothing to reassess
    again = [w for _, revision, _ in queue.state()["results"] if revision in steps
             for w in _write(writer, queries, *steps[revision])]
    pairs = writer.store.pairs()
    rollback = {"held": len(during), "created_while_paused": sum(1 for _, w in during if w["created"]),
                "newer_edition": refused, "restore": restored["status"], "pointer": restored["pointer"],
                "website": restored["website"]["revisions"], "api": restored["api"]["revisions"],
                "rebuild": [rebuilt["status"], rebuilt["cancelled"]], "queue": queue.state(), "flushed": flushed,
                "after_resume_created": sum(1 for _, w in again if w["created"]),
                "duplicates": sorted({tuple(p) for p in pairs if pairs.count(p) > 1})}
    queue.close()
    writer.store.close()

    # 5. Sparse or inaccessible families are carried forward as open.
    registry = [{"id": "F-roads", "kind": "family", "priority": "high", "status": "blocked"},
                {"id": "F-water", "kind": "family", "priority": "high", "status": "sparse"},
                {"id": "F-up", "kind": "family", "priority": "high", "status": "inaccessible"},
                {"id": "D-Saharsa", "kind": "district", "priority": "high", "status": "failed"}]
    card = E.scorecard(registry, [{"id": "F-roads", "status": "blocked"}, {"id": "F-up", "status": "inaccessible"},
                                  {"id": "D-Saharsa", "status": "covered"}])
    report = E.owner_report([{"scope": "BSBCCL works notices", "claim": "verified", "live_citation": None},
                             {"scope": "Sparse and inaccessible families", "claim": "pending_live_example"}],
                            [{"name": "R40 phase decision", "granted": False},
                             {"name": "independent V3 review", "granted": False},
                             {"name": "deployment", "granted": False}])
    out = {"audit_gate": audit_gate, "operating_period": {"qualified": period["qualified"],
                                                          "not_counted": period["not_counted"]},
           "replays": replays, "updates": pairs, "unknowns": {"lag": lag["minute_stats"],
                                                              "search_delay_seconds": latency[0]["search_delay_seconds"]},
           "rollback": rollback, "carried_open": card["unresolved"], "report": report,
           "status": "field_pending" if audit_gate != "recorded" or not period["qualified"] else "offline_ready"}
    out["digest"] = digest(out)
    return out
