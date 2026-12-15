"""B15 group 4 (identity by effective date): A, B and A-prime runs on synthetic NIT, schedule, EOI, IT and NDMC records."""
from v3.b15 import fixtures as F
from v3.b15 import records as RC
from v3.b15 import routes as R
from v3.b15.common import digest
from v3.b15.tests.base import B15Case

D16 = "2c2942d131159ecffb4af9325c4a0f20ebe4004d681ade2cb1ea14fb554c1812"
D17 = "a3eccc34ea431b2b43f6d2267d70bc8f62a9c3100bfbeb606502a633a801f602"
D18 = "bac778dd3c1cd2d4af92cb03e6230246b1205206c8824a434db5740570f29d6d"
D19 = "4085588b00b12038a6877c9060ac3910eb918fc6625d3758906137999f379886"
D20 = "93b70d77d514e5b9c8c342e8159fa64ead1d09a9bdbeb0c92ee5ddbabdefdef1"
DG4 = "eeaa067fd7ec72f634b575ee918d3e75e62789d2d50921276e8438e87815e1ed"


def run_16(rfp_only=False, nit=None, listings=None):
    rows = listings if listings is not None else F.LISTINGS + ([F.RFP_ONLY_LISTING] if rfp_only else [])
    return RC.join_references(nit or F.SIGNED_NIT, rows)


def run_17(reverse=False):
    return RC.parse_schedule(F.schedule(reverse))


def run_18(seen=None):
    return RC.eoi_history(F.ABACUS if seen is None else seen, "PEC/686")


def run_19(drop_cited=False):
    return RC.scan_it(F.it_entries(drop_cited), F.IT_REGISTER, F.IT_SINCE)


def run_20(north_date="2022-05-23", notices=None):
    return RC.resolve_ndmc(notices or F.ndmc_notices(north_date), F.NDMC_EDITION, F.LEGAL_NAMES, F.ACRONYMS)


def run_g4(north_late="2023-01-10"):
    notices = [{"id": "G-2021", "printed": "NDMC", "legal_name": "North Delhi Municipal Corporation", "date": "2021-11-10"},
               {"id": "G-LATE", "printed": "NDMC", "legal_name": "North Delhi Municipal Corporation", "date": north_late},
               {"id": "G-2026", "printed": "NDMC", "legal_name": F.ETENDER["buyer"], "date": F.ETENDER["published"]},
               {"id": "G-BARE", "printed": "NDMC", "legal_name": None, "date": "2026-11-26"}]
    resolved = run_20(notices=notices)
    council = R.index_council([F.QUOTATION], [F.ETENDER])
    return {"meanings": RC.ndmc_meanings(resolved), "resolved": resolved,
            "etender_buyer": council["opportunities"]["portal:" + F.ETENDER["portal_id"]]["buyer"]}


class TestB15_16(B15Case):
    """B15.16 NIT 05 (2026-27), DJB/IT-RFP/2026-27/03 and 2026_DJB_298986_1 resolve to one opportunity."""

    def test_a_original(self):
        out = run_16()
        self.assertEqual(list(out["opportunities"]), ["OPP:" + F.DJB_ID])
        opp = out["opportunities"]["OPP:" + F.DJB_ID]
        self.assertEqual(opp["references"], {"nit": "NIT 05 (2026-27)", "rfp": "DJB/IT-RFP/2026-27/03",
                                             "portal_id": F.DJB_ID})
        self.assertEqual((opp["listings"], opp["source"], out["unlinked"]), (["L-PORTAL", "L-BOARD"], "DL07", []))
        spaced = run_16(listings=[{"id": "L-SP", "source": "x", "refs": ["DJB / IT-RFP / 2026-27 / 03"]},
                                  {"id": "L-OTHER", "source": "x", "refs": ["DJB/IT-RFP/2026-27/04"]}])
        self.assertEqual(spaced["opportunities"]["OPP:" + F.DJB_ID]["listings"], ["L-SP"])
        self.assertEqual(spaced["unlinked"], [{"id": "L-OTHER", "refs": ["DJB/IT-RFP/2026-27/04"]}])
        self.assertEqual(self.rejected(run_16, nit=dict(F.SIGNED_NIT, signed=False)).reason, "unsigned-source")
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        original = run_16()
        out = run_16(rfp_only=True)
        opp, before = out["opportunities"]["OPP:" + F.DJB_ID], original["opportunities"]["OPP:" + F.DJB_ID]
        self.assertEqual(len(out["opportunities"]), 1)
        self.assertEqual(opp["listings"], ["L-PORTAL", "L-BOARD", "L-RFP"])
        self.assertEqual(opp["cited"]["L-RFP"], ["DJB/IT-RFP/2026-27/03"])
        self.assertEqual(opp["references"], before["references"])
        self.assertEqual({k: v for k, v in opp["cited"].items() if k != "L-RFP"}, before["cited"])
        self.assertEqual(out["unlinked"], [])

    def test_a_replay(self):
        again = self.assert_replay("b15-16", run_16, D16)
        self.assertEqual(len(again["opportunities"]), 1)


class TestB15_17(B15Case):
    """B15.17 DJB keeps 15:00 receipt and 15:30 technical opening on 30 Oct 2026; a 15:30 deadline is rejected."""

    def test_a_original(self):
        out = run_17()
        self.assertEqual((out["submission"], out["technical_opening"]),
                         ("2026-10-30T15:00:00+05:30", "2026-10-30T15:30:00+05:30"))
        self.assertEqual(out["labels"], {"submission": "Last date and time for receipt of bids",
                                         "technical_opening": "Date and time of opening of technical bids"})
        self.assertEqual(RC.check_deadline(out, "30-10-2026 15:00"), "2026-10-30T15:00:00+05:30")
        self.assertEqual(self.rejected(RC.check_deadline, out, "30.10.2026 at 15:30 hrs").reason,
                         "deadline-from-opening-row")
        self.assertEqual(self.rejected(RC.parse_schedule, F.schedule()[:3]).reason, "missing-schedule-row")
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        original = run_17()
        out = run_17(reverse=True)
        self.assertEqual(out, original)
        self.assertEqual(self.rejected(RC.check_deadline, out, "2026-10-30T15:30").reason, "deadline-from-opening-row")
        self.assertEqual(out["other"], [{"label": "Date of issue of RFP", "value": "09.10.2026"},
                                        {"label": "Pre-bid meeting", "value": "16.10.2026 at 11:00 hrs"}])

    def test_a_replay(self):
        again = self.assert_replay("b15-17", run_17, D17)
        self.assertEqual(again["submission"], "2026-10-30T15:00:00+05:30")


class TestB15_18(B15Case):
    """B15.18 The Abacus extension runs to 18 Apr 2023, the cancellation cites PEC/686, and a replay cannot reopen."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual((out["status"], out["deadline"], out["events"]), ("cancelled", "2023-04-18", 3))
        self.assertEqual(out["extension"], {"file": "SYN-PEC686-EXT.pdf", "deadline": "2023-04-18",
                                            "effective": "2023-04-10"})
        self.assertEqual(out["cancellation"], {"file": "SYN-PEC686-CAN.pdf", "ref": "PEC/686", "effective": "2023-05-02"})
        self.assertEqual([r["status"] for r in out["log"]], ["open", "open", "cancelled"])
        late = run_18([F.ABACUS[0], F.ABACUS[2], F.ABACUS[1]])
        self.assertEqual((late["status"], late["log"][-1]["status"], late["extension"]["deadline"]),
                         ("cancelled", "cancelled", "2023-04-18"))
        foreign = dict(F.ABACUS[2], file="SYN-PEC687-CAN.pdf", body=b"%PDF SYN cancellation PEC/687", ref="PEC/687")
        other = run_18([F.ABACUS[0], F.ABACUS[1], foreign])
        self.assertEqual((other["status"], other["cancellation"], other["unlinked"]), ("open", None, ["SYN-PEC687-CAN.pdf"]))
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18()
        out = run_18(F.ABACUS + [F.ABACUS[1]])
        self.assertEqual((out["status"], out["events"]), ("cancelled", 3))
        self.assertEqual(out["log"][-1], {"file": "SYN-PEC686-EXT.pdf", "result": "duplicate"})
        self.assertEqual(out["log"][:3], original["log"])
        self.assertEqual((out["extension"], out["cancellation"]), (original["extension"], original["cancellation"]))

    def test_a_replay(self):
        again = self.assert_replay("b15-18", run_18, D18)
        self.assertEqual(again["status"], "cancelled")


class TestB15_19(B15Case):
    """B15.19 A date-filtered scan keeps undated cancellations; only a cited RFP number closes the parent."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual((out["included"], out["undated"], out["skipped"]), (["IT-2", "IT-3"], ["IT-3"], ["IT-0"]))
        self.assertEqual(out["rfps"]["SYN-IT/RFP/2026/11"], {"id": "IT-1", "title": "RFP for SYN data centre services",
                                                            "date": "2026-09-02", "state": "cancelled", "by": "IT-3"})
        self.assertEqual((out["rfps"]["SYN-IT/RFP/2026/12"]["state"], out["held"]), ("open", []))
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        out = run_19(drop_cited=True)
        self.assertEqual(out["rfps"]["SYN-IT/RFP/2026/11"]["state"], "open")
        self.assertEqual(out["held"], [{"id": "IT-3", "reason": "no-cited-reference", "similar_titles": ["IT-1", "IT-2"]}])
        self.assertEqual((out["included"], out["undated"]), (original["included"], original["undated"]))
        self.assertEqual(out["rfps"]["SYN-IT/RFP/2026/12"], original["rfps"]["SYN-IT/RFP/2026/12"])

    def test_a_replay(self):
        again = self.assert_replay("b15-19", run_19, D19)
        self.assertEqual(again["rfps"]["SYN-IT/RFP/2026/11"]["state"], "cancelled")


class TestB15_20(B15Case):
    """B15.20 North Delhi notices follow the 22 May 2022 MCD transition; the New Delhi council stays its own buyer."""

    def test_a_original(self):
        out = run_20()
        self.assertEqual(out["NN-1"], {"buyer": "L-MCD", "state": "transition", "reason": "printed-legacy-name",
                                       "date": "2022-05-23", "legacy": "L-NORTH", "effective_on": "2022-05-22"})
        self.assertEqual(out["NN-2"], {"buyer": "L-NDMC", "state": "resolved", "reason": None, "date": "2026-11-20",
                                       "history": None})
        self.assertEqual(out["NN-3"], {"buyer": None, "state": "unresolved", "reason": "acronym-only",
                                       "candidates": ["L-NDMC", "L-NORTH"]})
        self.assertEqual(run_20("2022-05-22")["NN-1"]["buyer"], "L-MCD")
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        original = run_20()
        out = run_20("2022-05-21")
        self.assertEqual(out["NN-1"], {"buyer": "L-NORTH", "state": "resolved", "reason": None, "date": "2022-05-21",
                                       "history": {"successor": "L-MCD", "effective_on": "2022-05-22"}})
        self.assertEqual((out["NN-2"], out["NN-3"]), (original["NN-2"], original["NN-3"]))

    def test_a_replay(self):
        again = self.assert_replay("b15-20", run_20, D20)
        self.assertEqual(again["NN-2"]["buyer"], "L-NDMC")


class TestGroupB15_4(B15Case):
    """B15-4 Printed 'NDMC' separates into North Delhi, MCD after transition and the New Delhi council by date and name."""

    def test_group(self):
        out = run_g4()
        self.assertEqual(out["meanings"], {"L-MCD": ["G-LATE"], "L-NDMC": ["G-2026"], "L-NORTH": ["G-2021"],
                                           "unresolved": ["G-BARE"]})
        self.assertEqual(out["resolved"]["G-2021"]["history"], {"successor": "L-MCD", "effective_on": "2022-05-22"})
        self.assertEqual(out["etender_buyer"], "New Delhi Municipal Council")
        early = run_g4(north_late="2022-05-21")
        self.assertEqual(early["meanings"], {"L-NDMC": ["G-2026"], "L-NORTH": ["G-2021", "G-LATE"],
                                             "unresolved": ["G-BARE"]})
        self.assertEqual(digest(out), DG4)
        self.assert_replay("b15-g4", run_g4, DG4)
