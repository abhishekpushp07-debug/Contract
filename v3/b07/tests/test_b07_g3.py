"""B07 group 3 (works and services): A, B and A-prime runs on synthetic civil, signalling, station and service notices."""
from v3.b07 import fixtures as F
from v3.b07 import works as W
from v3.b07.common import digest
from v3.b07.tests.base import B07Case

D11 = "04cb62bf83ff7cdf41e33fed6a99a8ea360b72f7d05389d10d5230a2102320b7"
D12 = "ae165841bc3c0e19d6bf408d81842e6977f6e39b888dc19e9f8bc4b17234f9b8"
D13 = "154e18db318c805589e96ca1702820e7d8caed9c1522430aac4c18003bc7ce94"
D14 = "66632c919b6594be826ba7a2768203c29f2fe2192b150c2a95a08f09b3524d02"
D15 = "d336b735f5fef11f13e4621971257dab1eb81d7d8b2fdef64efc4b47458f1cc1"
DG3 = "ed7c10fcd74b1396dc4edd643713f3f839a2cd8609f54a3ddfaeb113d7ee2738"
MS = "WR-BCT-SIG-09-2026"


def run_11(distant_office=False, drop_section=False):
    return W.civil_location(F.civil_notice(distant_office, drop_section))


def run_12(shared_station=False):
    return W.signalling_packages(F.packages(shared_station))


def run_13(old_name=False):
    return W.station_sections(F.station_notice(old_name), F.STATION_ALIASES)


def run_14(filters=(("MH",), ("GJ",))):
    return W.cross_border(F.SPANS, [list(f) for f in filters])


def run_15(open_next_day=False):
    return W.service_deadline(F.service_notice(open_next_day))


def run_g3(second_copy=False):
    return W.multi_station(F.multi_station_copies(second_copy), F.STATION_ALIASES, F.corridor_packages(), F.SPANS)


class TestB07_11(B07Case):
    """B07.11 A railway civil contract is located by its stated work section, wherever it is advertised."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual((out["section"], out["km"], out["cited"]), (["Jalgaon", "Bhadli"], ["412/0", "419/6"], "NIT-4"))
        self.assertEqual(out["location"], "Jalgaon-Bhadli Km 412/0 to Km 419/6")
        self.assertEqual(out["advertised_city"], "Bhusawal")
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        out = run_11(distant_office=True)
        self.assertEqual(out["advertised_city"], "Guwahati")
        for field in ("section", "km", "cited", "location", "ref"):
            self.assertEqual(out[field], original[field])
        self.assertNotIn("Guwahati", out["location"])
        bare = run_11(drop_section=True)
        self.assertEqual((bare["location"], bare["reason"], bare["advertised_city"]),
                         (None, "work-section-not-stated", "Bhusawal"))
        clash = F.civil_notice()
        clash["clauses"][1]["text"] = "Location of work: Jalgaon–Bhadli section, Km 412/0 to Km 425/0."
        err = self.rejected(W.civil_location, clash)
        self.assertEqual((err.reason, err.detail["clauses"]), ("location-conflict", ["NIT-4", "SCH-A/1"]))

    def test_a_replay(self):
        self.assert_replay("b07-11", run_11, D11)


class TestB07_12(B07Case):
    """B07.12 Two signalling packages on one corridor keep separate references and scopes."""

    def test_a_original(self):
        out = run_12()
        corridor = out["corridors"]["COR-SYN-1"]
        self.assertEqual(sorted(corridor), ["PKG-E1", "PKG-S1", "PKG-S2"])
        self.assertEqual([i["station"] for i in corridor["PKG-S1"]["scope"]], ["STN-A", "STN-B"])
        self.assertEqual(out["by_station"]["STN-C"], ["PKG-S2"])
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        original = run_12()
        out = run_12(shared_station=True)
        corridor = out["corridors"]["COR-SYN-1"]
        self.assertEqual(out["by_station"]["STN-C"], ["PKG-S1", "PKG-S2"])
        self.assertEqual(corridor["PKG-S1"]["scope"][2], {"item": "3", "station": "STN-C",
                                                         "component": "Electronic interlocking"})
        self.assertEqual(corridor["PKG-S2"], original["corridors"]["COR-SYN-1"]["PKG-S2"])
        self.assertEqual(corridor["PKG-E1"], original["corridors"]["COR-SYN-1"]["PKG-E1"])
        moved = F.packages() + [dict(F.packages()[1], corridor="COR-SYN-2")]
        err = self.rejected(W.signalling_packages, moved)
        self.assertEqual((err.reason, err.detail["package"]), ("package-corridor-conflict", "PKG-S2"))
        loose = F.packages() + [{"package": "", "corridor": "COR-SYN-1", "kind": "signalling", "items": []}]
        self.assertEqual(self.rejected(W.signalling_packages, loose).reason, "unpackaged-item")

    def test_a_replay(self):
        self.assert_replay("b07-12", run_12, D12)


class TestB07_13(B07Case):
    """B07.13 A multi-station invitation keeps every named station and section under one tender reference."""

    def test_a_original(self):
        out = run_13()
        self.assertEqual(out["ref"], "CR-BB-SIG-07-2026")
        self.assertEqual([m["code"] for m in out["mentions"]], ["CSMT", "BY", "DR", "DR", "BY", "CSMT"])
        self.assertEqual(out["stations"], ["CSMT", "BY", "DR"])
        self.assertEqual([(s["from"], s["to"]) for s in out["sections"]], [("CSMT", "DR"), ("DR", "CSMT")])
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        out = run_13(old_name=True)
        self.assertEqual(out["mentions"][5], {"order": 6, "leg": "return", "raw": "Bombay V.T.", "code": "CSMT"})
        self.assertEqual(out["mentions"][:5], original["mentions"][:5])
        self.assertEqual((out["ref"], out["stations"], out["unresolved"]), (original["ref"], ["CSMT", "BY", "DR"], []))
        self.assertEqual(out["sections"][1]["raw"], ["Dadar", "Bombay V.T."])
        self.assertEqual(out["sections"][0], original["sections"][0])
        odd = dict(F.station_notice(), stations_text="Outbound: CSMT - Synthetic Halt")
        self.assertEqual(W.station_sections(odd, F.STATION_ALIASES)["unresolved"], ["Synthetic Halt"])

    def test_a_replay(self):
        self.assert_replay("b07-13", run_13, D13)


class TestB07_14(B07Case):
    """B07.14 A section spanning two states is found under either state and counted once nationally."""

    def test_a_original(self):
        out = run_14()
        self.assertIn(MS, out["results"][0]["tenders"])
        self.assertIn(MS, out["results"][1]["tenders"])
        self.assertEqual(out["national"], 4)
        self.assertEqual(out["unverified"], ["WR-BCT-ENGG-15-2026@DN"])
        self.assertNotIn("DN", out["index"])
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14()
        out = run_14(filters=(("MH", "GJ"),))
        both = out["results"][0]
        self.assertEqual(both["tenders"].count(MS), 1)
        self.assertEqual(both["count"], 4)
        self.assertEqual(both["count"], out["national"])
        self.assertEqual((out["index"], out["unverified"]), (original["index"], original["unverified"]))

    def test_a_replay(self):
        self.assert_replay("b07-14", run_14, D14)


class TestB07_15(B07Case):
    """B07.15 A service contract deadline comes from its submission clause, not its opening time."""

    def test_a_original(self):
        out = run_15()
        self.assertEqual((out["deadline"], out["deadline_clause"], out["zone"]),
                         ("2026-12-23T15:00:00+05:30", "NIT-7", "ZN-CR"))
        self.assertEqual(out["opening"], "2026-12-23T15:30:00+05:30")
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        original = run_15()
        out = run_15(open_next_day=True)
        self.assertEqual(out["opening"], "2026-12-24T15:30:00+05:30")
        self.assertEqual((out["deadline"], out["deadline_clause"], out["zone"]),
                         (original["deadline"], original["deadline_clause"], original["zone"]))
        only_open = F.service_notice()
        only_open["clauses"] = only_open["clauses"][1:]
        err = self.rejected(W.service_deadline, only_open)
        self.assertEqual((err.reason, err.detail), ("no-submission-clause", {"ref": "CR-BB-SRV-05-2026"}))

    def test_a_replay(self):
        self.assert_replay("b07-15", run_15, D15)


class TestGroupB07_3(B07Case):
    """B07-3 A multi-station job stays one tender with several sites."""

    def test_group(self):
        out = run_g3()
        self.assertEqual(out["count"], 1)
        job = out["tenders"][MS]
        self.assertEqual(job["sites"], ["DRD", "UBR", "VAPI"])
        self.assertEqual((job["section"], job["km"]), (["Dahanu Road", "Vapi"], ["124/0", "167/4"]))
        self.assertEqual((job["packages"], job["states"]), (["PKG-WR-S1", "PKG-WR-S2"], ["GJ", "MH"]))
        self.assertEqual(job["deadline"], "2026-12-30T15:00:00+05:30")
        self.assertEqual(out["filters"][2]["tenders"].count(MS), 1)
        two = run_g3(second_copy=True)
        self.assertEqual(two["count"], 1)
        self.assertEqual(two["tenders"][MS]["copies"], ["MS-1", "MS-2"])
        self.assertEqual(two["tenders"][MS]["sites"], job["sites"])
        bad = F.multi_station_copies(True)
        bad[1]["clauses"] = [bad[1]["clauses"][0], {"id": "NIT-6", "text": "Closing for submission of bids: 15:00 hrs on "
                                                                          "31.12.2026."}]
        err = self.rejected(W.multi_station, bad, F.STATION_ALIASES, F.corridor_packages(), F.SPANS)
        self.assertEqual((err.reason, err.detail["copy"]), ("copy-conflict", "MS-2"))
        self.assert_replay("b07-g3", run_g3, DG3)
