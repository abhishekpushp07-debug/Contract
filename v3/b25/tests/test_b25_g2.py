"""B25 group 2 (Andhra Pradesh): A, B and A-prime runs on synthetic host control, packages, orders and amendments."""
from v3.b25 import andhra as A
from v3.b25 import checks as C
from v3.b25 import fixtures as F
from v3.b25.common import digest
from v3.b25.tests.base import B25Case

D06 = "5da6b788e921cc3b9990604b564341579e829922faa5daac10f6c5068bdc8780"
D07 = "9a5801071018263336097651c9e39d51d4923d4688076b5c928b026702f66bcc"
D08 = "c983d69cec7eedb698391c9887c61d61855bdc8bd985da8963d107d93b413275"
D09 = "5bc971b60f827ba5054c75e522fa86c55234af29b23b9611450ccb1c81829631"
D10 = "e78d39cd6fba4c0127a42c827c4a58efc32a0aec438c81fa4f135cc4e594aae9"
DG2 = "2a19ad110a5cf2fdbf92f8e2040137d3b075550d64502198a655a69e61877a62"


def run_06(sample=None):
    return A.ap_host(F.AP_CONTROL, sample or F.AP_SAMPLE, F.AP_AMENDMENT)


def run_07(telangana=False):
    return A.namespace_packages(F.ap_packages(telangana))


def run_08(extra_school=False):
    return A.supply_order(F.supply_order(extra_school), F.AP_REGISTER)


def run_09(changed_deposit=False):
    return A.district_copy(F.AP_MUNICIPAL, F.district_copies(changed_deposit))


def run_10(drop_second=False):
    return [A.amendment_chain(F.AP_ORIGINAL, F.ap_revisions(drop_second)),
            A.amendment_chain(F.AP_OTHER, F.AP_OTHER_REVISIONS)]


def run_g2():
    return C.group2()


class TestB25_06(B25Case):
    """B25.06 The APGENCO control fixes the AP host; public listing access still needs independent evidence."""

    def test_a_original(self):
        out = run_06()
        self.assertEqual((out["host"], out["host_basis"], out["sample"], out["amendment"]),
                         ("ap-eproc.invalid", "993206", "SYN-AP-1041877", "SYN-AP-1041877-C1"))
        self.assertEqual((out["listing_access"], out["listing_basis"]), ("unverified", None))
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        original = run_06()
        err = self.rejected(run_06, F.AP_CONTROL_AS_SAMPLE)
        self.assertEqual((err.reason, err.detail), ("control-as-sample", {"id": "993206"}))
        self.assertEqual(run_06(), original)
        derived = A.ap_host(F.AP_CONTROL, F.AP_SAMPLE, F.AP_AMENDMENT,
                            {"host": F.AP_HOST, "independent": True, "observed_on": "2026-11-10", "source": "993206"})
        self.assertEqual(derived["listing_access"], "unverified")
        own = A.ap_host(F.AP_CONTROL, F.AP_SAMPLE, F.AP_AMENDMENT,
                        {"host": F.AP_HOST, "independent": True, "observed_on": "2026-11-10", "source": "SYN-OBS-7"})
        self.assertEqual((own["listing_access"], own["host"]), ("observed", original["host"]))

    def test_a_replay(self):
        again = self.assert_replay("b25-06", run_06, D06, between=lambda: run_06(F.AP_CONTROL_AS_SAMPLE))
        self.assertEqual(again["listing_access"], "unverified")


class TestB25_07(B25Case):
    """B25.07 Legacy package numbers are keyed by state, division and year, so a Telangana reuse never joins AP."""

    def test_a_original(self):
        out = run_07()
        self.assertEqual(out["count"], 2)
        self.assertEqual([p["ids"] for p in out["packages"]], [["SYN-AP-PKG-2"], ["SYN-AP-PKG-1", "SYN-AP-PKG-1-COPY"]])
        self.assertEqual(out["shared_codes"], {})
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        original = run_07()
        out = run_07(telangana=True)
        self.assertEqual(out["count"], 3)
        self.assertEqual(out["packages"][:2], original["packages"])
        self.assertEqual((out["packages"][2]["state"], out["packages"][2]["ids"]), ("TS", ["SYN-TS-PKG-9"]))
        self.assertNotEqual(out["packages"][2]["key"], out["packages"][1]["key"])
        self.assertEqual(out["shared_codes"], {"IRR/PKG-23/2008": ["AP", "TS"]})
        err = self.rejected(A.namespace_packages, [dict(F.ap_packages()[0], division="")])
        self.assertEqual((err.reason, err.detail), ("unscoped-legacy-number",
                                                    {"package": "SYN-AP-PKG-1", "missing": "division"}))
        # Undivided-AP numbering: same division label, year and legacy code; only the jurisdiction differs.
        twin = dict(F.ap_packages()[0], id="SYN-TS-PKG-10", state="TS", source="ts-eproc")
        split = A.namespace_packages([F.ap_packages()[0], twin])
        self.assertEqual([(p["state"], p["ids"]) for p in split["packages"]],
                         [("AP", ["SYN-AP-PKG-1"]), ("TS", ["SYN-TS-PKG-10"])])
        self.assertNotEqual(A.package_key(twin), A.package_key(F.ap_packages()[0]))
        self.assertEqual(split["packages"][0]["key"], original["packages"][1]["key"])
        stateless = self.rejected(A.namespace_packages, [dict(F.ap_packages()[0], state="")])
        self.assertEqual((stateless.reason, stateless.detail), ("unscoped-legacy-number",
                                                                {"package": "SYN-AP-PKG-1", "missing": "state"}))

    def test_a_replay(self):
        again = self.assert_replay("b25-07", run_07, D07, between=lambda: run_07(telangana=True))
        self.assertEqual(again["count"], 2)


class TestB25_08(B25Case):
    """B25.08 A school supplies invitation names its contracting body apart from the recipient schools."""

    def test_a_original(self):
        out = run_08()
        self.assertEqual((out["buyer"], out["buyer_kind"], out["recipient_count"]),
                         ("AP-SCHOOL-SUPPLY", "education-supply", 2))
        self.assertEqual({r["role"] for r in out["recipients"]}, {"recipient"})
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original = run_08()
        out = run_08(extra_school=True)
        self.assertEqual((out["buyer"], out["recipient_count"]), ("AP-SCHOOL-SUPPLY", 3))
        self.assertEqual(out["recipients"][:2], original["recipients"])
        self.assertEqual(out["recipients"][2]["school_code"], "SYN-SCH-2803")
        self.assertNotIn(out["buyer"], [r["school_code"] for r in out["recipients"]])
        order = F.supply_order()
        order["annex"][1]["school_code"] = ""
        err = self.rejected(A.supply_order, order, F.AP_REGISTER)
        self.assertEqual((err.reason, err.detail["school"]), ("recipient-without-code", "Synthetic Model School Kurnool"))

    def test_a_replay(self):
        again = self.assert_replay("b25-08", run_08, D08, between=lambda: run_08(extra_school=True))
        self.assertEqual(again["recipient_count"], 2)


class TestB25_09(B25Case):
    """B25.09 District reposts are read against the municipal invitation's terms and ID; a copy that differs is held."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual((out["local_id"], out["issuer"], out["terms"]["emd"]),
                         ("SYN-VJA-MC/ENG/2026-27/18", "AP-MC-VJA", 150000))
        self.assertEqual([c["status"] for c in out["copies"]], ["consistent", "consistent"])
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        original = run_09()
        out = run_09(changed_deposit=True)
        self.assertEqual(out["terms"], original["terms"])
        self.assertEqual(out["copies"][0], {"board": "district-ntr", "local_id": "SYN-VJA-MC/ENG/2026-27/18",
                                            "diffs": ["emd"], "status": "differs-held"})
        self.assertEqual(out["copies"][1], original["copies"][1])
        renumbered = [dict(F.district_copies()[0], local_id="SYN-NTR-DIST/ENG/2026-27/18")]
        err = self.rejected(A.district_copy, F.AP_MUNICIPAL, renumbered)
        self.assertEqual((err.reason, err.detail["board"]), ("copy-local-id-mismatch", "district-ntr"))

    def test_a_replay(self):
        again = self.assert_replay("b25-09", run_09, D09, between=lambda: run_09(changed_deposit=True))
        self.assertEqual(again["terms"]["emd"], 150000)


class TestB25_10(B25Case):
    """B25.10 A missing intermediate Andhra revision leaves a visible break even with the latest available."""

    def test_a_original(self):
        main, other = run_10()
        self.assertEqual((main["latest"], main["verified_through"], main["complete"], main["breaks"]),
                         ("SYN-AP-1041877-C3", "SYN-AP-1041877-C3", True, []))
        self.assertEqual(other["complete"], True)
        self.assertEqual(digest(run_10()), D10)

    def test_b_changed(self):
        original = run_10()
        main, other = run_10(drop_second=True)
        self.assertEqual((main["latest"], main["verified_through"], main["complete"]),
                         ("SYN-AP-1041877-C3", "SYN-AP-1041877-C1", False))
        self.assertEqual(main["breaks"], [{"rev": "SYN-AP-1041877-C3", "seq": 3, "cites": "SYN-AP-1041877-C2",
                                           "last_verified": "SYN-AP-1041877-C1", "missing_seq": [2]}])
        self.assertEqual(other, original[1])
        doubled = F.ap_revisions() + [dict(F.ap_revisions()[1], id="SYN-AP-1041877-C2B")]
        self.assertEqual(self.rejected(A.amendment_chain, F.AP_ORIGINAL, doubled).reason, "duplicate-issuer-sequence")

    def test_a_replay(self):
        again = self.assert_replay("b25-10", run_10, D10, between=lambda: run_10(drop_second=True))
        self.assertTrue(again[0]["complete"])


class TestGroupB25_2(B25Case):
    """B25-2 An identical legacy number in Telangana stays a separate package with its own amendment chain."""

    def test_group_check(self):
        out = run_g2()
        self.assertEqual((out["packages"], out["shared_codes"]), (3, {"IRR/PKG-23/2008": ["AP", "TS"]}))
        self.assertEqual(out["chains"], {"AP:SYN-AP-PKG-1": {"latest": "SYN-AP-PKG-1-C2", "complete": True,
                                                             "revisions": 2},
                                         "TS:SYN-TS-PKG-9": {"latest": "SYN-TS-PKG-9-C1", "complete": True,
                                                             "revisions": 1}})
        self.assertEqual((out["host"], out["listing_access"], out["supply_buyer"]),
                         ("ap-eproc.invalid", "unverified", "AP-SCHOOL-SUPPLY"))
        orphan = self.rejected(C.group2, telangana=False)
        self.assertEqual((orphan.reason, orphan.detail), ("revision-without-package", {"rev": "SYN-TS-PKG-9-C1"}))
        self.assert_group_replay("B25-2", run_g2, DG2, between=lambda: C.group2(telangana=False))
