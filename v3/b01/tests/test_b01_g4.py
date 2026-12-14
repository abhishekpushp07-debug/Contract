"""B01 group 4 (scope contract): A, B and A-prime runs on synthetic contracts, stages, sales, frameworks and scope rows."""
from v3.b01 import fixtures as F
from v3.b01 import scope as S
from v3.b01.common import Rejected, digest
from v3.b01.tests.base import B01Case

D16 = "dc2748d6b2c8c1f5e15d3e2b1882a77c9d094a1d2b05399d12b2b3dbc5f072ba"
D17 = "ab90bf9cc7d324c11ee7d442db94756d6550aef1c180279ef27728e03920b250"
D18 = "c92780f6440cafe996f1562e467c2309205e8e110448c5c9304c29829675029d"
D19 = "f383f551cc107f83146359badd127c91900e7fe9663e766c50b868a7f95a389a"
D20 = "410eea651c60ae421024b1a732b1dec7badbcb54f55c40f74f13c4af4180f4b0"
DG4 = "abf72569f4fa8155a52ccfcb675f3481cb04afbd75b436636d9e765acb904810"


def run_16(contracts=None):
    return [S.classify_contract(c) for c in (contracts or F.contracts())]


def run_17(stages=None):
    return S.link_stages(stages or F.stages())


def run_18(notices=None):
    notices = notices or F.scope_notices()
    return {"categories": {n["notice_id"]: S.route_category(n) for n in notices},
            "totals": S.procurement_totals(notices)}


def run_19(calloffs=None):
    return S.framework(F.framework_parent(), calloffs or F.calloffs())


def run_20(rows=None, version="scope-v1"):
    return S.scope_table(version, rows or F.scope_rows())


class TestB01_16(B01Case):
    """B01.16 A works contract with supplies keeps its works class and the supporting scope clause."""

    def test_a_original(self):
        works, services = run_16()
        self.assertEqual((works["class"], works["supporting_clause"]), ("works", "2.1"))
        self.assertEqual(works["ancillary"], [{"clause": "6.4", "kind": "supplies", "value": 3000000}])
        self.assertEqual(services["class"], "services")
        self.assertEqual(digest(run_16()), D16)

    def test_b_changed(self):
        original = run_16()
        contracts = F.contracts()
        contracts[0]["clauses"].append(dict(F.HIGH_VALUE_SUPPLY))
        works, services = run_16(contracts)
        self.assertGreater(F.HIGH_VALUE_SUPPLY["value"], contracts[0]["clauses"][0]["value"])
        self.assertEqual((works["class"], works["supporting_clause"]), ("works", "2.1"))
        self.assertEqual([a["clause"] for a in works["ancillary"]], ["6.4", "6.9"])
        self.assertEqual(services, original[1])

    def test_a_replay(self):
        self.assert_replay("contracts", run_16, D16)


class TestB01_17(B01Case):
    """B01.17 A qualification round linked to a later RFP keeps its own stage and eligibility rules."""

    def test_a_original(self):
        out = run_17()
        self.assertEqual(out["projects"], {"PRJ-77": ["S-EOI", "S-RFP", "S-RFQ"]})
        self.assertEqual(out["stages"]["S-RFQ"]["eligibility"], {"turnover_cr": 50, "similar_works": 2})
        self.assertEqual(out["stages"]["S-RFP"]["follows"], "S-RFQ")
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        original = run_17()
        stages = F.stages()
        stages[2]["eligibility"]["turnover_cr"] = 75
        out = run_17(stages)
        self.assertEqual(out["stages"]["S-RFP"]["eligibility"]["turnover_cr"], 75)
        self.assertEqual(out["stages"]["S-RFQ"], original["stages"]["S-RFQ"])
        self.assertEqual(out["stages"]["S-EOI"], original["stages"]["S-EOI"])
        self.assertEqual(out["projects"], original["projects"])

    def test_a_replay(self):
        self.assert_replay("stages-prj-77", run_17, D17)


class TestB01_18(B01Case):
    """B01.18 A property sale and a seller-only enquiry stay outside unrestricted procurement totals."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual(out["categories"], {"N-OPEN": "procurement-open", "N-AUCTION": "disposal",
                                             "N-SELLER": "restricted"})
        self.assertEqual(out["totals"], {"procurement-open": 1, "disposal": 1, "restricted": 1})
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18()
        out = run_18(F.scope_notices() + [dict(F.ASSET_SALE)])
        self.assertIn("tender", F.ASSET_SALE["title"].lower())
        self.assertEqual(out["categories"]["N-SALE"], "disposal")
        self.assertEqual(out["totals"]["procurement-open"], original["totals"]["procurement-open"])
        self.assertEqual(out["totals"]["disposal"], 2)
        self.assertEqual({k: v for k, v in out["categories"].items() if k != "N-SALE"}, original["categories"])

    def test_a_replay(self):
        self.assert_replay("sales-vs-procurement", run_18, D18)


class TestB01_19(B01Case):
    """B01.19 A framework keeps its term and scope when call-offs, including one past its end, appear."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual(out["parent"]["term"], {"start": "2026-01-01", "end": "2027-01-01"})
        self.assertEqual(out["attached"], ["CO-1", "CO-2"])
        self.assertEqual(out["exceptions"], [{"order_id": "CO-X", "reason": "different-agreement"}])
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        out = run_19(F.calloffs() + [dict(F.LATE_CALLOFF)])
        self.assertEqual(out["exceptions"][-1], {"order_id": "CO-3", "reason": "delivery-outside-term"})
        self.assertEqual(out["parent"], original["parent"])
        self.assertEqual(out["attached"], original["attached"])

    def test_a_replay(self):
        self.assert_replay("framework-fa-2026-03", run_19, D19)


class TestB01_20(B01Case):
    """B01.20 Excluded families carry a reason and never enter the generated coverage claim."""

    def test_a_original(self):
        out = run_20()
        self.assertEqual(out["claim"], "Coverage claim: services, supplies, works.")
        self.assertEqual(out["outside_claim"], ["auctions-disposals", "lease:premises", "seller-only-enquiries"])
        self.assertTrue(all(r["rationale"] for r in out["families"]))
        bad = F.scope_rows()
        bad[3]["rationale"] = " "
        with self.assertRaises(Rejected) as caught:
            S.scope_table("scope-bad", bad)
        self.assertEqual(caught.exception.reason, "excluded-without-reason")
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        original = run_20()
        out = run_20(F.scope_rows() + [{"family": "lease:land-sublease"}], version="scope-v2")
        self.assertEqual(out["undecided"], ["lease:land-sublease"])
        self.assertIn("lease:land-sublease", out["outside_claim"])
        self.assertEqual(out["claim"], original["claim"])
        self.assertEqual(out["families"][:6], original["families"])
        self.assertNotEqual(out["digest"], original["digest"])

    def test_a_replay(self):
        self.assert_replay("scope-v1", run_20, D20)


class TestGroupB01_4(B01Case):
    """B01-4 Auctions, seller-only invitations and disputed predecessor stages never inflate open verified bids."""

    def scenario(self):
        stages = F.stages()
        stages[0]["eligibility"]["disputed"] = True
        linked = S.link_stages(stages)
        notices = F.scope_notices() + [dict(F.ASSET_SALE),
                                       {"notice_id": "N-EOI", "title": "Expression of interest", "payer": "government",
                                        "payee": "contractor", "participation": "open", "verified": True,
                                        "stage_id": "S-EOI"},
                                       {"notice_id": "N-UNVERIFIED", "title": "Road repair", "payer": "government",
                                        "payee": "contractor", "participation": "open", "verified": False}]
        return S.open_bid_count(notices, linked)

    def test_group_check(self):
        out = self.scenario()
        self.assertEqual((out["open"], out["counted"]), (1, ["N-OPEN"]))
        self.assertEqual(out["outside"], {"N-AUCTION": "disposal", "N-EOI": "disputed-stage", "N-SALE": "disposal",
                                          "N-SELLER": "restricted", "N-UNVERIFIED": "unverified"})
        self.assert_replay("group-b01-4", self.scenario, DG4)
