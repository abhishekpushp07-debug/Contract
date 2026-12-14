"""B15 group 1 (NCT boundaries): A, B and A-prime runs on the synthetic directory, charters, budget and buyer register."""
from copy import deepcopy

from v3.b15 import directory as D
from v3.b15 import fixtures as F
from v3.b15.common import digest
from v3.b15.tests.base import B15Case

D01 = "6d82c5956c2a95fad2d8a9adf00939d0944245ddd8469b081fc28c99eee25eac"
D02 = "2fd18ea8d41070885fe7237276c320bb7c34edff885591b125baef842e84ee6f"
D03 = "6aa4259edc3fbdff21ad792901d3a1726220eb1376529f36131273e3326a642a"
D04 = "780d7539231f409b20e9e34ecbd86e494933cda086cf0fd4ce72fbddf1a203b9"
D05 = "e64037aeb5fc433480d4d3b84daf3a19798a059a9aa7644f5ec43ceebb69161d"
DG1 = "2c260b45cdc705db47044193844b49622e3ae8090cd3caf9820a99277b1493dc"


def run_01(drop_page=None, pages=None, reference=None):
    pages = pages or F.directory_pages(drop_page=drop_page)
    return D.capture_directory(pages.get, F.DIR_URL % 1, reference or F.REFERENCE)


def run_02(dtc_category=None, charters=None):
    rows = F.directory_rows()
    if dtc_category:
        rows = [dict(r, category=dtc_category) if r["office"] == "DTC" else r for r in rows]
    return D.classify_bodies(rows, charters or F.charters(), F.CATEGORY_TYPES)


def run_03(same_url=False, identity=None):
    return D.review_aliases(F.directory_rows(academy_same_url=same_url), F.IDENTITY if identity is None else identity,
                            F.NAME_PAIRS)


def run_04(omit=(), drop_page=None):
    return D.reconcile_budget(F.budget_pages(drop_page), F.directory_rows(omit=omit), F.EDUCATION_ISSUERS)


def run_05(common=False):
    register = deepcopy(F.BUYERS)
    if common:
        for bid in ("DJB", "MCD", "POLICE"):
            register[bid]["worksite"] = F.COMMON_WORKSITE
    return D.jurisdiction(register)


def run_g1(same_url=False):
    rows = F.directory_rows(academy_same_url=same_url)
    capture = D.capture_directory(F.directory_pages(academy_same_url=same_url).get, F.DIR_URL % 1, F.REFERENCE)
    classes = D.classify_bodies(rows, F.charters(), F.CATEGORY_TYPES)
    aliases = D.review_aliases(rows, F.IDENTITY, F.NAME_PAIRS)
    return D.shared_host_labels(capture, classes, aliases)


class TestB15_01(B15Case):
    """B15.01 All four pages give 182 labels on 180 hosts; a missing final page or count change is flagged."""

    def test_a_original(self):
        out = run_01()
        self.assertEqual((out["state"], out["declared_pages"], out["flags"]), ("complete", 4, []))
        self.assertEqual(out["counts"], {"pages": 4, "labels": 182, "hosts": 180, "raw_hosts": 181})
        self.assertEqual([len(p["labels"]) for p in out["pages"]], [50, 50, 50, 32])
        self.assertEqual((out["pages"][0]["labels"][0], out["pages"][2]["links"][1]),
                         ("Transport Department", "https://WWW.dsci.syn-delhi.invalid/"))
        changed = run_01(reference=dict(F.REFERENCE, labels=183))
        self.assertEqual(changed["flags"], [{"flag": "count-change", "field": "labels", "reference": 183,
                                             "observed": 182}])
        cut = F.directory_pages()
        cut[F.DIR_URL % 3] = dict(cut[F.DIR_URL % 3], next=None)
        short = run_01(pages=cut)
        self.assertEqual(short["flags"][0], {"flag": "missing-final-page", "pages": [4]})
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01()
        out = run_01(drop_page=4)
        self.assertEqual(out["state"], "incomplete")
        self.assertEqual(out["flags"], [
            {"flag": "page-unavailable", "page": 4, "url": F.DIR_URL % 4},
            {"flag": "missing-final-page", "pages": [4]},
            {"flag": "count-change", "field": "pages", "reference": 4, "observed": 3},
            {"flag": "count-change", "field": "labels", "reference": 182, "observed": 150},
            {"flag": "count-change", "field": "hosts", "reference": 180, "observed": 148}])
        self.assertEqual(out["pages"], original["pages"][:3])
        self.assertEqual([p["digest"] for p in out["pages"]], [p["digest"] for p in original["pages"][:3]])

    def test_a_replay(self):
        again = self.assert_replay("b15-01", run_01, D01)
        self.assertEqual(again["counts"]["labels"], 182)


class TestB15_02(B15Case):
    """B15.02 Body types come from charters or signed notices; DJB is typed by its NIT and DTC stays apart from Transport."""

    def test_a_original(self):
        out = run_02()
        self.assertEqual(out["bodies"]["DJB"], {"label": "Delhi Jal Board", "type": "statutory-body", "parent": "UD",
                                                "basis": {"kind": "signed-notice", "ref": "NIT 05 (2026-27)",
                                                          "source": "DL07"},
                                                "directory_category": "Corporations and Boards"})
        self.assertEqual((out["bodies"]["DTC"]["type"], out["bodies"]["DTC"]["parent"]), ("statutory-body", "TRANSPORT"))
        self.assertEqual(out["bodies"]["TRANSPORT"]["type"], "department")
        self.assertEqual(out["counts"], {"department": 47, "directorate": 42, "statutory-body": 42, "hospital": 3,
                                         "training-institute": 1, "other-office": 44})
        self.assertEqual((out["unclassified"], out["review"]), (["ACAD-HI", "SYN-OFF-077", "SYN-OFF-151"], []))
        no_nit = {k: v for k, v in F.charters().items() if k != "DJB"}
        self.assertEqual(run_02(charters=no_nit)["bodies"]["DJB"]["type"], None)
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02()
        out = run_02(dtc_category="Departments")
        self.assertEqual(out["review"], [{"office": "DTC", "reason": "directory-category-disagrees",
                                          "category": "Departments", "evidence_type": "statutory-body"}])
        self.assertEqual((out["bodies"]["DTC"]["type"], out["bodies"]["DTC"]["basis"]),
                         ("statutory-body", original["bodies"]["DTC"]["basis"]))
        self.assertNotIn("DTC", out["by_type"]["department"])
        self.assertEqual(out["counts"], original["counts"])
        self.assertEqual({k: v for k, v in out["bodies"].items() if k != "DTC"},
                         {k: v for k, v in original["bodies"].items() if k != "DTC"})

    def test_a_replay(self):
        again = self.assert_replay("b15-02", run_02, D02)
        self.assertEqual(again["bodies"]["DJB"]["type"], "statutory-body")


class TestB15_03(B15Case):
    """B15.03 Shared hosts and bilingual names keep every raw label; a pair links only on cited legal identity."""

    def test_a_original(self):
        out = run_03()
        self.assertEqual((out["labels_kept"], out["hosts"], out["merged"]), (182, 180, 1))
        self.assertEqual(out["shared_hosts"], {
            "dsci.syn-delhi.invalid": ["Delhi State Cancer Institute (East)", "Delhi State Cancer Institute (West)"],
            "health.syn-delhi.invalid": ["Department of Health and Family Welfare",
                                         "Directorate General of Health Services"]})
        self.assertEqual([(p["ids"], p["decision"]) for p in out["pairs"]],
                         [(["ACAD-EN", "ACAD-HI"], "review"), (["DGHS", "HFW"], "distinct"),
                          (["DSCI-E", "DSCI-W"], "linked")])
        self.assertEqual(out["pairs"][0]["labels"], ["Hindi Academy", "हिन्दी अकादमी"])
        unproven = run_03(identity=[])
        self.assertEqual(({p["decision"] for p in unproven["pairs"]}, unproven["merged"]), ({"review"}, 0))
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original = run_03()
        out = run_03(same_url=True)
        self.assertEqual((out["labels_kept"], out["hosts"], out["merged"]), (182, 179, 1))
        self.assertEqual(out["pairs"][0], {"ids": ["ACAD-EN", "ACAD-HI"], "labels": ["Hindi Academy", "हिन्दी अकादमी"],
                                           "basis": ["multilingual-name", "shared-host"], "decision": "review",
                                           "evidence": None})
        self.assertEqual(out["shared_hosts"]["hindiacademy.syn-delhi.invalid"], ["Hindi Academy", "हिन्दी अकादमी"])
        self.assertEqual(out["pairs"][1:], original["pairs"][1:])
        for name, labels in original["shared_hosts"].items():
            self.assertEqual(out["shared_hosts"][name], labels)

    def test_a_replay(self):
        again = self.assert_replay("b15-03", run_03, D03)
        self.assertEqual(again["labels_kept"], 182)


class TestB15_04(B15Case):
    """B15.04 D-1 to D-36 are accounted for; the Directorate of Education stays in through its education notices."""

    def test_a_original(self):
        out = run_04()
        self.assertEqual(out["codes"], ["D-%d" % n for n in range(1, 37)])
        self.assertEqual((out["missing"], out["unexpected"], out["accounted"]), ([], [], True))
        self.assertEqual(out["counts"], {"directory": 43, "education-only": 0, "budget-only": 1})
        self.assertEqual(out["units"]["D-7"][0], {"unit": "Directorate of Education", "status": "directory",
                                                  "office": "DOE", "education": True})
        self.assertEqual(out["units"]["D-9"][3]["status"], "budget-only")
        self.assertEqual(out["education_only_issuers"], ["DIET Keshav Puram", "Patrachar Vidyalaya"])
        half = run_04(drop_page=2)
        self.assertEqual((half["missing"], half["accounted"]), (["D-%d" % n for n in range(19, 37)], False))
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        out = run_04(omit=("DOE",))
        self.assertEqual(out["units"]["D-7"][0], {"unit": "Directorate of Education", "status": "education-only",
                                                  "office": None, "education": True})
        self.assertEqual(out["counts"], {"directory": 42, "education-only": 1, "budget-only": 1})
        self.assertEqual((out["codes"], out["accounted"]), (original["codes"], True))
        self.assertEqual(out["education_only_issuers"], ["DIET Keshav Puram", "Directorate of Education",
                                                         "Patrachar Vidyalaya"])
        self.assertEqual(out["units"]["D-7"][1:], original["units"]["D-7"][1:])
        self.assertEqual({k: v for k, v in out["units"].items() if k != "D-7"},
                         {k: v for k, v in original["units"].items() if k != "D-7"})

    def test_a_replay(self):
        again = self.assert_replay("b15-04", run_04, D04)
        self.assertTrue(again["accounted"])


class TestB15_05(B15Case):
    """B15.05 DJB, MCD and Delhi Police land in GNCTD, municipal and Union groups whatever their worksite."""

    def test_a_original(self):
        out = run_05()
        self.assertEqual(out["groups"], {"gnctd": ["DJB", "DOE", "GTBH", "HFW", "PWD"], "municipal": ["MCD", "NDMC-C"],
                                         "union": ["POLICE"], "unresolved": ["SYN-UNK"]})
        self.assertEqual([out["buyers"][b] for b in ("DJB", "MCD", "POLICE")],
                         [{"group": "gnctd", "basis": "statutory-description", "source": "DL07"},
                          {"group": "municipal", "basis": "civic-record", "source": "DL09"},
                          {"group": "union", "basis": "union-demand", "source": "DL10"}])
        self.assertEqual((out["buyers"]["SYN-UNK"]["group"], out["worksites"]["SYN-UNK"]),
                         ("unresolved", "SYN Delhi 110003"))
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05()
        out = run_05(common=True)
        self.assertEqual({out["worksites"][b] for b in ("DJB", "MCD", "POLICE")}, {F.COMMON_WORKSITE})
        self.assertEqual((out["groups"], out["buyers"]), (original["groups"], original["buyers"]))
        self.assertEqual(len({out["buyers"][b]["group"] for b in ("DJB", "MCD", "POLICE")}), 3)
        self.assertEqual({k: v for k, v in out["worksites"].items() if k not in ("DJB", "MCD", "POLICE")},
                         {k: v for k, v in original["worksites"].items() if k not in ("DJB", "MCD", "POLICE")})

    def test_a_replay(self):
        again = self.assert_replay("b15-05", run_05, D05)
        self.assertEqual(again["groups"]["union"], ["POLICE"])


class TestGroupB15_1(B15Case):
    """B15-1 Labels that share a host stay distinct rows with their own type and pair decision."""

    def test_group(self):
        out = run_g1()
        self.assertEqual((out["capture"], out["labels"], out["hosts"], out["labels_kept"]), ("complete", 182, 180, 182))
        self.assertEqual(out["shared"]["dsci.syn-delhi.invalid"], [
            {"label": "Delhi State Cancer Institute (East)", "office": "DSCI-E", "type": "hospital",
             "pair_decision": "linked"},
            {"label": "Delhi State Cancer Institute (West)", "office": "DSCI-W", "type": "hospital",
             "pair_decision": "linked"}])
        self.assertEqual([(r["office"], r["type"], r["pair_decision"]) for r in out["shared"]["health.syn-delhi.invalid"]],
                         [("HFW", "department", "distinct"), ("DGHS", "directorate", "distinct")])
        self.assertEqual(out["distinct_labels"], 4)
        shared_academy = run_g1(same_url=True)
        self.assertEqual([(r["office"], r["type"], r["pair_decision"])
                          for r in shared_academy["shared"]["hindiacademy.syn-delhi.invalid"]],
                         [("ACAD-EN", "other-office", "review"), ("ACAD-HI", None, "review")])
        self.assertEqual(shared_academy["labels_kept"], 182)
        self.assertEqual(digest(out), DG1)
        self.assert_replay("b15-g1", run_g1, DG1)
