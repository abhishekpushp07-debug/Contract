"""B02 group 4 (invitation classification): A, B and A-prime runs on synthetic notices and corrections."""
import copy

from v3.b02 import classify as C
from v3.b02 import fixtures as F
from v3.b02.common import digest
from v3.b02.tests.base import B02Case

D16 = "9c358adf4598d52142c9d25e25e8e0d005e7a3279e1f6475cf674fa1766e3e3a"
D17 = "c4a3757154d387e6f9ce2ecf8ac729f983ce6de3ded9b3b587158fb86bbf25f3"
D18 = "c90c0a125803e966ad8515f9622ca688f234f48d9b21ba698f5ed743fa291819"
D19 = "8ac94482ec9c23f1daf6345fa13848de9ee3aee5a9743c5ab88d542dc5effdd9"
D20 = "ba0397bc31bd37bda146549ef3e1bf21b3cc385fd5aba4a00fff68907957623d"
DG4 = "1a9fa3115d6644ca54521b7b5b553a715968dd50bd14b201eb611de4f5eb229a"


def run_16(docs=None):
    docs = docs or F.invitation_docs()
    return {"events": [C.classify_event(d) for d in docs], "fresh": C.fresh_invitations(docs)}


def run_17(sale=False):
    docs = F.vehicle_docs(sale)
    return {"terms": [C.trade_terms(d) for d in docs], "registers": C.registers(docs)}


def run_18(shortlist=False):
    return C.qualification_rounds(F.eoi_docs(shortlist), F.AS_OF)


def run_19(with_lot=True):
    return C.route_correction(F.corrigendum(with_lot), F.package_notices())


def run_20(fee_link=False):
    return {"sealed": C.submission_mode(F.sealed_notice(fee_link)), "conflict": C.submission_mode(F.conflicting_notice())}


class TestB02_16(B02Case):
    """B02.16 Event type is read from the heading first; an award adds no invitation in any category."""

    def test_a_original(self):
        out = run_16()
        self.assertEqual([e["scope"] for e in out["events"]], ["works", "goods", "services", None])
        self.assertEqual(out["events"][3]["event"], "award")
        self.assertEqual(out["fresh"]["invitations"], {"works": 1, "goods": 1, "services": 1})
        self.assertEqual(out["fresh"]["others"], {"award": ["A1"]})
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        original = run_16()
        docs = F.invitation_docs()
        docs[3]["attachments"] = [copy.deepcopy(F.ORIGINAL_NIT)]
        out = run_16(docs)
        self.assertEqual(out["events"][3], {"id": "A1", "event": "award", "scope": None})
        self.assertEqual(out["fresh"]["invitations"], {"works": 1, "goods": 1, "services": 1})
        self.assertEqual(out["fresh"]["ids"], ["W1", "G1", "S1"])
        self.assertEqual(out["events"][:3], original["events"][:3])

    def test_a_replay(self):
        again = self.assert_replay("events-feed", run_16, D16)
        self.assertEqual(again["fresh"]["ids"], ["W1", "G1", "S1"])


class TestB02_17(B02Case):
    """B02.17 A sale to the highest bidder stays outside the buyer's purchase register."""

    def test_a_original(self):
        out = run_17()
        self.assertEqual(out["registers"], {"purchases": ["V1", "G2"], "disposals": [], "review": []})
        self.assertEqual(out["terms"][0]["payment"], "office-pays-supplier")
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        original = run_17()
        out = run_17(sale=True)
        self.assertEqual(out["terms"][0], {"id": "V1", "owner": "office", "payment": "bidder-pays-office",
                                           "register": "disposals"})
        self.assertEqual(out["registers"], {"purchases": ["G2"], "disposals": ["V1"], "review": []})
        self.assertEqual(out["terms"][1], original["terms"][1])

    def test_a_replay(self):
        self.assert_replay("register-dto", run_17, D17)


class TestB02_18(B02Case):
    """B02.18 A shortlist joins its earlier round and cannot open an EOI or a financial round."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual(out["open"], ["EOI/15/2026"])
        self.assertEqual(out["rounds"]["EOI/12/2026"]["open"], False)
        self.assertEqual((out["financial"], out["review"]), ([], []))
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18()
        out = run_18(shortlist=True)
        self.assertEqual(out["open"], ["EOI/15/2026"])
        self.assertEqual(sorted(out["rounds"]), ["EOI/12/2026", "EOI/15/2026"])
        self.assertEqual(out["rounds"]["EOI/12/2026"]["outcomes"],
                         [{"kind": "shortlist", "source": "Shortlist of consultants for EOI/12/2026", "count": 3}])
        self.assertEqual(out["rounds"]["EOI/12/2026"]["open"], False)
        self.assertEqual((out["financial"], out["review"]), ([], []))
        self.assertEqual(out["rounds"]["EOI/15/2026"], original["rounds"]["EOI/15/2026"])

    def test_a_replay(self):
        self.assert_replay("rounds-eoi", run_18, D18)


class TestB02_19(B02Case):
    """B02.19 A corrigendum with an ambiguous parent stays pending and changes no candidate deadline."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual((out["status"], out["parent"]), ("applied", "N-L2"))
        self.assertEqual(out["deadlines"], {"N-L1": "2026-12-18T15:00+05:30", "N-L2": "2026-12-24T15:00+05:30",
                                            "N-BS": "2026-12-18T15:00+05:30"})
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        out = run_19(with_lot=False)
        self.assertEqual((out["status"], out["reason"], out["candidates"]), ("pending", "ambiguous-parent",
                                                                             ["N-L1", "N-L2"]))
        self.assertEqual(out["deadlines"], {n["id"]: n["deadline"] for n in F.package_notices()})
        self.assertEqual(out["deadlines"]["N-BS"], "2026-12-18T15:00+05:30")

    def test_a_replay(self):
        self.assert_replay("corr-045", run_19, D19)


class TestB02_20(B02Case):
    """B02.20 A sealed-envelope instruction survives web publication; conflicting directions go to review."""

    def test_a_original(self):
        out = run_20()
        sealed = out["sealed"]
        self.assertEqual((sealed["mode"], sealed["review"]), ("sealed", None))
        self.assertEqual(sealed["address"], "the Executive Engineer, Road Division 2")
        conflict = out["conflict"]
        self.assertEqual((conflict["mode"], conflict["review"]["reason"]), (None, "conflicting-submission"))
        self.assertEqual([e["clause"] for e in conflict["review"]["excerpts"]], ["3", "7"])
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        original = run_20()
        out = run_20(fee_link=True)
        self.assertEqual((out["sealed"]["mode"], out["sealed"]["review"]), ("sealed", None))
        self.assertEqual(out["sealed"]["payment_links"], ["https://pay.invalid/rcd/045"])
        self.assertEqual(out["sealed"]["address"], original["sealed"]["address"])
        self.assertEqual(out["conflict"], original["conflict"])

    def test_a_replay(self):
        self.assert_replay("mode-sb", run_20, D20)


def run_g4(docs=None):
    return C.fresh_invitations(docs or F.mixed_feed())


class TestGroupB02_4(B02Case):
    """B02-4 An award letter must not appear as a fresh invitation."""

    def test_group(self):
        out = run_g4()
        self.assertEqual(out["ids"], ["W1", "G1", "S1"])
        self.assertEqual(out["others"]["award"], ["A1", "K3"])
        self.assertNotIn("A1", out["ids"])
        self.assertEqual(digest(out), DG4)
        hindi = F.mixed_feed() + [{"id": "K4", "heading": "कार्यादेश RCD/PTN/2026-27/027", "body": "Road work."}]
        self.assertEqual(run_g4(hindi)["ids"], ["W1", "G1", "S1"])
        self.assert_replay("group-b02-4", run_g4, DG4)
