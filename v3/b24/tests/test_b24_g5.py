"""B24 group 5 (regional checks): A, B and A-prime runs on synthetic digits, ownership, island evidence and omissions."""
from v3.b24 import fixtures as F
from v3.b24 import regional as R
from v3.b24.common import digest
from v3.b24.tests.base import B24Case

D21 = "343109c0604f68cf4a15248b7eec8ae88e4ddc987d2a286f1b347860262be13b"
D22 = "12cc91b850a8ebe5cece9e22768676c7aa67d528df2254502677652d211f8f77"
D23 = "8cb193ab8bb3498ef4e1d27288177915dc7746f22830476775d962be8a0c39c7"
D24 = "37526692cd75f5eb9fa8eb5bf5b9fd347bdeed628174195f082cbb743aa926bd"
D25 = "881e24d6032fd0fb4984e9c53c8c55d797a22b724045a84934a11c36ce7f7525"
DG5 = "5a461182a0c0c7430511dd3210e6696ee6ed7831db9cf0ccaff2fe9b0e147865"


def run_21(last="୭", resolutions=None):
    recon = R.reconcile_refs(F.rg_local_refs(last), F.RG_FEED)
    return {"recon": recon, "count": R.count_missing(recon, resolutions)}


def run_22(same_address=False):
    return R.buyer_totals(F.RG_CONTRACTS, F.rg_entities(same_address), F.RG_OWNERSHIP)


def run_23(drop=False):
    return [R.assign_island(n, F.AN_ISLANDS) for n in F.rg_island_notices(drop)]


def run_24(swap=False):
    return R.check_local(F.rg_announcements(swap), F.RG_LOCAL_FEED, F.WINDOW, F.RG_SCOPE)


def run_25(unflag=False, frame=None):
    return R.omission_report(F.rg_items(unflag), F.RG_INACCESSIBLE, frame or F.RG_FRAME)


def run_g5(last="୮", resolutions=None):
    return R.group_check(F.rg_group_announcements(last), F.RG_GROUP_FEED, F.WINDOW, F.RG_SCOPE, F.RG_INACCESSIBLE,
                         F.RG_GROUP_FRAME, resolutions)


class TestB24_21(B24Case):
    """B24.21 Indic-digit near matches wait for page review instead of being counted missing."""

    def test_a_original(self):
        out = run_21()
        items = {i["id"]: i for i in out["recon"]["items"]}
        self.assertEqual((items["L-OD-1"]["status"], items["L-OD-1"]["glyphs"], items["L-OD-1"]["folded"]),
                         ("present", "SYN-OD-WRD/2026-27/୧୪୭", "SYN-OD-WRD/2026-27/147"))
        self.assertEqual(items["L-OD-1"]["scripts"], ["ASCII", "ODIA"])
        self.assertEqual((items["L-BN-1"]["status"], items["L-BN-1"]["scripts"]), ("present", ["ASCII", "BENGALI"]))
        self.assertEqual(out["recon"]["review"], [])
        self.assertEqual(out["count"], {"missing": ["L-OD-2"], "review_open": [], "matched": ["L-BN-1", "L-OD-1"]})
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        out = run_21(last="୮")
        self.assertEqual(out["recon"]["review"], [{"id": "L-OD-1", "local": "SYN-OD-WRD/2026-27/୧୪୮",
                                                   "folded": "SYN-OD-WRD/2026-27/148",
                                                   "feed": ["SYN-OD-WRD/2026-27/147"],
                                                   "page": "od-register-p3-line4", "reason": "indic-digit-conflict"}])
        self.assertEqual(out["count"], {"missing": ["L-OD-2"], "review_open": ["L-OD-1"], "matched": ["L-BN-1"]})
        self.assertEqual(out["recon"]["items"][0], original["recon"]["items"][0])
        self.assertEqual(out["recon"]["items"][2], original["recon"]["items"][2])
        ruled = run_21(last="୮", resolutions={"L-OD-1": "different"})
        self.assertEqual(ruled["count"]["missing"], ["L-OD-1", "L-OD-2"])
        self.assertEqual(ruled["count"]["review_open"], [])

    def test_a_replay(self):
        again = self.assert_replay("b24-21", run_21, D21, between=lambda: run_21(last="୮"))
        self.assertEqual(again["count"]["missing"], ["L-OD-2"])


class TestB24_22(B24Case):
    """B24.22 A state enterprise and its parent department keep distinct buyer totals under common ownership."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual(out["by_signer"], {"SYN-OD-INDCORP": 3, "SYN-OD-INDUSTRIES-DEPT": 2, "SYN-OD-MINCORP": 1})
        self.assertEqual(out["consolidated"], {"SYN-OD-INDUSTRIES-DEPT": 5, "SYN-OD-MINCORP": 1})
        self.assertEqual(out["unattributed"], ["C-999"])
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        entities = F.rg_entities(same_address=True)
        self.assertEqual(entities["SYN-OD-INDCORP"]["address"], entities["SYN-OD-INDUSTRIES-DEPT"]["address"])
        out = run_22(same_address=True)
        self.assertEqual(out["by_signer"]["SYN-OD-INDCORP"], 3)
        self.assertEqual(out["by_signer"]["SYN-OD-INDUSTRIES-DEPT"], 2)
        self.assertEqual(out["by_signer"]["SYN-OD-MINCORP"], original["by_signer"]["SYN-OD-MINCORP"])
        self.assertEqual(out["consolidated"], original["consolidated"])
        self.assertEqual(out, original)

    def test_a_replay(self):
        again = self.assert_replay("b24-22", run_22, D22, between=lambda: run_22(same_address=True), same=True)
        self.assertEqual(again["by_signer"]["SYN-OD-INDCORP"], 3)


class TestB24_23(B24Case):
    """B24.23 Invoice geography never fills a missing island delivery clause."""

    def test_a_original(self):
        first, second = run_23()
        self.assertEqual((first["status"], first["island"], first["basis"]), ("assigned", "Little Andaman", "delivery"))
        self.assertEqual(first["billing"]["city"], "Kolkata")
        self.assertEqual((second["status"], second["island"], second["basis"]), ("assigned", "Car Nicobar", "consignee"))
        self.assertEqual(digest([first, second]), D23)

    def test_b_changed(self):
        original = run_23()
        first, second = run_23(drop=True)
        self.assertEqual((first["status"], first["island"], first["reason"]),
                         ("unresolved", None, "no-island-delivery-clause"))
        self.assertEqual(first["billing"], original[0]["billing"])
        self.assertEqual(second, original[1])

    def test_a_replay(self):
        again = self.assert_replay("b24-23", run_23, D23, between=lambda: run_23(drop=True))
        self.assertEqual(again[0]["island"], "Little Andaman")


class TestB24_24(B24Case):
    """B24.24 A local announcement withheld from the feed is missing only after its eligibility is confirmed."""

    def test_a_original(self):
        out = run_24()
        self.assertEqual([(i["id"], i["status"], i["eligibility"]) for i in out["items"]],
                         [("LA-1", "present", "confirmed"), ("LA-2", "missing", "confirmed")])
        self.assertEqual(out["ineligible"], [{"id": "LA-3", "channel": "jh-district-board", "status": "ineligible",
                                              "reasons": ["non-competitive-terms"]}])
        self.assertEqual(out["missing"], ["LA-2"])
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original = run_24()
        out = run_24(swap=True)
        self.assertEqual(out["missing"], [])
        self.assertEqual(out["ineligible"][1], {"id": "LA-4", "channel": "wb-district-board", "status": "ineligible",
                                                "reasons": ["out-of-scope", "non-competitive-terms"]})
        self.assertEqual(out["ineligible"][0], original["ineligible"][0])
        self.assertEqual(out["items"], [original["items"][0]])

    def test_a_replay(self):
        again = self.assert_replay("b24-24", run_24, D24, between=lambda: run_24(swap=True))
        self.assertEqual(again["missing"], ["LA-2"])


class TestB24_25(B24Case):
    """B24.25 Omissions reconcile by channel with inaccessible registers and unresolved script matches apart."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual(out["totals"], {"sampled": 6, "present": 2, "missing": 2, "inaccessible": 1, "script_review": 1})
        self.assertEqual(out["channels"]["wb-district-board"]["script_review"], ["I3"])
        self.assertEqual(out["channels"]["jh-district-board"]["inaccessible"], ["REG-JH-DUMKA"])
        self.assertEqual({ch: b["missing"] for ch, b in out["channels"].items() if b["missing"]},
                         {"od-portal": ["I5"], "wb-eproc": ["I2"]})
        self.assertEqual((out["reconciles"], out["corrected_flags"]), (True, []))
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(unflag=True)
        self.assertEqual(out["corrected_flags"], ["I3"])
        self.assertEqual(out["channels"], original["channels"])
        self.assertEqual(out["totals"], original["totals"])
        self.assertNotIn("I3", [i for b in out["channels"].values() for i in b["missing"]])
        bare = F.rg_items()
        bare[4]["eligibility"] = None
        err = self.rejected(R.omission_report, bare, F.RG_INACCESSIBLE, F.RG_FRAME)
        self.assertEqual((err.reason, err.detail), ("missing-without-confirmed-eligibility", {"id": "I5"}))
        ruled = {}
        for verdict in ("different", "same"):
            items = F.rg_items(unflag=True)
            items[2]["resolution"] = verdict
            ruled[verdict] = R.omission_report(items, F.RG_INACCESSIBLE, F.RG_FRAME)
        wb = {v: out["channels"]["wb-district-board"] for v, out in ruled.items()}
        self.assertEqual((wb["different"]["missing"], wb["different"]["script_review"]), (["I3"], []))
        self.assertEqual((wb["same"]["present"], wb["same"]["missing"], wb["same"]["script_review"]), (1, [], []))
        self.assertEqual(ruled["different"]["corrected_flags"], [])
        self.assertEqual(ruled["same"]["corrected_flags"], ["I3"])
        self.assertEqual(ruled["different"]["totals"], dict(original["totals"], missing=3, script_review=0))
        self.assertEqual(ruled["same"]["channels"]["od-portal"], original["channels"]["od-portal"])
        short = run_25(frame=dict(F.RG_FRAME, **{"od-portal": 3}))
        self.assertEqual((short["reconciles"], short["unreconciled"]),
                         (False, {"od-portal": {"frame": 3, "accounted": 2}}))

    def test_a_replay(self):
        again = self.assert_replay("b24-25", run_25, D25, between=lambda: run_25(unflag=True))
        self.assertEqual(again["totals"]["missing"], 2)


class TestGroupB24_5(B24Case):
    """B24-5 Digit-script conflicts surface as review entries in the omission report until a page ruling."""

    def test_group_check(self):
        clean = run_g5(last="୭")
        out = run_g5()
        self.assertEqual(clean["missing"], ["GA-OD-2"])
        self.assertEqual(out["missing"], ["GA-OD-2"])
        self.assertEqual(out["script_review"], ["GA-BN-1", "GA-OD-1"])
        self.assertEqual(out["review_queue"], [
            ("GA-BN-1", "SYN-WB-ZP/NIT/১৯/2026-27", "SYN-WB-ZP/NIT/18/2026-27", "wb-db-p4"),
            ("GA-OD-1", "SYN-OD-WRD/2026-27/୧୪୮", "SYN-OD-WRD/2026-27/147", "od-register-p3-line4")])
        self.assertEqual(out["counted"]["review_open"], ["GA-BN-1", "GA-OD-1"])
        self.assertEqual((out["inaccessible"], out["ineligible"]), (["REG-JH-DUMKA"], ["GA-JH-1"]))
        self.assertEqual(out["totals"], {"sampled": 4, "present": 0, "missing": 1, "inaccessible": 1,
                                         "script_review": 2})
        self.assertTrue(out["reconciles"])
        local = R.check_local(F.rg_group_announcements("୮"), F.RG_GROUP_FEED, F.WINDOW, F.RG_SCOPE)
        self.assertEqual(local["missing"], ["GA-OD-2"])
        ruled = run_g5(resolutions={"GA-OD-1": "different"})
        self.assertEqual((ruled["missing"], ruled["counted"]["missing"]),
                         (["GA-OD-1", "GA-OD-2"], ["GA-OD-1", "GA-OD-2"]))
        self.assertEqual((ruled["script_review"], ruled["counted"]["review_open"]), (["GA-BN-1"], ["GA-BN-1"]))
        both = run_g5(resolutions={"GA-OD-1": "different", "GA-BN-1": "same"})
        self.assertEqual((both["missing"], both["script_review"], both["totals"]["present"]),
                         (["GA-OD-1", "GA-OD-2"], [], 1))
        self.assertEqual((both["counted"]["missing"], both["counted"]["matched"]),
                         (["GA-OD-1", "GA-OD-2"], ["GA-BN-1"]))
        again = self.assert_replay("b24-g5", run_g5, DG5, between=lambda: run_g5(last="୭"))
        self.assertEqual(again["missing"], ["GA-OD-2"])
