"""B19 group 1 (department keys): A, B and A-prime runs on a synthetic 54-department directory and its neighbours."""
from v3.b19 import departments as D
from v3.b19 import fixtures as F
from v3.b19.common import Ledger, digest
from v3.b19.tests.base import B19Case

D01 = "d2879e700155d216c53ec2c0e754746f6ffd311d5d6fc4ea82270fbc4ebb07eb"
D02 = "a18a6d6c1eb2ee20fe4d00df173ca418af93a339d0bd5070aa61e13abdaca440"
D03 = "33a9971638c0611a2475b46ac097468378709022ac45d4692bd4474eaa17e1b0"
D04 = "569cd9d6290a2cdbc8c9c7ff613457fab25ac413182febd8c952a756277440c8"
D05 = "0bfb826a5bc107971e6b357d73dd384b2c945d566285f7d02636a127e4c61de5"
DG1 = "00f21483992d688b33baa1746a9941c9997053d69d05bbc8f81d1b2925ff8bd3"
RECHECK = "2026-12-21"
COMBINED = F.PORTAL + "/dept/planning-statistics-programme-monitoring"


def run_01(map_agri_marketing=False):
    return D.import_directory(F.directory_html(map_agri_marketing), F.OBSERVED_ON, F.DIRECTORY_URL)


def run_02(duplicate=None, rename=None, extra=None):
    return D.compare_filter(run_01(), F.filter_html(duplicate, rename, extra))


def deps():
    return {p["id"]: p["label"] for p in run_01()["pairs"]}


def run_03(shared=False):
    return D.map_alternate(deps(), F.alternate_directory(shared))


def run_04(drop_notice_for=None):
    evidence = F.route_evidence(drop_notice_for) + D.filter_entries(run_02())
    return D.route_register(deps(), evidence, F.REVIEWER, RECHECK)


def run_05(city_only=False):
    return D.classify_authorities(F.authorities(city_only))


def run_g1():
    return D.department_keys(run_01(), run_02(), run_03(shared=True))


class TestB19_01(B19Case):
    """B19.01 All 54 option values and unmodified labels are kept; Agriculture and Agricultural Marketing stay apart."""

    def test_a_original(self):
        out = run_01()
        self.assertEqual((out["rows"], out["unique_pairs"], out["unique_ids"], out["flags"], out["state"]),
                         (54, 54, 54, [], "promoted"))
        self.assertIn({"id": F.AGRI, "label": "Agriculture"}, out["pairs"])
        self.assertIn({"id": F.AGRI_MKT, "label": "Agricultural Marketing"}, out["pairs"])
        self.assertIn({"id": "120", "label": "Industry, Commerce & Enterprises"}, out["pairs"])  # label not folded
        self.assertEqual((out["observed_on"], out["source"]), (F.OBSERVED_ON, F.DIRECTORY_URL))
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01()
        out = run_01(map_agri_marketing=True)
        self.assertEqual(out["flags"], [{"flag": "repeated-id", "id": F.AGRI,
                                         "labels": ["Agriculture", "Agricultural Marketing"]}])
        self.assertEqual((out["state"], out["unique_ids"], out["rows"]), ("held", 53, 54))
        self.assertNotIn(F.AGRI_MKT, [p["id"] for p in out["pairs"]])
        self.assertEqual([p for p in out["pairs"] if p["label"] != "Agricultural Marketing"],
                         [p for p in original["pairs"] if p["label"] != "Agricultural Marketing"])

    def test_a_replay(self):
        again = self.assert_replay("b19-01", run_01, D01)
        self.assertEqual(again["state"], "promoted")


class TestB19_02(B19Case):
    """B19.02 The filter matches all 54 IDs; a duplicate that keeps 54 entries is reported as repeated and missing."""

    def test_a_original(self):
        out = run_02()
        self.assertEqual((out["entries"], out["matches"], out["complete"]),
                         ({"directory": 54, "filter": 54}, 54, True))
        self.assertEqual((out["new"], out["missing"], out["renamed"], out["repeated"]),
                         ([], [], [], {"directory": [], "filter": []}))
        self.assertEqual(digest(out), D02)
        other = run_02(rename=(F.TOURISM, "Tourism Dept (synthetic rename)"), extra=("199", "Synthetic New Office"))
        self.assertEqual((other["renamed"], other["new"], other["matches"]),
                         ([{"id": F.TOURISM, "directory": "Tourism", "filter": "Tourism Dept (synthetic rename)"}],
                          ["199"], 53))

    def test_b_changed(self):
        original = run_02()
        out = run_02(duplicate=(F.TOURISM, F.TRANSPORT))
        self.assertEqual(out["entries"], {"directory": 54, "filter": 54})  # the count alone still looks right
        self.assertEqual((out["matches"], out["missing"], out["new"], out["repeated"], out["complete"]),
                         (52, [F.TOURISM], [], {"directory": [], "filter": [F.TRANSPORT]}, False))
        self.assertEqual(out["matched_ids"], [i for i in original["matched_ids"] if i not in (F.TOURISM, F.TRANSPORT)])

    def test_a_replay(self):
        again = self.assert_replay("b19-02", run_02, D02)
        self.assertEqual(again["matches"], 54)


class TestB19_03(B19Case):
    """B19.03 Planning and Statistics and Programme Monitoring stay two records under one combined directory link."""

    def test_a_original(self):
        out = run_03()
        self.assertEqual((out["distinct_departments"], out["links"], out["shared"], out["ambiguous"]),
                         (54, 54, {}, []))
        self.assertEqual(out["unmatched"], [F.UNLISTED_ENTRY])
        self.assertEqual(out["departments"][F.PLANNING]["directory_labels"], ["Department of Planning and Statistics"])
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original = run_03()
        out = run_03(shared=True)
        self.assertEqual((out["distinct_departments"], out["links"]), (54, 53))
        self.assertEqual(out["shared"], {COMBINED: {"titles": ["Planning, Statistics and Programme Monitoring Department"],
                                                    "departments": [F.PLANNING, F.PROGRAMME]}})
        self.assertEqual(out["departments"][F.PLANNING], {"label": "Planning & Statistics", "links": [COMBINED],
                                                         "directory_labels": ["Department of Planning and Statistics"]})
        self.assertEqual(out["departments"][F.PROGRAMME], {"label": "Programme Monitoring", "links": [COMBINED],
                                                          "directory_labels": ["Department of Programme Monitoring"]})
        self.assertEqual({k: v for k, v in out["departments"].items() if k not in (F.PLANNING, F.PROGRAMME)},
                         {k: v for k, v in original["departments"].items() if k not in (F.PLANNING, F.PROGRAMME)})

    def test_a_replay(self):
        again = self.assert_replay("b19-03", run_03, D03)
        self.assertEqual(again["shared"], {})


class TestB19_04(B19Case):
    """B19.04 Every department has verified evidence or a gap with owner and recheck; a filter entry proves nothing."""

    def test_a_original(self):
        out = run_04()
        self.assertTrue(out["accounted"])
        self.assertEqual(out["verified"], {"publication": 51, "submission": 48})
        self.assertEqual(len(out["rows"]), 54)
        self.assertEqual(out["rows"][F.ID["Judicial"]]["publication"],
                         {"state": "gap", "reason": "filter-only", "owner": F.REVIEWER, "recheck": RECHECK})
        self.assertEqual(out["rows"][F.TOURISM]["publication"],
                         {"state": "verified", "evidence": ["https://wbtenders.invalid/notice/%s-01" % F.TOURISM]})
        self.assertEqual(len(out["queue"]), 9)
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        out = run_04(drop_notice_for=F.TOURISM)
        self.assertEqual(out["rows"][F.TOURISM]["publication"],
                         {"state": "gap", "reason": "filter-only", "owner": F.REVIEWER, "recheck": RECHECK})
        self.assertEqual(out["rows"][F.TOURISM]["submission"], original["rows"][F.TOURISM]["submission"])
        self.assertEqual(out["verified"], {"publication": 50, "submission": 48})
        self.assertIn({"department": F.TOURISM, "role": "publication", "reason": "filter-only", "owner": F.REVIEWER,
                       "recheck": RECHECK}, out["queue"])
        self.assertTrue(out["accounted"])
        self.assertEqual({k: v for k, v in out["rows"].items() if k != F.TOURISM},
                         {k: v for k, v in original["rows"].items() if k != F.TOURISM})

    def test_a_replay(self):
        again = self.assert_replay("b19-04", run_04, D04)
        self.assertEqual(again["verified"]["publication"], 51)


class TestB19_05(B19Case):
    """B19.05 Each authority type has dated affiliation evidence; a city or footer never fills a parent link."""

    def test_a_original(self):
        out = run_05()
        self.assertEqual(out["evidenced_by_type"], {
            "board": ["AUTH-SYN-PCB"], "university": ["AUTH-SYN-UNIV"], "directorate": ["AUTH-SYN-DHS"],
            "local_body": ["AUTH-GORSHA-GP"], "utility": ["AUTH-WBSEDCL", "AUTH-WBSETCL"]})
        self.assertEqual(out["types_without_evidence"], [])
        self.assertEqual(out["nodes"]["AUTH-WBSETCL"]["affiliation"],
                         {"doc": "SYN-PWR-NOTIF-02", "dated": "2007-04-01", "kind": "notification"})
        self.assertEqual((out["nodes"]["AUTH-SYN-DPL"]["parent"], out["nodes"]["AUTH-SYN-DPL"]["state"]),
                         (None, "unresolved"))
        self.assertEqual(out["review"], [{"node": "AUTH-SYN-DPL", "claimed_parent": F.POWER,
                                          "reason": "unsupported-evidence:website-footer"}])
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05()
        out = run_05(city_only=True)
        self.assertEqual(out["nodes"]["AUTH-WBSETCL"]["parent"], None)
        self.assertEqual((out["nodes"]["AUTH-WBSETCL"]["state"], out["nodes"]["AUTH-WBSETCL"]["reason"]),
                         ("unresolved", "unsupported-evidence:city"))
        self.assertEqual(out["evidenced_by_type"]["utility"], ["AUTH-WBSEDCL"])
        self.assertEqual({k: v for k, v in out["nodes"].items() if k != "AUTH-WBSETCL"},
                         {k: v for k, v in original["nodes"].items() if k != "AUTH-WBSETCL"})

    def test_a_replay(self):
        again = self.assert_replay("b19-05", run_05, D05)
        self.assertEqual(again["nodes"]["AUTH-WBSETCL"]["state"], "affiliated")


class TestGroupB19_1(B19Case):
    """B19-1 A combined planning link in another directory leaves 54 distinct department keys; replay is unchanged."""

    def test_group_check(self):
        out = run_g1()
        self.assertEqual((out["count"], out["distinct"], out["filter_matches"]), (54, True, 54))
        self.assertIn(F.PLANNING, out["keys"])
        self.assertIn(F.PROGRAMME, out["keys"])
        self.assertEqual(out["diff"]["combined_links"], [{
            "url": COMBINED, "departments": [F.PLANNING, F.PROGRAMME],
            "labels": ["Department of Planning and Statistics", "Department of Programme Monitoring"]}])
        self.assertEqual((out["diff"]["alternate_links"], out["diff"]["department_keys"]), (53, 54))
        self.assertEqual(out["review"]["state"], "pending-private-review")
        self.assertEqual(digest(out), DG1)
        ledger = Ledger(self.tmpdir() / "g1.jsonl")
        self.assertEqual(ledger.put("b19-g1", out), "written")
        before = ledger.bytes()
        self.assertEqual(ledger.put("b19-g1", run_g1()), "duplicate")
        self.assertEqual(ledger.bytes(), before)
