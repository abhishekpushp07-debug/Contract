"""B27 group 1 (Assam): A, B and A-prime runs on synthetic samples, notices, contracts, councils and amendments."""
from v3.b27 import assam as A
from v3.b27 import checks as C
from v3.b27 import fixtures as F
from v3.b27.common import digest
from v3.b27.tests.base import B27Case

D01 = "db6d4f3562a6839ab7e2dbdbb66ea6dbaa98a0bdab3caded798a5b71e32cadfa"
D02 = "64194545d74a1d52e2328c7090f9cb6705e3783d3dc8b05afe34ff773762f4e1"
D03 = "d91bcf80dce2fdeabf297b5e23ceadbcffdee05d9843e4343bd163dd13034c8c"
D04 = "98e119962ccd5bd79764addf8e557f90ad6751076031afbd2cd35768145d9a66"
D05 = "2cef757f124c2cb64ea5ba7ddbcd8f240781037671944d5cb8837e7249d9fa5d"
DG1 = "ddbc34aa80f3347cfce7882ea5052d5e78170415ca9425842cbffeb168f98065"


def run_01(late=False):
    return A.index_misses(A.freeze_sample(F.AS_SAMPLE, F.WINDOW, F.AS_FROZEN_ON), F.as_index(late))


def run_02(warning=False):
    return A.flood_control(F.embankment_notices(warning), F.AS_OF)


def run_03(utility=False):
    return A.contract_pairs(F.drain_documents(utility), F.AS_REGISTER)


def run_04(mirror=False):
    return [A.attribute(F.council_observation(mirror), F.AS_REGISTER, F.AS_BOARDS),
            A.attribute(F.DISTRICT_OBSERVATION, F.AS_REGISTER, F.AS_BOARDS)]


def run_05(year_digit="৬"):
    return A.resolve_amendment(F.as_amendment(year_digit), F.AS_TENDERS)


def run_g1():
    return C.group1()


class TestB27_01(B27Case):
    """B27.01 A department board notice with no state index match inside the sample window is logged as missed."""

    def test_a_original(self):
        out = run_01()
        self.assertEqual([(r["id"], r["status"], r["reason"]) for r in out["rows"]],
                         [("AS-S1", "listed", None), ("AS-S2", "listed", None), ("AS-S3", "miss", "absent-from-index")])
        self.assertEqual((out["sampled"], out["misses"], out["miss_count"]), (3, ["AS-S3"], 1))
        self.assertEqual(out["rows"][1]["listed_on"], "2026-11-30")
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01()
        out = run_01(late=True)
        self.assertEqual(out["rows"][1], {"id": "AS-S2", "department": "AS-PWRD", "ref": "SYN/PWRD/EE-JRT/2026-27/58",
                                          "status": "miss", "listed_on": None, "reason": "index-entry-after-cutoff"})
        self.assertEqual((out["misses"], out["miss_count"]), (["AS-S2", "AS-S3"], 2))
        self.assertEqual([out["rows"][0], out["rows"][2]], [original["rows"][0], original["rows"][2]])
        self.assertEqual(out["sample_digest"], original["sample_digest"])
        stray = dict(F.AS_SAMPLE[0], published_on="2026-12-02")
        err = self.rejected(A.freeze_sample, [stray], F.WINDOW, F.AS_FROZEN_ON)
        self.assertEqual((err.reason, err.detail), ("sample-outside-window", {"row": "AS-S1",
                                                                             "published_on": "2026-12-02"}))
        frozen = A.freeze_sample(F.AS_SAMPLE, F.WINDOW, F.AS_FROZEN_ON)
        frozen["rows"] = frozen["rows"][:2]
        self.assertEqual(self.rejected(A.index_misses, frozen, F.as_index()).reason, "sample-changed-after-freeze")

    def test_a_replay(self):
        again = self.assert_replay("b27-01", run_01, D01, between=lambda: run_01(late=True))
        self.assertEqual(again["misses"], ["AS-S3"])


class TestB27_02(B27Case):
    """B27.02 Bid terms and open status make an embankment notice flood work; warnings stay out of tallies."""

    def test_a_original(self):
        out = run_02()
        self.assertEqual(out["counts"], {"procurement": 3, "flood_control": 1})
        self.assertEqual(out["eligible"], ["AS-E1"])
        self.assertEqual([(r["id"], r["open"], r["purpose"]) for r in out["procurement"]],
                         [("AS-E1", True, "flood-control"), ("AS-E2", False, "flood-control"), ("AS-E4", True, None)])
        self.assertEqual(out["excluded"], [])
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02()
        out = run_02(warning=True)
        self.assertEqual(out["excluded"], [{"id": "AS-E3", "reason": "no-request-for-offers"}])
        self.assertEqual(out["counts"], original["counts"])
        self.assertEqual(out["procurement"], original["procurement"])
        self.assertIn("embankment", F.embankment_notices(True)[3]["subject"])
        termless = dict(F.embankment_notices()[0], id="AS-E5", bid_terms={"closes": "2026-11-28T14:00:00+05:30"})
        self.assertEqual(A.flood_control([termless], F.AS_OF)["excluded"], [{"id": "AS-E5", "reason": "no-bid-terms"}])

    def test_a_replay(self):
        again = self.assert_replay("b27-02", run_02, D02, between=lambda: run_02(warning=True))
        self.assertEqual(again["eligible"], ["AS-E1"])


class TestB27_03(B27Case):
    """B27.03 Contract ID plus signer keep a PWD drain package apart from a utility upkeep order on the same asset."""

    def test_a_original(self):
        out = run_03()
        self.assertEqual([(c["contract_id"], c["buyer"], c["scope"]) for c in out["contracts"]],
                         [("SYN-PWD/GHY/DR/2026-27/07", "AS-PWD", "construction"),
                          ("SYN-PWD/GHY/DR/2026-27/09", "AS-PWD", "construction")])
        self.assertEqual(out["by_asset"], {"SYN-DRAIN-GHY-14": ["SYN-PWD/GHY/DR/2026-27/07"],
                                           "SYN-DRAIN-GHY-22": ["SYN-PWD/GHY/DR/2026-27/09"]})
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original = run_03()
        out = run_03(utility=True)
        self.assertEqual(out["by_asset"]["SYN-DRAIN-GHY-14"], ["SYN-GDU/MNT/2026-27/03", "SYN-PWD/GHY/DR/2026-27/07"])
        utility = out["contracts"][0]
        self.assertEqual((utility["buyer"], utility["buyer_kind"], utility["scope"]),
                         ("AS-UTIL-GDU", "utility", "maintenance"))
        self.assertEqual(out["contracts"][1:], original["contracts"])
        self.assertEqual(out["by_asset"]["SYN-DRAIN-GHY-22"], original["by_asset"]["SYN-DRAIN-GHY-22"])
        clash = dict(F.drain_documents(True)[2], contract_id="SYN-PWD/GHY/DR/2026-27/07")
        err = self.rejected(A.contract_pairs, F.drain_documents() + [clash], F.AS_REGISTER)
        self.assertEqual((err.reason, err.detail["buyers"]), ("contract-id-buyer-conflict", ["AS-PWD", "AS-UTIL-GDU"]))

    def test_a_replay(self):
        again = self.assert_replay("b27-03", run_03, D03, between=lambda: run_03(utility=True))
        self.assertEqual(len(again["contracts"]), 2)


class TestB27_04(B27Case):
    """B27.04 Printed council issuer is the buyer; the serving board is only recorded as host."""

    def test_a_original(self):
        council, district = run_04()
        self.assertEqual((council["purchaser"], council["purchaser_kind"], council["register_entry"]),
                         ("AS-AC-HILLS", "autonomous-council", "REG-AS-03"))
        self.assertEqual(council["host"], {"board": "council-hills.invalid", "body": "AS-AC-HILLS"})
        self.assertFalse(council["hosted_elsewhere"])
        self.assertEqual(A.purchaser_tally(run_04()), {"AS-AC-HILLS": 1, "AS-DC-HILL": 1})
        self.assertEqual(digest(run_04()), D04)

    def test_b_changed(self):
        original = run_04()
        council, district = run_04(mirror=True)
        self.assertEqual((council["purchaser"], council["register_entry"], council["file_sha256"]),
                         ("AS-AC-HILLS", "REG-AS-03", original[0]["file_sha256"]))
        self.assertEqual(council["host"], {"board": "district-hill.invalid", "body": "AS-DC-HILL"})
        self.assertTrue(council["hosted_elsewhere"])
        self.assertEqual(district, original[1])
        self.assertEqual(A.purchaser_tally([council, district]), {"AS-AC-HILLS": 1, "AS-DC-HILL": 1})
        blank = dict(F.council_observation(True), issuer_text="")
        self.assertEqual(self.rejected(A.attribute, blank, F.AS_REGISTER, F.AS_BOARDS).reason, "no-issuer")

    def test_a_replay(self):
        again = self.assert_replay("b27-04", run_04, D04, between=lambda: run_04(mirror=True))
        self.assertEqual(again[0]["purchaser"], "AS-AC-HILLS")


class TestB27_05(B27Case):
    """B27.05 Folded Assamese digits find the parent only inside its own division and year before terms move."""

    def test_a_original(self):
        out = run_05()
        self.assertEqual(out["ref_verbatim"], "জলসম্পদ/ডিব্ৰুগড়/টেণ্ডাৰ/২০২৬-২৭/৪৫")
        self.assertEqual(out["lookup"], {"division": "AS-WRD-DIV-DBR", "year": "2026-27", "serial": "45"})
        self.assertEqual((out["status"], out["parent"]), ("resolved", "AS-T-45"))
        self.assertEqual(out["terms"]["AS-T-45"], {"closes": "2026-12-04T14:00:00+05:30", "emd": 150000})
        self.assertEqual(out["terms"]["AS-T-45-NLB"], F.AS_TENDERS[1]["terms"])
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05()
        out = run_05(year_digit="৫")
        self.assertEqual(out["ref_verbatim"], "জলসম্পদ/ডিব্ৰুগড়/টেণ্ডাৰ/২০২৫-২৭/৪৫")
        self.assertEqual((out["status"], out["parent"], out["reason"]), ("unresolved", None, "year-not-in-division"))
        self.assertEqual(out["terms"], {t["id"]: t["terms"] for t in F.AS_TENDERS})
        self.assertEqual(out["terms"]["AS-T-46"], original["terms"]["AS-T-46"])
        self.assertEqual(F.AS_TENDERS[0]["terms"]["closes"], "2026-11-27T14:00:00+05:30")
        other = dict(F.as_amendment(), division="AS-WRD-DIV-XYZ")
        self.assertEqual(A.resolve_amendment(other, F.AS_TENDERS)["reason"], "no-parent-in-division")

    def test_a_replay(self):
        again = self.assert_replay("b27-05", run_05, D05, between=lambda: run_05(year_digit="৫"))
        self.assertEqual(again["parent"], "AS-T-45")


class TestGroupB27_1(B27Case):
    """B27-1 The hill council stays buyer of what the district board serves, in samples, contracts and amendments."""

    def test_group_check(self):
        out = run_g1()
        self.assertEqual(out["council_invitation"], {"purchaser": "AS-AC-HILLS", "host": "AS-DC-HILL"})
        self.assertEqual(out["tally"], {"AS-AC-HILLS": 1, "AS-DC-HILL": 1})
        self.assertEqual(out["misses"], {"AS-AC-HILLS": "miss", "AS-DC-HILL": "listed"})
        self.assertEqual(out["flood_eligible"], ["AS-INV-AC-11"])
        self.assertEqual(out["contract_buyers"], {"SYN/DC-HILL/DEV/2026-27/04": "AS-DC-HILL",
                                                  "SYN/HAC/PWD/2026-27/11": "AS-AC-HILLS"})
        self.assertEqual(out["amendment_parent"], "AS-INV-AC-11")
        own = C.group1(mirror=False)
        self.assertEqual(own["council_invitation"]["host"], "AS-AC-HILLS")
        self.assertEqual({k: v for k, v in own.items() if k != "council_invitation"},
                         {k: v for k, v in out.items() if k != "council_invitation"})
        self.assert_group_replay("B27-1", run_g1, DG1, between=lambda: C.group1(mirror=False))
