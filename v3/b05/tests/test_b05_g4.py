"""B05 group 4 (CPWD field offices): A, B and A-prime runs on a synthetic office tree, routes, leads and rounds."""
from v3.b05 import field_offices as O
from v3.b05 import fixtures as F
from v3.b05.common import digest
from v3.b05.tests.base import B05Case

D16 = "668d0c8f0dd64192cfc5c5b5cbfa1ceb009db6d059e29a6a1a875b6382d3e4ae"
D17 = "b21f9e7839f6a27a213d4759c5bb206e34d1c6118decf85da731de82defdce15"
D18 = "b1c8ca744ab2f37ef066c90f70250c26b5a569eecc1b1a4f04fea8c64136bb20"
D19 = "48dae5302f5abe7824ac874180d4bb8e7920009aec2bbe68116915e46ec3dbe5"
D20 = "88de7b690e4999c40c8f7935d3871eb11869d007f8f97c55ab2632f0d2f770ed"
DG4 = "35c7c20859d813d11baa8cbb574dd4d41ccedc49fd4bdf8a4b3b878053780d70"
SJHD = "65/EE/SJHD/2026-27"
KEY = SJHD + "#Package 2"
SIBLING = "65/EE/BCD-II/2026-27#Package 1"


def run_16(move=False):
    tree = F.cpwd_tree(move)
    return [O.scope_reference(tree, ref, day) for ref, day in F.TREE_REFS]


def run_17(**kw):
    return O.verify_routes(F.route_observations(**kw))


def run_18(package="Package 2", nits=None):
    return O.resolve_lead(F.cpwd_tree(), F.lead(package), F.official_nits() if nits is None else nits)


def run_19(goods=False):
    return O.group_copies(F.site_records(goods))


def run_20(reissue=None):
    return O.apply_recall(F.round_history(), F.RECALL, reissue)


def run_g4(observations=None, records=None, nits=None):
    return O.works_coverage(F.cpwd_tree(), observations or F.route_observations(), [F.lead(), F.SIBLING_LEAD],
                            F.official_nits() if nits is None else nits,
                            F.site_records(goods=True) if records is None else records)


class TestB05_16(B05Case):
    """B05.16 Two divisions reusing serial 65 keep distinct references in the right year and circle."""

    def test_a_original(self):
        out = run_16()
        self.assertEqual([(r["office"], r["serial"], r["fy"], r["circle"]) for r in out],
                         [("DIV-SJHD", 65, "2026-27", "DCC-3"), ("DIV-BCD2", 65, "2026-27", "BCC-1"),
                          ("DIV-SJHD", 71, "2026-27", "DCC-3")])
        self.assertNotEqual(out[0]["key"], out[1]["key"])
        self.assertEqual(out[2]["alias"], "S.J.H.D.")
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        original = run_16()
        out = run_16(move=True)
        self.assertEqual(out[0], original[0])
        self.assertEqual((out[2]["circle"], out[2]["zone"]), ("DCC-7", "Z-ND"))
        self.assertEqual([r["key"] for r in out], [r["key"] for r in original])
        self.assertEqual(len({r["key"] for r in out}), 3)
        self.assertEqual(out[1], original[1])
        err = self.rejected(O.scope_reference, F.cpwd_tree(), "65/EE/SJHD/2025-26", "2026-07-14")
        self.assertEqual((err.reason, err.detail["fy"]), ("year-mismatch", "2026-27"))
        self.assertEqual(self.rejected(O.scope_reference, F.cpwd_tree(), "65/EE/XYZ/2026-27", "2026-07-14").reason,
                         "unknown-office-alias")

    def test_a_replay(self):
        self.assert_replay("b05-16", run_16, D16)


class TestB05_17(B05Case):
    """B05.17 A working homepage alone verifies none of the listing, NIT or corrigendum routes."""

    def test_a_original(self):
        out = run_17()
        self.assertEqual(out["verified"], ["corrigendum", "nit", "register"])
        self.assertEqual(out["routes"]["nit"]["checked_at"], "2026-12-10T09:07Z")
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        original = run_17()
        out = run_17(corrigendum_shell=True)
        self.assertEqual((out["routes"]["corrigendum"]["verified"], out["routes"]["corrigendum"]["reason"]),
                         (False, "empty-shell"))
        self.assertEqual(out["routes"]["nit"], original["routes"]["nit"])
        self.assertEqual(out["routes"]["register"], original["routes"]["register"])
        home = run_17(home_only=True)
        self.assertEqual((home["home_reachable"], home["verified"]), (True, []))
        self.assertEqual({v["reason"] for v in home["routes"].values()}, {"not-observed"})
        borrowed = F.route_observations()
        borrowed[1]["url"] = F.CPWD + "/"
        self.assertEqual(O.verify_routes(borrowed)["routes"]["register"]["reason"], "borrowed-evidence")
        same_time = F.route_observations()
        same_time[3]["checked_at"] = same_time[2]["checked_at"]
        self.assertEqual(self.rejected(O.verify_routes, same_time).reason, "shared-check-time")

    def test_a_replay(self):
        self.assert_replay("b05-17", run_17, D17)


class TestB05_18(B05Case):
    """B05.18 65/EE/SJHD/2026-27 stays unverified unless the official NIT matches division, date and package."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual((out["status"], out["office"], out["circle"], out["lot"]),
                         ("verified", "DIV-SJHD", "DCC-3", "Package 2"))
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        sibling = O.resolve_lead(F.cpwd_tree(), F.SIBLING_LEAD, F.official_nits())
        out = run_18(package="Package 3")
        self.assertEqual((out["status"], out["mismatch"]), ("unverified", ["package"]))
        self.assertEqual(O.resolve_lead(F.cpwd_tree(), F.SIBLING_LEAD, F.official_nits()), sibling)
        self.assertEqual(sibling["status"], "verified")
        self.assertEqual(run_18(nits=[])["mismatch"], ["no-official-nit"])
        moved = dict(F.lead(), date="2026-07-15")
        self.assertEqual(O.resolve_lead(F.cpwd_tree(), moved, F.official_nits())["mismatch"], ["date"])

    def test_a_replay(self):
        self.assert_replay("b05-18", run_18, D18)


class TestB05_19(B05Case):
    """B05.19 A GeM goods order at the same site cannot establish coverage of a CPWD works package."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual(out["coverage"][KEY], {"office": "DIV-SJHD", "sources": ["cppp", "cpwd"], "status": "verified"})
        self.assertEqual((len(out["coverage"]), out["non_qualifying"]), (2, []))
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        out = run_19(goods=True)
        self.assertEqual(out["coverage"], original["coverage"])
        self.assertEqual(out["non_qualifying"], [{"source": "gem", "office": "DIV-SJHD", "reference": "GEM/2026/B/7987573",
                                                  "reasons": ["goods-scope", "no-package"], "same_site_as": KEY}])
        gem_only = O.group_copies([r for r in F.site_records(goods=True) if r["source"] == "gem"])
        self.assertEqual(gem_only["coverage"], {})

    def test_a_replay(self):
        self.assert_replay("b05-19", run_19, D19)


class TestB05_20(B05Case):
    """B05.20 A recalled work keeps its original notice and links a fresh call as a separate round."""

    def test_a_original(self):
        out = run_20()
        self.assertEqual(len(out["rounds"]), 1)
        first = out["rounds"][0]
        self.assertEqual((first["status"], first["notice_sha256"], first["events"][0]["order"]),
                         ("recalled", "a" * 64, "SYN-RECALL-65"))
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        original = run_20()
        out = run_20(F.reissue())
        self.assertEqual(len(out["rounds"]), 2)
        self.assertEqual(out["rounds"][0], original["rounds"][0])
        fresh = out["rounds"][1]
        self.assertEqual((fresh["nit"], fresh["call_date"], fresh["follows"]), (SJHD, "2026-08-20", original["rounds"][0]["key"]))
        self.assertNotEqual(fresh["key"], out["rounds"][0]["key"])
        self.assertEqual(run_20(F.reissue(cited=False))["unlinked"][0]["reason"], "no-cited-earlier")
        self.assertEqual(self.rejected(run_20, F.reissue(call_date="2026-08-01")).reason, "reissue-before-recall")
        self.assertEqual(self.rejected(O.apply_recall, F.sibling_history(), F.RECALL).reason, "recall-unknown-nit")
        self.assertEqual(F.sibling_history()["rounds"][0]["events"], [])

    def test_a_replay(self):
        self.assert_replay("b05-20", run_20, D20)


class TestGroupB05_4(B05Case):
    """B05-4 A third-party reference or GeM goods purchase alone cannot verify CPWD works coverage."""

    def test_group(self):
        out = run_g4()
        nit = F.CPWD + "/nit/65-EE-SJHD-2026-27.pdf"
        self.assertEqual(out["packages"][KEY], {"lead": "verified", "mismatch": [], "basis": [nit],
                                                "copies": ["cppp", "cpwd"], "covered": True, "ignored": ["gem"]})
        gem_only = [r for r in F.site_records(goods=True) if r["source"] == "gem"]
        alone = run_g4(observations=F.route_observations(home_only=True), records=gem_only)
        self.assertEqual(alone["packages"][KEY], {"lead": "unverified", "mismatch": ["no-official-nit"], "basis": [],
                                                  "copies": [], "covered": False, "ignored": ["gem"]})
        no_nit = run_g4(records=gem_only, nits=[])
        self.assertEqual((no_nit["packages"][KEY]["covered"], no_nit["packages"][KEY]["ignored"]), (False, ["gem"]))
        self.assertEqual(alone["packages"][SIBLING]["covered"], False)
        self.assert_replay("b05-g4", run_g4, DG4)
