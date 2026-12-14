"""B04 group 1 (runner): A, B and A-prime runs over a synthetic durable job store reopened like a restart."""
import sqlite3

from v3.b04 import fixtures as F
from v3.b04 import runner as R
from v3.b04.common import Rejected, digest, plus
from v3.b04.tests.base import B04Case

D01 = "dce82bcd1f564cc0171c585a500e9452a04a4530c1bb4a56d0467208b751b6d2"
D02 = "660eb1cc76c95171dd20b7be124afd182144eed3c5b68dd6eaf36aa0bff4824c"
D03 = "e2b4bb29a8c8668dc4a53563efb0401db60ba37d8becc28bb458c97074fd0c7a"
D04 = "fe2f20ec956eb0f40419500d72834a1a250f23a761a4fbb622be7cd5064b4421"
D05 = "d38a58134466dab04a021aa79ddbfb31226be2ac99152291406ac359b28da777"
DG1 = "39c2a2bce4f4ebaf63ba58132b275df240da935964d60d1b054ec2d888d1679a"


def run_01(folder, disable_after_queue=False):
    path = folder / "jobs.sqlite"
    session = R.open_store(path)
    R.authorise(session, F.RUNNER, F.AUTHORISED_BY)
    R.set_source(session, F.BR)
    R.set_source(session, F.GEM)
    queued = [R.enqueue(session, "J-BR-new-1130", F.BR, "new", F.T0),
              R.enqueue(session, "J-GEM-new-1130", F.GEM, "new", F.T0),
              R.enqueue(session, "J-BR-files-1230", F.BR, "files", plus(F.T0, hours=1))]
    if disable_after_queue:
        R.set_source(session, F.BR, enabled=False)
    session.close()                      # the interactive session ends here
    service = R.open_store(path)         # the separately authorised runner wakes later
    out = {"queued": queued,
           "early": R.wake(service, F.RUNNER, plus(F.T0, minutes=-1)),
           "wake": R.wake(service, F.RUNNER, plus(F.T0, seconds=30)),
           "again": R.wake(service, F.RUNNER, plus(F.T0, seconds=45)),
           "jobs": R.jobs(service)}
    service.close()
    return out


def run_02(folder, archive_done=False, failed_changes=False):
    conn = R.open_store(folder / "jobs.sqlite")
    R.plan_route(conn, F.BR, F.INTERVALS, F.T0)
    runs = [R.complete(conn, F.BR, "new", plus(F.T0, minutes=5), True)]
    if archive_done:
        runs.append(R.complete(conn, F.BR, "archives", plus(F.T0, minutes=10), True))
    if failed_changes:
        runs.append(R.complete(conn, F.BR, "changes", plus(F.T0, minutes=10), False))
    out = {"runs": runs, "overdue": R.overdue(conn, F.BR, plus(F.T0, minutes=10)), "schedule": R.schedule(conn, F.BR)}
    conn.close()
    return out


def run_03(folder, second=False):
    path = folder / "jobs.sqlite"
    first, other = R.open_store(path), R.open_store(path)
    out = {"first": R.open_window(first, F.BR, "changes", 900, F.ZONE, F.T0, "page-0")}
    if second:
        out["second"] = R.open_window(other, F.BR, "changes", 900, F.ZONE, plus(F.T0, seconds=0.001), "page-0")
    out["files"] = R.open_window(first, F.BR, "files", 3600, F.ZONE, F.T0, "page-0")
    out["windows"] = R.windows(first)
    first.close()
    other.close()
    return out


def run_04(folder, delayed=False):
    path = folder / "jobs.sqlite"
    conn = R.open_store(path)
    w = R.open_window(conn, F.BR, "changes", 900, F.ZONE, F.T0, "page-0")["window"]
    R.open_window(conn, F.BR, "files", 3600, F.ZONE, F.T0, "page-0")
    steps = [R.claim(conn, w, "worker-1", F.T0, F.TTL)]
    if not delayed:
        steps.append(R.commit(conn, w, "worker-1", 1, plus(F.T0, seconds=60), "page-3"))
    else:
        other = R.open_store(path)
        steps.append(R.claim(other, w, "worker-2", plus(F.T0, seconds=180), F.TTL))
        steps.append(R.claim(other, w, "worker-2", plus(F.T0, seconds=301), F.TTL))
        steps.append(R.commit(other, w, "worker-2", 2, plus(F.T0, seconds=360), "page-5"))
        try:
            R.commit(conn, w, "worker-1", 1, plus(F.T0, seconds=390), "page-3")
        except Rejected as exc:
            steps.append({"rejected": exc.reason, **exc.detail})
        other.close()
    out = {"window": w, "steps": steps, "windows": R.windows(conn)}
    conn.close()
    return out


def run_05(folder, together=False):
    path = folder / "jobs.sqlite"
    conn = R.open_store(path)
    w = R.open_window(conn, F.BR, "changes", 900, F.ZONE, F.T0, "page-0")["window"]
    done = R.open_window(conn, F.GEM, "new", 900, F.ZONE, F.T0, "page-0")["window"]
    live = R.open_window(conn, F.GEM, "files", 3600, F.ZONE, F.T0, "page-0")["window"]
    R.claim(conn, w, "worker-1", F.T0, F.TTL)                       # abandoned: expires T0+300 s
    R.claim(conn, done, "worker-1", F.T0, F.TTL)
    R.commit(conn, done, "worker-1", 1, plus(F.T0, seconds=30), "page-2", finish=True)
    R.claim(conn, live, "worker-3", plus(F.T0, seconds=240), F.TTL)  # live until T0+540 s
    conn.close()                                                     # runner stops mid-window
    a, b = R.open_store(path), R.open_store(path)
    if not together:
        out = {"recover": {"runner-a": R.recover(a, "runner-a", plus(F.T0, seconds=360), F.TTL)}}
    else:
        early = plus(F.T0, seconds=299)
        out = {"early": {"runner-a": R.recover(a, "runner-a", early, F.TTL),
                         "runner-b": R.recover(b, "runner-b", early, F.TTL)}}
        now = plus(F.T0, seconds=300)
        seen_a, seen_b = R.scan_abandoned(a, now), R.scan_abandoned(b, now)   # both restart together
        out["recover"] = {"runner-a": R.recover(a, "runner-a", now, F.TTL, seen_a),
                          "runner-b": R.recover(b, "runner-b", now, F.TTL, seen_b)}
        stale = [c for c in seen_b if c["window"] == w]          # runner-b retries its pre-race scan later
        out["stale"] = R.recover(b, "runner-b", plus(F.T0, seconds=601), F.TTL, stale)
    out.update(ids={"abandoned": w, "done": done, "live": live}, windows=R.windows(a))
    a.close()
    b.close()
    return out


def owners(rows, window):
    return [r["owner"] for r in rows if r["window_id"] == window]


class TestB04_01(B04Case):
    """B04.01 A separately opened authorised runner dispatches due jobs after the queuing session closes."""

    def test_a_original(self):
        out = run_01(self.folder())
        self.assertEqual(out["queued"], ["queued"] * 3)
        self.assertEqual(out["early"], [])
        self.assertEqual(out["wake"], [{"job": "J-BR-new-1130", "state": "dispatched", "reason": None},
                                       {"job": "J-GEM-new-1130", "state": "dispatched", "reason": None}])
        self.assertEqual(out["again"], [])
        self.assertEqual([(j["job"], j["state"], j["by"]) for j in out["jobs"]],
                         [("J-BR-files-1230", "queued", None), ("J-BR-new-1130", "dispatched", F.RUNNER),
                          ("J-GEM-new-1130", "dispatched", F.RUNNER)])
        conn = R.open_store(self.folder() / "x.sqlite")
        with self.assertRaises(Rejected) as caught:
            R.wake(conn, "unlisted-worker", F.T0)
        conn.close()
        self.assertEqual(caught.exception.reason, "worker-not-authorised")
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01(self.folder())
        out = run_01(self.folder(), disable_after_queue=True)
        self.assertEqual(out["wake"][0], {"job": "J-BR-new-1130", "state": "held", "reason": "source-disabled"})
        self.assertEqual(out["wake"][1], original["wake"][1])
        self.assertEqual(out["jobs"][2], original["jobs"][2])
        self.assertEqual(out["jobs"][0]["state"], "queued")
        self.assertEqual(out["again"], [])

    def test_a_replay(self):
        again = self.assert_replay("b04-01", run_01, D01)
        self.assertEqual(len([j for j in again["jobs"] if j["state"] == "dispatched"]), 2)


class TestB04_02(B04Case):
    """B04.02 Each route function keeps its own next-due time; only a complete run advances it."""

    def test_a_original(self):
        out = run_02(self.folder())
        self.assertEqual(out["runs"], [{"route": F.BR, "function": "new", "advanced": True,
                                        "next_due": "2026-06-14T06:20:00Z"}])
        self.assertEqual([o["function"] for o in out["overdue"]], ["archives", "awards", "changes", "files"])
        self.assertEqual({o["due"] for o in out["overdue"]}, {"2026-06-14T06:00:00Z"})
        guarded = run_02(self.folder(), failed_changes=True)
        self.assertEqual(guarded["runs"][1], {"route": F.BR, "function": "changes", "advanced": False,
                                              "reason": "completeness-failed"})
        self.assertIn("changes", [o["function"] for o in guarded["overdue"]])
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02(self.folder())
        out = run_02(self.folder(), archive_done=True)
        self.assertEqual(out["schedule"]["archives"], {"next_due": "2026-06-15T06:10:00Z",
                                                       "last_complete": "2026-06-14T06:10:00Z"})
        self.assertEqual(out["overdue"], [{"function": "awards", "due": "2026-06-14T06:00:00Z"},
                                          {"function": "changes", "due": "2026-06-14T06:00:00Z"},
                                          {"function": "files", "due": "2026-06-14T06:00:00Z"}])
        for function in ("new", "changes", "files", "awards"):
            self.assertEqual(out["schedule"][function], original["schedule"][function])

    def test_a_replay(self):
        again = self.assert_replay("b04-02", run_02, D02)
        self.assertEqual(len(again["overdue"]), 4)


class TestB04_03(B04Case):
    """B04.03 Two schedulers on the same source window derive one run identity and one stored row."""

    def test_a_original(self):
        out = run_03(self.folder())
        self.assertEqual(out["first"]["start"], "2026-06-14T11:30:00+05:30")
        self.assertTrue(out["first"]["created"])
        self.assertEqual(len(out["windows"]), 2)
        self.assertEqual(R.window_key(F.BR, "changes", 900, F.ZONE, plus(F.T0, seconds=899.999))[0],
                         out["first"]["window"])
        self.assertNotEqual(R.window_key(F.BR, "changes", 900, F.ZONE, plus(F.T0, seconds=900))[0],
                            out["first"]["window"])
        conn = R.open_store(self.folder() / "tx.sqlite")
        with self.assertRaises(sqlite3.IntegrityError):
            R.open_window(conn, F.BR, "changes", 900, F.ZONE, F.T0, None)
        self.assertEqual(R.windows(conn), [])
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM windows").fetchone()[0], 0)
        conn.close()
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original = run_03(self.folder())
        out = run_03(self.folder(), second=True)
        self.assertEqual(out["second"], {"window": out["first"]["window"], "start": out["first"]["start"],
                                         "created": False})
        self.assertEqual(len([w for w in out["windows"] if w["function"] == "changes"]), 1)
        self.assertEqual(out["windows"], original["windows"])
        self.assertEqual(out["files"], original["files"])
        self.assertNotEqual(out["files"]["window"], out["first"]["window"])

    def test_a_replay(self):
        again = self.assert_replay("b04-03", run_03, D03)
        self.assertTrue(again["first"]["created"])


class TestB04_04(B04Case):
    """B04.04 A worker whose lease expired cannot overwrite the successor's newer checkpoint."""

    def test_a_original(self):
        out = run_04(self.folder())
        self.assertEqual(out["steps"][0], {"claimed": True, "worker": "worker-1", "generation": 1,
                                           "expires": "2026-06-14T06:05:00Z"})
        row = [r for r in out["windows"] if r["window_id"] == out["window"]][0]
        self.assertEqual((row["cursor"], row["generation"], row["written_by"]), ("page-3", 1, "worker-1"))
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04(self.folder())
        out = run_04(self.folder(), delayed=True)
        self.assertEqual(out["steps"][1], {"claimed": False, "reason": "lease-held", "owner": "worker-1",
                                           "generation": 1})
        self.assertEqual(out["steps"][2]["generation"], 2)
        self.assertEqual(out["steps"][4], {"rejected": "stale-lease", "window": out["window"],
                                           "worker": "worker-1", "generation": 1})
        row = [r for r in out["windows"] if r["window_id"] == out["window"]][0]
        self.assertEqual((row["cursor"], row["generation"], row["written_by"], row["owner"]),
                         ("page-5", 2, "worker-2", "worker-2"))
        sibling = [r for r in out["windows"] if r["window_id"] != out["window"]]
        self.assertEqual(sibling, [r for r in original["windows"] if r["window_id"] != out["window"]])

    def test_a_replay(self):
        again = self.assert_replay("b04-04", run_04, D04)
        self.assertEqual(len(again["steps"]), 2)


class TestB04_05(B04Case):
    """B04.05 After a restart only one replacement claims an abandoned window, and only after expiry."""

    def test_a_original(self):
        out = run_05(self.folder())
        ids = out["ids"]
        actions = {r["window"]: (r["action"], r["generation"]) for r in out["recover"]["runner-a"]}
        self.assertEqual(actions, {ids["abandoned"]: ("claimed", 2), ids["live"]: ("wait-live-lease", 1)})
        self.assertEqual(owners(out["windows"], ids["abandoned"]), ["runner-a"])
        self.assertEqual(owners(out["windows"], ids["done"]), [None])
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05(self.folder())
        out = run_05(self.folder(), together=True)
        ids = out["ids"]
        for runner in ("runner-a", "runner-b"):
            self.assertEqual({r["action"] for r in out["early"][runner]}, {"wait-live-lease"})
        actions = {k: {r["window"]: r["action"] for r in v} for k, v in out["recover"].items()}
        self.assertEqual((actions["runner-a"][ids["abandoned"]], actions["runner-b"][ids["abandoned"]]),
                         ("claimed", "lost-race"))
        self.assertEqual(out["stale"], [{"window": ids["abandoned"], "action": "lost-race", "generation": 1}])
        self.assertEqual(owners(out["windows"], ids["abandoned"]), ["runner-a"])
        self.assertEqual([r["generation"] for r in out["windows"] if r["window_id"] == ids["abandoned"]], [2])
        for key in ("done", "live"):
            self.assertEqual([r for r in out["windows"] if r["window_id"] == ids[key]],
                             [r for r in original["windows"] if r["window_id"] == ids[key]])

    def test_a_replay(self):
        again = self.assert_replay("b04-05", run_05, D05)
        self.assertEqual(owners(again["windows"], again["ids"]["abandoned"]), ["runner-a"])


def run_group1(folder):
    path = folder / "jobs.sqlite"
    session = R.open_store(path)
    R.authorise(session, F.RUNNER, F.AUTHORISED_BY)
    R.set_source(session, F.BR)
    R.plan_route(session, F.BR, F.INTERVALS, F.T0)
    R.enqueue(session, "J-BR-changes-1130", F.BR, "changes", F.T0)
    session.close()
    a, b = R.open_store(path), R.open_store(path)
    log = {"dispatch": R.wake(a, F.RUNNER, plus(F.T0, seconds=1))}
    wa = R.open_window(a, F.BR, "changes", 900, F.ZONE, F.T0, "page-0")
    wb = R.open_window(b, F.BR, "changes", 900, F.ZONE, plus(F.T0, seconds=0.001), "page-0")
    w = wa["window"]
    log["identity"] = [wa["window"] == wb["window"], wa["created"], wb["created"]]
    log["claims"] = [R.claim(a, w, "worker-1", plus(F.T0, seconds=2), F.TTL),
                     R.claim(b, w, "worker-2", plus(F.T0, seconds=3), F.TTL)]
    log["owners_live"] = owners(R.windows(b), w)
    a.close()                                   # worker-1 stops without finishing
    r1, r2 = R.open_store(path), R.open_store(path)
    now = plus(F.T0, seconds=302)
    seen = R.scan_abandoned(r1, now), R.scan_abandoned(r2, now)
    log["recover"] = [R.recover(r1, "runner-a", now, F.TTL, seen[0]), R.recover(r2, "runner-b", now, F.TTL, seen[1])]
    try:
        R.commit(r2, w, "worker-1", 1, plus(now, seconds=5), "page-9")
    except Rejected as exc:
        log["stale"] = exc.reason
    log["finish"] = R.commit(r1, w, "runner-a", 2, plus(now, seconds=10), "page-4", finish=True)
    log["schedule"] = R.complete(r1, F.BR, "changes", plus(now, seconds=10), True)
    log["windows"] = R.windows(r1)
    for conn in (b, r1, r2):
        conn.close()
    return log


class TestGroupB04_1(B04Case):
    """B04-1 A second worker never owns the same source window, at any step."""

    def test_group_scenario(self):
        out = run_group1(self.folder())
        self.assertEqual(out["dispatch"], [{"job": "J-BR-changes-1130", "state": "dispatched", "reason": None}])
        self.assertEqual(out["identity"], [True, True, False])
        self.assertEqual(out["claims"][1]["reason"], "lease-held")
        self.assertEqual(out["owners_live"], ["worker-1"])
        self.assertEqual([r[0]["action"] for r in out["recover"]], ["claimed", "lost-race"])
        self.assertEqual(out["stale"], "stale-lease")
        self.assertEqual(len(out["windows"]), 1)
        self.assertEqual({k: out["windows"][0][k] for k in ("status", "generation", "owner", "cursor", "written_by")},
                         {"status": "done", "generation": 2, "owner": None, "cursor": "page-4",
                          "written_by": "runner-a"})
        self.assertEqual(out["schedule"]["next_due"], "2026-06-14T06:20:12Z")
        self.assert_replay("b04-g1", run_group1, DG1)
