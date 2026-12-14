"""B07 group 5 (rail amendments): A, B and A-prime runs on a synthetic outage bulletin, orders, meetings and zones."""
from v3.b07 import bulletins as B
from v3.b07 import directory as D
from v3.b07 import fixtures as F
from v3.b07.common import digest
from v3.b07.tests.base import B07Case

D21 = "5e46525587a1b849650844826c731641008ff74d44d2a4771b406a622633f817"
D22 = "9c3b9f5c417d64f73b199ec8e175961dc80df7cb51929cd15a9ce398bcca7ffa"
D23 = "c4122222cd4214253dd42bfece2ce9ce9312cbf42739d454ebbda9492409caab"
D24 = "2852c8a5c8f90926f29afcb3b52c77a0f02e9408283a4a51de67168c94c40d6d"
D25 = "a1ec441f7913bcdb0035e226014388cdd85887afa83b5345e7591cdc3c4b9fe1"
DG5 = "3e3b82201e117e0866b6c6dafa87b829d8e389705018a54dc462bad574446a8d"
BUL = "SYN-IREPS-BUL-2026-12-02"
EVENT = "CR-BY|71265093|2026-11-26"


def roster():
    return D.division_roster(F.charts(), [], F.AS_OF)


def run_21(division_fix=False):
    return B.bulletin_rules([F.BULLETIN], F.corrections(division_fix), F.outage_tenders())


def run_22(compare_pair=False):
    return B.apply_outage_extension(F.BULLETIN, F.outage_tenders(compare_pair))


def run_23(repeat_number=False, orders=None):
    return B.withdraw_items(F.item_tender(repeat_number), orders or F.WITHDRAWAL)


def run_24(retitled=False, extra=()):
    return B.reconcile_meeting(F.byculla_copies(retitled) + list(extra))


def run_25(drop_bsl_services=False):
    return B.zone_audit(roster(), F.OFFICE_CODES, F.route_cells(drop_bsl_services))


def run_g5(tenders=None):
    return B.rail_amendments(F.BULLETIN, F.corrections(True), tenders or F.outage_tenders(True), F.item_tender(True),
                             F.WITHDRAWAL, F.byculla_copies(True), roster(), F.OFFICE_CODES, F.route_cells())


class TestB07_21(B07Case):
    """B07.21 A portal-wide disruption bulletin keeps its selection conditions apart from a division corrigendum."""

    def test_a_original(self):
        out = run_21()
        rule = out["rules"][BUL]
        self.assertEqual((rule["window"], rule["conditions"]),
                         ({"date": "2026-12-02", "from": "13:10", "to": "13:30"}, {"status": "unopened"}))
        self.assertEqual([r["result"] for r in out["rule_log"]],
                         ["eligible", "eligible", "eligible", "outside-window", "not-on-date"])
        self.assertEqual(list(out["events"]), ["NGP-ENGG-05-2026"])
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        out = run_21(division_fix=True)
        self.assertEqual(out["rules"], original["rules"])
        self.assertEqual(out["rule_log"], original["rule_log"])
        self.assertEqual(out["events"]["PA-SIG-07-2026"], [{"id": "CORR-PA-02", "unit": "DIV-CR-PA", "field": "emd",
                                                            "value": "INR 2,50,000",
                                                            "issued": "2026-12-02T13:15:00+05:30"}])
        self.assertEqual(out["events"]["NGP-ENGG-05-2026"], original["events"]["NGP-ENGG-05-2026"])
        scoped = dict(F.BULLETIN, scope="DIV-CR-PA")
        err = self.rejected(B.bulletin_rules, [scoped], [], F.outage_tenders())
        self.assertEqual((err.reason, err.detail), ("unit-scoped-bulletin", {"bulletin": BUL}))
        loose = F.corrections(True)
        loose[1]["unit"] = ""
        self.assertEqual(self.rejected(B.bulletin_rules, [F.BULLETIN], loose, F.outage_tenders()).reason,
                         "unscoped-correction")

    def test_a_replay(self):
        self.assert_replay("b07-21", run_21, D21)


class TestB07_22(B07Case):
    """B07.22 Only unopened bids due 13:10-13:30 on 2 December move, to the same times on 3 December."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual({t: (m["from"], m["to"]) for t, m in out["moved"].items()}, {
            "BB-ENGG-01-2026": ("2026-12-02T13:10:00+05:30", "2026-12-03T13:10:00+05:30"),
            "PA-SIG-07-2026": ("2026-12-02T13:20:00+05:30", "2026-12-03T13:20:00+05:30"),
            "BCT-ENGG-03-2026": ("2026-12-02T13:30:00+05:30", "2026-12-03T13:30:00+05:30")})
        self.assertTrue(all(m["bulletin"] == BUL for m in out["moved"].values()))
        self.assertEqual({t: k["reason"] for t, k in out["kept"].items()},
                         {"NGP-ENGG-05-2026": "outside-window", "BSL-ELEC-11-2026": "not-on-date"})
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        out = run_22(compare_pair=True)
        self.assertEqual(out["kept"]["SUR-STR-02-2026"], {"closing": "2026-12-02T13:20:00+05:30", "reason": "opened"})
        self.assertEqual(out["kept"]["ADI-ENGG-08-2026"], {"closing": "2026-12-02T13:31:00+05:30",
                                                           "reason": "outside-window"})
        self.assertEqual(out["moved"], original["moved"])
        for t, k in original["kept"].items():
            self.assertEqual(out["kept"][t], k)
        late = [{"tender": "X-1", "zone": "ZN-CR", "closing": "2026-12-02T13:30:30+05:30", "status": "unopened"}]
        self.assertEqual(B.apply_outage_extension(F.BULLETIN, late)["kept"]["X-1"]["reason"], "outside-window")
        open_ended = dict(F.BULLETIN, window={"date": "2026-12-02", "from": "13:10", "to": ""})
        err = self.rejected(B.apply_outage_extension, open_ended, F.outage_tenders())
        self.assertEqual((err.reason, err.detail), ("bulletin-without-window", {"bulletin": BUL}))

    def test_a_replay(self):
        self.assert_replay("b07-22", run_22, D22)


class TestB07_23(B07Case):
    """B07.23 Withdrawing one schedule item leaves the others active unless the whole tender is cancelled."""

    def test_a_original(self):
        out = run_23()
        self.assertEqual(out["items"], {"SCH-1/1": "active", "SCH-1/2": "withdrawn:WD-1", "SCH-1/3": "active",
                                        "SCH-2/1": "active", "SCH-2/3": "active"})
        self.assertEqual(out["status"], "active")
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        original = run_23()
        out = run_23(repeat_number=True)
        self.assertEqual(out["items"]["SCH-2/2"], "active")
        self.assertEqual(out["items"]["SCH-1/2"], "withdrawn:WD-1")
        self.assertEqual({k: v for k, v in out["items"].items() if k != "SCH-2/2"}, original["items"])
        self.assertEqual(out["status"], "active")
        whole = run_23(orders=F.WITHDRAWAL + [{"order": "CN-2", "withdraw": [], "cancel_entire": True}])
        self.assertEqual((whole["status"], whole["items"]["SCH-2/1"]), ("cancelled", "cancelled:CN-2"))
        err = self.rejected(run_23, orders=[{"order": "WD-3", "withdraw": [["", "2"]], "cancel_entire": False}])
        self.assertEqual((err.reason, err.detail["order"]), ("unscoped-withdrawal", "WD-3"))
        err = self.rejected(run_23, orders=[{"order": "WD-4", "withdraw": [["SCH-2", "2"]], "cancel_entire": False}])
        self.assertEqual((err.reason, err.detail["item"]), ("unknown-item", "SCH-2/2"))

    def test_a_replay(self):
        self.assert_replay("b07-23", run_23, D23)


class TestB07_24(B07Case):
    """B07.24 Central Railway and IREPS copies of 71265093 make one meeting; minutes are checked separately."""

    def test_a_original(self):
        out = run_24()
        self.assertEqual(out["count"], 1)
        ev = out["events"][EVENT]
        self.assertEqual([d["copy"] for d in ev["documents"]], ["BY-CR", "BY-IREPS"])
        self.assertEqual(ev["sources"], ["central-railway", "ireps"])
        self.assertEqual(ev["minutes"], {"status": "awaited", "copies": []})
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original = run_24()
        out = run_24(retitled=True)
        self.assertEqual(out["count"], 1)
        self.assertEqual(out["events"][EVENT]["minutes"], {"status": "awaited", "copies": []})
        self.assertEqual(out, original)
        minutes = {"copy": "BY-MIN", "source": "central-railway", "unit": "CR-BY", "ref": "71265093",
                   "title": "Minutes", "meeting_date": "2026-11-26", "digest": "sha256:" + "c" * 64,
                   "proceedings": "Synthetic record of queries and replies"}
        held = run_24(extra=[minutes])
        self.assertEqual(held["events"][EVENT]["minutes"], {"status": "received", "copies": ["BY-MIN"]})
        self.assertEqual(held["events"][EVENT]["documents"], original["events"][EVENT]["documents"])
        other = dict(minutes, copy="PL-1", unit="CR-PL", proceedings=None)
        self.assertEqual(run_24(extra=[other])["count"], 2)
        err = self.rejected(run_24, extra=[dict(other, meeting_date="")])
        self.assertEqual((err.reason, err.detail), ("undated-meeting-copy", {"copy": "PL-1"}))

    def test_a_replay(self):
        self.assert_replay("b07-24", run_24, D24)


class TestB07_25(B07Case):
    """B07.25 A zone with verified works keeps named gaps for uncovered divisions, services and stores."""

    def test_a_original(self):
        out = run_25()
        cr = out["ZN-CR"]
        self.assertTrue(cr["verified_works"])
        self.assertEqual(cr["uncovered_divisions"], ["DIV-CR-NGP", "DIV-CR-SUR"])
        self.assertIn({"division": "DIV-CR-PA", "office": "SYN-OFF-PA", "category": "stores"}, cr["gaps"])
        self.assertEqual(len(cr["gaps"]), 8)
        self.assertEqual(out["ZN-WR"]["uncovered_divisions"], ["DIV-WR-ADI"])
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(drop_bsl_services=True)
        cr = out["ZN-CR"]
        self.assertTrue(cr["verified_works"])
        self.assertIn({"division": "DIV-CR-BSL", "office": "SYN-OFF-BSL", "category": "services"}, cr["gaps"])
        self.assertEqual([g for g in cr["gaps"] if g["division"] != "DIV-CR-BSL"], original["ZN-CR"]["gaps"])
        self.assertNotIn("DIV-CR-BSL", cr["uncovered_divisions"])
        self.assertEqual(out["ZN-WR"], original["ZN-WR"])
        ghost = F.route_cells() + [{"division": "DIV-CR-GHOST", "category": "works", "verified": True, "route": "x"}]
        err = self.rejected(B.zone_audit, roster(), F.OFFICE_CODES, ghost)
        self.assertEqual((err.reason, err.detail), ("division-not-on-roster", {"division": "DIV-CR-GHOST"}))

    def test_a_replay(self):
        self.assert_replay("b07-25", run_25, D25)


class TestGroupB07_5(B07Case):
    """B07-5 An unopened-only bulletin moves neither an opened bid nor one outside its window."""

    def test_group(self):
        out = run_g5()
        self.assertEqual(sorted(out["moved"]), ["BB-ENGG-01-2026", "BCT-ENGG-03-2026", "PA-SIG-07-2026"])
        self.assertEqual(out["kept"]["SUR-STR-02-2026"]["reason"], "opened")
        self.assertEqual(out["kept"]["ADI-ENGG-08-2026"]["reason"], "outside-window")
        self.assertEqual(out["zone_peers_kept"], ["ADI-ENGG-08-2026", "BSL-ELEC-11-2026", "NGP-ENGG-05-2026",
                                                  "SUR-STR-02-2026"])
        self.assertEqual(out["events"]["PA-SIG-07-2026"][0]["id"], "CORR-PA-02")
        self.assertEqual((out["items"], out["meetings"]), ("active", 1))
        self.assertEqual(out["zone_gaps"], {"ZN-CR": 8, "ZN-WR": 4})
        reopened = F.outage_tenders(True)
        reopened[1] = dict(reopened[1], status="opened")
        again = run_g5(tenders=reopened)
        self.assertNotIn("PA-SIG-07-2026", again["moved"])
        self.assertEqual(again["kept"]["PA-SIG-07-2026"]["reason"], "opened")
        self.assertEqual(again["rule"], out["rule"])
        self.assert_replay("b07-g5", run_g5, DG5)
