"""B24 group 3 (West Bengal): A, B and A-prime runs on synthetic migration, citations, buyers, joins and language copies."""
from v3.b24 import bengal as W
from v3.b24 import fixtures as F
from v3.b24.common import diff, digest
from v3.b24.tests.base import B24Case

D11 = "aded00ce0ccbf79a8ef3524b2afa3cf8786488ff2c7c8a680a482470828592bc"
D12 = "84bc956340990082d5b7d02806911262026373c8bff9f714a691f3df324899ee"
D13 = "be5701c12567ef5ecb10cc50d7d284fbf4b79d63504945ea9e1d0f9cf56effed"
D14 = "3bd7ddbf143b059cba7bafd7e391dc43541fa38295e264755fae185a1da083d6"
D15 = "ee5020e4e46b8a5bff02cf31a9194fac98c39d0b9b8d42ccb1e9043fe54ee0c7"
DG3 = "413b0229e1902f3761fe2ca6d8006c4b9f573cb7e0bd73aca318ad32c28bb756"
LEGACY, EPROC = "wb-legacy.invalid", "wb-eproc.invalid"


def run_11(extra=False):
    return W.check_hosts(F.wb_host_notices(extra), W.host_assignments(F.WB_ORDER), F.wb_current_hosts(extra))


def run_12(renumber=False):
    return W.cite_invitation(F.wb_captures(renumber))


def run_13(prefixed=False, unsigned=False):
    return [W.irrigation_buyer(doc, F.WB_OFFICES) for doc in F.wb_irrigation(prefixed, unsigned)]


def run_14(same_title=False):
    return W.join_copies(F.wb_signed(same_title), F.wb_copies(same_title))


def run_15(late=False):
    return W.merge_language_copies(F.wb_language_files(late))


def run_g3(same_title=True):
    return W.group_check(F.WB_ORDER, F.wb_host_notices(), F.wb_current_hosts(), F.wb_group_captures(),
                         F.wb_signed(same_title), F.wb_copies(same_title), F.WB_OFFICES, F.wb_irrigation())


class TestB24_11(B24Case):
    """B24.11 A dated migration order moves only the named authorities, each at its own cutover."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual({n["id"]: (n["expected"], n["status"]) for n in out["notices"]},
                         {"WB-N1": (LEGACY, "consistent"), "WB-N2": (EPROC, "consistent"),
                          "WB-N3": (LEGACY, "consistent"), "WB-N4": (EPROC, "consistent"),
                          "WB-N5": (EPROC, "host-mismatch"), "WB-N6": (EPROC, "consistent")})
        self.assertEqual(out["by_authority"]["SYN-WB-PWD"], {"consistent": 2, "host-mismatch": 1})
        self.assertEqual(sorted(W.host_assignments(F.WB_ORDER)["moves"]), ["SYN-WB-DEVAUTH", "SYN-WB-PWD"])
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        out = run_11(extra=True)
        added = {n["id"]: (n["expected"], n["basis"], n["status"]) for n in out["notices"] if n["id"] in ("WB-N7", "WB-N8")}
        self.assertEqual(added, {"WB-N7": (LEGACY, "outside-order", "consistent"),
                                 "WB-N8": (LEGACY, "outside-order", "host-mismatch")})
        self.assertEqual([n for n in out["notices"] if n["id"] not in ("WB-N7", "WB-N8")], original["notices"])
        self.assertEqual(sorted(W.host_assignments(F.WB_ORDER)["moves"]), ["SYN-WB-DEVAUTH", "SYN-WB-PWD"])
        self.assertEqual({k: v for k, v in out["by_authority"].items() if k != "SYN-WB-FISHERIES"},
                         original["by_authority"])
        err = self.rejected(W.check_hosts, F.wb_host_notices(True), W.host_assignments(F.WB_ORDER),
                            F.wb_current_hosts())
        self.assertEqual((err.reason, err.detail),
                         ("authority-host-unknown", {"authority": "SYN-WB-FISHERIES", "notice": "WB-N7"}))

    def test_a_replay(self):
        again = self.assert_replay("b24-11", run_11, D11, between=lambda: run_11(extra=True))
        self.assertEqual(len(again["notices"]), 6)


class TestB24_12(B24Case):
    """B24.12 The departmental invitation keeps its printed reference when the second host renumbers it."""

    def test_a_original(self):
        out = run_12()
        self.assertEqual(out["citation"], F.PWD14)
        self.assertEqual(out["host_records"], [{"host": EPROC, "record_id": "2026_WBPWD_884410_1"},
                                               {"host": LEGACY, "record_id": "WBL-2026-004410"}])
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        original = run_12()
        out = run_12(renumber=True)
        self.assertEqual((out["citation"], out["key"]), (original["citation"], original["key"]))
        self.assertEqual(out["host_records"][0], {"host": EPROC, "record_id": "2026_WBPWD_884977_1"})
        self.assertEqual(out["host_records"][1], original["host_records"][1])
        sibling = W.cite_invitation(F.wb_captures_other())
        self.assertEqual(sibling["citation"], "SYN-PWD/WB/NIT-15/2026-27")
        self.assertNotEqual(sibling["key"], out["key"])
        mixed = F.wb_captures(True)
        mixed[1]["printed_ref"] = "SYN-PWD/WB/NIT-41/2026-27"
        err = self.rejected(W.cite_invitation, mixed)
        self.assertEqual((err.reason, err.detail),
                         ("printed-reference-conflict", {"refs": ["SYN-PWD/WB/NIT-14/2026-27",
                                                                  "SYN-PWD/WB/NIT-41/2026-27"]}))

    def test_a_replay(self):
        again = self.assert_replay("b24-12", run_12, D12, between=lambda: run_12(renumber=True))
        self.assertEqual(again["citation"], F.PWD14)


class TestB24_13(B24Case):
    """B24.13 An irrigation scheme procured by a local body keeps the local signatory as buyer."""

    def test_a_original(self):
        local, division = run_13()
        self.assertEqual((local["buyer"], local["buyer_kind"], local["sponsor"]),
                         ("SYN-WB-GP-KHARIBARI", "gram-panchayat", "SYN-WB-IWD"))
        self.assertEqual(division["buyer"], "SYN-WB-IWD-DIV-MALDA")
        self.assertEqual(digest([local, division]), D13)

    def test_b_changed(self):
        original = run_13()
        local, division = run_13(prefixed=True)
        self.assertTrue(local["title"].startswith("SYN Minor Irrigation Programme: "))
        self.assertEqual((local["buyer"], local["buyer_kind"]), ("SYN-WB-GP-KHARIBARI", "gram-panchayat"))
        self.assertEqual(local["sponsor"], original[0]["sponsor"])
        self.assertEqual(division, original[1])
        err = self.rejected(run_13, True, True)
        self.assertEqual((err.reason, err.detail), ("signatory-missing", {"ref": "SYN-GP-KHB/NIT-03/2026-27"}))

    def test_a_replay(self):
        again = self.assert_replay("b24-13", run_13, D13, between=lambda: run_13(prefixed=True))
        self.assertEqual(again[0]["buyer"], "SYN-WB-GP-KHARIBARI")


class TestB24_14(B24Case):
    """B24.14 Same-titled development authority and city corporation notices stay apart by issuing organisation."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual([(n["notice"], n["org_id"], [c["copy"] for c in n["copies"]]) for n in out["notices"]],
                         [("WB-S-CC", "SYN-WB-CITYCORP", ["WB-C2"]), ("WB-S-DA", "SYN-WB-DEVAUTH", ["WB-C1"])])
        self.assertEqual(out["unjoined"], ["WB-C3"])
        self.assertEqual(out["buyers"], ["SYN-WB-CITYCORP", "SYN-WB-DEVAUTH"])
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14()
        out = run_14(same_title=True)
        self.assertEqual({n["title"] for n in out["notices"]}, {"Construction of market complex"})
        self.assertEqual([(n["notice"], n["org_id"], [c["copy"] for c in n["copies"]]) for n in out["notices"]],
                         [(n["notice"], n["org_id"], [c["copy"] for c in n["copies"]]) for n in original["notices"]])
        self.assertEqual(out["buyers"], original["buyers"])
        self.assertEqual(out["unjoined"], ["WB-C3"])
        self.assertTrue(all(c["title_matches"] for n in out["notices"] for c in n["copies"]))

    def test_a_replay(self):
        again = self.assert_replay("b24-14", run_14, D14, between=lambda: run_14(same_title=True))
        self.assertEqual(len(again["notices"]), 2)


class TestB24_15(B24Case):
    """B24.15 Bengali and English copies of the same revision make one change dated by the printed issue date."""

    def test_a_original(self):
        out = run_15()
        self.assertEqual([(c["amendment"], c["dated"], c["languages"]) for c in out],
                         [(1, "2026-11-18", ["bn", "en"]), (2, "2026-11-26", ["bn"])])
        self.assertEqual([f["printed"] for f in out[0]["files"]], ["১৮/১১/২০২৬", "18/11/2026"])
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        original = run_15()
        out = run_15(late=True)
        self.assertEqual(len(out), 2)
        self.assertEqual((out[0]["dated"], out[0]["languages"]), ("2026-11-18", ["bn", "en"]))
        self.assertEqual(out[0]["files"][1]["uploaded_at"], "2026-11-19T09:00:00Z")
        self.assertEqual(out[0]["files"][0], original[0]["files"][0])
        self.assertEqual(out[1], original[1])

    def test_a_replay(self):
        again = self.assert_replay("b24-15", run_15, D15, between=lambda: run_15(late=True))
        self.assertEqual(len(again), 2)


class TestGroupB24_3(B24Case):
    """B24-3 A development authority and a municipal buyer publishing similar titles stay two buyers."""

    def test_group_check(self):
        out = run_g3()
        distinct = run_g3(same_title=False)
        self.assertEqual(out["titles"], ["Construction of market complex"])
        self.assertEqual(out["notices"], [("WB-S-CC", "SYN-WB-CITYCORP", 1), ("WB-S-DA", "SYN-WB-DEVAUTH", 1)])
        self.assertEqual(out["citations"]["WB-S-CC"][0], out["citations"]["WB-S-DA"][0])
        self.assertNotEqual(out["citations"]["WB-S-CC"][1], out["citations"]["WB-S-DA"][1])
        self.assertEqual(out["buyers"], ["SYN-WB-CITYCORP", "SYN-WB-DEVAUTH", "SYN-WB-GP-KHARIBARI",
                                         "SYN-WB-IWD-DIV-MALDA"])
        self.assertEqual(out["host_status"]["WB-N5"], "host-mismatch")
        self.assertEqual(sorted(diff(distinct, out)), ["titles"])
        again = self.assert_replay("b24-g3", run_g3, DG3, between=lambda: run_g3(same_title=False))
        self.assertEqual(len(again["notices"]), 2)
