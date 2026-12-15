"""B25 group 3 (Telangana): A, B and A-prime runs on synthetic host rights, intervals, buyers, reposts and filing."""
import copy

from v3.b25 import checks as C
from v3.b25 import fixtures as F
from v3.b25 import telangana as T
from v3.b25.common import digest
from v3.b25.tests.base import B25Case

D11 = "425d1858a5038ad3cc84f2db8cacf0d22ae882e02d5d6bd5f4535ecf8fbef6e3"
D12 = "fe314dc9a677410770d8da2ff1384b077353c3a44fd858f4d35b97428d5e862d"
D13 = "39bf4097e59dfad356db7c14a13928b345c27dafa8d2d9dfe8f3d0150c73b09b"
D14 = "b3e1bf83830c04b44a0408a274bc064bb76cb88fec4e3a1ff92ce80726bab25b"
D15 = "b4fc1348942fee000e1d37c5338a79d4bb5b938bc3f5e82c5273064fd3fc32c3"
DG3 = "301f0918086ed16e3afade050a5a46974cb062635a461a824a87e4755fdcfbbc"


def run_11(grant=True):
    return T.host_listing_rights(F.TS_DIRECTORY, F.ts_terms(grant), F.WHEN)


def run_12(earlier=False):
    return [T.service_intervals(F.ts_service(earlier)), T.service_intervals(F.TS_SERVICE_OTHER)]


def run_13(operator="Synthetic Hyderabad Metro Water Board"):
    return T.industrial_buyer(F.industrial_order(operator), F.TS_ROSTER)


def run_14(outside=False):
    return T.hyderabad_repost(F.HYD_NOTICE, F.hyd_reposts(outside), F.TS_PLACES, F.TS_ROSTER)


def run_15(online=False):
    return T.filing_revision(F.TS_FILING, F.ts_filing_revision(online))


def run_g3():
    return C.group3()


class TestB25_11(B25Case):
    """B25.11 The information site identifies the transaction host without granting reuse of its listings."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual(out["host"], "ts-eproc.invalid")
        self.assertEqual(out["host_basis"], {"directory": "ts-info.invalid", "observed_at": "2026-11-10T06:30:00Z"})
        self.assertEqual(out["reuse"], {"status": "allow", "reason": "granted", "rules": ["R-TS-REUSE"],
                                        "snapshot": "ts-eproc-terms"})
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        out = run_11(grant=False)
        self.assertEqual((out["host"], out["host_basis"]), (original["host"], original["host_basis"]))
        self.assertEqual(out["reuse"], {"status": "pending", "reason": "no_grant", "rules": [],
                                        "snapshot": "ts-eproc-terms"})
        self.assertEqual(F.ts_terms(grant=False)["snapshots"][0], F.INFO_SNAPSHOT)
        self.assertEqual(F.INFO_SNAPSHOT["rules"][0]["path"], "/")
        undated = dict(F.TS_DIRECTORY, observed_at="")
        self.assertEqual(self.rejected(T.host_listing_rights, undated, F.ts_terms(), F.WHEN).reason,
                         "undated-or-hostless-directory-link")

    def test_a_replay(self):
        again = self.assert_replay("b25-11", run_11, D11, between=lambda: run_11(grant=False))
        self.assertEqual(again["reuse"]["status"], "allow")


class TestB25_12(B25Case):
    """B25.12 A service contract keeps its performance period apart from its bid submission window."""

    def test_a_original(self):
        out, other = run_12()
        self.assertEqual(out["performance"], {"start": "2027-01-01", "end": "2027-12-31", "days": 365})
        self.assertEqual(out["submission"], {"opens": "2026-11-12T10:00:00+05:30",
                                             "closes": "2026-11-26T17:00:00+05:30"})
        self.assertEqual(other["performance"]["days"], 365)
        self.assertEqual(digest(run_12()), D12)

    def test_b_changed(self):
        original = run_12()
        out, other = run_12(earlier=True)
        self.assertEqual(out["performance"], {"start": "2026-12-01", "end": "2027-12-31", "days": 396})
        self.assertEqual(out["submission"], original[0]["submission"])
        self.assertEqual(other, original[1])
        missing = dict(F.ts_service(), submission_table={"bid_open": "2026-11-12T10:00:00+05:30"})
        err = self.rejected(T.service_intervals, missing)
        self.assertEqual((err.reason, err.detail), ("no-submission-window", {"contract": "SYN-TS-SRV/2026-27/77"}))

    def test_a_replay(self):
        again = self.assert_replay("b25-12", run_12, D12, between=lambda: run_12(earlier=True))
        self.assertEqual(again[0]["performance"]["start"], "2027-01-01")


class TestB25_13(B25Case):
    """B25.13 An industrial water project follows the signing infrastructure buyer, not the operating water board."""

    def test_a_original(self):
        out = run_13()
        self.assertEqual((out["buyer"], out["buyer_kind"], out["operator"], out["operator_kind"]),
                         ("TS-IIC", "infrastructure", "TS-HMWB", "water"))
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        out = run_13("Synthetic Telangana Rural Water Board")
        self.assertEqual((out["buyer"], out["buyer_kind"], out["operator"]), ("TS-IIC", "infrastructure", "TS-RWB"))
        self.assertEqual(out["order"], original["order"])
        self.assertEqual(run_13(), original)
        err = self.rejected(T.industrial_buyer, dict(F.industrial_order(), signatory="Chief Engineer, Unknown Body"),
                            F.TS_ROSTER)
        self.assertEqual((err.reason, err.detail), ("unregistered-signatory", {"name": "Unknown Body"}))

    def test_a_replay(self):
        again = self.assert_replay("b25-13", run_13, D13,
                                   between=lambda: run_13("Synthetic Telangana Rural Water Board"))
        self.assertEqual(again["buyer"], "TS-IIC")


class TestB25_14(B25Case):
    """B25.14 A Hyderabad authority's district repost keeps the authority and the real worksite as separate fields."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual((out["authority"], out["worksite_districts"]), ("TS-HDA", ["TS-D-RRD"]))
        self.assertEqual([(r["board"], r["in_work_district"]) for r in out["reposts"]],
                         [("district-rangareddy", True), ("hyderabad-civic", False)])
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14()
        out = run_14(outside=True)
        self.assertEqual((out["authority"], out["worksite_districts"]),
                         (original["authority"], original["worksite_districts"]))
        self.assertEqual(out["reposts"][0], {"board": "district-nalgonda", "board_district": "TS-D-NLG",
                                             "in_work_district": False})
        self.assertEqual(out["reposts"][1], original["reposts"][1])
        err = self.rejected(T.hyderabad_repost, dict(F.HYD_NOTICE, site_schedule=["Atlantis"]), F.hyd_reposts(),
                            F.TS_PLACES, F.TS_ROSTER)
        self.assertEqual((err.reason, err.detail["place"]), ("unknown-site-place", "Atlantis"))

    def test_a_replay(self):
        again = self.assert_replay("b25-14", run_14, D14, between=lambda: run_14(outside=True))
        self.assertEqual(again["authority"], "TS-HDA")


class TestB25_15(B25Case):
    """B25.15 Revised filing instructions change the channel and keep the deadline unless explicitly extended."""

    def test_a_original(self):
        out = run_15()
        self.assertEqual((out["filing"]["channel"], out["filing"]["address"], out["closes"], out["deadline"]),
                         ("postal", "Synthetic R and B Circle Office, Room 12", "2026-11-28T15:00:00+05:30",
                          "carried-forward"))
        self.assertEqual((out["amended"], out["carried"]), (["address"], ["channel"]))
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        before = copy.deepcopy(F.TS_FILING)
        out = run_15(online=True)
        self.assertEqual((out["filing"]["channel"], out["closes"], out["deadline"], out["amended"]),
                         ("online", "2026-11-28T15:00:00+05:30", "carried-forward", ["channel"]))
        self.assertEqual(F.TS_FILING, before)
        other = T.filing_revision(F.TS_FILING_OTHER, {"rev": "SYN-TS-RNB-32-C0", "clause": {}})
        self.assertEqual((other["filing"]["channel"], other["closes"]), ("postal", "2026-11-29T15:00:00+05:30"))
        silent = {"rev": "SYN-TS-RNB-31-C2", "clause": {"channel": "online", "closes": "2026-12-05T15:00:00+05:30"}}
        self.assertEqual(self.rejected(T.filing_revision, F.TS_FILING, silent).reason, "unflagged-deadline-change")
        extended = T.filing_revision(F.TS_FILING, dict(silent, extends=True))
        self.assertEqual((extended["closes"], extended["deadline"]), ("2026-12-05T15:00:00+05:30", "extended"))

    def test_a_replay(self):
        again = self.assert_replay("b25-15", run_15, D15, between=lambda: run_15(online=True))
        self.assertEqual(again["filing"]["channel"], "postal")


class TestGroupB25_3(B25Case):
    """B25-3 AP and TS feeds share a listing format, yet each host's reuse grant is decided and applied on its own."""

    def test_group_check(self):
        out = run_g3()
        self.assertTrue(out["shared_format"])
        self.assertEqual((out["ts_host"], out["ts_reuse"], out["ts_feed"]), ("ts-eproc.invalid", "no_grant",
                                                                            ["pending", False]))
        self.assertEqual((out["ap_feed"], out["available"]), (["allow", 2], ["ap-eproc-feed", "kppp-feed"]))
        self.assertEqual((out["buyer"], out["authority"], out["channel"], out["closes"]),
                         ("TS-IIC", "TS-HDA", "online", "2026-11-28T15:00:00+05:30"))
        granted = C.group3(ts_grant=True)
        self.assertEqual((granted["ts_reuse"], granted["ts_feed"]), ("granted", ["allow", True]))
        self.assertEqual(granted["ap_feed"], out["ap_feed"])
        self.assert_group_replay("B25-3", run_g3, DG3, between=lambda: C.group3(ts_grant=True))
