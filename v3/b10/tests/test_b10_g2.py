"""B10 group 2 (health and education): A, B and A-prime runs on synthetic hospital, supply and campus inputs."""
from v3.b10 import fixtures as F
from v3.b10 import health as H
from v3.b10.common import digest, review_record
from v3.b10.tests.base import B10Case

D06 = "b09e9d52f5696936d13264aeef74a3df78955ff7e724381dd7f76df3e4360d14"
D07 = "ce48d42a656f8111c56d63fd3e8ee57354973aae4239e5d4f206fe22f31e48aa"
D08 = "abc0645a30100ba25eca61f8f52a91d95bad2ba8a28807e2a38840605cf3431e"
D09 = "afa8f759a49ff1fa76f45d25da69a2f3b95ec596bbc5259df607d8772d7ea6ce"
D10 = "dc9a7ac412131d999d07dc8c1dd864b42ed4089a6cdaedb404e0f26faa3de47a"
DG2 = "7f1ac76ae68cc978b49dee6e3b50dd2b9861eb51578031f4e2013e96fb85db98"
CPS = "Central Purchase Section"


def run_06(shared=False, notices=None):
    return H.hospital_boards(F.HOSP_EDITION, F.CAMPUS_OF, F.HOSP_UNITS, notices or F.hospital_notices(shared))


def run_07(second=False):
    return [H.supply_order(o, F.SUPPLY_AGENCIES, F.HOSPITALS) for o in F.supply_orders(second)]


def run_08(admission=False):
    return H.tender_register(F.edu_notices(admission), F.EDU_OFFICES)


def run_09(section=CPS, signed=True, terms=F.INST_TERMS):
    return [H.institutional_tender(n, F.PURCHASE_UNITS, terms, F.AT) for n in F.equipment_notices(section, signed)]


def run_10(cites="PUR/2026/117", corr=None):
    return H.attach_corrigendum(corr or F.corrigendum(cites), F.edu_tenders())


def run_g2(admission=False):
    return H.campus_check((F.HOSP_EDITION, F.CAMPUS_OF, F.HOSP_UNITS, F.hospital_notices(True)),
                          F.campus_feed(admission), F.CAMPUS_OFFICES, F.PURCHASE_UNITS, F.INST_TERMS, F.AT,
                          (F.supply_orders(True), F.SUPPLY_AGENCIES, F.HOSPITALS), F.campus_corrigenda(admission),
                          F.edu_tenders())


class TestB10_06(B10Case):
    """B10.06 AIIMS campuses and a central hospital stay separate boards even when two share a host."""

    def test_a_original(self):
        out = run_06()
        self.assertEqual(sorted(out["boards"]), ["LEGAL-AIIMS-A|Alpha main campus", "LEGAL-AIIMS-B|Beta main campus",
                                                 "LEGAL-CH-G|Gamma city campus"])
        self.assertEqual((out["notices"]["H-A-1"]["institution"], out["notices"]["H-A-1"]["unit"]),
                         ("LEGAL-AIIMS-A", "AIIMS-A-STORES"))
        self.assertEqual(out["shared_hosts"], {})
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        original = run_06()
        out = run_06(shared=True)
        self.assertEqual(out["boards"], original["boards"])
        self.assertEqual({n: (out["notices"][n]["host"], out["notices"][n]["board"]) for n in ("H-A-1", "H-B-1")},
                         {"H-A-1": ("aiims-notices.invalid", "LEGAL-AIIMS-A|Alpha main campus"),
                          "H-B-1": ("aiims-notices.invalid", "LEGAL-AIIMS-B|Beta main campus")})
        self.assertEqual(out["shared_hosts"], {"aiims-notices.invalid": ["LEGAL-AIIMS-A|Alpha main campus",
                                                                         "LEGAL-AIIMS-B|Beta main campus"]})
        self.assertEqual(out["notices"]["H-G-1"], original["notices"]["H-G-1"])
        stray = F.hospital_notices(True) + [{"id": "H-X-1", "url": "https://aiims-notices.invalid/x/tenders/1",
                                             "issuing_unit": "Stores Section, AIIMS (Synthetic) Omega"}]
        row = run_06(notices=stray)["notices"]["H-X-1"]
        self.assertEqual((row["status"], row["institution"], row["host"]),
                         ("unattributed", None, "aiims-notices.invalid"))

    def test_a_replay(self):
        self.assert_replay("b10-06", run_06, D06, changed=lambda: run_06(shared=True))


class TestB10_07(B10Case):
    """B10.07 The supply agency stays buyer while each receiving hospital is a consignee row under its order."""

    def test_a_original(self):
        out = run_07()
        self.assertEqual([(o["order"], o["buyer"], [c["hospital"] for c in o["consignees"]]) for o in out],
                         [("MSO/PO/2026/311", "MSO-CENTRAL", ["HOSP-ALPHA"]),
                          ("MSC/PO/2026/88", "MSC-STATE-A", ["HOSP-GAMMA"])])
        self.assertEqual((out[0]["consignees"][0]["role"], out[0]["total"]), ("consignee", 4000))
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        original = run_07()
        out = run_07(second=True)
        self.assertEqual((out[0]["buyer"], out[0]["buyer_role"]), ("MSO-CENTRAL", "ordering-authority"))
        self.assertEqual([(c["hospital"], c["role"], c["quantity"]) for c in out[0]["consignees"]],
                         [("HOSP-ALPHA", "consignee", 4000), ("HOSP-BETA", "consignee", 2500)])
        self.assertEqual(out[0]["consignees"][0], original[0]["consignees"][0])
        self.assertEqual(out[1], original[1])
        headless = dict(F.supply_orders(True)[0], text=F.supply_orders(True)[0]["text"].split("\n", 1)[1])
        self.assertEqual(self.rejected(H.supply_order, headless, F.SUPPLY_AGENCIES, F.HOSPITALS).reason,
                         "ordering-authority-missing")

    def test_a_replay(self):
        self.assert_replay("b10-07", run_07, D07, changed=lambda: run_07(second=True))


class TestB10_08(B10Case):
    """B10.08 An admission notice contributes nothing to its purchasing office's tender register."""

    def test_a_original(self):
        out = run_08()
        self.assertEqual({o: [e["reference"] for e in rows] for o, rows in out["register"].items()},
                         {"CU-ALPHA-PURCHASE": ["CUA/PUR/2026/41"], "INST-BETA-STORES": ["IB/SP/2026/09"]})
        self.assertEqual((out["count"], out["excluded"]), (2, {}))
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original = run_08()
        out = run_08(admission=True)
        self.assertEqual(out["excluded"], {"E-2": "admission-notice"})
        self.assertEqual((out["register"], out["count"]), (original["register"], 2))

    def test_a_replay(self):
        self.assert_replay("b10-08", run_08, D08, changed=lambda: run_08(admission=True))


class TestB10_09(B10Case):
    """B10.09 A permitted equipment tender links its signing purchase unit to its official URL and reference."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual([(r["reference"], r["unit_id"], r["campus"]) for r in out],
                         [("IA/CPS/2026/52", "INST-A-CPS", "Main Campus"), ("IA/NC/2026/19", "INST-A-N-CPS",
                                                                            "North Campus")])
        self.assertEqual((out[0]["url"], out[0]["permission"]),
                         ("https://inst-alpha.invalid/tenders/ia-cps-2026-52",
                          {"snapshot": "inst-alpha-terms-2026-11", "rules": ["r-inst-tenders"]}))
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        original = run_09()
        out = run_09("Departmental Stores Section")
        self.assertEqual((out[0]["unit_id"], out[0]["section"]), ("INST-A-DSS", "Departmental Stores Section"))
        for f in ("reference", "url", "institution", "campus", "permission"):
            self.assertEqual(out[0][f], original[0][f])
        self.assertEqual(out[1], original[1])
        self.assertEqual(self.rejected(run_09, signed=False).reason, "purchase-section-unsigned")
        closed = {"snapshots": [dict(F.INST_TERMS["snapshots"][0], rules=[])]}
        self.assertEqual(self.rejected(run_09, terms=closed).detail["rights"], "no_grant")

    def test_a_replay(self):
        self.assert_replay("b10-09", run_09, D09, changed=lambda: run_09("Departmental Stores Section"))


class TestB10_10(B10Case):
    """B10.10 A campus corrigendum versions eligibility only on the tender its institution and reference name."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual(out["attached_to"], "T-A-117")
        self.assertEqual({t["key"]: [v["version"] for v in t["clauses"]["4.2"]] for t in out["tenders"]},
                         {"T-A-117": [1, 2], "T-A-118": [1], "T-B-117": [1]})
        self.assertEqual(out["tenders"][0]["clauses"]["4.2"][1]["text"], "two similar works in the last seven years")
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        original = run_10()
        out = run_10("PUR/2026/118")
        self.assertEqual(out["attached_to"], "T-A-118")
        self.assertEqual({t["key"]: [v["version"] for v in t["clauses"]["4.2"]] for t in out["tenders"]},
                         {"T-A-117": [1], "T-A-118": [1, 2], "T-B-117": [1]})
        self.assertEqual(out["tenders"][2], original["tenders"][2])
        self.assertEqual(self.rejected(run_10, "PUR/2026/119").reason, "no-matching-invitation")
        north = dict(F.corrigendum(), campus="North Campus")
        self.assertEqual(self.rejected(run_10, corr=north).reason, "campus-mismatch")

    def test_a_replay(self):
        self.assert_replay("b10-10", run_10, D10, changed=lambda: run_10("PUR/2026/118"))


class TestGroupB10_2(B10Case):
    """B10-2 A campus admission notice on the tenders path never becomes a tender; the original replays unchanged."""

    def test_group_check(self):
        original = run_g2()
        self.assertEqual((original["tender_count"], original["units"]), (1, ["INST-A-CPS"]))
        self.assertEqual(original["supply_buyers"], ["MSO-CENTRAL", "MSC-STATE-A"])
        self.assertEqual(len(original["boards"]), 3)
        changed = run_g2(admission=True)
        self.assertEqual(changed["excluded"], {"G-ADM-3": "admission-notice"})
        self.assertEqual(changed["corrigenda_refused"], {"CORR-ADM": "no-matching-invitation"})
        for f in ("register", "tender_count", "units", "tender_keys", "versions", "boards", "supply_buyers"):
            self.assertEqual(changed[f], original[f])
        replay = run_g2()
        record = review_record("B10-2", original, changed, replay)
        self.assertEqual((record["replay_equal"], record["original"]), (True, DG2))
        self.assertEqual(record["diff"], ["/corrigenda_refused/CORR-ADM", "/excluded/G-ADM-3"])
        ledger = self.ledger()
        self.assertEqual(ledger.put("b10-2-review", record), "written")
        self.assertEqual(ledger.put("b10-2-review", review_record("B10-2", original, changed, run_g2())), "duplicate")
