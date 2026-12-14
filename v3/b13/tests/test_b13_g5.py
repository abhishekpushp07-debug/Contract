"""B13 group 5 (UP omissions): A, B and A-prime runs on synthetic indexes, territories, aliases, sectors and roster rows."""
from v3.b13 import allocations as A
from v3.b13 import fixtures as F
from v3.b13 import omissions as O
from v3.b13 import publicity as P
from v3.b13.common import digest
from v3.b13.tests.base import B13Case

D21 = "da5f34aff693ab18d6d1cdbb76c0c802e99fe622ed6069145e8954e3e4f1ad08"
D22 = "98ffb10c83dca6a06514d89b35efc1c81fd524507c3c2b1c958747c2894929d8"
D23 = "42435599d7d8a69e69aaf18689d7c4df156a1a9387f3724e9f455855ce8f5a25"
D24 = "1dee6bbb6c1f4d1f3dd8dfeefc45dcdeb93908092ae9733bf10dff8864e2fee7"
D25 = "301efde7fdfc3ac828d5269b9416f2d059ba06bf36bf242cbeef366bb7c9e0c2"
DG5 = "e02e924841007d061932d4f19591fc905de024da14ba605b031155ed90f591cd"
PWD_LABEL = {"value": "1142", "label": "लोक निर्माण विभाग, मुख्य अभियन्ता कार्यालय"}


def run_21(insert_eoi=False):
    return O.reconcile_index(F.CURRENT_INDEX, F.ARCHIVE_INDEX, F.homepage_links(insert_eoi))


def run_22(london=False):
    return O.ad_geography(F.ad_territories(london), F.UP_DISTRICTS)


def run_23(respell=False):
    return O.link_aliases(F.alias_variants(respell), F.DEPT_RECORDS)


def run_24(drop_check=None):
    return O.sector_coverage(F.SECTOR_CHECKLIST, F.sector_channels(drop_check), F.SECTOR_EXCEPTIONS)


def run_25(extra=(), unavailable=()):
    inventory = A.portfolio_inventory(F.portfolios(unavailable), F.ORDERS, F.DEPARTMENTS, F.AS_OF)
    classes = A.classify_filters(A.capture_filters(F.options(extra=extra)), F.roster(), F.GENERIC)
    crosswalk = A.grant_crosswalk(F.grants(), F.grant_mappings(), F.ORDERS, F.AS_OF)
    return O.unmatched_report(inventory, classes, crosswalk, F.PORTAL_ORGS, F.AS_OF)


def run_g5(insert_eoi=True, homepage_down=None):
    channels = P.authority_channels(F.authority_sites(homepage_down=homepage_down))
    return O.authority_index_check(channels, "UPEIDA", run_21(insert_eoi), F.AS_OF)


class TestB13_21(B13Case):
    """B13.21 A visible homepage EOI triggers reconciliation even when UPEIDA's current index shows zero."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual(out, {"current_count": 0, "matched": {"H0": "archive"}, "queue": [],
                               "state": "empty-consistent"})
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        out = run_21(insert_eoi=True)
        self.assertEqual((out["state"], out["current_count"]), ("reconcile", 0))
        self.assertEqual(out["queue"], [{"id": "H1", "ref": F.VINDHYA, "title": "EOI - Vindhya Expressway",
                                         "action": "portal-check", "reason": "homepage-eoi-not-indexed"}])
        self.assertEqual(out["matched"], original["matched"])

    def test_a_replay(self):
        again = self.assert_replay("b13-21", run_21, D21)
        self.assertEqual(again["queue"], [])


class TestB13_22(B13Case):
    """B13.22 London and Bhopal are kept as advertising locations and refused as UP district identifiers."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual([t["district"] for t in out["ads"]["AD-SYN-0101"]], ["SYN-UPD-LKO", "SYN-UPD-GBN"])
        self.assertEqual(out["ads"]["AD-SYN-0102"][0], {"label": "Bhopal", "district": None,
                                                        "kind": "advertising-location"})
        self.assertEqual(O.district_id("लखनऊ", F.UP_DISTRICTS), "SYN-UPD-LKO")
        self.assertEqual(self.rejected(O.district_id, "Bhopal", F.UP_DISTRICTS).reason, "not-a-up-district")
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        out = run_22(london=True)
        self.assertEqual(out["ads"]["AD-SYN-0103"], [{"label": "London", "district": None,
                                                      "kind": "advertising-location"}])
        self.assertEqual(self.rejected(O.district_id, "London", F.UP_DISTRICTS).reason, "not-a-up-district")
        for ad in ("AD-SYN-0101", "AD-SYN-0102"):
            self.assertEqual(out["ads"][ad], original["ads"][ad])

    def test_a_replay(self):
        again = self.assert_replay("b13-22", run_22, D22)
        self.assertEqual(again["ads"]["AD-SYN-0103"][0]["district"], "SYN-UPD-VNS")


class TestB13_23(B13Case):
    """B13.23 GeM and Invest UP variants of the industrial department link through the office; raw labels are kept."""

    def test_a_original(self):
        out = run_23()
        self.assertEqual(out["departments"]["IIDD"]["variants"], ["V-GEM", "V-IUP"])
        self.assertEqual(out["departments"]["IIDD"]["offices"], ["SYN-OFF-IUP-LKO"])
        self.assertEqual(out["variants"]["V-IUP"]["evidence"], {"office": "SYN-OFF-IUP-LKO",
                                                                "record": "SYN-DEPARTMENT-RECORDS",
                                                                "date": "2026-09-15"})
        self.assertIn("SYN अवस्थापना एवं औद्योगिक विकास विभाग", out["departments"]["IIDD"]["labels"])
        self.assertEqual((out["variants"]["V-X"]["state"], out["variants"]["V-X"]["dept"]), ("no-office", None))
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        original = run_23()
        out = run_23(respell=True)
        row = out["variants"]["V-IUP"]
        self.assertEqual((row["state"], row["dept"], row["office"]), ("linked", "IIDD", "SYN-OFF-IUP-LKO"))
        self.assertEqual(row["label_en"], "SYN Infrastucture & Industrial Devlopment Deptt.")
        self.assertIn("SYN Infrastucture & Industrial Devlopment Deptt.", out["departments"]["IIDD"]["labels"])
        for vid in ("V-GEM", "V-PWD", "V-X"):
            self.assertEqual(out["variants"][vid], original["variants"][vid])
        self.assertEqual(out["departments"]["PWD"], original["departments"]["PWD"])

    def test_a_replay(self):
        again = self.assert_replay("b13-23", run_23, D23)
        self.assertEqual(again["variants"]["V-GEM"]["dept"], "IIDD")


class TestB13_24(B13Case):
    """B13.24 Energy, irrigation, health and rural offices each need a tested route or a dated unresolved exception."""

    def test_a_original(self):
        out = run_24()
        self.assertEqual((out["complete"], out["violations"]), (True, []))
        self.assertEqual({s: len(c["covered"]) for s, c in out["sectors"].items()},
                         {"energy": 2, "irrigation": 2, "health": 2, "rural-development": 1})
        self.assertEqual(out["sectors"]["rural-development"]["exception"], ["SYN-OFF-RD-DRDA-LKO"])
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original = run_24()
        out = run_24(drop_check="SYN-OFF-IRR-AGRA-DIV2")
        self.assertFalse(out["complete"])
        self.assertEqual(out["violations"], [{"office": "SYN-OFF-IRR-AGRA-DIV2", "sector": "irrigation",
                                              "reason": "no-tested-route-or-dated-exception"}])
        self.assertEqual(out["sectors"]["irrigation"]["covered"], ["SYN-OFF-IRR-LKO-DIV1"])
        for sector in ("energy", "health", "rural-development"):
            self.assertEqual(out["sectors"][sector], original["sectors"][sector])

    def test_a_replay(self):
        again = self.assert_replay("b13-24", run_24, D24)
        self.assertTrue(again["complete"])


class TestB13_25(B13Case):
    """B13.25 Unmatched rows are listed per source with follow-up dates; department IDs are counted once, never summed."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual((out["department_count"], len(out["department_ids"])), (12, 12))
        self.assertEqual(out["source_rows"], {"UP01": 9, "UP02": 141, "UP03": 7, "portal": 5})
        self.assertEqual({k: len(v) for k, v in out["unmatched"].items()}, {"UP01": 0, "UP02": 20, "UP03": 1,
                                                                            "portal": 1})
        self.assertEqual({r["follow_up"] for rows in out["unmatched"].values() for r in rows}, {"2026-12-28"})
        gap = run_25(unavailable=("P-I2",))
        self.assertEqual(gap["unmatched"]["UP01"], [
            {"row": "P-I2", "reason": "link-unavailable:404", "follow_up": "2026-12-28"},
            {"row": "RD", "reason": "department-without-reconciled-portfolio", "follow_up": "2026-12-28"}])
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(extra=[PWD_LABEL])
        self.assertEqual((out["department_count"], out["department_ids"]),
                         (original["department_count"], original["department_ids"]))
        self.assertEqual(out["source_rows"]["UP02"], 142)
        self.assertNotEqual(out["department_count"], sum(out["source_rows"].values()))
        self.assertEqual(out["unmatched"], original["unmatched"])

    def test_a_replay(self):
        again = self.assert_replay("b13-25", run_25, D25)
        self.assertEqual(again["department_count"], 12)


class TestGroupB13_5(B13Case):
    """B13-5 An authority homepage and an empty tender index are read together before zero is accepted."""

    def test_group(self):
        out = run_g5()
        self.assertEqual((out["state"], out["index_count"], out["homepage"]),
                         ("reconcile", 0, "https://upeida.invalid/"))
        self.assertEqual(out["follow_ups"], [{"ref": F.VINDHYA, "action": "portal-check", "due": "2026-12-28"}])
        quiet = run_g5(insert_eoi=False)
        self.assertEqual((quiet["state"], quiet["follow_ups"]), ("empty-consistent", []))
        down = run_g5(insert_eoi=False, homepage_down="UPEIDA")
        self.assertEqual((down["state"], down["follow_ups"]),
                         ("unverified-empty", [{"ref": None, "action": "homepage-recheck", "due": "2026-12-28"}]))
        self.assertEqual(down["archive"], quiet["archive"])
        self.assert_replay("b13-g5", run_g5, DG5)
