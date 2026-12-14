"""B15 group 3 (institutional routes): A, B and A-prime runs on synthetic board lists, RFQs, quotations and postings."""
from copy import deepcopy

from v3.b15 import directory as D
from v3.b15 import fixtures as F
from v3.b15 import routes as R
from v3.b15.common import digest, sha
from v3.b15.tests.base import B15Case

D11 = "6021d201d0c7f8bb95a13155263828c549c72c98a090b531c21c7261dc554472"
D12 = "00fe2ce3c5ac78544cffe5b7af4db6246cc259083b33e0b3736bd2242212fdba"
D13 = "6406c173a493bef7995192d2ee21b6350b5065323db13636a34d7a5377a9e7f7"
D14 = "99d32445c784e4dd133c73063624516c892426130d2539eef343f6cd5ec7cb4c"
D15 = "d31659fe2bd58c11ad544602997a9088bf108e38730d6a98ccc07a257f5f5f5c"
DG3 = "e09b1404367bb3dae874f1ba3f3f2b560d66e9ccfca6fbc7fc5af442bf5ee158"


def run_11(moved=False, prior=None):
    if moved:
        current, archive = F.board_moved()
        return R.board_inventory(current, archive, F.TRACKED, prior=prior)
    return R.board_inventory(F.BOARD_CURRENT, F.BOARD_ARCHIVE, F.TRACKED, prior=prior)


def run_12(drop_current=False, hops=None, link=None):
    orders = [o for o in F.THRESHOLD_ORDERS if not (drop_current and o["id"] == F.CURRENT_ORDER)]
    return R.low_value_service(link or F.LOW_VALUE_LINK, hops or F.LOW_VALUE_HOPS, F.LOW_VALUE_NOTICES, orders, F.AS_OF)


def run_13(strip=False):
    return R.rfq_keys(F.rfqs(strip_patrachar=strip))


def run_14(same_date=False, quotation=None):
    q = quotation or dict(F.QUOTATION)
    if same_date:
        q["published"] = F.ETENDER["published"]
    return R.index_council([q], [dict(F.ETENDER)])


def run_15(ceo_under_it=False, documents=None):
    return R.attribute_postings(F.postings(ceo_under_it), documents or F.DOCUMENTS, F.SIGNATORIES, F.HOST_OWNERS)


def run_g3(same_date=False):
    council = run_14(same_date)
    juris = D.jurisdiction(deepcopy(F.BUYERS))
    out = R.compare_routes(council)
    out["buyer_group"] = juris["buyers"]["NDMC-C"]["group"]
    return out


class TestB15_11(B15Case):
    """B15.11 Current and archive links are indexed by date and issuer; a moved March CEO notice is recorded as migrated."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual(out["tracked"], {
            "EOI-0512": {"state": "current", "list": "current", "was": None, "issuer": "Department of Environment",
                         "published": "2026-05-12"},
            "CEO-0316": {"state": "current", "list": "current", "was": None, "issuer": "Chief Electoral Officer, Delhi",
                         "published": "2026-03-16"}})
        self.assertEqual((out["counts"], out["gaps"]), ({"current": 3, "archive": 2}, []))
        self.assertEqual([r["published"] for r in out["index"]],
                         ["2026-06-02", "2026-05-12", "2026-03-16", "2026-01-20", "2025-11-03"])
        lost = R.board_inventory([dict(F.EOI)], F.BOARD_ARCHIVE, F.TRACKED)
        self.assertEqual((lost["gaps"], lost["tracked"]["CEO-0316"]["state"]), (["CEO-0316"], "missing"))
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        out = run_11(moved=True, prior=original)
        self.assertEqual(out["tracked"]["CEO-0316"], {"state": "migrated-to-archive", "list": "archive", "was": "current",
                                                      "issuer": "Chief Electoral Officer, Delhi",
                                                      "published": "2026-03-16"})
        eoi, before = out["tracked"]["EOI-0512"], original["tracked"]["EOI-0512"]
        self.assertEqual({k: v for k, v in eoi.items() if k != "was"}, {k: v for k, v in before.items() if k != "was"})
        self.assertEqual((out["counts"], out["gaps"]), ({"current": 2, "archive": 3}, []))
        for row in original["index"]:
            if row["ref"] != F.CEO_NOTICE["ref"]:
                self.assertIn(row, out["index"])

    def test_a_replay(self):
        again = self.assert_replay("b15-11", run_11, D11)
        self.assertEqual(again["gaps"], [])


class TestB15_12(B15Case):
    """B15.12 The low-value link's destination, access and last dated notice are logged; a cutoff needs a current order."""

    def test_a_original(self):
        out = run_12()
        self.assertEqual((out["destination"], out["hops"], out["access"]),
                         ("https://lvt.syn-delhi.invalid/home", 2, "accessible"))
        self.assertEqual((out["last_notice"], out["undated_notices"]),
                         ({"ref": "SYN-LV/2024/007", "date": "2024-02-10"}, 1))
        self.assertEqual((out["maintenance"], out["days_since_last"], out["label_value"]), ("dormant", 1038, "500000"))
        self.assertEqual(out["cutoff"], {"applied": True, "amount": "500000", "order": "SYN-FIN/2021/LV-02"})
        expired = run_12(hops=F.LOW_VALUE_HOPS[:1] + [dict(F.LOW_VALUE_HOPS[1], text=F.EXPIRY_TEXT)])
        self.assertEqual(expired["access"], "stale_session")
        plain = run_12(link=dict(F.LOW_VALUE_LINK, label="Low value tenders"))
        self.assertEqual(plain["cutoff"]["reason"], "no-value-in-label")
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        original = run_12()
        out = run_12(drop_current=True)
        self.assertEqual(out["cutoff"], {"applied": False, "amount": None, "order": None, "reason": "no-current-order"})
        self.assertEqual({k: v for k, v in out.items() if k != "cutoff"},
                         {k: v for k, v in original.items() if k != "cutoff"})

    def test_a_replay(self):
        again = self.assert_replay("b15-12", run_12, D12)
        self.assertTrue(again["cutoff"]["applied"])


class TestB15_13(B15Case):
    """B15.13 Without a portal number the Patrachar RFQ keeps a provisional branch, date and PDF key."""

    def test_a_original(self):
        out = run_13()
        self.assertEqual({k: v["key"] for k, v in out["keys"].items()}, {
            "DL06-R1": "portal:" + F.DE_ID,
            "DL06-R2": "prov:it branch|2026-07-01|" + sha(F.rfqs()[1]["pdf"])[:16],
            "DL06-R3": "portal:2026_DE_SYN_300417_1"})
        self.assertEqual(out["held"], [{"id": "DL06-R4", "reason": "incomplete-provisional-key",
                                        "missing": ["branch", "pdf"]}])
        twin = F.rfqs()[1]
        self.assertEqual(self.rejected(R.rfq_keys, [twin, dict(twin, id="DL06-R2b")]).reason, "key-collision")
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        out = run_13(strip=True)
        self.assertEqual(out["keys"]["DL06-R1"], {
            "key": "prov:patrachar vidyalaya|2025-09-15|" + sha(F.rfqs()[0]["pdf"])[:16], "basis": "provisional",
            "branch": "Patrachar Vidyalaya", "issued": "2025-09-15",
            "title": "RFQ for relocation of the Patrachar Vidyalaya office (SYN)"})
        self.assertEqual({k: v for k, v in out["keys"].items() if k != "DL06-R1"},
                         {k: v for k, v in original["keys"].items() if k != "DL06-R1"})
        self.assertEqual(out["held"], original["held"])

    def test_a_replay(self):
        again = self.assert_replay("b15-13", run_13, D13)
        self.assertEqual(again["keys"]["DL06-R1"]["basis"], "portal-id")


class TestB15_14(B15Case):
    """B15.14 The D/2024 council quotation and 2026_NDMC_301903_1 stay two opportunities with their own deadlines."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual(sorted(out["opportunities"]), ["council:D/2024", "portal:2026_NDMC_301903_1"])
        q, e = out["opportunities"]["council:D/2024"], out["opportunities"]["portal:2026_NDMC_301903_1"]
        self.assertEqual((q["mode"], q["deadline"]), ("physical", "2026-12-04T15:00:00+05:30"))
        self.assertEqual((e["mode"], e["deadline"]), ("online", "2026-12-10T15:00:00+05:30"))
        self.assertEqual(out["review"], [])
        vague = dict(F.QUOTATION, clause="Quotations by 03:00 PM on 04-12-2026.")
        self.assertEqual(self.rejected(run_14, quotation=vague).reason, "ambiguous-submission-mode")
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14()
        out = run_14(same_date=True)
        self.assertEqual(len(out["opportunities"]), 2)
        self.assertEqual(out["opportunities"]["council:D/2024"]["published"], "2026-11-25")
        self.assertEqual(out["opportunities"]["council:D/2024"]["deadline"], "2026-12-04T15:00:00+05:30")
        self.assertEqual(out["review"], [{"keys": ["council:D/2024", "portal:2026_NDMC_301903_1"],
                                          "reason": "same-buyer-and-date-not-merged"}])
        self.assertEqual(out["opportunities"]["portal:2026_NDMC_301903_1"],
                         original["opportunities"]["portal:2026_NDMC_301903_1"])

    def test_a_replay(self):
        again = self.assert_replay("b15-14", run_14, D14)
        self.assertEqual(len(again["opportunities"]), 2)


class TestB15_15(B15Case):
    """B15.15 The CEO is the issuer only because the document says so; the IT host and heading never make a buyer."""

    def test_a_original(self):
        out = run_15()
        ceo, it = out["SYN-CEO/MEDIA/2026/04"], out["SYN-IT/RFP/2026/11"]
        self.assertEqual((ceo["issuer"], ceo["basis"], ceo["it_procurement"], ceo["review"]),
                         ("CEO", "document-signature", False, []))
        self.assertEqual((it["issuer"], it["it_procurement"], [p["id"] for p in it["postings"]]),
                         ("ITDEPT", True, ["P2", "P3"]))
        unsigned = {k: dict(v, signature=None) if v["ref"].startswith("SYN-CEO") else v for k, v in F.DOCUMENTS.items()}
        blind = run_15(ceo_under_it=True, documents=unsigned)["SYN-CEO/MEDIA/2026/04"]
        self.assertEqual((blind["issuer"], blind["postings"][0]["host_owner"]), (None, "ITDEPT"))
        self.assertIn({"posting": "P1", "reason": "issuer-not-in-document"}, blind["review"])
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        original = run_15()
        out = run_15(ceo_under_it=True)
        ceo = out["SYN-CEO/MEDIA/2026/04"]
        self.assertEqual((ceo["issuer"], ceo["basis"], ceo["it_procurement"]), ("CEO", "document-signature", False))
        self.assertEqual(ceo["postings"], [{"id": "P1", "host": "it.syn-delhi.invalid", "heading": "IT Procurement",
                                            "host_owner": "ITDEPT"}])
        self.assertEqual(ceo["review"], [{"posting": "P1", "reason": "heading-issuer-mismatch"}])
        self.assertEqual(out["SYN-IT/RFP/2026/11"], original["SYN-IT/RFP/2026/11"])

    def test_a_replay(self):
        again = self.assert_replay("b15-15", run_15, D15)
        self.assertEqual(again["SYN-CEO/MEDIA/2026/04"]["issuer"], "CEO")


class TestGroupB15_3(B15Case):
    """B15-3 A physical NDMC council quotation and a digital bid keep separate modes, keys and deadlines."""

    def test_group(self):
        out = run_g3()
        self.assertEqual(out["physical"], {"council:D/2024": "2026-12-04T15:00:00+05:30"})
        self.assertEqual(out["digital"], {"portal:2026_NDMC_301903_1": "2026-12-10T15:00:00+05:30"})
        self.assertEqual((out["opportunities"], out["same_deadline"], out["buyer_group"]), (2, False, "municipal"))
        same = run_g3(same_date=True)
        self.assertEqual((same["physical"], same["digital"], same["opportunities"]),
                         (out["physical"], out["digital"], 2))
        self.assertEqual(len(same["review"]), 1)
        self.assertEqual(digest(out), DG3)
        self.assert_replay("b15-g3", run_g3, DG3)
