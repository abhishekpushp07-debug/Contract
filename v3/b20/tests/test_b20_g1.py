"""B20 group 1 (Bihar): A, B and A-prime runs on synthetic eProc2 probes, BSPTCL events, districts, orders and adverts."""
from v3.b20 import bihar as B
from v3.b20 import fixtures as F
from v3.b20.common import digest, review_record
from v3.b20.tests.base import B20Case

D01 = "d1c2c0806359d6f02c263d7a7024cfbc97164e245df0cb15fd557b89acdd5e3f"
D02 = "9905adfc7c123fb1472074a6e897a2c05a28394e24e843af81158c9c7548eadd"
D03 = "b5b4ff29cb6fa30d479cc5bd07d24fc62e017a0704abc42b3bf4fe6efec3ef99"
D04 = "b98e89e1284d2bc28d3df8b821288a5d86ed7014601c44f0344e400c05a5c672"
D05 = "6c418bad08118175593910d50ba869fdb86e743506e1bdc18692fa769189b2f1"
DG1 = "210dc439f0b658156881add44d0bba09b114d6cc2bfe5938f2cb67f64e37b1da"


def run_01(deny=None):
    return B.qualify_eproc2(F.eproc2_probes(deny), F.BR_WINDOW)


def run_02(tag="NIT 46"):
    return B.index_bsptcl(F.BSPTCL_INVITATIONS, F.GEM_BIDS, F.bsptcl_events(tag), F.UTILITY_CANDIDATES)


def run_03(silent=None):
    return B.resolve_districts(F.bihar_roster(), F.district_observations(silent), F.BR_WINDOW)


def run_04(clone=False):
    return B.join_orders(F.agency_registers(clone), F.ORDERS)


def run_05(hindi=False):
    return B.blind_spots(F.pr_adverts(hindi), F.PR_GEM, F.PR_MUNICIPAL, F.PR_SEALED, F.EPROC2_LISTED)


def run_g1(probes=None, events=None):
    q = B.qualify_eproc2(F.list_only_probes() if probes is None else probes, F.BR_WINDOW)
    idx = B.index_bsptcl(F.BSPTCL_INVITATIONS, F.GEM_BIDS, F.bsptcl_events() if events is None else events,
                         F.UTILITY_CANDIDATES)
    return {"coverage": B.change_coverage(q, idx), "nit46": idx["index"]["BSPTCL|2026-27|NIT|46"],
            "districts": run_03()["counts"], "orders": sorted(run_04()["links"]),
            "blind_spots": run_05()["blind_spots"]}


class TestB20_01(B20Case):
    """B20.01 A visible eProc2 list verifies only the list; other operations need their own dated probes."""

    def test_a_original(self):
        out = run_01()
        self.assertEqual({op: v["status"] for op, v in out["operations"].items()},
                         {"list": "verified", "detail": "verified", "files": "verified", "amendments": "verified",
                          "cancellations": "unverified", "archive": "unverified"})
        self.assertFalse(out["qualified"])
        self.assertEqual(out["outside_window"], ["cancellations:2026_BSPTCL_0035_1"])
        arts = [i["artifact"] for v in out["operations"].values() for i in v["items"]]
        self.assertEqual(len(arts), len(set(arts)))
        only_list = B.qualify_eproc2(F.list_only_probes(), F.BR_WINDOW)
        self.assertEqual((only_list["verified"], only_list["not_verified"]),
                         (["list"], ["detail", "files", "amendments", "cancellations", "archive"]))
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01()
        out = run_01("AMD-02")
        self.assertEqual(out["operations"]["amendments"]["status"], "denied")
        self.assertEqual(out["operations"]["amendments"]["items"][1], {"item": "AMD-02", "outcome": "denied",
                                                                      "artifact": None})
        self.assertEqual(out["operations"]["amendments"]["items"][0], original["operations"]["amendments"]["items"][0])
        for op in ("list", "detail", "files", "cancellations", "archive"):
            self.assertEqual(out["operations"][op], original["operations"][op])
        self.assertEqual(out["verified"], ["list", "detail", "files"])
        reused = F.eproc2_probes()
        reused[2] = dict(reused[2], artifact=reused[1]["artifact"])
        self.assertEqual(B.qualify_eproc2(reused, F.BR_WINDOW)["operations"]["files"]["items"][0]["outcome"],
                         "artifact-reused")

    def test_a_replay(self):
        again = self.assert_replay("b20-01", run_01, D01, between=lambda: run_01("AMD-02"))
        self.assertEqual(again["verified"], ["list", "detail", "files", "amendments"])


class TestB20_02(B20Case):
    """B20.02 BSPTCL events attach by signed NIT or full GeM ID; the controls leave the unseen sample."""

    def test_a_original(self):
        out = run_02()
        self.assertEqual(out["index"]["BSPTCL|2026-27|NIT|46"], {"deadline": "2026-12-21T15:00", "status": "open",
                                                                 "events": ["EV-46-EXT"]})
        self.assertEqual(out["index"]["BSPTCL|2026-27|NIT|35"]["status"], "cancelled")
        self.assertEqual(out["index"]["GEM|GEM/2026/B/7987573"]["events"], ["EV-GEM-CAN"])
        self.assertEqual(out["index"]["GEM|GEM/2026/B/7987574"], {"deadline": None, "status": "open", "events": []})
        self.assertEqual((out["unseen_sample"], out["excluded_controls"]), (["U-02", "U-03", "U-04", "U-06"],
                                                                            ["U-01", "U-05"]))
        self.assertEqual(out["listing_mismatches"], [])
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02()
        out = run_02("NIT 35")
        self.assertEqual(out["index"]["BSPTCL|2026-27|NIT|46"]["events"], ["EV-46-EXT"])
        self.assertEqual(out["index"]["BSPTCL|2026-27|NIT|46"]["deadline"], "2026-12-21T15:00")
        self.assertEqual(out["index"]["BSPTCL|2026-27|NIT|35"], original["index"]["BSPTCL|2026-27|NIT|35"])
        self.assertEqual(out["index"]["BSPTCL|2026-27|NIT|35"]["deadline"], "2026-11-20T15:00")
        self.assertEqual(out["listing_mismatches"], [{"event": "EV-46-EXT", "listing": "35", "signed": "46"}])
        self.assertEqual(out["index"]["GEM|GEM/2026/B/7987574"], original["index"]["GEM|GEM/2026/B/7987574"])
        self.assertEqual(out["unseen_sample"], original["unseen_sample"])

    def test_a_replay(self):
        again = self.assert_replay("b20-02", run_02, D02, between=lambda: run_02("NIT 35"))
        self.assertEqual(again["controls"], ["BSPTCL|2026-27|NIT|35", "BSPTCL|2026-27|NIT|46", "GEM|GEM/2026/B/7987573"])


class TestB20_03(B20Case):
    """B20.03 All 38 districts get separate current and archive outcomes; a silent archive redirect is caught."""

    def test_a_original(self):
        out = run_03()
        self.assertEqual((out["districts"], out["checks"]), (38, 76))
        self.assertEqual(out["counts"], {"current": {"board": 38}, "archive": {"board": 37, "unavailable": 1}})
        for name in ("Muzaffarpur", "Madhubani", "Samastipur"):
            self.assertEqual((out["outcomes"][name]["current"]["outcome"], out["outcomes"][name]["archive"]["outcome"]),
                             ("board", "board"))
        self.assertEqual(out["outcomes"]["Madhubani"]["archive"]["final"],
                         "https://madhubani.br-synth.invalid/notice_category/tenders/archive/")
        self.assertEqual(out["outcomes"]["Sheohar"]["archive"]["outcome"], "unavailable")
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original = run_03()
        out = run_03("Madhubani")
        self.assertEqual(out["outcomes"]["Madhubani"]["archive"]["outcome"], "returns-current")
        self.assertEqual(out["outcomes"]["Madhubani"]["current"], original["outcomes"]["Madhubani"]["current"])
        self.assertEqual(out["counts"]["archive"], {"board": 36, "returns-current": 1, "unavailable": 1})
        for name, row in original["outcomes"].items():
            if name != "Madhubani":
                self.assertEqual(out["outcomes"][name], row)
        err = self.rejected(B.resolve_districts, F.bihar_roster()[:37], F.district_observations(), F.BR_WINDOW)
        self.assertEqual((err.reason, err.detail["count"]), ("roster-not-38", 37))

    def test_a_replay(self):
        again = self.assert_replay("b20-03", run_03, D03, between=lambda: run_03("Madhubani"))
        self.assertEqual(again["checks"], 76)


class TestB20_04(B20Case):
    """B20.04 Orders join invitations on legal buyer, year and reference, so a reused number elsewhere is harmless."""

    def test_a_original(self):
        out = run_04()
        self.assertEqual(len(out["links"]), 6)
        self.assertEqual(out["links"]["ORD-BSBCCL-17"], {"buyer": "BSBCCL", "sector": "building",
                                                         "ref": "NIT-04/2026-27",
                                                         "work": "District hospital block (synthetic)"})
        self.assertEqual(sorted(v["sector"] for v in out["links"].values()),
                         ["building", "health", "power", "road", "rural", "water"])
        self.assertEqual((out["unlinked"], out["same_reference_elsewhere"]), ([], {}))
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        out = run_04(clone=True)
        self.assertEqual(out["links"]["ORD-BSBCCL-17"], original["links"]["ORD-BSBCCL-17"])
        self.assertEqual(out["same_reference_elsewhere"], {"ORD-BSBCCL-17": ["BSRDCL"]})
        self.assertEqual(out["links"]["ORD-BSRDCL-21"], original["links"]["ORD-BSRDCL-21"])
        self.assertEqual(out["links"], original["links"])
        stray = B.join_orders(F.agency_registers(True), [{"id": "ORD-X", "issuer": "BSRDCL",
                                                          "text": "Order under NIT No. NIT-04/2026-27"}])
        self.assertEqual(stray["links"]["ORD-X"]["work"], "Bypass culverts (synthetic)")

    def test_a_replay(self):
        again = self.assert_replay("b20-04", run_04, D04, between=lambda: run_04(clone=True))
        self.assertEqual(again["unlinked"], [])


class TestB20_05(B20Case):
    """B20.05 A PR advert counts once across languages; unmatched GeM, municipal and sealed bids stay visible."""

    def test_a_original(self):
        out = run_05()
        self.assertEqual((out["pr_groups"], out["adverts"], out["sample"]), (3, 4, 6))
        self.assertEqual(out["editions"]["PR 004519 (PHED) 2026-27"], ["en", "hi"])
        self.assertEqual(out["blind_spots"], {"gem": ["BSPTCL|GEM/2026/B/7987573"],
                                              "municipal": ["Patna Municipal Corporation|PMC/ENG/2026/41"],
                                              "pr": ["PHED Bihar|NIT-11/2026-27"],
                                              "sealed": ["BRLPS|BRLPS/PROC/2026/07"]})
        self.assertEqual(out["matched"], ["BSBCCL|NIT-04/2026-27", "RWD Bihar|NIT-02/2026-27"])
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05()
        out = run_05(hindi=True)
        self.assertEqual((out["pr_groups"], out["adverts"], out["sample"]), (3, 5, 6))
        self.assertEqual(out["editions"]["PR 004512 (BSBCCL) 2026-27"], ["en", "hi"])
        self.assertEqual(out["blind_spots"], original["blind_spots"])
        self.assertEqual(out["matched"], original["matched"])
        self.assertEqual(out["editions"]["PR 004530 (RWD) 2026-27"], ["hi"])

    def test_a_replay(self):
        again = self.assert_replay("b20-05", run_05, D05, between=lambda: run_05(hindi=True))
        self.assertEqual(again["pr_groups"], 3)


class TestGroupB20_1(B20Case):
    """B20-1 A BSPTCL extension on the buyer site cannot prove complete eProc2 change coverage."""

    def test_group_check(self):
        out = run_g1()
        self.assertEqual(out["coverage"], {"eproc2_change_coverage": "unproven", "basis": "eproc2-amendment-probes",
                                           "amendment_probe_status": "unverified",
                                           "buyer_site_events": ["EV-35-CAN", "EV-46-EXT", "EV-GEM-CAN"],
                                           "buyer_site_counts_toward_eproc2": False, "complete_claim_allowed": False})
        self.assertEqual(out["nit46"]["deadline"], "2026-12-21T15:00")
        no_extension = run_g1(events=[e for e in F.bsptcl_events() if e["id"] != "EV-46-EXT"])
        self.assertEqual(no_extension["coverage"]["eproc2_change_coverage"], "unproven")
        with_probes = run_g1(probes=F.eproc2_probes())
        self.assertEqual((with_probes["coverage"]["eproc2_change_coverage"],
                          with_probes["coverage"]["complete_claim_allowed"]), ("verified", False))
        self.assertEqual(out["districts"]["current"], {"board": 38})
        replay = run_g1()
        record = review_record("B20-1", out, replay)
        self.assertEqual((record["diff"], record["review"]), ([], "pending-private-review"))
        ledger = self.ledger()
        self.assertEqual(ledger.put("b20-g1", record), "written")
        self.assertEqual(ledger.put("b20-g1", review_record("B20-1", out, run_g1())), "duplicate")
        self.assertEqual(digest(out), DG1)
        changed = review_record("B20-1", out, with_probes)
        self.assertIn("/coverage/eproc2_change_coverage", changed["diff"])
