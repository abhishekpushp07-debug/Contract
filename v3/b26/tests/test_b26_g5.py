"""B26 group 5 (regional): A, B and A-prime runs on aliases, consignment roles, Mahe routes, money cells and rights."""
from v3.b26 import fixtures as F
from v3.b26 import regional as R
from v3.b26.common import diff, digest
from v3.b26.tests.base import B26Case

D21 = "0f7323d1bcbdd1581a90c0e9f7ddaadd07c120e04152d64271c735028d7ac18e"
D22 = "dd5817060711bb004106ec1bf219788815e75c0c26526a8c221126867bc8676f"
D23 = "8cb8e5f34f72264fbcd26d764ea6734c4cc6b21a2cbef42af4d1f1d08ef93a2b"
D24 = "e6085fc09556c0153f82f1182ec11301c87bea43b831a3f3eb974031b306f9fc"
D25 = "ba463c8260743241cfc4fcde155af565e299eda599cce910876075df86342cee"
DG5 = "b412ca651b81377dce507c4c112a0a85bd615b8f7b743d653e7ad53082e7bd6b"
KK = "SYN-TN-KK-COLLECTORATE"
DEPOT = "SYN Mainland Transit Depot, Beypore, Kozhikode 673015"


def run_21(drop=False):
    return R.alias_table(F.RG_ALIASES, F.rg_confirmations(drop), F.RG_OFFICE_SCRIPT)


def run_22(buyer_at_depot=False):
    return R.consignment_locations(F.rg_consignment(buyer_at_depot))


def run_23(waypoint=False):
    return R.locate_worksite(F.rg_mahe_site(waypoint), F.PY_DISTRICTS)


def run_24(blank=False):
    return R.financial_fields(F.rg_financial_rows(blank))


def run_25(withdraw=None):
    return R.permission_table(F.rg_resources(), F.rg_terms(withdraw), F.RG_AT)


def run_g5(blank_closing=False, sailing_days=0):
    changes = F.ld_changes(sailing_days) if sailing_days else []
    return R.group_check(F.rg_closing_rows(blank_closing), F.ld_timetable(), changes, F.rg_consignment(True))


class TestB26_21(B26Case):
    """B26.21 Tamil and Malayalam variants keep their source spelling until the issuing office confirms identity."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual([(a["id"], a["script"], a["status"], a["cross_script"]) for a in out["aliases"]],
                         [("AL-ML-1", "MALAYALAM", "confirmed", True), ("AL-ML-2", "MALAYALAM", "confirmed", False),
                          ("AL-TA-1", "TAMIL", "confirmed", False)])
        self.assertEqual(out["linked"], {KK: ["AL-ML-1", "AL-TA-1"], "SYN-KL-TVM-CORP": ["AL-ML-2"]})
        self.assertEqual(out["aliases"][0]["source_text"], "കന്യാകുമാരി ജില്ലാ കളക്ടറേറ്റ്")
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        out = run_21(drop=True)
        ml = out["aliases"][0]
        self.assertEqual((ml["status"], ml["linked_to"], ml["confirmation"]), ("unconfirmed", None, None))
        self.assertEqual(ml["source_text"], original["aliases"][0]["source_text"])
        self.assertEqual(out["pending"], ["AL-ML-1"])
        self.assertEqual(out["linked"], {KK: ["AL-TA-1"], "SYN-KL-TVM-CORP": ["AL-ML-2"]})
        self.assertEqual(out["aliases"][1:], original["aliases"][1:])
        mixed = [dict(F.RG_ALIASES[0], source_text="கன்னியாகுமரி കളക്ടറേറ്റ്")]
        err = self.rejected(R.alias_table, mixed, F.rg_confirmations(), F.RG_OFFICE_SCRIPT)
        self.assertEqual((err.reason, err.detail), ("alias-script-mixed", {"alias": "AL-TA-1",
                                                                           "scripts": ["MALAYALAM", "TAMIL"]}))

    def test_a_replay(self):
        again = self.assert_replay("b26-21", run_21, D21, between=lambda: run_21(drop=True))
        self.assertEqual(again["pending"], [])


class TestB26_22(B26Case):
    """B26.22 One consignment keeps mainland dispatch, island delivery and contracting office as separate roles."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual({k: v["region"] for k, v in out["locations"].items()},
                         {"buyer": "LD", "consignee": "LD", "dispatch": "KL"})
        self.assertEqual((out["delivery_island"], out["shared_text"]), ("Kavaratti", []))
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        out = run_22(buyer_at_depot=True)
        self.assertEqual(out["locations"]["buyer"], {"text": DEPOT, "region": "KL"})
        self.assertEqual(out["locations"]["dispatch"], original["locations"]["dispatch"])
        self.assertEqual(out["locations"]["consignee"], original["locations"]["consignee"])
        self.assertEqual((out["delivery_island"], out["shared_text"]), ("Kavaratti", [["buyer", "dispatch"]]))
        self.assertEqual(sorted(out["locations"]), ["buyer", "consignee", "dispatch"])
        merged = F.rg_consignment(True)
        merged["addresses"] = [a for a in merged["addresses"] if a["role"] != "buyer"]
        err = self.rejected(R.consignment_locations, merged)
        self.assertEqual((err.reason, err.detail), ("role-missing", {"consignment": "CN-LD-0091", "roles": ["buyer"]}))

    def test_a_replay(self):
        again = self.assert_replay("b26-22", run_22, D22, between=lambda: run_22(buyer_at_depot=True))
        self.assertEqual(again["delivery_island"], "Kavaratti")


class TestB26_23(B26Case):
    """B26.23 A Mahe worksite stays in Puducherry when the approach route passes through Kerala."""

    def test_a_original(self):
        out = run_23()
        self.assertEqual((out["district"], out["jurisdiction"], out["status"]), ("Mahe", "PY", "mapped"))
        self.assertEqual([s["stop"] for s in out["route"]], ["SYN Bus Stand, Kozhikode", "SYN Junction, Mahe bridge"])
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        original = run_23()
        out = run_23(waypoint=True)
        self.assertEqual((out["jurisdiction"], out["status"], out["site"]),
                         (original["jurisdiction"], original["status"], original["site"]))
        self.assertEqual([(s["seq"], s["stop"]) for s in out["route"]],
                         [(1, "SYN Bus Stand, Kozhikode"), (2, "SYN Railway Station, Thalassery, Kerala"),
                          (3, "SYN Junction, Mahe bridge")])
        site = F.rg_mahe_site(True)
        site["district"] = ""
        lost = R.locate_worksite(site, F.PY_DISTRICTS)
        self.assertEqual((lost["jurisdiction"], lost["status"], lost["site"]),
                         (None, "unresolved-site-district", "SYN Government Hospital, Mahe"))

    def test_a_replay(self):
        again = self.assert_replay("b26-23", run_23, D23, between=lambda: run_23(waypoint=True))
        self.assertEqual(again["jurisdiction"], "PY")


class TestB26_24(B26Case):
    """B26.24 A missing local estimate stays unknown while an explicitly waived deposit stays distinguishable."""

    def test_a_original(self):
        gp, mun = run_24()
        self.assertEqual(gp["estimate"], {"raw": "", "disclosure": "not-disclosed", "amount": None})
        self.assertEqual(gp["deposit"], {"raw": "EMD waived", "disclosure": "waived", "amount": None})
        self.assertEqual((mun["estimate"]["amount"], mun["deposit"]["amount"]), ("1840000", "18400"))
        self.assertEqual(digest(run_24()), D24)

    def test_b_changed(self):
        original = run_24()
        gp, mun = run_24(blank=True)
        self.assertEqual(gp["deposit"], {"raw": "", "disclosure": "not-disclosed", "amount": None})
        self.assertNotEqual(gp["deposit"], original[0]["deposit"])
        self.assertEqual(gp["estimate"], original[0]["estimate"])
        self.assertEqual(mun, original[1])
        self.assertEqual(R.financial_cell("Rs. 2,50,000", "estimate")["disclosure"], "unreadable")

    def test_a_replay(self):
        again = self.assert_replay("b26-24", run_24, D24, between=lambda: run_24(blank=True))
        self.assertEqual(again[0]["deposit"]["disclosure"], "waived")


class TestB26_25(B26Case):
    """B26.25 A readable public listing with withdrawn attachment reuse keeps separate metadata and attachment rights."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual(set(out["table"].values()), {"allow"})
        self.assertEqual(len(out["table"]), 8)
        self.assertEqual((out["gaps"], out["listing_readable"]), ([], ["KL-lsg", "TN-board"]))
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(withdraw="KL-lsg")
        self.assertEqual(out["table"]["KL-lsg|attachment|derivative"], "deny")
        self.assertEqual(out["reasons"], {"KL-lsg|attachment|derivative": "withdrawn"})
        for key in ("KL-lsg|listing|metadata", "KL-lsg|listing|link", "KL-lsg|attachment|retrieve"):
            self.assertEqual(out["table"][key], "allow")
        self.assertEqual({k: v for k, v in out["table"].items() if k.startswith("TN-board")},
                         {k: v for k, v in original["table"].items() if k.startswith("TN-board")})
        self.assertEqual(out["listing_readable"], ["KL-lsg", "TN-board"])

    def test_a_replay(self):
        again = self.assert_replay("b26-25", run_25, D25, between=lambda: run_25(withdraw="KL-lsg"))
        self.assertEqual(again["gaps"], [])


class TestGroupB26_5(B26Case):
    """B26-5 Closing is read only from the closing cell; sailing dates never fill it."""

    def test_group_check(self):
        out = run_g5()
        self.assertEqual([(c["ref"], c["closing"], c["sailing"]) for c in out["closings"]],
                         [("SYN-DHS/MED/23/2026-27", "2026-12-11T15:00", "2026-12-20T18:00"),
                          ("SYN-DPSA/STR/19/2026-27", "2026-12-09T15:00", "2026-12-15T18:00")])
        self.assertEqual((out["unknown"], out["delivery_island"]), ([], "Kavaratti"))
        blank = run_g5(blank_closing=True)
        self.assertEqual(blank["closings"][1], {"ref": "SYN-DPSA/STR/19/2026-27", "closing": None,
                                                "closing_status": "unknown", "sailing": "2026-12-15T18:00"})
        self.assertEqual(blank["unknown"], ["SYN-DPSA/STR/19/2026-27"])
        self.assertEqual(blank["closings"][0], out["closings"][0])
        sailed = run_g5(sailing_days=3)
        self.assertEqual(sailed["timetable"]["sailing"], "2026-12-18T18:00")
        self.assertEqual(sailed["timetable"]["bid"], out["timetable"]["bid"])
        self.assertEqual(sorted(diff(out, sailed)), ["timetable"])
        again = self.assert_replay("b26-g5", run_g5, DG5, between=lambda: run_g5(blank_closing=True))
        self.assertEqual(again["unknown"], [])
