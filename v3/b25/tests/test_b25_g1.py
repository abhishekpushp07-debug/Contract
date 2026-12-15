"""B25 group 1 (Karnataka): A, B and A-prime runs on synthetic KPPP, legacy, depot, civic and extension inputs."""
from v3.b25 import checks as C
from v3.b25 import fixtures as F
from v3.b25 import karnataka as K
from v3.b25.common import digest
from v3.b25.tests.base import B25Case

D01 = "550fba22c868bd105bd9ff9b1e82b6c0c6133ac4ace0be1855e8406d01b854bc"
D02 = "61be081be0b494a6f92775221f5243e7ec82145d0accc462959a3a970095bfb9"
D03 = "06644d53cb49e6bc2b5cb9cff92d6257ca318e1b09a6bc1c3e3e4a00da152dd1"
D04 = "0a5cc584dcf7692e1472fb1bd824e1ff5998f23062f1ba4d612add2e60773709"
D05 = "10e4b7102d1dc6b3b516029a798f1e57a04f8524883aafe79aaf2152ab38d6fa"
DG1 = "9e305b4ee25b3adb12b8b026807ce973c9111ec08c971f5993d97bb634a67c1a"


def run_01(shell=False):
    return K.route_matrix(F.KA_ROUTES, F.ka_records(shell), F.WINDOW)


def run_02(drop_zero=False):
    return K.kppp_match(F.kppp_extract(drop_zero), F.KA_INVITATIONS)


def run_03(provider="Synthetic Hassan City Water Board"):
    return [K.depot_contract(F.depot_notice(provider), F.KA_REGISTER), K.depot_contract(F.WATER_NOTICE, F.KA_REGISTER)]


def run_04(mandya=False):
    return K.civic_index(F.civic_entries(mandya))


def run_05(legacy=False):
    return K.extension_status(F.KA_TENDERS, F.ka_proposals(legacy))


def run_g1():
    return C.group1()


class TestB25_01(B25Case):
    """B25.01 Only a dated invitation credits a current route; a portal shell plus an old archive leaves PWD legacy."""

    def test_a_original(self):
        out = run_01()
        self.assertEqual([(r["route"], r["credit"], r["evidence"]) for r in out["rows"]],
                         [("KA-R1", "current", "SYN-KPPP-2026-PWD-0418"), ("KA-R2", "current", "SYN-KPPP-2026-RDPR-0233"),
                          ("KA-R3", "legacy-only", "2024-03-31"), ("KA-R4", "current", "SYN-BWSSB/CE/2026-27/41")])
        self.assertEqual((out["current_coverage"], out["legacy_only"]), (["KA-BWSSB", "KA-PWD", "KA-RDPR"], []))
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01()
        out = run_01(shell=True)
        self.assertEqual((out["rows"][0]["credit"], out["rows"][0]["evidence"], out["rows"][0]["reason"]),
                         ("none", None, "application-shell-only"))
        self.assertEqual((out["current_coverage"], out["legacy_only"]), (["KA-BWSSB", "KA-RDPR"], ["KA-PWD"]))
        self.assertEqual(out["rows"][1:], original["rows"][1:])
        self.assertEqual(F.ka_records(shell=True)[0]["published_on"], "2026-11-04")
        self.assertTrue(F.ka_records(shell=True)[2]["complete"])
        deep = [{"route": "KA-R1", "kind": "app-shell", "tender_id": "SYN-KPPP-2026-PWD-0418",
                 "published_on": "2026-11-04"}] + F.ka_records()[1:]
        framed = K.route_matrix(F.KA_ROUTES, deep, F.WINDOW)
        self.assertEqual((framed["rows"][0]["credit"], framed["rows"][0]["evidence"], framed["rows"][0]["reason"]),
                         ("none", None, "application-shell-only"))
        self.assertEqual((framed["current_coverage"], framed["legacy_only"]), (["KA-BWSSB", "KA-RDPR"], ["KA-PWD"]))
        stale = [dict(F.ka_records()[0], published_on="2026-10-02")] + F.ka_records()[1:]
        late = K.route_matrix(F.KA_ROUTES, stale, F.WINDOW)
        self.assertEqual(late["rows"][0]["reason"], "no-dated-invitation-in-window")
        bad = [dict(F.KA_ROUTES[2], period="current")] + F.KA_ROUTES[:2]
        err = self.rejected(K.route_matrix, bad, [], F.WINDOW)
        self.assertEqual((err.reason, err.detail), ("period-system-mismatch", {"route": "KA-R3"}))

    def test_a_replay(self):
        again = self.assert_replay("b25-01", run_01, D01, between=lambda: run_01(shell=True))
        self.assertEqual(again["current_coverage"], ["KA-BWSSB", "KA-PWD", "KA-RDPR"])


class TestB25_02(B25Case):
    """B25.02 Each permitted KPPP row is joined by tender ID and must agree on buyer, printed package and IST close."""

    def test_a_original(self):
        out = run_02()
        self.assertEqual(out["matched"], ["SYN-KPPP-2026-PWD-0418", "SYN-KPPP-2026-RDPR-0233"])
        self.assertEqual((out["rows"][0]["buyer"], out["rows"][0]["package"], out["rows"][0]["closes"]),
                         ("KA-PWD-DIV-HSN", "PWD/HSN/2026-27/007", "2026-11-25T17:00:00+05:30"))
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02()
        out = run_02(drop_zero=True)
        row = out["rows"][0]
        self.assertEqual((row["status"], row["mismatch"], row["package"], row["invitation_package"]),
                         ("mismatch", ["package"], "PWD/HSN/2026-27/07", "PWD/HSN/2026-27/007"))
        self.assertEqual(out["matched"], ["SYN-KPPP-2026-RDPR-0233"])
        self.assertEqual(out["rows"][1], original["rows"][1])
        other_buyer = K.kppp_match([dict(F.kppp_extract()[0], buyer="KA-PWD-DIV-MYS")] + F.kppp_extract()[1:],
                                   F.KA_INVITATIONS)
        self.assertEqual((other_buyer["rows"][0]["status"], other_buyer["rows"][0]["mismatch"]),
                         ("mismatch", ["buyer"]))
        self.assertEqual(other_buyer["rows"][1], original["rows"][1])
        early = K.kppp_match([dict(F.kppp_extract()[0], closes="2026-11-25T16:00:00+05:30")] + F.kppp_extract()[1:],
                             F.KA_INVITATIONS)
        self.assertEqual((early["rows"][0]["status"], early["rows"][0]["mismatch"]), ("mismatch", ["closes"]))
        self.assertEqual((early["matched"], early["rows"][1]), (["SYN-KPPP-2026-RDPR-0233"], original["rows"][1]))
        utc = [dict(F.kppp_extract()[0], closes="2026-11-25T11:30:00+00:00")] + F.kppp_extract()[1:]
        err = self.rejected(K.kppp_match, utc, F.KA_INVITATIONS)
        self.assertEqual((err.reason, err.detail["tender"]), ("non-local-close", "SYN-KPPP-2026-PWD-0418"))
        unpermitted = [dict(F.kppp_extract()[0], permitted=False)]
        self.assertEqual(self.rejected(K.kppp_match, unpermitted, F.KA_INVITATIONS).reason, "extract-not-permitted")

    def test_a_replay(self):
        again = self.assert_replay("b25-02", run_02, D02, between=lambda: run_02(drop_zero=True))
        self.assertEqual(len(again["matched"]), 2)


class TestB25_03(B25Case):
    """B25.03 A depot water contract follows the transport body that signs it, whichever utility serves it."""

    def test_a_original(self):
        depot, water = run_03()
        self.assertEqual((depot["buyer"], depot["buyer_kind"], depot["roles"]),
                         ("KA-TRANSPORT", "transport", {"depot": "SYN-DEPOT-HSN-07", "utility": "KA-WATER-HSN"}))
        self.assertEqual(water["buyer"], "KA-WATER-HSN")
        self.assertEqual(digest(run_03()), D03)

    def test_b_changed(self):
        original = run_03()
        depot, water = run_03("Synthetic Karnataka Urban Water Board")
        self.assertEqual((depot["buyer"], depot["roles"]["utility"], depot["roles"]["depot"]),
                         ("KA-TRANSPORT", "KA-WATER-KUWS", "SYN-DEPOT-HSN-07"))
        self.assertEqual(water, original[1])
        err = self.rejected(K.depot_contract, dict(F.depot_notice(), contracting_party=""), F.KA_REGISTER)
        self.assertEqual(err.reason, "no-contracting-party")

    def test_a_replay(self):
        again = self.assert_replay("b25-03", run_03, D03,
                                   between=lambda: run_03("Synthetic Karnataka Urban Water Board"))
        self.assertEqual(again[0]["buyer"], "KA-TRANSPORT")


class TestB25_04(B25Case):
    """B25.04 District-board copies of a Bengaluru civic notice attach to the original and add nothing to its count."""

    def test_a_original(self):
        out = run_04()
        self.assertEqual(out["counts"], {"KA-BLR-CIVIC": 2, "KA-MYS-CIVIC": 1})
        self.assertEqual([(n["original"], n["copies"]) for n in out["notices"]],
                         [("SYN-CIV-1", ["district-tumakuru"]), ("SYN-CIV-2", []), ("SYN-CIV-4", [])])
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        out = run_04(mandya=True)
        self.assertEqual(out["counts"], original["counts"])
        self.assertEqual(out["notices"][0]["copies"], ["district-mandya", "district-tumakuru"])
        self.assertEqual(out["notices"][1:], original["notices"][1:])
        self.assertEqual(out["held"], [])
        unverified = F.civic_entries() + [dict(F.civic_entries(True)[4], verified=False)]
        held = K.civic_index(unverified)
        self.assertEqual((held["held"], held["counts"]),
                         ([{"notice": "SYN-CIV-5", "reason": "unverified-copy"}], original["counts"]))

    def test_a_replay(self):
        again = self.assert_replay("b25-04", run_04, D04, between=lambda: run_04(mandya=True))
        self.assertEqual(again["counts"]["KA-BLR-CIVIC"], 2)


class TestB25_05(B25Case):
    """B25.05 A deadline change seen only in the old archive is held; the KPPP close stays as issued, unconfirmed."""

    def test_a_original(self):
        out = run_05()
        self.assertEqual(out["SYN-KPPP-2026-PWD-0418"], {"deadline": "2026-12-02T17:00:00+05:30",
                                                         "applied": ["SYN-CORR-0418-1"], "pending": [],
                                                         "status": "confirmed"})
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05()
        out = run_05(legacy=True)
        self.assertEqual(out["SYN-KPPP-2026-PWD-0418"],
                         {"deadline": "2026-11-25T17:00:00+05:30", "applied": [], "status": "unconfirmed",
                          "pending": [{"proposal": "SYN-EXT-0418", "proposed": "2026-12-02T17:00:00+05:30",
                                       "reason": "legacy-archive-only"}]})
        self.assertEqual(out["SYN-KPPP-2026-RDPR-0233"], original["SYN-KPPP-2026-RDPR-0233"])
        stray = [dict(F.ka_proposals()[0], tender_id="SYN-KA-LEGACY-2019-0418")]
        err = self.rejected(K.extension_status, F.KA_TENDERS, stray)
        self.assertEqual((err.reason, err.detail["tender"]), ("not-current-tender", "SYN-KA-LEGACY-2019-0418"))

    def test_a_replay(self):
        again = self.assert_replay("b25-05", run_05, D05, between=lambda: run_05(legacy=True))
        self.assertEqual(again["SYN-KPPP-2026-PWD-0418"]["status"], "confirmed")


class TestGroupB25_1(B25Case):
    """B25-1 With a portal shell and an archive-only extension, the legacy system never stands in for KPPP service."""

    def test_group_check(self):
        out = run_g1()
        self.assertEqual((out["current_service"], out["legacy_only"], out["archive_credit"]),
                         (["KA-BWSSB", "KA-RDPR"], ["KA-PWD"], ["legacy-only"]))
        self.assertEqual(out["pwd_route"], "application-shell-only")
        self.assertEqual((out["deadline"], out["deadline_status"]), ("2026-11-25T17:00:00+05:30", "unconfirmed"))
        self.assertEqual((out["depot_buyer"], out["civic_counts"]), ("KA-TRANSPORT", {"KA-BLR-CIVIC": 2,
                                                                                      "KA-MYS-CIVIC": 1}))
        live = C.group1(shell=False, legacy_extension=False)
        self.assertEqual((live["current_service"], live["deadline_status"]),
                         (["KA-BWSSB", "KA-PWD", "KA-RDPR"], "confirmed"))
        self.assertEqual(live["archive_credit"], out["archive_credit"])
        self.assert_group_replay("B25-1", run_g1, DG1,
                                 between=lambda: C.group1(shell=False, legacy_extension=False))
