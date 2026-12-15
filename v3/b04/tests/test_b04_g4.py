"""B04 group 4 (failure handling): A, B and A-prime runs over synthetic replies, durable gates and incidents."""
from v3.b04 import failures as E
from v3.b04 import fixtures as F
from v3.b04 import runner as R
from v3.b04.common import at, digest, plus
from v3.b04.tests.base import B04Case

D16 = "a046f2d55f404aa22c96bcc13624321e3faee3793a88fd443bc84eed8f34f858"
D17 = "5ec234fbcfc9a796c1a367770990b59125494dbed167c6a71bb514157d9b9bc1"
D18 = "0b7548f5e41a691883de74dcac7b1aed6b0e2f19f915c7438701049e9ba59bbc"
D19 = "e0ce2fd6b074f9a62e29cd5adb26c67bbb9de2cd9051d45c2c718b3bff77957b"
D20 = "b4f9a7867eddfe07037d4c32269c2423fd968b7a0474aa40b0e06b637c13dbf0"
DG4 = "5b2f2bc1da47dc39f9e9d28f13d7ddefb1fb0226c33d74cec3b2c12ec0b9b29f"
BR, GEM, ENERGY = f"{F.BR}:listing", f"{F.GEM}:listing", "SYN-BR-ENERGY:listing"
W, WG = "W-BR-changes-1130", "W-GEM-new-1130"


def run_16(folder, restart=False):
    path = folder / "failures.sqlite"
    conn = E.open_failures(path)
    notes = [E.note_retry_after(conn, BR, "600", F.T0),
             E.note_retry_after(conn, GEM, "Sun, 14 Jun 2026 06:20:00 GMT", F.T0,
                                limits=[("backoff", plus(F.T0, minutes=8))]),
             E.note_retry_after(conn, ENERGY, "-1", F.T0, limits=[("backoff", plus(F.T0, minutes=2))])]
    if restart:
        conn.close()                       # scheduler restarts halfway through the 600 s delay
        conn = E.open_failures(path)
    checks = [E.may_request(conn, BR, plus(F.T0, minutes=5)),
              E.may_request(conn, BR, plus(F.T0, seconds=599)),
              E.may_request(conn, BR, plus(F.T0, minutes=10)),
              E.may_request(conn, GEM, plus(F.T0, minutes=10)),
              E.may_request(conn, ENERGY, plus(F.T0, minutes=2))]
    conn.close()
    return {"notes": notes, "checks": checks}


def run_17(folder=None, challenge=False):
    third = {"status": 200, "body": F.CHALLENGE_BODY if challenge else F.OK_BODY}
    replies = [{"status": 503}, {"status": 502}, third, {"status": 200, "body": F.OK_BODY}]
    return {"br": E.retry_run(BR, replies, F.T0),
            "gem": E.retry_run(GEM, [{"error": "timeout"}, {"status": 200, "body": F.OK_BODY}], F.T0)}


def run_18(folder, restart=False):
    path = folder / "failures.sqlite"
    conn = E.open_failures(path)
    E.dispatch_attempt(conn, WG, GEM, 3)
    E.report_attempt(conn, WG, "ok", F.T0, "RUN-GEM-0600", "page-2")
    E.record_success(conn, BR, "RUN-BR-0545", "page-4", plus(F.T0, minutes=-15))
    log = []
    for n in (1, 2):
        log += [E.dispatch_attempt(conn, W, BR, 3), E.report_attempt(conn, W, "timeout", plus(F.T0, minutes=n))]
    if restart:
        conn.close()                       # runner restarts after the penultimate attempt
        conn = E.open_failures(path)
    log += [E.dispatch_attempt(conn, W, BR, 3), E.report_attempt(conn, W, "timeout", plus(F.T0, minutes=3)),
            E.dispatch_attempt(conn, W, BR, 3)]
    out = {"log": log, "window": E.window_state(conn, W), "success": E.last_success(conn, BR),
           "gem": E.window_state(conn, WG), "gem_success": E.last_success(conn, GEM)}
    conn.close()
    return out


def run_19(folder, repeat=False):
    path = folder / "failures.sqlite"
    conn = E.open_failures(path)
    E.record_success(conn, BR, "RUN-BR-0545", "page-4", plus(F.T0, minutes=-15))
    for n in (1, 2, 3):
        E.dispatch_attempt(conn, W, BR, 3)
        E.report_attempt(conn, W, "timeout", plus(F.T0, minutes=n))
    sealed = E.window_state(conn, W)["outcome"]
    E.escalate(conn, GEM, F.GEM, F.T0, plus(F.T0, minutes=15), "http-503")
    E.escalate(conn, BR, F.BR, F.T0, plus(F.T0, minutes=15), E.window_state(conn, W)["last_reason"])
    if repeat:
        conn.close()
        conn = E.open_failures(path)
        E.dispatch_attempt(conn, W, BR, 3)
        E.escalate(conn, BR, F.BR, F.T0, plus(F.T0, minutes=15), "timeout")
    out = {"sealed": sealed, "incidents": E.incidents(conn)}
    conn.close()
    return out


def run_20(folder=None, with_processed=False):
    listing = F.corrections(with_processed)
    first = E.recovery_scan(F.LAST_GOOD, plus(F.T0, hours=4), 1800, ["CORR-0101-1"], listing)
    replay = E.recovery_scan(F.LAST_GOOD, plus(F.T0, hours=4), 1800, first["processed"], listing)
    return {"first": first, "replay": replay}


class TestB04_16(B04Case):
    """B04.16 A stored absolute Retry-After instant blocks requests until it passes, across a restart."""

    def test_a_original(self):
        out = run_16(self.folder())
        self.assertEqual([(n["earliest"], n["basis"], n["valid_header"]) for n in out["notes"]],
                         [("2026-06-14T06:10:00Z", "retry-after", True), ("2026-06-14T06:20:00Z", "retry-after", True),
                          ("2026-06-14T06:02:00Z", "backoff", False)])
        self.assertEqual([c["allowed"] for c in out["checks"]], [False, False, True, False, True])
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        original = run_16(self.folder())
        out = run_16(self.folder(), restart=True)
        self.assertEqual(out["checks"][0], {"route": BR, "allowed": False, "basis": "retry-after",
                                            "earliest": "2026-06-14T06:10:00Z"})
        self.assertEqual(out["checks"][1]["allowed"], False)
        self.assertEqual(out["checks"][2], {"route": BR, "allowed": True})
        self.assertEqual(out["checks"][3:], original["checks"][3:])
        self.assertEqual(out, original)

    def test_a_replay(self):
        again = self.assert_replay("b04-16", run_16, D16)
        self.assertEqual(again["notes"][0]["earliest"], "2026-06-14T06:10:00Z")


class TestB04_17(B04Case):
    """B04.17 Temporary failures back off for longer each time; a 200 challenge page stops retries at once."""

    def test_a_original(self):
        out = run_17()
        br = out["br"]
        self.assertEqual([a["class"] for a in br["attempts"]], ["temporary", "temporary", "ok"])
        self.assertEqual([a["delay_s"] for a in br["attempts"][:2]], [32, 73])
        self.assertEqual(br["state"], "done")
        storm = E.retry_run(BR, [{"status": 503}] * 8, F.T0)
        delays = [a["delay_s"] for a in storm["attempts"]]
        self.assertEqual(delays, sorted(delays))
        self.assertLess(delays[0], delays[3])
        self.assertEqual(max(delays), 1800)
        self.assertEqual(E.classify({"status": 503, "body": F.MAINTENANCE_BODY}), "temporary")
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        original = run_17()
        out = run_17(challenge=True)
        br = out["br"]
        self.assertEqual([a["class"] for a in br["attempts"]], ["temporary", "temporary", "challenge"])
        self.assertEqual((br["state"], br["next_retry"], len(br["attempts"])), ("review", None, 3))
        self.assertNotIn("retry_at", br["attempts"][2])
        self.assertEqual(br["attempts"][:2], original["br"]["attempts"][:2])
        self.assertEqual(out["gem"], original["gem"])
        # The challenge is recognised before the status, so a captcha served with 429 or 503 is not retried either.
        for status in (429, 503):
            run = E.retry_run(BR, [{"status": 503}, {"status": status, "body": F.CHALLENGE_BODY},
                                   {"status": 200, "body": F.OK_BODY}], F.T0)
            self.assertEqual([a["class"] for a in run["attempts"]], ["temporary", "challenge"])
            self.assertEqual((run["state"], run["next_retry"]), ("review", None))
            self.assertNotIn("retry_at", run["attempts"][1])

    def test_a_replay(self):
        again = self.assert_replay("b04-17", run_17, D17)
        self.assertEqual(again["br"]["state"], "done")


class TestB04_18(B04Case):
    """B04.18 The attempt cap survives a restart and exhaustion leaves the success checkpoint unchanged."""

    def test_a_original(self):
        out = run_18(self.folder())
        self.assertEqual([e.get("attempt") for e in out["log"][0::2]], [1, 2, 3, None])
        self.assertEqual(out["log"][-1], {"window": W, "dispatched": False, "reason": "window-failed"})
        self.assertEqual((out["window"]["count"], out["window"]["outcome"]), (3, "failed"))
        self.assertEqual(out["success"], {"run_id": "RUN-BR-0545", "checkpoint": "page-4",
                                          "at": "2026-06-14T05:45:00Z"})
        conn = E.open_failures(self.folder() / "crash.sqlite")        # three dispatches, no report reached
        crashed = [E.dispatch_attempt(conn, W, BR, 3) for _ in range(4)]
        conn.close()
        self.assertEqual(crashed[-1], {"window": W, "dispatched": False, "reason": "attempts-exhausted"})
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18(self.folder())
        out = run_18(self.folder(), restart=True)
        self.assertEqual(out["log"][4], {"window": W, "dispatched": True, "attempt": 3})
        self.assertEqual(out["log"][5]["outcome"], "failed")
        self.assertEqual(out["log"][6]["reason"], "window-failed")
        self.assertEqual(out["success"], original["success"])
        self.assertEqual((out["gem"], out["gem_success"]), (original["gem"], original["gem_success"]))

    def test_a_replay(self):
        again = self.assert_replay("b04-18", run_18, D18)
        self.assertEqual(again["window"]["outcome"], "failed")


class TestB04_19(B04Case):
    """B04.19 A persistent failure reaches the operator queue once per route and missed interval."""

    def test_a_original(self):
        out = run_19(self.folder())
        self.assertEqual(out["sealed"], "failed")
        self.assertEqual(out["incidents"][0], {"route": BR, "source": F.BR,
                                               "missed": ["2026-06-14T06:00:00Z", "2026-06-14T06:15:00Z"],
                                               "last_success": "RUN-BR-0545", "reason": "timeout", "occurrences": 1})
        self.assertEqual(len(out["incidents"]), 2)
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19(self.folder())
        out = run_19(self.folder(), repeat=True)
        br = [i for i in out["incidents"] if i["route"] == BR]
        self.assertEqual(len(br), 1)
        self.assertEqual(br[0]["occurrences"], 2)
        self.assertEqual({k: v for k, v in br[0].items() if k != "occurrences"},
                         {k: v for k, v in original["incidents"][0].items() if k != "occurrences"})
        self.assertEqual([i for i in out["incidents"] if i["route"] == GEM],
                         [i for i in original["incidents"] if i["route"] == GEM])

    def test_a_replay(self):
        again = self.assert_replay("b04-19", run_19, D19)
        self.assertEqual(again["incidents"][0]["occurrences"], 1)


class TestB04_20(B04Case):
    """B04.20 Recovery overlaps the last good observation and applies each missed correction once."""

    def test_a_original(self):
        out = run_20()
        rec = out["first"]["recovery"]
        self.assertEqual((rec["from"], rec["to"], rec["covers_last_good"]),
                         ("2026-06-14T05:30:00Z", "2026-06-14T10:00:00Z", True))
        self.assertEqual((rec["applied"], rec["skipped"]), (["CORR-0103-2"], []))
        self.assertEqual(out["first"]["checkpoint"], F.LAST_GOOD)
        self.assertEqual(out["replay"]["recovery"]["applied"], [])
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        original = run_20()
        out = run_20(with_processed=True)
        rec = out["first"]["recovery"]
        self.assertEqual((rec["applied"], rec["skipped"]), (["CORR-0103-2"], ["CORR-0101-1"]))
        self.assertEqual(out["first"]["processed"], original["first"]["processed"])
        self.assertEqual(out["first"]["checkpoint"], original["first"]["checkpoint"])
        self.assertNotIn("CORR-0099-1", rec["applied"] + rec["skipped"])

    def test_a_replay(self):
        again = self.assert_replay("b04-20", run_20, D20)
        self.assertEqual(again["first"]["recovery"]["applied"], ["CORR-0103-2"])


def run_group4(folder, challenge_status=200):
    jobs = R.open_store(folder / "jobs.sqlite")
    R.authorise(jobs, F.RUNNER, F.AUTHORISED_BY)
    R.set_source(jobs, F.BR)
    R.set_source(jobs, F.GEM)
    R.enqueue(jobs, "J-BR-changes-1145", F.BR, "changes", plus(F.T0, minutes=15))
    R.enqueue(jobs, "J-GEM-new-1145", F.GEM, "new", plus(F.T0, minutes=15))
    conn = E.open_failures(folder / "failures.sqlite")
    E.record_success(conn, BR, F.LAST_GOOD["run_id"], F.LAST_GOOD["cursor"], at(F.LAST_GOOD["at"]))
    out = {"first": E.dispatch_attempt(conn, W, BR, 3)}
    run = E.retry_run(BR, [{"status": 503}, {"status": challenge_status, "body": F.CHALLENGE_BODY},
                           {"status": 200, "body": F.OK_BODY}], F.T0)
    out["run"] = {"state": run["state"], "attempts": len(run["attempts"]), "next_retry": run["next_retry"]}
    if run["state"] == "review":
        when = at(run["attempts"][-1]["at"])
        E.enter_review(conn, BR, "access-challenge", when)
        R.set_source(jobs, F.BR, access="challenge-review")
        E.escalate(conn, BR, F.BR, F.T0, plus(F.T0, minutes=15), "access-challenge")
    out["blocked"] = [E.may_request(conn, BR, plus(F.T0, hours=24)), E.dispatch_attempt(conn, W, BR, 3)]
    out["wake"] = R.wake(jobs, F.RUNNER, plus(F.T0, minutes=15))
    out["incidents"] = E.incidents(conn)
    E.clear_review(conn, BR)                                    # operator review done, access confirmed
    out["recovery"] = E.recovery_scan(F.LAST_GOOD, plus(F.T0, hours=4), 1800, ["CORR-0101-1"],
                                      F.corrections(True))["recovery"]
    out["window"] = E.window_state(conn, W)
    jobs.close()
    conn.close()
    return out


class TestGroupB04_4(B04Case):
    """B04-4 An access challenge stops retries, blocks dispatch and opens an operator review."""

    def test_group_scenario(self):
        out = run_group4(self.folder())
        self.assertEqual(out["run"], {"state": "review", "attempts": 2, "next_retry": None})
        self.assertEqual(out["blocked"][0], {"route": BR, "allowed": False, "basis": "review:access-challenge"})
        self.assertEqual(out["blocked"][1], {"window": W, "dispatched": False, "reason": "access-review"})
        self.assertEqual(out["wake"], [{"job": "J-BR-changes-1145", "state": "held", "reason": "access-challenge-review"},
                                       {"job": "J-GEM-new-1145", "state": "dispatched", "reason": None}])
        self.assertEqual([(i["reason"], i["last_success"], i["occurrences"]) for i in out["incidents"]],
                         [("access-challenge", "RUN-BR-0545", 1)])
        self.assertEqual(out["window"]["count"], 1)
        self.assertEqual((out["recovery"]["applied"], out["recovery"]["skipped"]), (["CORR-0103-2"], ["CORR-0101-1"]))
        for status in (429, 503):                       # the same captcha page served with a temporary status
            self.assertEqual(run_group4(self.folder(), challenge_status=status), out)
        self.assert_replay("b04-g4", run_group4, DG4)
