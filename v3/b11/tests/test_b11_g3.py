"""B11 group 3 (district and agency boards): A, B and A-prime runs on synthetic boards, orders, proposals and editions."""
from v3.b11 import boards as Bd
from v3.b11 import fixtures as F
from v3.b11.common import digest
from v3.b11.tests.base import B11Case

D11 = "079035da50317aa06984a064b639e0ad54958933b83e4b795f51e58cf39c6fd3"
D12 = "3f98bd15c83e8ba9bfc199856c2b6320c382753d34255e5a916570ebaddf00d6"
D13 = "e6bfe0ce534ca7a255a743e123069b6096c2906f5adcffd1672b30e6325a96e2"
D14 = "3ff4f5c17c258aaa5dc1ac4be32df362a2ac7247684282319fbb4b168055e7e2"
D15 = "f99deb7eccbf3cab0cca23369f7868bf456e072eb363d91f1df6041766397f1d"
DG3 = "112049b186a41b30cfb394ee11db83f91e8abd6eb60d4de997de586ef858f6ff"
W1, W2, W3 = ("%s|%s" % (F.BSBCCL_REF, w) for w in ("W-01", "W-02", "W-03"))


def run_11(redirect=False, paths=None):
    return Bd.district_checklist(F.DISTRICTS, paths or F.district_paths(redirect))


def run_12(saharsa_only=False):
    return Bd.apply_board_orders(F.bsbccl_notices(), F.bsbccl_orders(saharsa_only))


def run_13(sealed_download=False):
    return [Bd.submission_mode(p) for p in F.proposals(sealed_download)]


def run_14(shared_address=False, notices=None):
    return Bd.local_authorities(notices or F.local_notices(shared_address), F.LOCAL_CODES)


def run_15(translated_lot=None):
    return Bd.merge_editions(F.HINDI_ORDERS, F.english_ads(translated_lot))


def run_g3(notices=None):
    return Bd.neutral_title_buyers(notices or F.NEUTRAL_NOTICES, run_14(), run_12(), run_15())


class TestB11_11(B11Case):
    """B11.11 A district archive redirected to an unchecked board keeps its old locator and holds coverage."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual((out["total"], out["counts"]), (114, {"covered": 112, "held": 0, "missing": 2}))
        self.assertEqual(sorted(k for k, c in out["cells"].items() if c["state"] == "missing"),
                         ["Arwal|archive", "Sheohar|archive"])
        self.assertEqual(out["cells"]["Madhubani|archive"]["locator"], "https://madhubani.bihar.invalid/archive/")
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        out = run_11(redirect=True)
        cell = out["cells"]["Madhubani|archive"]
        self.assertEqual(cell, {"state": "held", "locator": "https://madhubani.bihar.invalid/archive/",
                                "checked_on": "2026-12-01", "successor": "https://madhubani-new.bihar.invalid/archive/"})
        self.assertEqual(out["counts"], {"covered": 111, "held": 1, "missing": 2})
        self.assertEqual(out["cells"]["Darbhanga|archive"], original["cells"]["Darbhanga|archive"])
        self.assertEqual(out["cells"]["Madhubani|active"], original["cells"]["Madhubani|active"])
        checked = F.district_paths(True) + [{"district": "Madhubani", "category": "archive", "checked_on": "2026-12-13",
                                             "locator": "https://madhubani-new.bihar.invalid/archive/", "successor": None}]
        moved = run_11(paths=checked)["cells"]["Madhubani|archive"]
        self.assertEqual((moved["state"], moved["locator"], moved["checked_on"]),
                         ("covered", "https://madhubani-new.bihar.invalid/archive/", "2026-12-13"))

    def test_a_replay(self):
        again = self.assert_replay("b11-11", run_11, D11)
        self.assertEqual(again["counts"]["covered"], 112)


class TestB11_12(B11Case):
    """B11.12 A BSBCCL order narrowed to Saharsa changes the Saharsa work and leaves Darbhanga as it was."""

    def test_a_original(self):
        out = run_12()
        self.assertEqual((out["works"][W1]["close"], out["works"][W2]["close"]), ("2026-12-26T15:00", "2026-12-26T15:00"))
        self.assertEqual((out["works"][W3]["close"], out["works"][W3]["orders"]), ("2026-12-18T15:00", []))
        self.assertEqual(out["skipped"], [])
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        original = run_12()
        out = run_12(saharsa_only=True)
        self.assertEqual((out["works"][W2]["close"], out["works"][W2]["orders"]), ("2026-12-26T15:00", ["SYN-BSBCCL-ORD-77"]))
        self.assertEqual((out["works"][W1]["close"], out["works"][W1]["orders"]), ("2026-12-18T15:00", []))
        self.assertEqual(out["skipped"], [{"order": "SYN-BSBCCL-ORD-77", "work": W1, "reason": "district-not-named"}])
        self.assertEqual(out["works"][W3], original["works"][W3])
        bad = [dict(F.bsbccl_orders()[0], works=["W-09"])]
        self.assertEqual(self.rejected(Bd.apply_board_orders, F.bsbccl_notices(), bad).reason, "unknown-work")

    def test_a_replay(self):
        again = self.assert_replay("b11-12", run_12, D12)
        self.assertEqual(again["works"][W1]["orders"], ["SYN-BSBCCL-ORD-77"])


class TestB11_13(B11Case):
    """B11.13 A download link on a sealed BRLPS proposal never moves it into the electronic submission queue."""

    def test_a_original(self):
        out = run_13()
        self.assertEqual([(r["id"], r["mode"], r["queue"]) for r in out],
                         [("BRLPS-SYN-EOI-07", "physical", "sealed"), ("EP2-2026-0451", "electronic", "electronic")])
        self.assertIsNone(out[0]["download"])
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        out = run_13(sealed_download=True)
        self.assertEqual((out[0]["mode"], out[0]["queue"], out[0]["download"]),
                         ("physical", "sealed", "https://brlps.bihar.invalid/eoi-07.pdf"))
        self.assertEqual(out[1], original[1])
        mixed = dict(F.proposals()[0], receipt_clause="Sealed proposals or online bids are accepted.")
        self.assertEqual(Bd.submission_mode(mixed)["queue"], "review")

    def test_a_replay(self):
        again = self.assert_replay("b11-13", run_13, D13)
        self.assertEqual(again[0]["queue"], "sealed")


class TestB11_14(B11Case):
    """B11.14 A smart city company sharing the corporation's address stays a distinct company buyer."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual(sorted((v["kind"], v["authority"]) for v in out["authorities"].values()),
                         [("company", "Bihar Urban Infrastructure Development Corporation Limited"),
                          ("company", "Patna Smart City Limited"), ("municipal", "Patna Municipal Corporation")])
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14()
        out = run_14(shared_address=True)
        self.assertEqual(out["notices"]["PSCL-SYN-N1"]["address"], out["notices"]["PMC-SYN-N1"]["address"])
        self.assertEqual((out["notices"]["PSCL-SYN-N1"]["authority"], out["notices"]["PSCL-SYN-N1"]["kind"]),
                         ("Patna Smart City Limited", "company"))
        self.assertEqual(len(out["authorities"]), 3)
        self.assertEqual(out["authorities"]["LB-SYN-0101"], original["authorities"]["LB-SYN-0101"])
        self.assertEqual(out["notices"]["BUIDCO-SYN-N1"], original["notices"]["BUIDCO-SYN-N1"])
        swapped = [dict(F.local_notices()[1], signed_by="Patna Municipal Corporation")]
        self.assertEqual(self.rejected(run_14, notices=swapped).reason, "signing-code-mismatch")
        codes = dict(F.LOCAL_CODES, **{"LB-SYN-0999": dict(F.LOCAL_CODES["CO-SYN-U75100BR"])})
        moved = [dict(F.local_notices()[1], code="LB-SYN-0999")]
        self.assertEqual(self.rejected(Bd.local_authorities, moved, codes).reason, "code-kind-mismatch")

    def test_a_replay(self):
        again = self.assert_replay("b11-14", run_14, D14)
        self.assertEqual(len(again["authorities"]), 3)


class TestB11_15(B11Case):
    """B11.15 A bilingual copy adds a citation to its own lot; distinct lots keep their own amounts."""

    def test_a_original(self):
        out = run_15()
        self.assertEqual(Bd.pr_key(F.HINDI_ORDERS[0]["pr"]), "012345|2026-27")
        lot1, lot2 = out["records"]["BCD|012345|2026-27|01"], out["records"]["BCD|012345|2026-27|02"]
        self.assertEqual((lot1["amount"], lot1["citations"]), (12500000, ["IPRD-SYN-HI-1", "IPRD-SYN-EN-1"]))
        self.assertEqual((lot2["amount"], lot2["citations"]), (8000000, ["IPRD-SYN-HI-1"]))
        self.assertEqual(out["unmatched"], [])
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        original = run_15()
        out = run_15(translated_lot="02")
        lot1, lot2 = out["records"]["BCD|012345|2026-27|01"], out["records"]["BCD|012345|2026-27|02"]
        self.assertEqual((lot2["amount"], lot2["citations"]), (8000000, ["IPRD-SYN-HI-1", "IPRD-SYN-EN-2"]))
        self.assertEqual(lot1, original["records"]["BCD|012345|2026-27|01"])
        self.assertEqual(run_15(translated_lot="03")["unmatched"], ["IPRD-SYN-EN-2"])

    def test_a_replay(self):
        again = self.assert_replay("b11-15", run_15, D15)
        self.assertEqual(len(again["records"]), 2)


class TestGroupB11_3(B11Case):
    """B11-3 A department-neutral title gets a buyer only from issuer evidence, never from the hosting board."""

    def test_group_check(self):
        out = run_g3()
        self.assertEqual({k: (v["state"], v["buyer"], v["basis"]) for k, v in out.items()},
                         {"NT-1": ("assigned", "Patna Smart City Limited", ["signing-block"]),
                          "NT-2": ("assigned", "BSBCCL", ["orders-register"]),
                          "NT-3": ("assigned", "BCD", ["pr-edition"]),
                          "NT-4": ("issuer-unresolved", None, [])})
        self.assertEqual(out["NT-4"]["host"], "madhubani.bihar.invalid")
        clash = [dict(F.NEUTRAL_NOTICES[0], cites={"signing": "PSCL-SYN-N1", "order_ref": F.BSBCCL_REF})]
        self.assertEqual(run_g3(clash)["NT-1"]["state"], "issuer-conflict")
        self.assert_replay("b11-g3", run_g3, DG3)
