"""B11 group 2 (direct eProc2): A, B and A-prime runs on synthetic entry checks, list pages, details and file packs."""
from v3.b11 import eproc2 as E
from v3.b11 import fixtures as F
from v3.b11.common import digest
from v3.b11.tests.base import B11Case

D06 = "08853817344b0816e1cb7122aab98d327c7c21ba553c1d21fed2f876118940cf"
D07 = "fb8bfc068e41007f5e9a0d1458ef441b18ac277677601bd90dabcab84efa1957"
D08 = "56a2d2d19518b6b989632ff5fd592d8c2b82982282ec7c8f0ad58f0c8ecf07db"
D09 = "5d767b0d73db86a1a6fd5ac6176a6385fe4ae54852eebf52cbed26522c8aae50"
D10 = "84d1d0f0fa66925a0b11a9a9e61cbcdaf0531f4e1eea8cf95fcb2d7c1c9a125a"
DG2 = "684dab66699cad97d494b98394e458636050f6c04af1ea16518e35048a93988e"
NOW = "2026-12-04T13:00"


def run_06(outage=False):
    state = E.entry_check(F.entry_history(), F.entry_check(), F.INSTRUCTIONS)
    if outage:
        state = E.entry_check(state, F.entry_check(503, "2026-12-14T11:00"), F.INSTRUCTIONS)
    return state


def run_07(truncate_last=False):
    return E.read_list(F.WINDOW, F.list_pages(truncate_last), F.export())


def run_08(reuse=False):
    return E.key_details(F.list_rows(reuse), F.details(reuse))


def run_09(restrict_boq=False):
    return E.file_pack(F.NIT_FILES, F.file_observations(restrict_boq))


def run_10(board_at="2026-12-04T09:00", eproc2_at="2026-12-04T09:00"):
    return E.amendment_freshness(F.CHANGE_NIT, F.route_checks(board_at, eproc2_at), NOW, 120)


def run_g2(outage=True, truncate_last=False, eproc2_at="2026-12-04T12:30"):
    return E.channel_verdict(run_06(outage), run_07(truncate_last), run_10(eproc2_at=eproc2_at), district_seen=True)


class TestB11_06(B11Case):
    """B11.06 A 503 after a good public check opens an access gap and deletes no earlier record or control."""

    def test_a_original(self):
        out = run_06()
        self.assertEqual(out["state"], "reachable")
        self.assertEqual([c["at"] for c in out["checks"]], ["2026-12-01T10:00", "2026-12-14T10:00"])
        self.assertEqual(out["controls"], ["date-range", "department", "tender-id", "tender-stage"])
        self.assertEqual((len(out["records"]), out["gaps"]), (20, []))
        wrong = dict(F.entry_check(), route="https://mirror.bihar.invalid/")
        self.assertEqual(self.rejected(E.entry_check, F.entry_history(), wrong, F.INSTRUCTIONS).reason,
                         "route-not-named")
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        original = run_06()
        out = run_06(outage=True)
        self.assertEqual(out["state"], "access-gap")
        self.assertEqual(out["gaps"], [{"route": F.EPROC2, "opened_at": "2026-12-14T11:00", "reason": "http-503",
                                        "retest": "2026-12-15T10:00", "closed_at": None}])
        self.assertEqual(out["records"], original["records"])
        self.assertEqual(out["controls"], original["controls"])
        self.assertEqual(out["checks"][:2], original["checks"])
        self.assertEqual(out["checks"][2]["controls"], None)

    def test_a_replay(self):
        again = self.assert_replay("b11-06", run_06, D06)
        same = E.entry_check(again, F.entry_check(), F.INSTRUCTIONS)
        self.assertEqual(same, again)
        self.assertEqual(len(same["checks"]), 2)


class TestB11_07(B11Case):
    """B11.07 The list window matches the same-window export; a truncated last page names its lost tail rows."""

    def test_a_original(self):
        out = run_07()
        self.assertEqual(out["state"], "matched")
        self.assertEqual([(e["page"], e["first"], e["last"], e["rows"]) for e in out["edges"]],
                         [(1, "2026_BSPTCL_3001", "2026_BSPTCL_3010", 10), (2, "2026_BSPTCL_3011", "2026_BSPTCL_3020", 10),
                          (3, "2026_BSPTCL_3021", "2026_BSPTCL_3024", 4)])
        self.assertEqual((out["missing_tail"], out["extra"], out["cancelled"]), ([], [], []))
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        original = run_07()
        out = run_07(truncate_last=True)
        self.assertEqual(out["state"], "incomplete")
        self.assertEqual(out["missing_tail"], ["2026_BSPTCL_3022", "2026_BSPTCL_3023", "2026_BSPTCL_3024"])
        self.assertEqual((out["missing_inner"], out["cancelled"]), ([], []))
        self.assertEqual(out["edges"][2], {"page": 3, "first": "2026_BSPTCL_3021", "last": "2026_BSPTCL_3021", "rows": 1})
        self.assertEqual(out["edges"][:2], original["edges"][:2])
        other = dict(F.export(), window=dict(F.WINDOW, to="2026-12-08"))
        self.assertEqual(self.rejected(E.read_list, F.WINDOW, F.list_pages(), other).reason, "export-window-mismatch")

    def test_a_replay(self):
        again = self.assert_replay("b11-07", run_07, D07)
        self.assertEqual(len(again["ids"]), 24)


class TestB11_08(B11Case):
    """B11.08 A PR sequence reused under another department is a distinct invitation, keyed with its authority."""

    def test_a_original(self):
        out = run_08()
        self.assertEqual(out["count"], 2)
        self.assertEqual(sorted((b["authority"], b["pr"]) for b in out["bids"].values()),
                         [("BCD", "PR No. 004512"), ("RCD", "PR No. 004513")])
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original = run_08()
        out = run_08(reuse=True)
        self.assertEqual(out["count"], 3)
        reused = sorted(b["authority"] for b in out["bids"].values() if b["pr"] == "PR No. 004512")
        self.assertEqual(reused, ["BCD", "RWD"])
        for key, bid in original["bids"].items():
            self.assertEqual(out["bids"][key], bid)
        clash = F.details(True)
        clash[2] = dict(clash[2], authority="BCD")
        rows = [dict(r, authority="BCD") if r["notice_id"] == "EP2-2026-0460" else r for r in F.list_rows(True)]
        self.assertEqual(self.rejected(E.key_details, rows, clash).reason, "key-collision")
        self.assertEqual(self.rejected(E.key_details, F.list_rows(), F.details(True)).reason, "list-detail-mismatch")

    def test_a_replay(self):
        again = self.assert_replay("b11-08", run_08, D08)
        self.assertEqual(again["count"], 2)


class TestB11_09(B11Case):
    """B11.09 Each NIT file carries its own permission and retrieval; one restricted BOQ leaves the pack incomplete."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual((out["complete"], out["gaps"], out["unlisted"]), (True, [], []))
        self.assertEqual([m["kind"] for m in out["manifest"]], ["instruction", "schedule", "boq", "boq", "amendment"])
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        original = run_09()
        out = run_09(restrict_boq=True)
        self.assertEqual((out["complete"], out["gaps"]), (False, ["BOQ-02.xls:restricted/not-permitted"]))
        self.assertEqual([m for m in out["manifest"] if m["name"] != "BOQ-02.xls"],
                         [m for m in original["manifest"] if m["name"] != "BOQ-02.xls"])

    def test_a_replay(self):
        again = self.assert_replay("b11-09", run_09, D09)
        self.assertTrue(again["complete"])


class TestB11_10(B11Case):
    """B11.10 Only an eProc2 check certifies amendment freshness; a newer BSPTCL board check cannot."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual((out["route"], out["designated_age"], out["fresh"], out["certified_by"]),
                         ("eproc2", 240, False, None))
        recent = run_10(eproc2_at="2026-12-04T12:30")
        self.assertEqual((recent["designated_age"], recent["fresh"], recent["certified_by"]), (30, True, "eproc2"))
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        out = run_10(board_at="2026-12-04T12:55")
        self.assertEqual(out["checks"], {"eproc2": "2026-12-04T09:00", "bsptcl-board": "2026-12-04T12:55"})
        self.assertEqual((out["fresh"], out["certified_by"], out["designated_age"]), (False, None, 240))
        self.assertEqual(out["checks"]["eproc2"], run_10()["checks"]["eproc2"])

    def test_a_replay(self):
        again = self.assert_replay("b11-10", run_10, D10)
        self.assertFalse(again["fresh"])


class TestGroupB11_2(B11Case):
    """B11-2 An eProc2 access gap stays a gap when the district board shows the same notice."""

    def test_group_check(self):
        out = run_g2()
        self.assertEqual(out, {"eproc2": "access-gap", "district": "observed", "primary_proof": False,
                               "amendments_fresh": True, "secondary_only": True})
        self.assertEqual(run_g2(outage=False, truncate_last=True)["eproc2"], "incomplete")
        healthy = run_g2(outage=False)
        self.assertEqual((healthy["eproc2"], healthy["primary_proof"], healthy["secondary_only"]),
                         ("observed", True, False))
        stale = run_g2(outage=False, eproc2_at="2026-12-04T09:00")
        self.assertFalse(stale["primary_proof"])
        self.assert_replay("b11-g2", run_g2, DG2)
