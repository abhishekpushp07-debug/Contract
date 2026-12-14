"""R29 group 2 (tender card): A, B and A-prime runs on synthetic notices, amounts and check logs."""
import copy
import unittest

from v3.r29 import card as C
from v3.r29 import fixtures as F
from v3.r29.core import Rejected, digest

REG, CH, D = F.authorities(), F.channels(), F.DISTRICTS


class TestR29_06(unittest.TestCase):
    """R29.06 Cards keyed by notice ID show the raw reference beside the canonical department."""

    def run_original(self):
        return C.result_cards(F.card_notices(), REG)

    def test_a_original(self):
        cards = self.run_original()
        self.assertEqual(list(cards), ["BCD-201", "RCD-202"])
        self.assertEqual(cards["BCD-201"]["heading"], "NIT-04/2026-27 · Building Construction Department, Bihar")

    def test_b_changed(self):
        base = self.run_original()
        notices = F.card_notices()
        notices[1]["reference"] = notices[0]["reference"]  # same reference, different department
        cards = C.result_cards(notices, REG)
        self.assertEqual(len(cards), 2)
        self.assertEqual({c["reference"] for c in cards.values()}, {"NIT-04/2026-27"})
        self.assertEqual(cards["RCD-202"]["heading"], "NIT-04/2026-27 · Road Construction Department, Bihar")
        self.assertNotEqual(cards["RCD-202"]["heading"], cards["BCD-201"]["heading"])
        # Sibling: the first card is byte-for-byte unchanged.
        self.assertEqual(digest(cards["BCD-201"]), digest(base["BCD-201"]))
        with self.assertRaises(Rejected) as refused:
            C.result_cards(notices + [copy.deepcopy(notices[0])], REG)
        self.assertEqual(refused.exception.reason, "duplicate_notice_id")

    def test_a_replay(self):
        first = self.run_original()
        notices = F.card_notices()
        notices[1]["reference"] = notices[0]["reference"]
        C.result_cards(notices, REG)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR29_07(unittest.TestCase):
    """R29.07 Issuer office, confirmed worksite and bidding portal are separate fields of the matched lot."""

    def run_original(self):
        return C.places(F.card_notices()[0], "02", REG, CH, D)

    def test_a_original(self):
        self.assertEqual(self.run_original(), {
            "lot": "02", "issuer": "Building Construction Department, Bihar · Patna, Bihar",
            "worksite": "Saharsa, Bihar",
            "portal": {"name": "Synthetic Bihar e-procurement channel", "url": "https://br-eproc.invalid/"}})

    def test_b_changed(self):
        base = self.run_original()
        railway = F.railway_notice()
        lot1 = C.places(railway, "01", REG, CH, D)
        self.assertEqual(lot1["issuer"], "Synthetic Railway Division Engineering Office · New Delhi, Delhi")
        self.assertEqual(lot1["worksite"], "Patna, Bihar")
        self.assertEqual(lot1["portal"], {"name": "Synthetic third-party bidding service",
                                          "url": "https://thirdparty-bids.invalid/"})
        self.assertEqual(len({lot1["issuer"], lot1["worksite"], lot1["portal"]["name"]}), 3)
        # Sibling lot: unconfirmed site is not taken from the Delhi office; it keeps the notice's own channel.
        lot2 = C.places(railway, "02", REG, CH, D)
        self.assertEqual(lot2["worksite"], "Worksite not confirmed")
        self.assertEqual(lot2["portal"]["url"], "https://cppp.invalid/")
        self.assertEqual(digest(self.run_original()), digest(base))
        with self.assertRaises(Rejected) as refused:
            C.places(railway, "09", REG, CH, D)
        self.assertEqual(refused.exception.reason, "unknown_lot")

    def test_a_replay(self):
        first = self.run_original()
        C.places(F.railway_notice(), "01", REG, CH, D)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR29_08(unittest.TestCase):
    """R29.08 Estimate and EMD each carry their own evidence; missing evidence or value is marked, not ₹0."""

    def run_original(self):
        return C.amounts(F.card_notices()[0], "02")

    def test_a_original(self):
        a = self.run_original()
        self.assertEqual((a["estimate"]["text"], a["estimate"]["evidence"]),
                         ("₹13,61,62,606", "Synthetic NIT · page 1, row 02, cost column"))
        self.assertEqual((a["emd"]["text"], a["emd"]["evidence"]),
                         ("₹23,61,700", "Synthetic NIT · page 1, row 02, EMD column"))
        zero = C.amounts(F.card_notices()[1], "01")["emd"]
        self.assertEqual((zero["value"], zero["text"], zero["state"]), (0, "₹0", "zero"))

    def test_b_changed(self):
        base = self.run_original()
        notices = F.card_notices()
        notices[0]["lots"][1]["emd"]["evidence"] = None  # remove only the EMD evidence
        a = C.amounts(notices[0], "02")
        self.assertEqual(a["emd"], {"name": "Bid deposit (EMD)", "value": None, "text": "Unverified · no evidence",
                                    "evidence": None, "state": "unevidenced"})
        self.assertEqual(a["estimate"], base["estimate"])
        unknown = C.amount_field("Estimated value", F.amount(None))
        self.assertEqual((unknown["text"], unknown["value"]), ("Not stated", None))
        # Sibling: lot 01 of the same notice keeps both evidenced amounts.
        self.assertEqual(C.amounts(notices[0], "01")["emd"]["text"], "₹4,64,000")
        self.assertNotIn("₹0", [a["emd"]["text"], unknown["text"]])

    def test_a_replay(self):
        first = self.run_original()
        notices = F.card_notices()
        notices[0]["lots"][1]["emd"]["evidence"] = None
        C.amounts(notices[0], "02")
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR29_09(unittest.TestCase):
    """R29.09 Conflicting authoritative deadlines are listed with the official link and no countdown."""

    def run_original(self):
        return C.deadline(F.card_notices()[0], "02", F.NOW)

    def test_a_original(self):
        d = self.run_original()
        self.assertEqual((d["state"], d["countdown"]), ("single", "29 days 3 h left"))
        self.assertEqual(d["official"], "https://official-bcd-201.invalid/notice")

    def test_b_changed(self):
        base_sibling = C.deadline(F.card_notices()[0], "01", F.NOW)
        notices = F.card_notices()
        notices[0]["lots"][1]["closing"].append(F.closing("2027-01-19T15:00", "Synthetic corrigendum 1", "2026-12-10"))
        d = C.deadline(notices[0], "02", F.NOW)
        self.assertEqual(d["state"], "disputed")
        self.assertIsNone(d["countdown"])
        self.assertEqual([(v["value"], v["source"]) for v in d["values"]],
                         [("2027-01-12T15:00", "Synthetic NIT"), ("2027-01-19T15:00", "Synthetic corrigendum 1")])
        self.assertEqual(d["official"], "https://official-bcd-201.invalid/notice")
        # A non-authoritative mirror value does not create a dispute; the sibling lot keeps its countdown.
        mirror = F.card_notices()
        mirror[0]["lots"][1]["closing"].append(F.closing("2027-01-20T15:00", "Synthetic mirror", "2026-12-11", False))
        self.assertEqual(C.deadline(mirror[0], "02", F.NOW)["state"], "single")
        self.assertEqual(C.deadline(notices[0], "01", F.NOW), base_sibling)

    def test_a_replay(self):
        first = self.run_original()
        notices = F.card_notices()
        notices[0]["lots"][1]["closing"].append(F.closing("2027-01-19T15:00", "Synthetic corrigendum 1", "2026-12-10"))
        C.deadline(notices[0], "02", F.NOW)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR29_10(unittest.TestCase):
    """R29.10 Latest successful invitation, attachment and amendment checks are shown separately."""

    def run_original(self):
        return C.check_times(F.check_log())

    def test_a_original(self):
        t = self.run_original()
        self.assertEqual(t["ch-br-eproc"], {"invitation": "2026-12-13T04:00:00Z",
                                            "attachment": "2026-12-12T22:00:00Z",
                                            "amendment": "2026-12-11T09:30:00Z"})
        self.assertIsNone(t["ch-up-etender"]["amendment"])

    def test_b_changed(self):
        base = self.run_original()
        log = F.check_log() + [
            {"source": "ch-br-eproc", "type": "invitation", "at": "2026-12-14T05:00:00Z", "ok": True},
            {"source": "ch-br-eproc", "type": "attachment", "at": "2026-12-14T05:05:00Z", "ok": False}]
        t = C.check_times(log)
        self.assertEqual(t["ch-br-eproc"]["invitation"], "2026-12-14T05:00:00Z")
        self.assertEqual(t["ch-br-eproc"]["attachment"], base["ch-br-eproc"]["attachment"])
        self.assertEqual(t["ch-br-eproc"]["amendment"], base["ch-br-eproc"]["amendment"])
        # Sibling source untouched.
        self.assertEqual(t["ch-up-etender"], base["ch-up-etender"])
        with self.assertRaises(Rejected) as refused:
            C.check_times(log + [{"source": "x", "type": "listing", "at": "2026-12-14T05:00:00Z", "ok": True}])
        self.assertEqual(refused.exception.reason, "unknown_check_type")

    def test_a_replay(self):
        first = self.run_original()
        C.check_times(F.check_log() + [{"source": "ch-br-eproc", "type": "invitation",
                                        "at": "2026-12-14T05:00:00Z", "ok": True}])
        self.assertEqual(digest(self.run_original()), digest(first))


class TestGroupR29_2(unittest.TestCase):
    """R29-2 An unknown amount must not display as ₹0."""

    def scenario(self):
        notices = F.card_notices() + [F.railway_notice()]
        # A placeholder zero with no evidence stands for "not stated" in a source cell.
        notices[2]["lots"][0]["emd"] = F.amount(0)
        rendered = {}
        for n in notices:
            for lot in n["lots"]:
                view = C.card(n, lot["id"], REG, CH, D, F.NOW)
                rendered[f"{n['id']}/{lot['id']}"] = (C.card_text(view), view["amounts"])
        return rendered

    def test_group(self):
        rendered = self.scenario()
        zero_lines = {key: [line for line in text if "₹0" in line] for key, (text, _) in rendered.items()}
        self.assertEqual({k: v for k, v in zero_lines.items() if v},
                         {"RCD-202/01": ["Bid deposit (EMD): ₹0 (Synthetic NIT · page 2, item 5)"]})
        for key, (_, fields) in rendered.items():
            for field in fields.values():
                if field["value"] is None:
                    self.assertNotIn("₹", field["text"], key)
        self.assertEqual(rendered["RLY-203/01"][0], ["Estimated value: Not stated",
                                                     "Bid deposit (EMD): Unverified · no evidence"])
        self.assertEqual(rendered["RLY-203/02"][0], ["Estimated value: Not stated", "Bid deposit (EMD): Not stated"])
        self.assertEqual(digest(self.scenario()), digest(rendered))


if __name__ == "__main__":
    unittest.main()
