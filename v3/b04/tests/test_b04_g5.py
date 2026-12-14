"""B04 group 5 (run evidence): A, B and A-prime runs over synthetic timelines, windows, pages and lag records."""
from v3.b04 import evidence as V
from v3.b04 import fixtures as F
from v3.b04.common import at, digest
from v3.b04.tests.base import B04Case

D21 = "b623c611642158a80f1ab38a6b01bec5c274fbe5133311724b28585c2e24dae1"
D22 = "5e3f0aa27cd96e1fe13ff6c77a8d71bcae49dd15960b6343218678de2d5df8ea"
D23 = "0170b071adb0cff8fc7faebd3e1f83c8d552ec7f73da56ffa9d5ed68d288cb97"
D24 = "3cbb3832425320b487e059e1aed8ce4c3ec64abf412277284b099d4d6c64556f"
D25 = "e1bc29a48b545aa30cc22d832c22578d6645d288d5d94645f8ba730323a19acc"
DG5 = "285a62028e4057c341a4f2655742950eed25dad7074cfe900158b9bbbd2cb4d2"
PRIOR = {"source": F.BR, "last_complete": "2026-06-14T05:47:00Z", "attempt_completed": "2026-06-14T05:47:00Z"}
GEM_STATE = {"source": F.GEM, "last_complete": "2026-06-14T05:50:00Z", "attempt_completed": "2026-06-14T05:50:00Z"}


def run_21(folder=None, change=False):
    return {"br": V.timeline("SYN-BR-2026-0103", F.timeline_events(publisher=not change, delayed_search=change)),
            "gem": V.timeline("SYN-GEM-2026-0042", F.timeline_events())}


def run_22(folder=None, missing_middle=False):
    run = {"run_id": "RUN-BR-0600", "page_count": 3, "pages": [1, 3] if missing_middle else [1, 2, 3],
           "http_ok": True, "controls_ok": True}
    return {"br": V.finish_run(PRIOR, run, at("2026-06-14T06:02:00Z")), "gem": dict(GEM_STATE)}


def run_23(folder=None, short=False):
    runs = F.short_runs() if short else F.window_runs(F.BR, F.STARTS)
    return {"br": V.coverage(F.BR, F.STARTS, F.SIX_HOURS, runs, F.AS_OF),
            "gem": V.coverage(F.GEM, F.STARTS, F.SIX_HOURS, F.window_runs(F.GEM, F.STARTS), F.AS_OF)}


def run_24(folder, stop=False):
    path = folder / "events.sqlite"
    conn = V.open_events(path)
    V.process_page(conn, "JOB-GEM-p1", F.GEM, 1, [{"notice": "SYN-GEM-2026-0042", "correction": "CORR-0042-1"}])
    log = [V.process_page(conn, "JOB-BR-p1", F.BR, 1, F.PAGES[1])]
    stopped = None
    try:
        log.append(V.process_page(conn, "JOB-BR-p2", F.BR, 2, F.PAGES[2], stop_before_ack=stop))
    except V.Stopped as exc:
        stopped = str(exc)
        before = V.event_state(conn)
        conn.close()                                  # runner restarts here
        conn = V.open_events(path)
        log.append({"before_restart": before, "resumed": V.resume(conn, F.BR, F.PAGES)})
    out = {"log": log, "stopped": stopped, "state": V.event_state(conn)}
    conn.close()
    return out


def run_25(folder=None, delayed=False):
    return V.amendment_metrics(F.LATE_EVENT, F.LATE_CLOSE, F.late_sightings(delayed), F.late_runs(delayed))


class TestB04_21(B04Case):
    """B04.21 Downstream times stay null until confirmed and fetch time never stands in for publication."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual(out["br"]["record"], {"notice": "SYN-BR-2026-0103", "planned": "2026-06-14T06:00:00Z",
                                               "publisher": "2026-06-14T05:52:00Z", "fetched": "2026-06-14T06:00:40Z",
                                               "indexed": None, "searchable": None, "public": None})
        self.assertEqual(out["br"]["publication_to_fetch_minutes"], 8.667)
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        out = run_21(change=True)
        rec = out["br"]["record"]
        self.assertEqual((rec["publisher"], rec["fetched"]), (None, "2026-06-14T06:00:40Z"))
        self.assertEqual((rec["indexed"], rec["searchable"], rec["public"]), ("2026-06-14T06:03:00Z", None, None))
        self.assertEqual(out["br"]["log"][-1], ("searchable", "ignored-unconfirmed"))
        self.assertIsNone(out["br"]["publication_to_fetch_minutes"])
        self.assertEqual(out["gem"], original["gem"])

    def test_a_replay(self):
        again = self.assert_replay("b04-21", run_21, D21)
        self.assertIsNone(again["br"]["record"]["searchable"])


class TestB04_22(B04Case):
    """B04.22 A run that completes with a missing middle page leaves successful freshness unchanged."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual((out["br"]["last_complete"], out["br"]["attempt_completed"], out["br"]["gaps"]),
                         ("2026-06-14T06:02:00Z", "2026-06-14T06:02:00Z", []))
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        out = run_22(missing_middle=True)
        self.assertEqual(out["br"]["attempt_completed"], "2026-06-14T06:02:00Z")
        self.assertEqual(out["br"]["last_complete"], PRIOR["last_complete"])
        self.assertEqual((out["br"]["last_outcome"], out["br"]["gaps"]), ("incomplete", [2]))
        self.assertEqual(out["gem"], original["gem"])

    def test_a_replay(self):
        again = self.assert_replay("b04-22", run_22, D22)
        self.assertEqual(again["br"]["last_outcome"], "complete")


class TestB04_23(B04Case):
    """B04.23 Three complete windows must span 24 hours per source, and misses stay listed."""

    def test_a_original(self):
        out = run_23()
        self.assertEqual((out["br"]["complete"], out["br"]["span_hours"], out["br"]["missed"], out["br"]["qualifies"]),
                         (5, 24.0, [], True))
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        original = run_23()
        out = run_23(short=True)
        br = out["br"]
        self.assertEqual((br["complete"], br["span_hours"], br["qualifies"]), (3, 23.0, False))
        self.assertEqual(br["missed"], ["2026-06-14T18:00:00Z"])
        self.assertEqual(br["windows"][-1], {"window": "2026-06-15T06:00:00Z", "status": "open", "run": None})
        self.assertEqual(out["gem"], original["gem"])

    def test_a_replay(self):
        again = self.assert_replay("b04-23", run_23, D23)
        self.assertTrue(again["br"]["qualifies"])


class TestB04_24(B04Case):
    """B04.24 A restart replays the accepted page without re-emitting public changes."""

    def test_a_original(self):
        out = run_24(self.folder())
        self.assertEqual([len(e["emitted"]) for e in out["log"]], [1, 2])
        self.assertEqual(len(out["state"]["outbox"]), 4)
        self.assertEqual(out["state"]["unacked"], [])
        self.assertEqual(out["state"]["checkpoints"], [{"source": F.BR, "page": 2, "cursor": "page-2"},
                                                       {"source": F.GEM, "page": 1, "cursor": "page-1"}])
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original = run_24(self.folder())
        out = run_24(self.folder(), stop=True)
        self.assertEqual(out["stopped"], "JOB-BR-p2")
        restart = out["log"][1]
        self.assertEqual(restart["before_restart"]["unacked"], ["JOB-BR-p2"])
        self.assertEqual(len(restart["before_restart"]["outbox"]), 4)
        self.assertEqual(restart["resumed"][0]["page"], 2)
        self.assertEqual((restart["resumed"][0]["emitted"], len(restart["resumed"][0]["suppressed"])), ([], 2))
        self.assertEqual(out["state"], original["state"])
        self.assertEqual(out["log"][0], original["log"][0])

    def test_a_replay(self):
        again = self.assert_replay("b04-24", run_24, D24)
        self.assertEqual(len(again["state"]["outbox"]), 4)


class TestB04_25(B04Case):
    """B04.25 Late-extension lag, the 75-minute margin, requests and missed windows are reported apart."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual((out["margin_minutes"], out["lag_minutes"], out["requests"]), (75.0, 5.5, 13))
        self.assertEqual(out["missed_windows"], ["2026-06-15T08:05:00Z"])
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(delayed=True)
        self.assertEqual((out["lag_minutes"], out["requests"]), (15.5, 14))
        self.assertEqual(out["margin_minutes"], original["margin_minutes"])
        self.assertEqual(out["missed_windows"], original["missed_windows"])
        self.assertEqual((out["notice"], out["version"], out["published"]),
                         (original["notice"], original["version"], original["published"]))

    def test_a_replay(self):
        again = self.assert_replay("b04-25", run_25, D25)
        self.assertEqual(again["margin_minutes"], 75.0)


def run_group5(folder):
    asleep, woke = at("2026-06-14T11:50:00Z"), at("2026-06-14T18:20:00Z")
    runs = F.window_runs(F.BR, F.STARTS[:1]) + [{"run_id": "RUN-BR-1800-catchup", "started": "2026-06-14T18:20:00Z",
                                                  "completed": "2026-06-14T18:22:00Z", "complete": True}]
    report = V.sleep_report(F.BR, F.STARTS, F.SIX_HOURS, asleep, woke, runs)
    missed_planned = V.timeline("W-BR-1200", [{"kind": "planned", "at": F.STARTS[1]}])["record"]
    fresh_during = V.finish_run(PRIOR, {"run_id": runs[0]["run_id"], "page_count": 1, "pages": [1], "http_ok": True,
                                        "controls_ok": True}, at(runs[0]["completed"]))
    fresh_after = V.finish_run(fresh_during, {"run_id": "RUN-BR-1800-catchup", "page_count": 1, "pages": [1],
                                              "http_ok": True, "controls_ok": True}, at(runs[-1]["completed"]))
    conn = V.open_events(folder / "events.sqlite")
    emitted = V.process_page(conn, "JOB-BR-catchup", F.BR, 1, F.PAGES[1])
    conn.close()
    rows = [{"window": s, "outcome": "missed" if s in [m["window"] for m in report["missed"]] else "complete",
             "requests": 0 if s == F.STARTS[1] else 2} for s in F.STARTS[:3]]
    return {"report": report, "planned_only": missed_planned, "fresh_during": fresh_during["last_complete"],
            "fresh_after": fresh_after["last_complete"], "catch_up_events": len(emitted["emitted"]),
            "coverage": V.coverage(F.BR, F.STARTS, F.SIX_HOURS, runs, woke),
            "metrics": {"missed": [r["window"] for r in rows if r["outcome"] == "missed"],
                        "requests": sum(r["requests"] for r in rows)}}


class TestGroupB04_5(B04Case):
    """B04-5 A runner asleep across a window records that window as missed, plus gap, last success and catch-up."""

    def test_group_scenario(self):
        out = run_group5(self.folder())
        self.assertEqual(out["report"]["missed"], [{"window": "2026-06-14T12:00:00Z", "cause": "runner-asleep"}])
        self.assertEqual(out["report"]["gap"], {"from": "2026-06-14T11:50:00Z", "to": "2026-06-14T18:20:00Z"})
        self.assertEqual(out["report"]["last_success"], f"RUN-{F.BR}-061406")
        self.assertEqual(out["report"]["catch_up"], [{"run": "RUN-BR-1800-catchup", "complete": True,
                                                      "completed": "2026-06-14T18:22:00Z"}])
        self.assertEqual((out["planned_only"]["planned"], out["planned_only"]["fetched"]), (F.STARTS[1], None))
        self.assertEqual((out["fresh_during"], out["fresh_after"]), ("2026-06-14T06:03:00Z", "2026-06-14T18:22:00Z"))
        self.assertEqual(out["coverage"]["missed"], ["2026-06-14T12:00:00Z"])
        self.assertFalse(out["coverage"]["qualifies"])
        self.assertEqual(out["metrics"], {"missed": ["2026-06-14T12:00:00Z"], "requests": 4})
        self.assertEqual(out["catch_up_events"], 1)
        self.assert_replay("b04-g5", run_group5, DG5)
