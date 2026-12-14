"""B12 group 4 (package and language checks): A, B and A-prime runs on synthetic revisions, packages and rounds."""
from v3.b12 import fixtures as F
from v3.b12 import packages as K
from v3.b12.common import digest
from v3.b12.tests.base import B12Case

D16 = "36f236d6da26515196b37994376a6eb84320928fe9642255f82f2dd046c40b4c"
D17 = "49964c5be22e86520f3a04eda51825248f2eb3d1163e3002d5dffc9ef2b42989"
D18 = "e1f23db474fa3767e1234e117f05a026add596fb64a7062adfadf7c87b76fe14"
D19 = "399cab4829098e895b60ed684f5ac8dd0843f402ff82a59a13136c4ff3a08e97"
D20 = "5c09f46271bfac3801ff113ff1d41e404e8a05af2e02ece18226cce3fef9f02f"
DG4 = "ad8516ac95ac6df32f6ab456f1a585cad30c7d09051c7ef8437b53befe9696ae"


def run_16(portal="AP eProcurement", quoted="2025-09-05T15:00"):
    return K.match_revision(F.tender_register(), F.ORIGINAL_993206, F.revision_993206(portal, quoted))


def run_17(double=False, lines=None):
    return K.apply_quantities(F.supply_package(), F.quantity_lines(double) if lines is None else lines)


def run_18(same_text=False, rows=None):
    return K.map_packages(F.crda_listing(same_text), rows or F.PHASE_ROWS)


def run_19(shared_place=False):
    return K.pair_variants(F.variant_copies(shared_place), F.WORK_SCHEDULES)


def run_20(reissue=False, docs=None):
    return K.register_rounds(docs or F.round_documents(reissue))


def run_g4(changed=False, reissue=False):
    register = run_16() if changed else F.tender_register()
    copies = F.variant_copies()
    return K.package_identities(register, run_17(double=changed), run_18(same_text=changed),
                                K.pair_variants(copies[::-1] if changed else copies, F.WORK_SCHEDULES),
                                run_20(reissue=reissue))


class TestB12_16(B12Case):
    """B12.16 The 993206 revision applies only when its named portal and quoted prior close match the signed original."""

    def test_a_original(self):
        out = run_16()
        self.assertEqual((out[F.T3]["close"], out[F.T3]["state"]), ("2025-09-19T15:00", "revised"))
        self.assertEqual(out[F.T3]["history"], [{"revision": "REV-993206-1", "from": "2025-09-05T15:00",
                                                 "to": "2025-09-19T15:00"}])
        misquoted = run_16(quoted="2025-09-04T15:00")[F.T3]
        self.assertEqual((misquoted["state"], misquoted["holds"][0]["reasons"]), ("unresolved", ["prior-close-differs"]))
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        out = run_16(portal="SYN Other Portal")
        row = out[F.T3]
        self.assertEqual((row["close"], row["state"], row["history"]), ("2025-09-05T15:00", "unresolved", []))
        self.assertEqual(row["holds"], [{"revision": "REV-993206-1", "reasons": ["portal-differs"],
                                         "proposed": "2025-09-19T15:00"}])
        self.assertEqual(out[F.T1], F.tender_register()[F.T1])
        other = dict(F.revision_993206(), station="SYN-TPS-A")
        self.assertEqual(self.rejected(K.match_revision, F.tender_register(), F.ORIGINAL_993206, other).reason,
                         "revision-not-matched")

    def test_a_replay(self):
        again = self.assert_replay("b12-16", run_16, D16)
        twice = K.match_revision(again, F.ORIGINAL_993206, F.revision_993206())
        self.assertEqual(twice, again)


class TestB12_17(B12Case):
    """B12.17 A revised quantity versions only its item and lot; shared terms and other items stay visible."""

    def test_a_original(self):
        out = run_17()
        self.assertEqual((out["changed_lots"], out["visible_items"]), ([], ["L1/I-01", "L1/I-02", "L2/I-03"]))
        self.assertEqual(out["package"]["lots"]["L1"]["items"]["I-02"]["qty"], 250)
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        original = run_17()
        out = run_17(double=True)
        item = out["package"]["lots"]["L1"]["items"]["I-02"]
        self.assertEqual((item["qty"], item["versions"]), (500, [{"revision": "ORIG", "qty": 250},
                                                                 {"revision": "REV-Q1", "qty": 500}]))
        self.assertEqual((out["changed_lots"], out["visible_items"]), (["L1"], original["visible_items"]))
        self.assertEqual(out["package"]["terms"], original["package"]["terms"])
        self.assertEqual(out["package"]["lots"]["L2"], original["package"]["lots"]["L2"])
        self.assertEqual(out["package"]["lots"]["L1"]["items"]["I-01"], original["package"]["lots"]["L1"]["items"]["I-01"])
        stray = [dict(F.quantity_lines(True)[0], lot="L2")]
        self.assertEqual(self.rejected(run_17, lines=stray).reason, "item-not-in-package")

    def test_a_replay(self):
        again = self.assert_replay("b12-17", run_17, D17)
        self.assertEqual(again["changed_lots"], [])


class TestB12_18(B12Case):
    """B12.18 792527 and 792545 keep their own phase, package row and source pointer despite one description."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual({k: (v["phase"], v["package"], v["source"]) for k, v in out["packages"].items()},
                         {"792527": ("1A", "SYN-CRDA-PKG-1A-03", "AP04-SYN page 2 row 3"),
                          "792545": ("1B", "SYN-CRDA-PKG-1B-01", "AP04-SYN page 2 row 7")})
        self.assertEqual(out["shared_descriptions"], {})
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18()
        out = run_18(same_text=True)
        self.assertEqual(len(out["packages"]), 2)
        self.assertEqual(out["shared_descriptions"],
                         {"trunk infrastructure roads in capital city (synthetic)": ["792527", "792545"]})
        for pid in ("792527", "792545"):
            self.assertEqual(out["packages"][pid]["identity"], original["packages"][pid]["identity"])
            self.assertEqual(out["packages"][pid]["phase"], original["packages"][pid]["phase"])
        self.assertNotEqual(out["packages"]["792527"]["identity"], out["packages"]["792545"]["identity"])
        self.assertEqual(self.rejected(run_18, rows=F.PHASE_ROWS[:1]).reason, "phase-unsourced")

    def test_a_replay(self):
        again = self.assert_replay("b12-18", run_18, D18)
        self.assertEqual(sorted(again["packages"]), ["792527", "792545"])


class TestB12_19(B12Case):
    """B12.19 Telugu and English copies pair by office and reference; a shared village name assigns no worksite."""

    def test_a_original(self):
        out = run_19()
        work = out["works"][F.PR_GNT + "|SYN/PRGNT/2026/14"]
        self.assertEqual((work["copies"], work["langs"], work["site"], work["site_basis"]),
                         (["EN-14", "TE-14"], ["en", "te"], "SITE-SYN-0141", "works-schedule:WS-SYN-14"))
        self.assertEqual(out["works"][F.RWS_TNL + "|SYN/RWSTNL/2026/08"]["site"], None)
        self.assertEqual((len(out["works"]), out["place_only_hints"]), (2, []))
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        out = run_19(shared_place=True)
        water = out["works"][F.RWS_TNL + "|SYN/RWSTNL/2026/08"]
        self.assertEqual((water["copies"], water["site"], water["site_basis"]), (["EN-08"], None, "unverified"))
        self.assertEqual(len(out["works"]), 2)
        self.assertEqual(out["place_only_hints"], [{"work": F.RWS_TNL + "|SYN/RWSTNL/2026/08",
                                                    "shares_place_with": F.PR_GNT + "|SYN/PRGNT/2026/14",
                                                    "action": "none"}])
        self.assertEqual(out["works"][F.PR_GNT + "|SYN/PRGNT/2026/14"], original["works"][F.PR_GNT + "|SYN/PRGNT/2026/14"])

    def test_a_replay(self):
        again = self.assert_replay("b12-19", run_19, D19)
        self.assertEqual(again["place_only_hints"], [])


class TestB12_20(B12Case):
    """B12.20 A reissued call is a new round; the awarded predecessor and other projects keep their state."""

    def test_a_original(self):
        out = run_20()
        water = out["projects"]["PRJ-SYN-WATER-7"]
        self.assertEqual([(r["call"], r["round"], r["state"]) for r in water], [("CALL-SYN-2025-031", 1, "awarded")])
        self.assertEqual(out["projects"]["PRJ-SYN-ROAD-2"][0]["state"], "withdrawn")
        self.assertEqual(out["open"], [])
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        original = run_20()
        out = run_20(reissue=True)
        water = out["projects"]["PRJ-SYN-WATER-7"]
        self.assertEqual([(r["call"], r["round"], r["state"]) for r in water],
                         [("CALL-SYN-2025-031", 1, "awarded"), ("CALL-SYN-2026-007", 2, "open")])
        self.assertEqual(water[0], original["projects"]["PRJ-SYN-WATER-7"][0])
        self.assertEqual(water[0]["title"], water[1]["title"])
        self.assertEqual(out["projects"]["PRJ-SYN-ROAD-2"], original["projects"]["PRJ-SYN-ROAD-2"])
        late = F.round_documents(True) + [{"id": "D6", "kind": "award", "project": "PRJ-SYN-WATER-7",
                                          "cites": "CALL-SYN-2025-031", "date": "2026-03-01"}]
        self.assertEqual(self.rejected(run_20, docs=late).reason, "round-already-closed")
        reused = F.round_documents(True)
        reused[-1] = dict(reused[-1], call="CALL-SYN-2025-031")
        self.assertEqual(self.rejected(run_20, docs=reused).reason, "call-number-reused")

    def test_a_replay(self):
        again = self.assert_replay("b12-20", run_20, D20)
        self.assertEqual(len(again["projects"]["PRJ-SYN-WATER-7"]), 1)


class TestGroupB12_4(B12Case):
    """B12-4 Package identity keys survive script order, revised dates, quantities and shared descriptions."""

    def test_group_check(self):
        out = run_g4()
        self.assertEqual(len(out), 9)
        self.assertEqual(run_g4(changed=True), out)
        reissued = run_g4(reissue=True)
        self.assertEqual(set(reissued) - set(out), {k for k, v in reissued.items()
                                                    if v == "round:PRJ-SYN-WATER-7#2"})
        self.assertTrue(set(out) <= set(reissued))
        self.assertEqual(len(reissued), 10)
        self.assert_replay("b12-g4", run_g4, DG4)
