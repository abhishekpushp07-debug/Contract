"""B18 group 4 (bid stages and calls): A, B and A-prime runs on synthetic schedules, calls, corrigenda and rounds."""
from v3.b18 import calls as C
from v3.b18 import fixtures as F
from v3.b18.common import digest
from v3.b18.tests.base import B18Case

D16 = "4aa4ffb056a235c504be37bd88bf8d96455d0c8a30e68a4656a74b44016b5b76"
D17 = "14ec63ad63271b527d7039fd53b9d8ee9b1adf35812f3506fa37047ee1e69456"
D18 = "bbe1299834830a9d387782e0af7e97e8c2883ab0020e70efe0e02aae7e3ceaa1"
D19 = "37d0c32d49ec97be062c26744a5ec186a08c647a3385e8a111026a3ca85d8859"
D20 = "b6939b628c36b9729ed6433582ff2ea1a59279024f1aaa68120a9c712bea0266"
DG4 = "5fe5f9ef4eeac72cf84d72892aa8711e9ec84cdbbfd321f96773b285412fe69c"
VTU3 = "VTU:T-752:call-3"
NEW_DEADLINE = "2024-06-15T16:00+05:30"


def run_16(swap=False):
    return C.read_schedule(F.vtu_schedule(swap))


def run_17(drop_second=False):
    return C.link_calls(F.call_notices(drop_second))


def run_18(repeat=False):
    return C.deadline_alerts(F.KPTCL_REF, F.KPTCL_ORIGINAL, [{"doc": "SYN-KPTCL-BUNDLE.pdf",
                                                             "pages": F.kptcl_bundle(repeat)}])


def run_19(same=False):
    return C.join_copies(*F.gis_copies(same), F.VERIFIED_BUYERS)


def run_20(replay=False):
    return C.round_states(F.round_events(replay), F.ROUNDS_AS_OF)


class TestB18_16(B18Case):
    """B18.16 VTU submission closes 10 December 2026 14:30 IST; neither 12:30 download nor next-day opening is the deadline."""

    def test_a_original(self):
        out = run_16()
        self.assertEqual(out, {"download": "2026-12-10T12:30+05:30", "submission": "2026-12-10T14:30+05:30",
                               "opening": "2026-12-11T11:00+05:30", "deadline": "2026-12-10T14:30+05:30",
                               "deadline_utc": "2026-12-10T09:00Z"})
        self.assertNotIn(out["deadline"], (out["download"], out["opening"]))
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        kptcl_before = C.read_schedule(F.KPTCL_SCHEDULE)
        err = self.rejected(run_16, True)
        self.assertEqual((err.reason, err.detail), ("download-after-submission",
                                                    {"download": "2026-12-10T14:30+05:30",
                                                     "submission": "2026-12-10T12:30+05:30"}))
        self.assertEqual(C.read_schedule(F.KPTCL_SCHEDULE), kptcl_before)
        self.assertEqual(kptcl_before["deadline"], "2024-06-08T16:00+05:30")
        swapped_open = [F.VTU_SCHEDULE[0], ["Last date and time for submission of bids", "11-12-2026 11:00"],
                        ["Date of opening of technical bids", "10-12-2026 14:30"]]
        self.assertEqual(self.rejected(C.read_schedule, swapped_open).reason, "opening-not-after-submission")

    def test_a_replay(self):
        again = self.assert_replay("b18-16", run_16, D16)
        self.assertEqual(again["deadline"], "2026-12-10T14:30+05:30")


class TestB18_17(B18Case):
    """B18.17 VTU's third call is its own round; earlier calls stay unresolved until their notices are located."""

    def test_a_original(self):
        out = run_17()
        third = out["rounds"][VTU3]
        self.assertEqual((third["call"], third["predecessor"], third["link"]), (3, "VTU:T-698:call-2", "linked"))
        req = out["requirements"][third["requirement"]]
        self.assertEqual((req["rounds"], req["unresolved_calls"]), (["VTU:T-698:call-2", VTU3], [1]))
        self.assertEqual(out["rounds"]["VTU:T-698:call-2"]["link"], "cited-not-located")
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        original = run_17()
        out = run_17(drop_second=True)
        third = out["rounds"][VTU3]
        self.assertEqual((third["call"], third["ref"], third["predecessor"], third["link"]),
                         (3, "T-752", None, "cited-not-located"))
        self.assertEqual(out["requirements"][third["requirement"]]["unresolved_calls"], [1, 2])
        k = "KPTCL:KPTCL/SYN/2024/GIS-17:call-1"
        self.assertEqual(out["rounds"][k], original["rounds"][k])
        self.assertEqual(third["requirement"], original["rounds"][VTU3]["requirement"])

    def test_a_replay(self):
        again = self.assert_replay("b18-17", run_17, D17)
        self.assertEqual(again["rounds"][VTU3]["link"], "linked")


class TestB18_18(B18Case):
    """B18.18 Amendments 3 and 4 are both kept with page spans; only one alert is issued for 15 June 2024 16:00."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual([(e["no"], e["dated"], e["pages"]) for e in out["events"]],
                         [(1, "2024-05-20", [2, 2]), (2, "2024-05-28", [3, 4]), (3, "2024-06-05", [5, 5]),
                          (4, "2024-06-10", [6, 7])])
        self.assertEqual(out["alerts"], [{"key": "KPTCL/SYN/2024/GIS-17|deadline|" + NEW_DEADLINE, "at": NEW_DEADLINE,
                                          "previous": "2024-06-08T16:00+05:30", "source": "amendment-3"}])
        self.assertEqual(out["events"][1]["changes"], {"emd": "250000"})
        self.assertEqual((out["effective"], out["restated"]),
                         ({"submission": NEW_DEADLINE, "opening": "2024-06-17T11:00+05:30"}, []))
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18()
        out = run_18(repeat=True)
        self.assertEqual(out["events"][3]["changes"], {"submission": NEW_DEADLINE, "opening": "2024-06-17T11:00+05:30"})
        self.assertEqual((out["restated"], out["alerts"]), ([4], original["alerts"]))
        self.assertEqual(out["events"][:3], original["events"][:3])
        ledger = self.ledger()
        self.assertEqual([ledger.put(a["key"], a) for a in original["alerts"]], ["written"])
        self.assertEqual([ledger.put(a["key"], a) for a in out["alerts"]], ["duplicate"])
        self.assertEqual(len(ledger.rows()), 1)

    def test_a_replay(self):
        again = self.assert_replay("b18-18", run_18, D18)
        self.assertEqual(len(again["alerts"]), 1)


class TestB18_19(B18Case):
    """B18.19 KPTCL's two GIS purchases stay separate by GeM ID; each confirmed match keeps both source links."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual({k.split("|")[1]: v["state"] for k, v in out["records"].items()},
                         {"GEM/2024/B/4812391": "confirmed", "GEM/2024/B/4876012": "confirmed",
                          "GEM/2024/B/4901537": "portal-only"})
        self.assertEqual(len(out["links"]), 5)
        self.assertEqual(out["unresolved"], [{"source": "kptcl-site/notice-cables", "gem_id": "GEM/2024/B/49",
                                              "reason": "incomplete-id"}])
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        out = run_19(same=True)
        self.assertEqual(out, original)
        self.assertEqual(sum(1 for r in out["records"].values() if r["state"] == "confirmed"), 2)
        copies, portal = F.gis_copies()
        copies[0]["buyer_id"] = "KA-SYN-BUYER-UNKNOWN"
        alt = C.join_copies(copies, portal, F.VERIFIED_BUYERS)
        self.assertEqual(alt["unresolved"][0]["reason"], "unverified-buyer")
        self.assertEqual(alt["records"]["KA-SYN-BUYER-KPTCL|GEM/2024/B/4876012|call-1"],
                         original["records"]["KA-SYN-BUYER-KPTCL|GEM/2024/B/4876012|call-1"])

    def test_a_replay(self):
        again = self.assert_replay("b18-19", run_19, D19)
        self.assertEqual(len(again["records"]), 3)


class TestB18_20(B18Case):
    """B18.20 A cancelled round stays closed when its older invitation is replayed; the replacement round is separate."""

    def test_a_original(self):
        out = run_20()
        line = out["rounds"][F.LINE]
        self.assertEqual((line["state"], line["cancelled_on"], line["replaced_by"]), ("cancelled", "2024-05-15", F.LINE_R))
        self.assertEqual((out["rounds"][F.LINE_R]["state"], out["rounds"][F.LINE_R]["predecessor"]), ("open", F.LINE))
        self.assertEqual(out["rounds"][F.GIS9]["state"], "awarded")
        self.assertEqual(out["awards"], [{"round": F.GIS9, "dated": "2024-04-25", "awardee": "SYN-VENDOR-01",
                                          "doc": "SYN-DOC-GIS9-AWD"}])
        self.assertEqual(out["open"], [F.LINE_R])
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        original = run_20()
        out = run_20(replay=True)
        line = out["rounds"][F.LINE]
        self.assertEqual((line["state"], line["log"][-1]), ("cancelled", {"seq": 6, "kind": "invitation",
                                                                          "dated": "2024-05-02",
                                                                          "effect": "stale-replay-ignored"}))
        self.assertEqual(line["deadline"], original["rounds"][F.LINE]["deadline"])
        self.assertEqual(out["open"], [F.LINE_R])
        self.assertEqual(out["rounds"][F.LINE_R], original["rounds"][F.LINE_R])
        self.assertEqual(out["rounds"][F.GIS9], original["rounds"][F.GIS9])
        self.assertEqual(out["awards"], original["awards"])
        recapture = dict(F.ROUND_EVENTS[0], seq=6, doc="SYN-DOC-LINE-INV-RECAPTURE", received="2024-05-18T09:00+05:30")
        held = C.round_states(F.round_events() + [recapture], F.ROUNDS_AS_OF)
        line = held["rounds"][F.LINE]
        self.assertEqual((line["state"], line["deadline"], line["log"][-1]["effect"]),
                         ("cancelled", original["rounds"][F.LINE]["deadline"], "after-cancellation-held"))
        self.assertEqual(line["deadline"], "2024-05-20T16:00+05:30")
        self.assertNotIn("SYN-DOC-LINE-INV-RECAPTURE", line["docs"])
        self.assertEqual(held["open"], [F.LINE_R])
        self.assertEqual(held["rounds"][F.LINE_R], original["rounds"][F.LINE_R])

    def test_a_replay(self):
        again = self.assert_replay("b18-20", run_20, D20)
        self.assertEqual(again["open"], [F.LINE_R])


class TestGroupB18_4(B18Case):
    """B18-4 The KPTCL bundle as two documents yields one deadline alert; replaying both writes nothing new."""

    def test_group_check(self):
        ledger = self.ledger()
        out = C.bundle_check(F.kptcl_documents(), F.KPTCL_ORIGINAL, F.KPTCL_REF, ledger)
        self.assertEqual(out["documents"], ["SYN-KPTCL-CORR-1-3.pdf", "SYN-KPTCL-CORR-4.pdf"])
        self.assertEqual((out["amendments"], out["restated"], out["writes"]), ([1, 2, 3, 4], [4], ["written"]))
        self.assertEqual([a["at"] for a in out["alerts"]], [NEW_DEADLINE])
        before = ledger.bytes()
        again = C.bundle_check(F.kptcl_documents(), F.KPTCL_ORIGINAL, F.KPTCL_REF, ledger)
        self.assertEqual((again["writes"], ledger.bytes()), (["duplicate"], before))
        reversed_docs = C.bundle_check(list(reversed(F.kptcl_documents())), F.KPTCL_ORIGINAL, F.KPTCL_REF, self.ledger())
        self.assertEqual(reversed_docs["alerts"], out["alerts"])
        self.assertEqual(out["record"], {"visibility": "private", "review": "pending-v3-reviewer"})
        self.assertEqual(digest(dict(out, writes=None)), DG4)
