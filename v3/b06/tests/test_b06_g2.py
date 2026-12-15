"""B06 group 2 (buyer mapping): A, B and A-prime runs on a synthetic buyer directory and GeM bids."""
from v3.b06 import buyer_map as M
from v3.b06 import fixtures as F
from v3.b06.common import Rejected, digest
from v3.b06.tests.base import B06Case

D06 = "792db1052f63d09c26b4e64944d6bd365d5a7741a03f36a485a8c72bfd0b4552"
D07 = "4d464818ec74ead248eee81803c47c268eb44a53a0f34ab3da6c3dcabb5a7eeb"
D08 = "445b90fafe5d177c96894e85d08a3e4279a7aadc721eb5584b1b60646db31867"
D09 = "27adf35be18d08e0a9f3ec3bf2a4708fde08380dc7aab81b81ea28307c76c29f"
D10 = "57826a66563cec3540547ccd098de4b31de9174808e04a2e820b19773a1af422"
DG2 = "3827054b06ad8fb668ca5ba74eda25b6be1dfb778674a002cd42e4c429c9fbec"
ORG = "Health Department, Government of Bihar"


def run_06(change=None):
    bid = F.state_bid() if change is None else change(F.state_bid())
    return {"state": M.affiliation(bid, F.DIRECTORY), "central": M.affiliation(F.central_bid(), F.DIRECTORY)}


def run_07(bid=None):
    return M.buyer_of(bid or F.state_bid())


def run_08(bid=None):
    return M.consignee_sites(bid or F.state_bid())


def run_09(bid=None):
    return M.allocations(bid or F.state_bid())


def run_10(notices=None):
    return [M.resolve_alias(n, F.DIRECTORY) for n in (notices or F.ALIAS_NOTICES)]


class TestB06_06(B06Case):
    """B06.06 Central marketplace hosting does not turn a state buyer into a central one."""

    def test_a_original(self):
        out = run_06()
        self.assertEqual((out["state"]["buyer"], out["state"]["level"], out["state"]["jurisdiction"]),
                         ("SYN-BR-HEALTH", "state", "Bihar"))
        self.assertEqual(out["state"]["marketplace"], {"operator": "GeM", "level": "central"})
        self.assertEqual((out["central"]["level"], out["central"]["jurisdiction"]), ("central", "India"))
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        original, moved = run_06(), run_06(F.central_delivery)
        st = moved["state"]
        self.assertEqual((st["status"], st["buyer"], st["level"], st["jurisdiction"]),
                         ("resolved", "SYN-BR-HEALTH", "state", "Bihar"))
        self.assertEqual(st["deliveries"]["D-1"], {"state": "Delhi", "level": "central"})
        self.assertEqual(st["deliveries"]["D-2"], original["state"]["deliveries"]["D-2"])
        self.assertEqual(moved["central"], original["central"])
        bare = F.central_delivery(F.state_bid())
        bare.pop("buyer_org_id")
        gap = M.affiliation(bare, F.DIRECTORY)
        self.assertEqual((gap["status"], gap["level"], gap["jurisdiction"]), ("unresolved", None, None))

    def test_a_replay(self):
        self.assert_replay("b06-06", run_06, D06)


class TestB06_07(B06Case):
    """B06.07 The named purchasing organisation stays the buyer when another department receives delivery."""

    def test_a_original(self):
        out = run_07()
        self.assertEqual(out["buyer"], ORG)
        self.assertEqual([r["name"] for r in out["recipients"]], ["District Hospital Store", "Regional Drug Warehouse"])
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        original, changed = run_07(), run_07(F.new_recipient(F.state_bid()))
        self.assertEqual((changed["buyer"], changed["evidence"]), (original["buyer"], original["evidence"]))
        self.assertEqual(changed["recipients"][0], {"clause": "D-1", "role": "consignee",
                                                    "name": "Medical College Store, Department of Medical Education"})
        self.assertEqual(changed["recipients"][1], original["recipients"][1])
        bad = F.state_bid()
        bad["signature"]["issuer"] = "Medical College Store, Department of Medical Education"
        with self.assertRaises(Rejected) as caught:
            M.buyer_of(bad)
        self.assertEqual(caught.exception.reason, "buyer-signature-mismatch")

    def test_a_replay(self):
        self.assert_replay("b06-07", run_07, D07)


class TestB06_08(B06Case):
    """B06.08 Moving a delivery site to another state leaves the buyer office where it was."""

    def test_a_original(self):
        out = run_08()
        self.assertEqual(out["office"], {"name": "Directorate of Health Services", "pin": "800001", "state": "Bihar"})
        self.assertEqual([(c["clause"], c["line"], c["state"]) for c in out["consignees"]],
                         [("D-1", "I-1", "Bihar"), ("D-2", "I-2", "Bihar")])
        self.assertEqual(out["outside_office_state"], [])
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original, moved = run_08(), run_08(F.across_border(F.state_bid()))
        self.assertEqual(moved["office"], original["office"])
        self.assertEqual((moved["consignees"][1]["state"], moved["consignees"][1]["pin"], moved["consignees"][1]["line"]),
                         ("West Bengal", "734001", "I-2"))
        self.assertEqual(moved["consignees"][0], original["consignees"][0])
        self.assertEqual(moved["outside_office_state"], ["D-2"])
        orphan = F.state_bid()
        orphan["deliveries"][1]["line"] = "I-9"
        with self.assertRaises(Rejected) as caught:
            M.consignee_sites(orphan)
        self.assertEqual(caught.exception.detail["clause"], "D-2")

    def test_a_replay(self):
        self.assert_replay("b06-08", run_08, D08)


class TestB06_09(B06Case):
    """B06.09 Two delivery addresses stay with one bid and their own item quantities; shortfalls are flagged."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual(out["quantities"], {F.STATE_BID + "|I-1|SYN-CON-PAT": 100, F.STATE_BID + "|I-2|SYN-CON-PUR": 30})
        self.assertEqual(out["discrepancies"], [])
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        original, split = run_09(), run_09(F.split_delivery(F.state_bid()))
        self.assertEqual(split["quantities"][F.STATE_BID + "|I-1|SYN-CON-PAT"], 40)
        self.assertEqual(split["quantities"][F.STATE_BID + "|I-1|SYN-CON-GAY"], 55)
        self.assertEqual(split["destinations"], ["SYN-CON-GAY", "SYN-CON-PAT", "SYN-CON-PUR"])
        self.assertEqual(split["discrepancies"], [{"line": "I-1", "ordered": 100, "allocated": 95, "difference": -5}])
        self.assertEqual(split["quantities"][F.STATE_BID + "|I-2|SYN-CON-PUR"],
                         original["quantities"][F.STATE_BID + "|I-2|SYN-CON-PUR"])
        self.assertEqual({k.split("|")[0] for k in split["quantities"]}, {F.STATE_BID})

    def test_a_replay(self):
        self.assert_replay("b06-09", run_09, D09)


class TestB06_10(B06Case):
    """B06.10 A shared abbreviation with two directory candidates needs evidence before assignment."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual([(r["notice"], r["buyer"], r["by"]) for r in out],
                         [("N-PHED", "SYN-BR-PHED", "dated-parent"), ("N-SBPHC", "SYN-BR-POWER", "unique-alias"),
                          ("N-OFFICE", "SYN-JH-PHED", "office-code")])
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        original = run_10()
        notices = F.copy(F.ALIAS_NOTICES)
        notices[0].pop("parent")
        out = run_10(notices)
        self.assertEqual(out[0], {"notice": "N-PHED", "status": "needs-evidence",
                                  "candidates": ["SYN-BR-PHED", "SYN-JH-PHED"]})
        self.assertEqual(out[1:], original[1:])
        early = dict(F.ALIAS_NOTICES[0], on="1999-06-01")
        self.assertEqual(M.resolve_alias(early, F.DIRECTORY)["status"], "needs-evidence")

    def test_a_replay(self):
        self.assert_replay("b06-10", run_10, D10)


def run_g2():
    bid = F.central_delivery(F.new_recipient(F.across_border(F.state_bid())))
    aff = M.affiliation(bid, F.DIRECTORY)
    return {"affiliation": {k: aff[k] for k in ("buyer", "level", "jurisdiction", "marketplace")},
            "buyer": M.buyer_of(bid)["buyer"], "office_state": M.consignee_sites(bid)["office"]["state"],
            "outside": M.consignee_sites(bid)["outside_office_state"],
            "alias": M.resolve_alias(F.ALIAS_NOTICES[0], F.DIRECTORY)}


class TestGroupB06_2(B06Case):
    """B06-2 Hosting on the central marketplace never re-labels a state buyer as central."""

    def test_group_check(self):
        out = run_g2()
        self.assertEqual(out["affiliation"], {"buyer": "SYN-BR-HEALTH", "level": "state", "jurisdiction": "Bihar",
                                              "marketplace": {"operator": "GeM", "level": "central"}})
        self.assertEqual((out["buyer"], out["office_state"], out["outside"]), (ORG, "Bihar", ["D-1", "D-2"]))
        self.assertEqual((out["alias"]["buyer"], out["alias"]["by"]), ("SYN-BR-PHED", "dated-parent"))
        self.assert_replay("b06-g2", run_g2, DG2)
