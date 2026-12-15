"""B05 group 2 (CPPP eProcurement): A, B and A-prime runs on synthetic terms, listing pages, chains and events."""
from v3.b05 import eprocure as E
from v3.b05 import fixtures as F
from v3.b05.common import digest
from v3.b05.tests.base import B05Case

D06 = "17de92ec91fe1b5faef40238b2aa8a1f6aaf7a8082796fcf420431317567abe5"
D07 = "7909637fd6d35b9c6e8aacaca6233c42fd5c56f3cc2c39de89bfb7d1be48f72d"
D08 = "c7d1ccde9d8cd7e0716df120b4257a19a6a486ce488b5564009693046365dcba"
D09 = "e11a920445215b7d29f675204cc638230391af8d44536fcf1051027ed1a2d440"
D10 = "0321db91c123d3f15780909fef9ca25c1fdb04bc893dd5eaf286cad437cb2d74"
DG2 = "c61d51c691f0e754d23df855125d873ab7b9cb79677acce3ba350692dda29ff5"
ORG = "Central Public Works Department"
T1, T2, T417 = "2026_CPWD_810001_1", "2026_CPWD_810002_1", "2026_CPWD_810417_1"


def run_06(export=True):
    return E.route_inventory(F.CPPP_ROUTES, F.cppp_terms(export), F.CPPP, F.AT)


def run_07(**page):
    return E.check_listing(F.cppp_listing(**page), ORG)


def run_08(same=False, codes=None):
    return E.chain_records(F.org_chain_records(same), codes or F.ORG_CODES)


def run_09(index=0, **detail):
    row = run_07()["rows"][index]
    return E.attach_detail(row, F.detail_page(row["raw_id"], **detail))


def run_10(add=False, tender=T1):
    return E.trace_events(tender, F.tender_events(add))


def run_g2(same=True):
    tids = [r["tender_id"] for r in F.org_chain_records(same)]
    return E.chain_view(F.org_chain_records(same), F.ORG_CODES, {t: F.detail_page(t) for t in tids},
                        F.tender_events(add_award=True))


class TestB05_06(B05Case):
    """B05.06 An accessible organisation filter implies no permission for bulk export or recurring feeds."""

    def test_a_original(self):
        out = run_06()
        self.assertEqual({k: v["authorised"] for k, v in out.items()},
                         {"view-active": True, "filter-org": True, "export-org": True, "feed-org": False})
        self.assertEqual(out["export-org"]["terms"], ["cppp-terms-1:t-export"])
        self.assertEqual((out["feed-org"]["accessible"], out["feed-org"]["reason"]), (True, "no_grant"))
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        original = run_06()
        out = run_06(export=False)
        self.assertEqual(out["filter-org"], original["filter-org"])
        self.assertTrue(out["filter-org"]["authorised"] and out["filter-org"]["accessible"])
        self.assertEqual((out["export-org"]["authorised"], out["export-org"]["accessible"], out["export-org"]["reason"],
                          out["export-org"]["terms"]), (False, True, "no_grant", []))
        self.assertEqual(out["feed-org"], original["feed-org"])
        self.assertEqual(out["view-active"], original["view-active"])

    def test_a_replay(self):
        self.assert_replay("b05-06", run_06, D06)


class TestB05_07(B05Case):
    """B05.07 A session-expired CPPP page served with HTTP 200 fails the current listing check."""

    def test_a_original(self):
        out = run_07()
        self.assertEqual((out["status"], out["org"], out["page"], out["pages"]), ("current", ORG, 1, 2))
        self.assertEqual([r["raw_id"] for r in out["rows"]], [T1, T2, "2026_CPWD_810003_1"])
        self.assertEqual(out["rows"][0]["tender_reference"], "05/EE/PD/2026-27")
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        ledger = self.ledger()
        self.assertEqual(ledger.put("listing-p1", run_07()), "written")
        receipt = ledger.bytes()
        err = self.rejected(run_07, prompt="Your session has expired. Please sign in to continue.")
        self.assertEqual((err.reason, err.detail["rows_withheld"]), ("stale_session", 3))
        self.assertEqual(self.rejected(run_07, prompt="Sign in to continue").reason, "access_limited")
        self.assertEqual(self.rejected(run_07, org="Ministry of Railways").reason, "wrong-organisation")
        self.assertEqual(self.rejected(run_07, pager=None).reason, "page-controls-missing")
        sibling = run_07(pager="Page 2 of 2", rows=F.LISTING_ROWS[2:])
        self.assertEqual((sibling["page"], [r["raw_id"] for r in sibling["rows"]]), (2, ["2026_CPWD_810003_1"]))
        self.assertEqual(ledger.bytes(), receipt)

    def test_a_replay(self):
        self.assert_replay("b05-07", run_07, D07)


class TestB05_08(B05Case):
    """B05.08 Identical references in two CPPP organisation chains stay separate until the issuers reconcile."""

    def test_a_original(self):
        out = run_08()
        keys = out["repeated"]["05/EE/PD/2026-27"]
        self.assertEqual(len(keys), 2)
        self.assertEqual(sorted(out["records"][k]["tender_ids"][0] for k in keys), [T1, T417])
        self.assertEqual({out["records"][k]["status"] for k in keys}, {"separate-until-reconciled"})
        self.assertEqual(sorted(out["records"][k]["unresolved_levels"] for k in keys), [[], ["BCC-1", "PD-BC1"]])
        self.assertEqual(len(out["records"]), 3)
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original = run_08()
        changed = F.org_chain_records(same_final_name=True)
        self.assertEqual(changed[0]["org_path"][-1][0], changed[1]["org_path"][-1][0])
        out = run_08(same=True)
        self.assertEqual(out["repeated"], original["repeated"])
        self.assertEqual(len(out["records"]), 3)
        sibling = [k for k, v in out["records"].items() if v["reference"] == "06/EE/PD/2026-27"][0]
        self.assertEqual(out["records"][sibling], original["records"][sibling])
        merged = run_08(same=True, codes=dict(F.ORG_CODES, **{"Z-S": "ZONE-N", "BCC-1": "CIR-3", "PD-BC1": "DIV-EAST"}))
        self.assertEqual(merged["repeated"], {})
        joined = [v for v in merged["records"].values() if v["reference"] == "05/EE/PD/2026-27"][0]
        self.assertEqual((joined["tender_ids"], len(joined["paths"])), ([T1, T417], 2))

    def test_a_replay(self):
        self.assert_replay("b05-08", run_08, D08)


class TestB05_09(B05Case):
    """B05.09 A detail page showing another tender ID cannot verify the selected listing row."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual((out["raw_id"], out["work_value"]), (T1, "4,10,000"))
        self.assertEqual(out["detail_url"], F.CPPP + "/app/detail/810001")
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        ledger = self.ledger()
        self.assertEqual(ledger.put("detail-810001", run_09()), "written")
        receipt = ledger.bytes()
        err = self.rejected(run_09, redirect_to="2025_CPWD_765432_1")
        self.assertEqual((err.reason, err.detail), ("detail-id-mismatch", {
            "listing": T1, "detail": ["2025_CPWD_765432_1"], "redirected": True}))
        # The selected ID shown together with a second tender ID on the same page still cannot verify the row.
        both = F.detail_page(T1)
        both["body"] += " Related Tender ID : 2025_CPWD_765432_1."
        err = self.rejected(E.attach_detail, run_07()["rows"][0], both)
        self.assertEqual((err.reason, err.detail), ("detail-id-mismatch", {
            "listing": T1, "detail": ["2025_CPWD_765432_1", T1], "redirected": False}))
        sibling = run_09(index=1)
        self.assertEqual((sibling["raw_id"], sibling["detail_url"]), (T2, F.CPPP + "/app/detail/810002"))
        self.assertEqual(ledger.bytes(), receipt)

    def test_a_replay(self):
        self.assert_replay("b05-09", run_09, D09)


class TestB05_10(B05Case):
    """B05.10 A missing award stays unresolved even with the enquiry and corrigendum linked."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual(out["slots"]["enquiry"], {"date": "2026-07-14", "citation": F.CPPP + "/app/detail/810001"})
        self.assertEqual(len(out["slots"]["corrigendum"]), 1)
        self.assertEqual((out["slots"]["award"], out["unresolved"], out["not_linked"]), (None, ["award"], []))
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        sibling = run_10(tender=T2)
        out = run_10(add=True)
        self.assertEqual((out["slots"]["award"], out["unresolved"]), (None, ["award"]))
        self.assertEqual(out["not_linked"], [{"tender_id": T417, "kind": "award", "reason": "different-tender-id"}])
        self.assertEqual(out["slots"]["corrigendum"], run_10()["slots"]["corrigendum"])
        self.assertEqual(run_10(add=True, tender=T2), sibling)
        self.assertEqual(sibling["unresolved"], [])
        events = F.tender_events()
        events[1]["citation"] = events[0]["citation"]
        self.assertEqual(self.rejected(E.trace_events, T1, events).reason, "citation-reused")
        events = F.tender_events()
        del events[3]["date"]
        self.assertEqual(self.rejected(E.trace_events, T1, events).reason, "uncited-event")

    def test_a_replay(self):
        self.assert_replay("b05-10", run_10, D10)


class TestGroupB05_2(B05Case):
    """B05-2 Repeated references in two organisation chains remain distinct through detail and event checks."""

    def test_group(self):
        out = run_g2()
        keys = out["repeated"]["05/EE/PD/2026-27"]
        self.assertEqual(len(keys), 2)
        tenders = [sorted(out["chains"][k]["tenders"]) for k in keys]
        self.assertEqual(sorted(tenders), [[T1], [T417]])
        by_tid = {t: out["chains"][k]["tenders"][t] for k in keys for t in out["chains"][k]["tenders"]}
        self.assertEqual(by_tid[T1]["slots"]["enquiry"]["date"], "2026-07-14")
        self.assertIsNone(by_tid[T1]["slots"]["award"])
        self.assertEqual(by_tid[T417]["slots"], {"enquiry": None, "corrigendum": [],
                                                 "award": {"date": "2026-09-30", "citation": F.CPPP + "/app/aoc/810417"}})
        self.assert_replay("b05-g2", run_g2, DG2)
