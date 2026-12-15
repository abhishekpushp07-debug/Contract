"""B04 exit (offline): three windows over 24 h and one restart per route, source delay, misses and rollback."""
from v3.b04 import evidence as V
from v3.b04 import fixtures as F
from v3.b04 import runner as R
from v3.b04.common import at, iso, plus

HALF_DAY = 43200


def _open(folder, source):
    return R.open_store(folder / f"{source}-jobs.sqlite"), V.open_events(folder / f"{source}-events.sqlite")


def run_route(folder, source, starts, skip=(), restart_between=None, restart_within=None):
    """Drive one synthetic route through its windows with an injected clock and one simulated runner restart."""
    jobs, events = _open(folder, source)
    R.authorise(jobs, F.RUNNER, F.AUTHORISED_BY)
    R.set_source(jobs, source)
    state, runs, delays, restarts = {"source": source, "last_complete": None}, [], [], []
    for n, text in enumerate(starts):
        start = at(text)
        R.enqueue(jobs, f"J-{source}-{n}", source, "changes", start)
        if n == restart_between:
            jobs.close()
            events.close()
            jobs, events = _open(folder, source)
            restarts.append({"before": text, "kind": "between-windows"})
        if text in skip:
            continue                                   # runner asleep: nothing dispatched in this window
        begun = plus(start, seconds=30)
        R.wake(jobs, F.RUNNER, begun)
        window = R.open_window(jobs, source, "changes", HALF_DAY, F.ZONE, start, "page-0")["window"]
        worker, generation = "worker-1", R.claim(jobs, window, "worker-1", begun, F.TTL)["generation"]
        done = plus(start, minutes=2)
        if n == restart_within:
            jobs.close()
            events.close()
            jobs, events = _open(folder, source)
            claimed = R.recover(jobs, "worker-2", plus(begun, seconds=F.TTL), F.TTL)
            worker, generation = "worker-2", claimed[0]["generation"]
            done = plus(begun, seconds=F.TTL + 60)
            restarts.append({"during": text, "kind": "mid-window", "recovery": claimed[0]["action"]})
        V.process_page(events, f"JOB-{source}-{n}", source, n + 1,
                       [{"notice": f"{source}-N{n}", "correction": f"C{n}"}])
        R.commit(jobs, window, worker, generation, done, f"page-{n + 1}", finish=True)
        line = V.timeline(f"{source}-N{n}", [{"kind": "planned", "at": text},
                                              {"kind": "publisher", "at": iso(plus(start, minutes=-8))},
                                              {"kind": "fetched", "at": iso(plus(start, seconds=40))}])
        delays.append(line["publication_to_fetch_minutes"])
        state = V.finish_run(state, {"run_id": f"RUN-{source}-{n}", "page_count": 1, "pages": [1], "http_ok": True,
                                     "controls_ok": True}, done)
        runs.append({"run_id": f"RUN-{source}-{n}", "started": iso(begun), "completed": iso(done), "complete": True})
    cover = V.coverage(source, starts, HALF_DAY, runs, plus(at(starts[-1]), hours=1))
    published = len(V.event_state(events)["outbox"])
    jobs.close()
    events.close()
    return {"complete": cover["complete"], "span_hours": cover["span_hours"], "missed": cover["missed"],
            "qualifies": cover["qualifies"], "restarts": restarts, "source_delay_minutes": delays,
            "last_complete": state["last_complete"], "public_events": published, "search_visible": None}


def rollback(folder, source, due):
    """B04-exit rollback: switch the source off, leave its checkpoint intact and report the last good run."""
    jobs, events = _open(folder, source)
    R.set_source(jobs, source, enabled=False)
    R.enqueue(jobs, f"J-{source}-paused", source, "changes", due)
    held = R.wake(jobs, F.RUNNER, plus(due, seconds=30))
    checkpoint = V.event_state(events)["checkpoints"]
    jobs.close()
    events.close()
    return {"held": held, "checkpoint": checkpoint}


def exit_check(folder, gem_skip=("2026-06-14T18:00:00Z",)):
    br = run_route(folder, F.BR, F.EXIT_STARTS[:3], restart_within=1)
    gem = run_route(folder, F.GEM, F.EXIT_STARTS, skip=gem_skip, restart_between=2)
    routes = {F.BR: br, F.GEM: gem}
    back = rollback(folder, F.BR, at("2026-06-15T18:00:00Z"))
    return {"routes": routes, "rollback": dict(back, last_success=br["last_complete"]),
            "search_timing": "awaits R27 and R29",
            "offline_pass": all(r["qualifies"] and r["restarts"] for r in routes.values())}
