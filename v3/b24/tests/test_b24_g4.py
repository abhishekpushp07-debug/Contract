"""B24 group 4 (Andaman and Nicobar): A, B and A-prime runs on synthetic redirects, schedules, port bids and windows."""
from v3.b24 import fixtures as F
from v3.b24 import islands as I
from v3.b24.common import diff, digest
from v3.b24.tests.base import B24Case

D16 = "2cc7d7e15e377c6bf874f298e458a22663d4cb5ed9aa4b34a6af9f666bc2e489"
D17 = "8d2a12742ca2764c90226ed71a5015958a9cd8de43fd3375e79f649ed9c7d84d"
D18 = "af241ec0cb7cd6b7cb8de979d9993e47bb47dd27bcc4dbbed5905a335b31e2c2"
D19 = "96659104c8f24e7ac2953ad484e9cf888d34e9d589c76e0cb28458109ad11f26"
D20 = "53656a6c1fade731a45311b8513c190fe24f3067688eda76cdf9164613ca13a4"
DG4 = "7f307d5fe376a5dd7808c231cf8b7b16f0c580d13f0e7eeca0db2587672da760"
DEADLINE = "2026-12-22T15:00+05:30"


def run_16(login=False):
    return {"admin": I.qualify_route(F.an_admin_trace(login)), "district": I.qualify_route(F.an_district_trace())}


def run_17(depot_first=False):
    return I.read_supply_schedule(F.an_supply_table(depot_first))


def run_18(shipping=False):
    return I.link_port_bid(F.an_port_captures(shipping), F.AN_DIVISIONS)


def run_19(generic=False):
    return I.civic_records(F.AN_CIVIC, F.an_district_board(generic))


def run_20(extend=False):
    return I.apply_schedule_revision(I.open_schedule(F.AN_SCHEDULE), F.an_revision(extend))


def run_g4(table=None, extend=True):
    return I.group_check([F.an_admin_trace(), F.an_district_trace()], F.AN_MAINLAND_OFFICE,
                         table or F.an_supply_table(), F.an_port_captures(True), F.AN_DIVISIONS, F.AN_SCHEDULE,
                         [F.an_revision(extend)])


class TestB24_16(B24Case):
    """B24.16 A legacy address ending on a login screen leaves public listing access unverified."""

    def test_a_original(self):
        out = run_16()
        admin = out["admin"]
        self.assertEqual([h["status"] for h in admin["path"]], [301, 302, 200])
        self.assertEqual((admin["legacy_redirect"], admin["final_host"], admin["access"]),
                         (True, "an-tenders.invalid", "verified"))
        self.assertEqual(admin["evidence"], {"ref": F.APWD33, "published_on": "2026-11-12"})
        self.assertEqual(out["district"]["access"], "verified")
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        original = run_16()
        out = run_16(login=True)
        admin = out["admin"]
        self.assertEqual((admin["access"], admin["reason"]), ("unverified", "login-screen"))
        self.assertEqual(admin["path"][-1], {"url": "https://an-tenders.invalid/login", "status": 200})
        self.assertEqual(admin["path"][:2], original["admin"]["path"][:2])
        self.assertNotIn("evidence", admin)
        self.assertEqual(out["district"], original["district"])
        undated = F.an_admin_trace()
        for row in undated["hops"][-1]["rows"]:
            row["published_on"] = ""
        self.assertEqual(I.qualify_route(undated)["reason"], "no-dated-area-result")

    def test_a_replay(self):
        again = self.assert_replay("b24-16", run_16, D16, between=lambda: run_16(login=True))
        self.assertEqual(again["admin"]["access"], "verified")


class TestB24_17(B24Case):
    """B24.17 An island delivery schedule keeps the named destination apart from the mainland dispatch depot."""

    def test_a_original(self):
        out = run_17()
        self.assertEqual([(r["consignment"], r["deliver_to"], r["island"], r["ship_from"], r["cite"])
                          for r in out["consignments"]],
                         [("CN-1", "SYN Medical Store, Sri Vijaya Puram", "South Andaman", "SYN Depot, Chennai",
                           "SYN-AN-SUPPLY-07-SCHEDULE#row-1"),
                          ("CN-2", "SYN Sub-divisional Store, Car Nicobar", "Car Nicobar", "SYN Depot, Kolkata",
                           "SYN-AN-SUPPLY-07-SCHEDULE#row-2")])
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        original = run_17()
        table = F.an_supply_table(depot_first=True)
        self.assertEqual(table["header"][0], "Ship from")
        out = run_17(depot_first=True)
        self.assertEqual(out, original)
        self.assertEqual(out["consignments"][1]["ship_from"], "SYN Depot, Kolkata")
        self.assertEqual(out["consignments"][1]["deliver_to"], "SYN Sub-divisional Store, Car Nicobar")
        table["rows"][1][table["header"].index("Deliver to")] = ""
        err = self.rejected(I.read_supply_schedule, table)
        self.assertEqual((err.reason, err.detail),
                         ("deliver-to-missing", {"table": "SYN-AN-SUPPLY-07-SCHEDULE", "consignment": "CN-2"}))

    def test_a_replay(self):
        again = self.assert_replay("b24-17", run_17, D17, between=lambda: run_17(depot_first=True), same=True)
        self.assertEqual(len(again["consignments"]), 2)


class TestB24_18(B24Case):
    """B24.18 A port repair notice follows the signing works division when the shipping department republishes it."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual((out["buyer"], out["buyer_kind"]), ("SYN-APWD-HARBOUR-DIV", "works-division"))
        self.assertEqual([r["route"] for r in out["routes"]], ["apwd-works"])
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18()
        out = run_18(shipping=True)
        self.assertEqual(out["buyer"], original["buyer"])
        self.assertEqual([(r["route"], r["masthead"]) for r in out["routes"]],
                         [("apwd-works", "SYN Andaman Public Works Department"),
                          ("shipping-dept", "SYN Directorate of Shipping Services")])
        self.assertEqual(out["routes"][0], original["routes"][0])
        unsigned = F.an_port_captures(True)[1:]
        unsigned[0]["signature"] = None
        err = self.rejected(I.link_port_bid, unsigned, F.AN_DIVISIONS)
        self.assertEqual((err.reason, err.detail), ("signing-division-unresolved", {"seen": []}))

    def test_a_replay(self):
        again = self.assert_replay("b24-18", run_18, D18, between=lambda: run_18(shipping=True))
        self.assertEqual(again["buyer"], "SYN-APWD-HARBOUR-DIV")


class TestB24_19(B24Case):
    """B24.19 A Sri Vijaya Puram civic invitation stays municipal when repeated on a district board."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual([(c["issuer"], c["issuer_kind"], len(c["sources"])) for c in out["civic"]],
                         [("SYN-AN-SVP-MC", "municipal", 2)])
        self.assertEqual(out["civic"][0]["headings"], ["Municipal Council notices"])
        self.assertEqual([(d["ref"], d["issuer"]) for d in out["district"]],
                         [("SYN-DC-SA/GEN/05/2026-27", "SYN-AN-DC-SOUTH")])
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        out = run_19(generic=True)
        self.assertEqual(out["civic"][0]["headings"], ["District Tenders"])
        self.assertEqual((out["civic"][0]["issuer"], out["civic"][0]["issuer_kind"]), ("SYN-AN-SVP-MC", "municipal"))
        self.assertEqual(out["civic"][0]["sources"], original["civic"][0]["sources"])
        self.assertEqual(out["district"], original["district"])

    def test_a_replay(self):
        again = self.assert_replay("b24-19", run_19, D19, between=lambda: run_19(generic=True))
        self.assertEqual(again["civic"][0]["issuer"], "SYN-AN-SVP-MC")


class TestB24_20(B24Case):
    """B24.20 A changed island delivery window updates only that consignment and keeps the bid deadline."""

    def test_a_original(self):
        out = run_20()
        self.assertEqual({k: len(v["versions"]) for k, v in out["consignments"].items()},
                         {"CN-1|South Andaman": 1, "CN-2|Car Nicobar": 1})
        self.assertEqual(out["submission"], {"deadline": DEADLINE, "events": [{"kind": "published",
                                                                               "source": "SYN-AN-SUPPLY-07"}]})
        self.assertEqual(out["applied"], ["SYN-AN-SUPPLY-07", "SYN-AN-SUPPLY-07-REV1"])
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        original = run_20()
        out = run_20(extend=True)
        self.assertEqual(out["consignments"]["CN-2|Car Nicobar"]["versions"][-1],
                         {"v": 2, "from": "2027-01-10", "to": "2027-02-15", "source": "SYN-AN-SUPPLY-07-REV1"})
        self.assertEqual(out["consignments"]["CN-1|South Andaman"], original["consignments"]["CN-1|South Andaman"])
        self.assertEqual([len(v["versions"]) for _, v in sorted(out["consignments"].items())], [1, 2])
        self.assertEqual(out["submission"], original["submission"])
        wrong = F.an_revision(True)
        wrong["id"] = "SYN-AN-SUPPLY-07-REV2"
        wrong["rows"][1]["island"] = "South Andaman"
        err = self.rejected(I.apply_schedule_revision, out, wrong)
        self.assertEqual((err.reason, err.detail), ("consignment-not-found", {
            "revision": "SYN-AN-SUPPLY-07-REV2", "consignment": "CN-2", "island": "South Andaman"}))
        dated = dict(F.an_revision(True), id="SYN-AN-SUPPLY-07-REV3", deadline="2026-12-29T15:00+05:30")
        kept = I.apply_schedule_revision(out, dated)
        self.assertEqual(kept["submission"]["deadline"], DEADLINE)
        self.assertEqual(kept["ignored"], [{"revision": "SYN-AN-SUPPLY-07-REV3", "field": "deadline",
                                            "reason": "not-a-submission-event"}])

    def test_a_replay(self):
        again = self.assert_replay("b24-20", run_20, D20, between=lambda: run_20(extend=True))
        self.assertEqual(again["submission"]["deadline"], DEADLINE)


class TestGroupB24_4(B24Case):
    """B24-4 Island delivery points survive a mainland issuing office, republication and window changes."""

    def test_group_check(self):
        out = run_g4()
        self.assertEqual(out["issuing_office"], ["SYN Andaman health services liaison office", "Kolkata"])
        self.assertEqual(out["delivery"], {"CN-1": ["SYN Medical Store, Sri Vijaya Puram", "South Andaman"],
                                           "CN-2": ["SYN Sub-divisional Store, Car Nicobar", "Car Nicobar"]})
        self.assertEqual(out["dispatch"], {"CN-1": "SYN Depot, Chennai", "CN-2": "SYN Depot, Kolkata"})
        self.assertEqual((out["buyer"], out["route_count"]), ("SYN-APWD-HARBOUR-DIV", 2))
        self.assertEqual(out["windows"]["CN-2|Car Nicobar"], ["2027-01-10", "2027-02-15"])
        self.assertEqual(out["deadline"], DEADLINE)
        self.assertEqual(out["routes"], {"an-admin-tenders": "verified", "an-district-board": "verified"})
        self.assertEqual(sorted(diff(run_g4(extend=False), out)), ["state_digest", "windows"])
        blank = F.an_supply_table()
        blank["rows"][0][1] = ""
        err = self.rejected(run_g4, blank)
        self.assertEqual(err.reason, "deliver-to-missing")
        again = self.assert_replay("b24-g4", run_g4, DG4, between=lambda: run_g4(extend=False))
        self.assertEqual(again["delivery"]["CN-1"][1], "South Andaman")
