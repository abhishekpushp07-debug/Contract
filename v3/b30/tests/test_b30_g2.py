"""B30 group 2 (freshness policy): A, B and A-prime runs on age budgets, search lag, badges, windows, verified time."""
from v3.b30 import ages as A
from v3.b30 import fixtures as F
from v3.b30.common import diff, digest, review_record
from v3.b30.tests.base import B30Case

D06 = "c3fbd97f8d44b9a7d5a1f06e71164a6ddf5a764f1ad7c71fd0ff69b88498fe1b"
D07 = "bddc0459980ce94fc41580c27153f4fe2bfc8ae5150f334d62888575f6fa453a"
D08 = "0bb9e64d68f3e9c6ab515e8b4ef8f6ccd78553a227daba53777ab59b4095194c"
D09 = "9bf9898efb9cb57411e635742c2f79d9c8729d0a3fbee964a9d3da19b8382280"
D10 = "19f01fd85f7fd6acdb34f7a28ddf15a7c43c790d4e44f822106b05fcd96d0cfe"
DG2 = "d420120af7b5d5f19148f48d729cf2595dbfb0ee7e43f46e2a4cb70304a50f16"
EXPIRY = "2026-12-10T05:30:00Z"


def run_06(advance=False):
    return A.age_budgets(F.age_checks(advance), F.BUDGETS, F.t("10:45" if advance else "10:20"))


def run_07(drop=False, edition=None):
    return A.search_lag(edition or F.LAG_EDITION, F.lag_results(drop), 30)


def run_08(display_at="2026-12-10T05:20:00Z"):
    return [A.render_card(F.card(), display_at),
            A.render_card(F.card("SYN-N-CPWD-57", "2026-12-10T06:30:00Z"), display_at)]


def run_09(catch_up=False):
    return A.window_log(F.schedule(), F.runs(catch_up), F.t("10:05"))


def run_10(failed_retry=False):
    checks = F.verify_checks(failed_retry)
    return [A.last_verified(checks, F.CPWD, "IST"), A.last_verified(checks, F.GEM_SRC, "UTC")]


def run_g2(failures=True):
    return A.group_check(F.g2_fixture(failures))


class TestB30_06(B30Case):
    """B30.06 A fresh invitation check leaves the overdue correction channel stale under its own limit."""

    def test_a_original(self):
        out = run_06()
        self.assertEqual({k: v["state"] for k, v in out[F.CPWD].items()},
                         {"notices": "fresh", "files": "fresh", "changes": "fresh"})
        self.assertEqual(out[F.CPWD]["changes"]["expires_at"], "2026-12-10T05:00:00Z")
        self.assertEqual(out[F.CPWD]["notices"]["age_minutes"], 20)
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        original = run_06()
        out = run_06(advance=True)
        cpwd = out[F.CPWD]
        self.assertEqual((cpwd["notices"]["state"], cpwd["notices"]["check"], cpwd["notices"]["last_success"]),
                         ("fresh", "c7", "2026-12-10T05:15:00Z"))
        self.assertEqual((cpwd["changes"]["state"], cpwd["changes"]["check"], cpwd["changes"]["age_minutes"]),
                         ("stale", "c3", 45))
        self.assertEqual(cpwd["files"]["state"], "fresh")
        for kind in A.CLASSES:
            for field in ("last_success", "check", "limit_minutes", "expires_at", "state"):
                self.assertEqual(out[F.RAIL][kind][field], original[F.RAIL][kind][field])

    def test_a_replay(self):
        again = self.assert_replay("b30-06", run_06, D06)
        self.assertEqual(again[F.CPWD]["changes"]["state"], "fresh")


class TestB30_07(B30Case):
    """B30.07 Search lag is recorded only on a measurable edition; publish-to-search stays pending without both times."""

    def test_a_original(self):
        out = run_07()
        self.assertTrue(out["measurable"])
        self.assertEqual([(r["id"], r["collection"], r["discovery_to_search"], r["publish_to_search"], r["target"])
                          for r in out["rows"]],
                         [("SYN-CPWD-NIT-41", 24, 13, 37, "over-target"), ("SYN-CPWD-NIT-42", 7, 8, 15, "met"),
                          ("SYN-CPWD-NIT-43", None, 8, None, "pending")])
        self.assertEqual(out["production"], {"ids": ["SYN-CPWD-NIT-44"], "status": "separate-not-measured"})
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        original = run_07()
        out = run_07(drop=True)
        self.assertEqual(out["rows"][0], {"id": "SYN-CPWD-NIT-41", "discovery_to_search": 13, "collection": None,
                                          "publish_to_search": None, "target": "pending",
                                          "pending": "issuer-time-missing"})
        self.assertEqual(out["rows"][1:], original["rows"][1:])
        self.assertEqual(out["production"], original["production"])
        early = run_07(edition={"id": F.LAG_EDITION["id"], "after": ["R27"]})
        self.assertEqual((early["measurable"], early["missing"], early["rows"]), (False, ["R29"], []))

    def test_a_replay(self):
        again = self.assert_replay("b30-07", run_07, D07)
        self.assertEqual(len(again["rows"]), 3)


class TestB30_08(B30Case):
    """B30.08 One second past verification expiry the live badge goes; dated facts and official links stay."""

    def test_a_original(self):
        out = run_08()
        self.assertEqual([(c["id"], c["live"]) for c in out], [("SYN-N-CPWD-41", True), ("SYN-N-CPWD-57", True)])
        self.assertEqual(out[0]["links"], [{"label": "Official notice", "url": "https://cpwd-etender.invalid/nit/41.pdf"}])
        self.assertEqual([f["as_of"] for f in out[0]["facts"]], ["2026-12-10", "2026-12-08"])
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original = run_08()
        self.assertTrue(run_08(EXPIRY)[0]["live"])
        out = run_08("2026-12-10T05:30:01Z")
        self.assertEqual((out[0]["live"], out[0]["badge"]), (False, None))
        self.assertEqual(out[0]["facts"], original[0]["facts"])
        self.assertEqual(out[0]["links"], original[0]["links"])
        self.assertEqual(out[1], original[1])

    def test_a_replay(self):
        again = self.assert_replay("b30-08", run_08, D08)
        self.assertTrue(again[0]["live"])


class TestB30_09(B30Case):
    """B30.09 A successful catch-up after a runner sleep keeps the missed window and its reason."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual([(w["window"], w["status"], w["reason"]) for w in out["windows"]],
                         [("W1", "on-time", None), ("W2", "on-time", None), ("W3", "missed", "runner-sleep"),
                          ("W4", "on-time", None)])
        self.assertEqual(out["missed"], ["W3"])
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        original = run_09()
        out = run_09(catch_up=True)
        w3 = out["windows"][2]
        self.assertEqual((w3["status"], w3["run"], w3["reason"]), ("missed-recovered", "R3", "runner-sleep"))
        self.assertEqual(w3["recoveries"], [{"run": "R3c", "at": F.t("09:50"), "outcome": "ok",
                                             "linked_missed_run": "R3", "linked_reason": "runner-sleep"}])
        self.assertEqual((out["missed"], out["recovered"]), (["W3"], ["W3"]))
        for i in (0, 1, 3):
            self.assertEqual(out["windows"][i], original["windows"][i])
        stray = F.runs() + [{"run": "R1c", "recovers": "W1", "at": F.t("09:55"), "outcome": "ok"}]
        err = self.rejected(A.window_log, F.schedule(), stray, F.t("10:05"))
        self.assertEqual((err.reason, err.detail), ("recovery-without-missed-run", {"run": "R1c", "window": "W1"}))

    def test_a_replay(self):
        again = self.assert_replay("b30-09", run_09, D09)
        self.assertEqual(again["recovered"], [])


class TestB30_10(B30Case):
    """B30.10 A failed later retry keeps the last verified instant, its source zone and the IST view."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual(out[0], {"source": F.CPWD, "verified_at": "2026-12-10T04:30:00Z", "source_zone": "IST",
                                  "source_local": "2026-12-10 10:00 IST", "ist": "10 Dec 2026, 10:00 IST",
                                  "failed_since": []})
        self.assertEqual((out[1]["source_local"], out[1]["ist"]), ("2026-12-10 04:10 UTC", "10 Dec 2026, 09:40 IST"))
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        original = run_10()
        out = run_10(failed_retry=True)
        for field in ("verified_at", "source_zone", "source_local", "ist"):
            self.assertEqual(out[0][field], original[0][field])
        self.assertEqual(out[0]["failed_since"], ["v3"])
        self.assertEqual(out[1], original[1])

    def test_a_replay(self):
        again = self.assert_replay("b30-10", run_10, D10)
        self.assertEqual(again[0]["failed_since"], [])


class TestGroupB30_2(B30Case):
    """B30-2 Fetch errors leave every source age pinned to its last good check."""

    def test_group_check(self):
        quiet = run_g2(failures=False)
        out = run_g2()
        self.assertEqual(out["ages"], quiet["ages"])
        self.assertEqual({k: v["check"] for k, v in out["ages"][F.CPWD].items()},
                         {"notices": "g1", "files": "g2", "changes": "g3"})
        self.assertEqual({k: v["state"] for k, v in out["ages"][F.CPWD].items()},
                         {"notices": "stale", "files": "fresh", "changes": "stale"})
        self.assertEqual((out["card"]["live"], out["card"]["links"]), (False, quiet["card"]["links"]))
        self.assertEqual(out["verified"]["verified_at"], quiet["verified"]["verified_at"])
        self.assertEqual(out["verified"]["failed_since"], ["g4", "g5", "g6"])
        self.assertEqual([(w["window"], w["reason"]) for w in out["windows"]["windows"] if w["status"] == "missed"],
                         [("W2", "timeout"), ("W3", "http-error"), ("W4", "login-shell")])
        self.assertEqual(sorted(diff(quiet, out)), ["verified", "windows"])
        self.assertEqual(review_record("B30-2", quiet, out)["changed"], ["verified", "windows"])
        again = self.assert_replay("b30-g2", run_g2, DG2)
        self.assertEqual(again["lag"]["rows"][0]["publish_to_search"], 37)
