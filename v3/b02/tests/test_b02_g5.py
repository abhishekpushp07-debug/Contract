"""B02 group 5 (source verification, evidence only): A, B and A-prime runs on synthetic issuer and bidding pairs."""
import tempfile

from v3.b02 import fixtures as F
from v3.b02 import verify as V
from v3.b02.common import digest
from v3.b02.tests.base import B02Case

D21 = "5beb6c9b13e58321813ac6648111c165bc4019692ce72ded1c7c22e3c5096951"
D22 = "681b5a1f3791b3480300b890c0eae96b1a8842625c2be3e78b98805285ad93e4"
D23 = "f20066443d42c32386ca633d316865a460594b59ed0038e77a5d9def2ab63b60"
D24 = "882ac7026f36c7add4fd174b5a59dedf70efaf444cec78ba81cd8b395f2ccafc"
D25 = "fd22640cd81c26096a35ffd2d08230c5942a0c1c7823c0315b0eb6ae682c2fd9"
DG5 = "de9ff8497674bd6ae8f17853df669d1b737d5c6072580c47d89dbf3604bbc6b0"


def run_21(other_office=False):
    return [V.trace_case(c) for c in F.trace_cases(other_office)]


def run_22(agent_letterhead=False):
    return [V.issuing_department(n, F.office_directory()) for n in F.department_notices(agent_letterhead)]


def run_23(lot_b=False):
    return {k: V.match_reference(*pair) for k, pair in F.reference_pairs(lot_b).items()}


def run_24(extend=False):
    return {k: V.bind_display(*pair) for k, pair in F.display_pairs(extend).items()}


def run_25(drop_unit=False):
    with tempfile.TemporaryDirectory() as out:
        digests = V.write_reports(F.TARGETS, F.route_evidence(drop_unit), out)
        reports = V.read_reports(out)
    return {"digests": digests, "reports": reports}


class TestB02_21(B02Case):
    """B02.21 Central and state cases each link dated issuer evidence to a matching bidding record."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual([(c["case"], c["status"]) for c in out], [("central", "linked"), ("state", "linked")])
        self.assertEqual(out[0]["pair"], [["2026-12-02", "synthetic issuer board copy"],
                                          ["2026-12-02", "synthetic bidding portal record"]])
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        cases = F.trace_cases(other_office=True)
        self.assertEqual(cases[1]["issuer"]["title"], cases[1]["bidding"]["title"])
        out = run_21(other_office=True)
        self.assertEqual((out[1]["status"], out[1]["mismatches"]), ("unmatched", ["reference", "office"]))
        self.assertEqual(out[0], original[0])

    def test_a_replay(self):
        self.assert_replay("trace-pairs", run_21, D21)


class TestB02_22(B02Case):
    """B02.22 The named contracting office decides the issuing department; host and agent stay separate."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual([(r["issuing_department"], r["contracting_office"], r["host"], r["agent"]) for r in out],
                         [("Health Department", "OFF-DHS", "HOST-EPROC", None),
                          ("Road Construction Department", "OFF-RD2", "HOST-EPROC", None)])
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        out = run_22(agent_letterhead=True)
        self.assertEqual((out[0]["issuing_department"], out[0]["contracting_office"], out[0]["agent"]),
                         ("Health Department", "OFF-DHS", "AGT-SMSC"))
        self.assertNotEqual(out[0]["issuing_department"], "Industries Department")
        self.assertEqual(out[1], original[1])

    def test_a_replay(self):
        self.assert_replay("dept-hn1", run_22, D22)


class TestB02_23(B02Case):
    """B02.23 Equal titles do not rescue a pair whose printed lot labels differ."""

    def test_a_original(self):
        out = run_23()
        self.assertEqual(out["P1"], {"match": True, "reasons": [], "same_title": True})
        self.assertEqual(out["P2"], {"match": False, "reasons": ["reference", "lot"], "same_title": True})
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        original = run_23()
        out = run_23(lot_b=True)
        self.assertEqual(out["P1"], {"match": False, "reasons": ["lot"], "same_title": True})
        self.assertEqual(out["P2"], original["P2"])

    def test_a_replay(self):
        self.assert_replay("ref-p1", run_23, D23)


class TestB02_24(B02Case):
    """B02.24 A later district listing end cannot override the invitation's printed submission cutoff."""

    def test_a_original(self):
        out = run_24()
        self.assertEqual((out["D-045"]["deadline"], out["D-045"]["listing_end"], out["D-045"]["flags"]),
                         ("2026-12-18T15:00+05:30", "2026-12-18", []))
        self.assertEqual(out["D-045"]["deadline_source"], "invitation: Last date and time for submission of bids")
        self.assertTrue(out["D-046"]["countdown"])
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original = run_24()
        out = run_24(extend=True)
        self.assertEqual(out["D-045"]["deadline"], "2026-12-18T15:00+05:30")
        self.assertEqual(out["D-045"]["listing_end"], "2026-12-25")
        self.assertEqual((out["D-045"]["flags"], out["D-045"]["countdown"]), (["listing-end-after-cutoff"], False))
        self.assertEqual(out["D-046"], original["D-046"])

    def test_a_replay(self):
        self.assert_replay("display-045", run_24, D24)


class TestB02_25(B02Case):
    """B02.25 Thirteen separate target files record evidenced steps and missing links without borrowed credit."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual(len(out["digests"]), 13)
        self.assertEqual(len(set(out["digests"].values())), 13)
        rail = out["reports"]["03-railways"]
        self.assertEqual(sorted(rail["evidenced"]), ["bidding", "ireps-unit", "zone"])
        self.assertEqual(rail["missing"], ["change"])
        self.assertEqual(rail["uncredited"][0]["scope"], "zone")
        maha = out["reports"]["10-maharashtra"]
        self.assertEqual((maha["missing_count"], maha["uncredited"][0]["scope"]), (3, "gem-replica"))
        self.assertEqual(sum(r["missing_count"] for r in out["reports"].values()), 14)
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(drop_unit=True)
        rail = out["reports"]["03-railways"]
        self.assertEqual(rail["missing"], ["ireps-unit", "change"])
        self.assertEqual(sorted(rail["evidenced"]), ["bidding", "zone"])
        self.assertEqual([u["scope"] for u in rail["uncredited"]], ["zone"])
        changed = sorted(k for k in out["digests"] if out["digests"][k] != original["digests"][k])
        self.assertEqual(changed, ["03-railways"])

    def test_a_replay(self):
        again = self.assert_replay("gap-files", run_25, D25)
        self.assertEqual(sorted(again["reports"])[0], "01-cpwd")


def run_g5(variant=None):
    listing, invitation = F.display_pairs(extend=True)["D-045"]
    if variant in ("no-clause", "no-clause-listing-cutoff"):
        invitation = {"clauses": []}
    if variant in ("listing-cutoff", "no-clause-listing-cutoff"):
        listing = {"fields": listing["fields"] + [{"label": "Bid submission end date", "value": "2026-12-25T17:00"}]}
    return V.bind_display(listing, invitation)


class TestGroupB02_5(B02Case):
    """B02-5 The bid deadline comes from the invitation, never from a listing display end."""

    def test_group(self):
        original = run_g5()
        self.assertEqual((original["deadline"], original["listing_end"]), ("2026-12-18T15:00+05:30", "2026-12-25"))
        self.assertEqual(digest(original), DG5)
        missing = run_g5("no-clause")
        self.assertEqual((missing["deadline"], missing["listing_end"], missing["flags"]),
                         (None, "2026-12-25", ["no-submission-clause"]))
        shown = run_g5("listing-cutoff")
        self.assertEqual(shown["deadline"], "2026-12-18T15:00+05:30")
        # With no invitation clause, a listing-side cutoff still cannot stand in for the bid deadline.
        borrowed = run_g5("no-clause-listing-cutoff")
        self.assertEqual((borrowed["deadline"], borrowed["flags"], borrowed["countdown"]),
                         (None, ["no-submission-clause"], False))
        self.assert_replay("group-b02-5", run_g5, DG5)
