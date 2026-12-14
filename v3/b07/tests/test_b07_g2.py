"""B07 group 2 (IREPS collection): A, B and A-prime runs on synthetic CRIS terms, samples, numbers, clauses, handoffs."""
from v3.b07 import fixtures as F
from v3.b07 import ireps as I
from v3.b07.common import digest
from v3.b07.tests.base import B07Case

D06 = "419bd539e949a1425cd29d80572aeee4c221af1fe41a2c41f398006fe46a9e2c"
D07 = "34bd457614fd0d1dc88b7d35adb0199f42959c0b6a9149e9b65e43c8a19f20e8"
D08 = "448b9893990678425c236db371d5ffd9faf5249b823de82280f9e1201939033e"
D09 = "75d695dad4173f386eb5446b0253a68467043f9c19a60cafec17a6e0cd62e041"
D10 = "1deb18e9a3e49cdbf667c911efe2ceab2aba224cc81c8c0874893c735c6f7e46"
DG2 = "d6695b9c90e4d0f0d4be7c1a5edc169be9f5b6ffe69b2d14778307e0b661ad4f"
BB = "DIV-CR-BB:2026-27:ENGG/12/2026"


def run_06(feed_expired=False):
    return I.cris_matrix(F.cris_terms(feed_expired), F.ASSETS, F.RIGHTS_AT)


def run_07(drop_stores=False):
    return I.stratified_sample(F.UNIT_REGISTER, F.samples(drop_stores))


def run_08(workshop_reuse=False):
    return I.scoped_tenders(F.tender_records(workshop_reuse))


def run_09(posted_guarantee=False, extra=()):
    return I.submission_modes(F.delivery_clauses(posted_guarantee) + list(extra))


def run_10(expired=False, leads=None):
    return I.handoff(leads or F.handoff_leads(), F.resolutions(expired), F.REPRESENTED, F.OFFICIAL_HOSTS)


def run_g2(terms=None, works=None):
    return I.route_states(terms or F.cris_terms(), F.ASSETS, F.RIGHTS_AT, F.ROUTES, works or F.route_works(),
                          F.tender_records(), F.handoff_leads(), F.resolutions(), F.REPRESENTED, F.OFFICIAL_HOSTS,
                          F.UNIT_REGISTER, F.samples())


class TestB07_06(B07Case):
    """B07.06 Citing rail facts is allowed while commercial document redistribution stays pending a CRIS decision."""

    def test_a_original(self):
        out = run_06()
        self.assertEqual({k: (v["action"], v["status"]) for k, v in out.items()},
                         {"facts": ("metadata", "allow"), "links": ("link", "allow"),
                          "documents": ("mirror", "pending"), "feed": ("derivative", "allow")})
        self.assertEqual(out["documents"], {"action": "mirror", "status": "pending", "reason": "no_grant",
                                            "clause": None, "effective": None, "expiry": None})
        self.assertEqual((out["facts"]["clause"], out["facts"]["effective"], out["facts"]["expiry"]),
                         ("synthetic clause 3.1 facts", "2026-10-01T00:00:00Z", "2027-10-01T00:00:00Z"))
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        original = run_06()
        out = run_06(feed_expired=True)
        self.assertEqual((out["feed"]["status"], out["feed"]["reason"], out["feed"]["expiry"]),
                         ("deny", "expired", "2026-11-30T00:00:00Z"))
        self.assertEqual(out["links"], original["links"])
        self.assertEqual(out["facts"], original["facts"])
        self.assertEqual(out["documents"]["status"], "pending")
        err = self.rejected(I.cris_matrix, F.cris_terms(), dict(F.ASSETS, bulk={"url": F.CRIS + "/bulk/all",
                                                                                "owner": F.CRIS_OWNER,
                                                                                "class": "bulk"}), F.RIGHTS_AT)
        self.assertEqual((err.reason, err.detail), ("unmapped-asset", {"asset": "bulk"}))

    def test_a_replay(self):
        self.assert_replay("b07-06", run_06, D06)


class TestB07_07(B07Case):
    """B07.07 A matched works sample never establishes stores or services coverage for the same unit."""

    def test_a_original(self):
        out = run_07()
        bb = out["units"]["DIV-CR-BB"]
        self.assertEqual({k: v["samples"] for k, v in bb.items()},
                         {"works": ["S1", "S2"], "stores": ["S3"], "services": ["S4"]})
        self.assertEqual(out["gaps"], [])
        self.assertEqual(out["register"], "SYN-UNIT-REG-2026-10")
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        original = run_07()
        out = run_07(drop_stores=True)
        bb = out["units"]["DIV-CR-BB"]
        self.assertEqual(bb["works"], {"samples": ["S1", "S2"], "status": "covered"})
        self.assertEqual(bb["stores"], {"samples": [], "status": "gap"})
        self.assertEqual(bb["services"], original["units"]["DIV-CR-BB"]["services"])
        self.assertEqual(out["gaps"], ["DIV-CR-BB/stores"])
        self.assertEqual(out["units"]["WS-CR-PL"], original["units"]["WS-CR-PL"])
        loose = F.samples() + [{"id": "S7", "unit": "WS-CR-PL", "stratum": None, "ref": "PL/X/1", "observed": "2026-11-06"}]
        self.assertEqual(self.rejected(I.stratified_sample, F.UNIT_REGISTER, loose).reason, "unstratified-sample")
        early = F.samples() + [{"id": "S8", "unit": "WS-CR-PL", "stratum": "works", "ref": "PL/X/2",
                                "observed": "2026-09-01"}]
        self.assertEqual(self.rejected(I.stratified_sample, F.UNIT_REGISTER, early).reason, "sample-before-register")
        offroster = F.samples() + [{"id": "S9", "unit": "WS-CR-PL", "stratum": "services", "ref": "PL/X/3",
                                    "observed": "2026-11-06"}]
        self.assertEqual(self.rejected(I.stratified_sample, F.UNIT_REGISTER, offroster).reason, "stratum-not-on-register")

    def test_a_replay(self):
        self.assert_replay("b07-07", run_07, D07)


class TestB07_08(B07Case):
    """B07.08 Two units printing the same tender number stay separate records under their issuing units."""

    def test_a_original(self):
        out = run_08()
        self.assertEqual(out["count"], 3)
        self.assertEqual(out["tenders"][BB]["copies"], ["T1", "T2"])
        self.assertEqual(out["tenders"][BB]["printed"], ["ENGG/12/2026", "ENGG / 12/2026"])
        pa = out["tenders"]["DIV-CR-PA:2026-27:ENGG/12/2026"]
        self.assertEqual((pa["number"], pa["copies"]), ("ENGG/12/2026", ["T3"]))
        self.assertNotEqual(pa["id"], out["tenders"][BB]["id"])
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original = run_08()
        out = run_08(workshop_reuse=True)
        self.assertEqual(out["count"], 4)
        ws = out["tenders"]["WS-CR-BB-PL:2026-27:ENGG/12/2026"]
        self.assertEqual((ws["unit"], ws["copies"]), ("WS-CR-BB-PL", ["T5"]))
        for label, row in original["tenders"].items():
            self.assertEqual(out["tenders"][label], row)
        self.assertEqual(len({t["id"] for t in out["tenders"].values()}), 4)
        bad = F.tender_records() + [{"copy": "T6", "unit": "DIV-CR-PA", "year": "", "number": "X/1", "route": "zone-board"}]
        err = self.rejected(I.scoped_tenders, bad)
        self.assertEqual((err.reason, err.detail), ("undocumented-year", {"copy": "T6"}))

    def test_a_replay(self):
        self.assert_replay("b07-08", run_08, D08)


class TestB07_09(B07Case):
    """B07.09 A postal instruction for documents cannot override an explicitly electronic bid submission."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual(out["bid"], {"clause": "C1", "mode": "electronic", "address": None,
                                      "deadline": "2026-12-23T15:00:00+05:30"})
        self.assertEqual([d["clause"] for d in out["documents"]], ["C2"])
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        original = run_09()
        out = run_09(posted_guarantee=True)
        self.assertEqual(out["bid"], original["bid"])
        self.assertEqual(out["documents"][0], original["documents"][0])
        self.assertEqual(out["documents"][1], {"clause": "C3", "mode": "physical",
                                               "address": "Office of Dy. CMM, Synthetic Depot, Block 3",
                                               "deadline": "2026-12-22T15:00:00+05:30"})
        box = {"id": "C4", "text": "Bids may also be dropped by hand in the tender box up to 15:00 hrs on 23.12.2026."}
        err = self.rejected(run_09, posted_guarantee=True, extra=[box])
        self.assertEqual((err.reason, err.detail), ("conflicting-bid-mode", {"clauses": ["C1", "C4"]}))

    def test_a_replay(self):
        self.assert_replay("b07-09", run_09, D09)


class TestB07_10(B07Case):
    """B07.10 An unresolved document handoff keeps the referring unit and its outstanding invitation lead."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual((out["H1"]["status"], out["H1"]["new_unit"]), ("document-linked", False))
        self.assertEqual((out["H2"]["unit"], out["H2"]["new_unit"], out["H2"]["status"]),
                         ("DEPOT-CR-SYN", True, "document-linked"))
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        original = run_10()
        out = run_10(expired=True)
        self.assertEqual(out["H2"], {"unit": "DEPOT-CR-SYN", "notice": "DEP/ST/77/2026",
                                     "handoff_url": "https://cr.rail.invalid/depot/DEP-77.pdf", "new_unit": True,
                                     "status": "outstanding-lead", "document": None, "gap": "expired-landing"})
        self.assertEqual(out["H1"], original["H1"])
        offsite = F.handoff_leads()
        offsite[1]["handoff_url"] = "https://files.example.invalid/DEP-77.pdf"
        err = self.rejected(run_10, leads=offsite)
        self.assertEqual((err.reason, err.detail["host"]), ("unofficial-handoff", "files.example.invalid"))
        orphan = F.handoff_leads()
        orphan[1]["unit"] = ""
        self.assertEqual(self.rejected(run_10, leads=orphan).reason, "no-referring-unit")

    def test_a_replay(self):
        self.assert_replay("b07-10", run_10, D10)


class TestGroupB07_2(B07Case):
    """B07-2 A restricted IREPS route stays restricted even when it or another route works."""

    def test_group(self):
        out = run_g2()
        self.assertEqual(out["routes"]["ireps-docs"], {"asset": "documents", "rights": "pending", "works": True,
                                                       "state": "restricted"})
        self.assertEqual(out["routes"]["zone-board"]["state"], "open")
        self.assertEqual(out["delivery"][BB], {"open": ["zone-board"], "restricted": ["ireps-docs"]})
        self.assertEqual(out["handoffs"]["BB-ENGG-01-2026"], "document-linked")
        down = run_g2(works=F.route_works(zone_down=True))
        self.assertEqual(down["routes"]["zone-board"]["state"], "down")
        self.assertEqual(down["routes"]["ireps-docs"]["state"], "restricted")
        self.assertEqual(down["delivery"][BB], {"open": [], "restricted": ["ireps-docs"]})
        granted = F.cris_terms()
        granted["snapshots"][0]["rules"].append(dict(granted["snapshots"][0]["rules"][0], id="R-DOC", action="mirror",
                                                     path="/docs/", **{"class": "document"}))
        self.assertEqual(run_g2(terms=granted)["routes"]["ireps-docs"]["state"], "open")
        self.assert_replay("b07-g2", run_g2, DG2)
