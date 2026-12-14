"""B10 group 5 (national gap review): A, B and A-prime runs on synthetic rosters, print placements and gap logs."""
from v3.b10 import fixtures as F
from v3.b10 import gaps as G
from v3.b10.common import digest, review_record
from v3.b10.tests.base import B10Case

D21 = "258378cddbe0ec48a7fd22c443b5487f334fe074feb9c2b0c46de8faecb439f9"
D22 = "b71e13be6a9efc665c0ab8e949854cc76b322c875f856141b4899b8c0fa95ed8"
D23 = "f6da18b2b0b350d4fd9896418b771882685d1562043bcb1d53de65f0a02dde6e"
D24 = "9e99d46c5cb9a6638e7a679c4fe4255712c1167babe805e18e024d24a7aa0f18"
D25 = "7c6f3c19f129c27a84d49255437374eb4d24d4de4e6c1d6eddaf69db04ae12f0"
DG5 = "9355b982e491ea812d0b7c944b18fb0cbbaeab9663b282d0ce22e4c324e9a242"


def run_21(drop=None, ministry=F.MINISTRY_LIST):
    return G.reconcile(ministry, F.AUTONOMOUS_LIST, F.ministry_search(drop))


def run_22(second=False, clips=None):
    return G.print_register(clips or F.clippings(second))


def run_23(extension=False, corrections=None):
    return G.confirm_print(G.print_register(F.clippings()), F.issuer_registers(), F.PRINT_ISSUERS,
                           corrections or F.web_corrections(extension))


def run_24(one_bid=False):
    return G.count_incremental(F.route_leads(one_bid), F.OFFICIAL, F.EXISTING)


def run_25(drop_quote=None, reviews=None):
    return G.gap_log(F.INACCESSIBLE, reviews or F.gap_reviews(drop_quote))


def run_g5(confirmed=True):
    other = [l for l in F.route_leads() if l["id"] == "OF-1"]
    return G.leads_stay_leads(F.clippings(True), F.issuer_registers(confirmed), F.PRINT_ISSUERS, F.web_corrections(True),
                              other, set(), F.INACCESSIBLE, F.gap_reviews())


def by_citation(out):
    return {p["citations"][0]: p for p in out["placements"].values()}


class TestB10_21(B10Case):
    """B10.21 A smaller autonomous buyer missing from ministry search stays in the dated reconciliation."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual((out["count"], out["unmatched"], out["missing_from_search"]),
                         (4, ["AB-3", "MIN-ATT-1"], ["AB-3"]))
        self.assertEqual((out["rows"]["SOC-SMALL-1"]["match"], out["rows"]["SOC-SMALL-1"]["search"]), ("both", "found"))
        self.assertEqual(out["as_of"], {"ministry": "2026-11-30", "autonomous": "2026-11-28", "search": "2026-12-01"})
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        out = run_21(drop="SOC-SMALL-1")
        soc = out["rows"]["SOC-SMALL-1"]
        self.assertEqual((soc["match"], soc["search"]), ("both", "missing-from-search"))
        self.assertEqual(soc["sources"], original["rows"]["SOC-SMALL-1"]["sources"])
        self.assertEqual((out["count"], out["missing_from_search"]), (4, ["AB-3", "SOC-SMALL-1"]))
        for b in ("AB-2", "AB-3", "MIN-ATT-1"):
            self.assertEqual(out["rows"][b], original["rows"][b])
        err = self.rejected(run_21, ministry=dict(F.MINISTRY_LIST, edition=None))
        self.assertEqual((err.reason, err.detail["source"]), ("undated-list", F.MINISTRY_LIST["source"]))

    def test_a_replay(self):
        self.assert_replay("b10-21", run_21, D21, changed=lambda: run_21(drop="SOC-SMALL-1"))


class TestB10_22(B10Case):
    """B10.22 Two editions of one title keep separate districts, languages, issue dates and PR references."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual((out["count"], out["titles"]), (2, {"Dainik (Synthetic) Prabhat": 1,
                                                             "Morning (Synthetic) Herald": 1}))
        self.assertEqual({r["status"] for r in out["placements"].values()}, {"lead"})
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        out = run_22(second=True)
        self.assertEqual((out["count"], out["titles"]["Dainik (Synthetic) Prabhat"]), (3, 2))
        same = sorted((r["edition"], r["district"], r["language"], r["issue_date"], r["pr_number"])
                      for r in out["placements"].values() if r["publication"] == "Dainik (Synthetic) Prabhat")
        self.assertEqual(same, [("Alpha City", "Alpha", "hi", "2026-11-20", "DIPR/2026/1187"),
                                ("Beta Town", "Beta", "ur", "2026-11-21", "DIPR/2026/1192")])
        for k, row in original["placements"].items():
            self.assertEqual(out["placements"][k], row)
        self.assertEqual(run_22(clips=F.clippings() + [F.clippings()[0]])["count"], 2)  # an identical copy adds nothing
        nolang = [dict(F.clippings()[0], language="")]
        self.assertEqual(self.rejected(run_22, clips=nolang).detail["missing"], ["language"])

    def test_a_replay(self):
        self.assert_replay("b10-22", run_22, D22, changed=lambda: run_22(second=True))


class TestB10_23(B10Case):
    """B10.23 An issuer-only web extension supersedes the printed deadline of a confirmed ID; an unconfirmed ad stays a lead."""

    def test_a_original(self):
        out = by_citation(run_23())
        self.assertEqual((out["CLIP-1"]["status"], out["CLIP-1"]["tender_id"], out["CLIP-1"]["deadline"]),
                         ("confirmed", "RWD-A-2026-31", "2026-12-10 15:00"))
        self.assertEqual((out["CLIP-3"]["status"], out["CLIP-3"]["tender_id"]), ("lead", None))
        raw = run_23()
        self.assertEqual((raw["applied"], raw["ignored"]), ([], {"WEB-AGG-1": "not-issuer"}))
        self.assertEqual(digest(raw), D23)

    def test_b_changed(self):
        original = by_citation(run_23())
        raw = run_23(extension=True)
        out = by_citation(raw)
        self.assertEqual((out["CLIP-1"]["deadline"], out["CLIP-1"]["deadline_basis"]), ("2026-12-17 15:00", "WEB-ISS-1"))
        self.assertEqual((out["CLIP-1"]["printed_deadline"], out["CLIP-1"]["print_text"]),
                         (original["CLIP-1"]["printed_deadline"], original["CLIP-1"]["print_text"]))
        self.assertEqual(out["CLIP-3"], original["CLIP-3"])
        self.assertEqual((raw["applied"], raw["ignored"]), (["WEB-ISS-1"], {"WEB-AGG-1": "not-issuer"}))
        early = [dict(F.web_corrections(True)[1], published="2026-11-18")]
        self.assertEqual(run_23(corrections=early)["ignored"], {"WEB-ISS-1": "precedes-print"})

    def test_a_replay(self):
        self.assert_replay("b10-23", run_23, D23, changed=lambda: run_23(extension=True))


class TestB10_24(B10Case):
    """B10.24 One official bid seen through press, agency and offline lists counts once as a new verified find."""

    def test_a_original(self):
        out = run_24()
        self.assertEqual(out["matched"], {"RWD-A-2026-31|1": ["press"], "WRD-B-2026-77|2": ["agency"]})
        self.assertEqual((out["new_verified"], out["already_verified"], out["unconfirmed_leads"]),
                         (["RWD-A-2026-31|1"], ["WRD-B-2026-77|2"], ["OF-1"]))
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original = run_24()
        out = run_24(one_bid=True)
        self.assertEqual(out["matched"]["PHD-C-2026-12|1"], ["agency", "offline", "press"])
        self.assertEqual(out["counts"], {"leads_in": 6, "new": 2, "existing": 1, "unconfirmed": 1})
        self.assertEqual(out["new_verified"], ["PHD-C-2026-12|1", "RWD-A-2026-31|1"])
        for k, v in original["matched"].items():
            self.assertEqual(out["matched"][k], v)
        self.assertEqual((out["already_verified"], out["unconfirmed_leads"]),
                         (original["already_verified"], original["unconfirmed_leads"]))

    def test_a_replay(self):
        self.assert_replay("b10-24", run_24, D24, changed=lambda: run_24(one_bid=True))


class TestB10_25(B10Case):
    """B10.25 Every inaccessible edition has an owner, review date and a quoted licence cost or an explicit unknown."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual([(r["edition_id"], r["owner"], r["due"], r["cost"]) for r in out["rows"]],
                         [("ED-HI-GAMMA", "coverage reviewer (role)", "2027-01-31", "INR 9600 per year"),
                          ("ED-UR-DELTA", "source-desk lead (role)", "2027-01-15", "INR 18000 per year")])
        self.assertEqual(out["unknown_costs"], [])
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(drop_quote="ED-UR-DELTA")
        row = out["rows"][1]
        self.assertEqual((row["cost"], row["cost_basis"], row["owner"], row["due"]),
                         ("unknown", "no-quote", "source-desk lead (role)", "2027-01-15"))
        self.assertEqual((out["rows"][0], out["unknown_costs"]), (original["rows"][0], ["ED-UR-DELTA"]))
        self.assertEqual(self.rejected(run_25, reviews={"ED-HI-GAMMA": F.gap_reviews()["ED-HI-GAMMA"]}).reason,
                         "gap-without-review")
        ownerless = dict(F.gap_reviews(), **{"ED-HI-GAMMA": dict(F.gap_reviews()["ED-HI-GAMMA"], owner="")})
        self.assertEqual(self.rejected(run_25, reviews=ownerless).detail["missing"], ["owner"])

    def test_a_replay(self):
        self.assert_replay("b10-25", run_25, D25, changed=lambda: run_25(drop_quote="ED-UR-DELTA"))


class TestGroupB10_5(B10Case):
    """B10-5 An ad without issuer confirmation stays a lead and never counts as a new verified tender."""

    def test_group_check(self):
        original = run_g5()
        self.assertEqual(original["new_verified"], ["RWD-A-2026-31|1"])  # Hindi and Urdu placements count once
        self.assertEqual(sorted(s for s, _, _ in original["placements"].values()), ["confirmed", "confirmed", "lead"])
        self.assertEqual(len(original["unconfirmed_leads"]), 2)  # the Kappa print ad and the Kappa offline list
        self.assertEqual(original["gaps"], [["ED-HI-GAMMA", "INR 9600 per year"], ["ED-UR-DELTA", "INR 18000 per year"]])
        changed = run_g5(confirmed=False)
        self.assertEqual(changed["new_verified"], [])
        self.assertEqual(sorted(s for s, _, _ in changed["placements"].values()), ["lead", "lead", "lead"])
        self.assertEqual(len(changed["unconfirmed_leads"]), 4)
        self.assertEqual(changed["gaps"], original["gaps"])
        replay = run_g5()
        record = review_record("B10-5", original, changed, replay)
        self.assertEqual((record["replay_equal"], record["original"]), (True, DG5))
        ledger = self.ledger()
        self.assertEqual(ledger.put("b10-5-review", record), "written")
        self.assertEqual(ledger.put("b10-5-review", review_record("B10-5", original, changed, run_g5())), "duplicate")
