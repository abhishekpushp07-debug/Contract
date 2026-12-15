"""R29 group 3 (detail view): A, B and A-prime runs on synthetic notices, evidence rows and history."""
import unittest

from v3.r29 import detail as X
from v3.r29 import firstview as V
from v3.r29 import fixtures as F
from v3.r29.core import Rejected, digest

REG, CH = F.authorities(), F.channels()


class TestR29_11(unittest.TestCase):
    """R29.11 A detail link carries the matched lot, resolved inside the notice before any default."""

    def run_original(self):
        return X.open_detail(X.detail_link("BCD-301", "02"), F.detail_notices())

    def test_a_original(self):
        self.assertEqual(X.detail_link("BCD-301", "02"), "/notice/BCD-301?lot=02")
        self.assertEqual(self.run_original(), {"state": "open", "notice": "BCD-301", "lot": "02",
                                               "title": "Synthetic hostel block B", "default_used": False})

    def test_b_changed(self):
        base = self.run_original()
        notices = F.detail_notices()
        hits = V.search({"id": "E-SYN", "notices": notices}, {"district": "br-gaya"})
        matches = hits["lots"]["BCD-301"]
        self.assertEqual(matches, ["02", "03"])
        notices[0]["lots"].reverse()
        self.assertEqual([lot["id"] for lot in notices[0]["lots"]], ["03", "02", "01"])
        # The second matching lot (03) opens by ID; list position 2 would now give lot 01.
        href = X.detail_link("BCD-301", matches[1])
        self.assertEqual(href, "/notice/BCD-301?lot=03")
        self.assertEqual(X.open_detail(href, notices), {"state": "open", "notice": "BCD-301", "lot": "03",
                                                        "title": "Synthetic hostel block C",
                                                        "default_used": False})
        self.assertEqual(X.open_detail("/notice/BCD-301?lot=02", notices), base)
        # Default only when no lot is named, and it is the lowest lot ID, not list position.
        self.assertEqual(X.open_detail("/notice/BCD-301", notices)["lot"], "01")
        missing = X.open_detail("/notice/BCD-301?lot=09", notices)
        self.assertEqual((missing["state"], missing["lot"]), ("lot_not_found", None))
        # Sibling notice is unaffected by the reversal.
        self.assertEqual(X.open_detail("/notice/UPP-302?lot=01", notices)["title"], "Synthetic Lucknow culvert")

    def test_a_replay(self):
        first = self.run_original()
        reversed_notices = F.detail_notices()
        reversed_notices[0]["lots"].reverse()
        X.open_detail("/notice/BCD-301?lot=02", reversed_notices)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR29_12(unittest.TestCase):
    """R29.12 Issuer, hosting portal and tender ID come from three different records."""

    def run_original(self):
        return X.issuer_host_id(F.detail_notices()[0], REG, CH)

    def test_a_original(self):
        self.assertEqual(self.run_original(), {"issuer": "Building Construction Department, Bihar",
                                               "host": "Synthetic shared state portal",
                                               "tender_id": "2026_BCD_301_1"})

    def test_b_changed(self):
        base = self.run_original()
        second = F.detail_notices()[1]
        second["channel"] = "ch-shared"  # a second issuer hosted on the same shared portal
        other = X.issuer_host_id(second, REG, CH)
        self.assertEqual(other["host"], base["host"])
        self.assertEqual(other["issuer"], "Public Works Department, Uttar Pradesh")
        self.assertEqual(other["tender_id"], "2026_PWD_302_1")
        self.assertNotEqual(other["issuer"], other["host"])
        self.assertEqual(digest(self.run_original()), digest(base))
        second["authority"] = "auth-missing"
        with self.assertRaises(Rejected) as refused:
            X.issuer_host_id(second, REG, CH)
        self.assertEqual(refused.exception.reason, "unknown_issuer")

    def test_a_replay(self):
        first = self.run_original()
        second = F.detail_notices()[1]
        second["channel"] = "ch-shared"
        X.issuer_host_id(second, REG, CH)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR29_13(unittest.TestCase):
    """R29.13 Publication, submission start and closing dates are rendered from independent fields."""

    def run_original(self):
        return X.dates(F.detail_notices()[0], "01")

    def test_a_original(self):
        d = self.run_original()
        self.assertEqual((d["publication"]["text"], d["publication"]["precision"]), ("2026-12-01", "day"))
        self.assertEqual((d["start"]["text"], d["start"]["precision"]), ("2026-12-05 10:00 IST", "minute"))
        self.assertEqual(d["closing"]["text"], "2027-01-12 15:00 IST")

    def test_b_changed(self):
        base = self.run_original()
        notices = F.detail_notices()
        notices[0]["lots"][0]["start"] = None
        d = X.dates(notices[0], "01")
        self.assertEqual(d["start"], {"value": None, "precision": None, "text": "Unknown"})
        self.assertEqual(d["publication"], base["publication"])
        self.assertEqual(d["closing"], base["closing"])
        # Sibling lot keeps its own start.
        self.assertEqual(X.dates(notices[0], "02")["start"]["text"], "2026-12-05 10:00 IST")

    def test_a_replay(self):
        first = self.run_original()
        notices = F.detail_notices()
        notices[0]["lots"][0]["start"] = None
        X.dates(notices[0], "01")
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR29_14(unittest.TestCase):
    """R29.14 A disputed estimate lists both source values and flags the disagreement."""

    def run_original(self):
        return X.facts(F.estimate_evidence())

    def test_a_original(self):
        f = self.run_original()
        self.assertEqual(sorted(f), ["emd:01", "estimate:01", "estimate:02"])
        self.assertEqual((f["estimate:01"]["status"], f["estimate:01"]["value"]), ("agreed", 4500000))

    def test_b_changed(self):
        base = self.run_original()
        rows = F.estimate_evidence() + [{"field": "estimate", "lot": "01", "value": 4750000, "currency": "INR",
                                         "source": "Synthetic corrigendum p.2"}]
        f = X.facts(rows)
        self.assertEqual(f["estimate:01"]["status"], "disputed")
        self.assertIsNone(f["estimate:01"]["value"])
        self.assertEqual(f["estimate:01"]["values"], [{"value": 4500000, "source": "Synthetic NIT p.1"},
                                                      {"value": 4750000, "source": "Synthetic corrigendum p.2"}])
        self.assertEqual(f["estimate:01"]["flag"], "2 different estimate values; resolution pending")
        # Siblings: lot 02 estimate and lot 01 EMD unchanged.
        self.assertEqual(f["estimate:02"], base["estimate:02"])
        self.assertEqual(f["emd:01"], base["emd:01"])
        with self.assertRaises(Rejected) as refused:
            X.facts(rows + [{"field": "estimate", "lot": "02", "value": 1, "currency": "USD", "source": "x"}])
        self.assertEqual(refused.exception.reason, "currency_mismatch")

    def test_a_replay(self):
        first = self.run_original()
        X.facts(F.estimate_evidence() + [{"field": "estimate", "lot": "01", "value": 1, "currency": "INR",
                                          "source": "s"}])
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR29_15(unittest.TestCase):
    """R29.15 Back returns to the opened card on page two, restored only after that page mounts."""

    def run_original(self):
        pages = F.result_pages()
        nav = X.ReturnPosition()
        nav.open("c2", pages["c2"][-1], 1840)
        waiting = nav.back()
        return waiting, nav.mounted("c2", pages["c2"])

    def test_a_original(self):
        waiting, restored = self.run_original()
        self.assertEqual(waiting, {"state": "waiting", "cursor": "c2"})
        self.assertEqual(restored, {"state": "restored", "focus": "N-08", "scroll": 1840, "cursor": "c2"})

    def test_b_changed(self):
        pages = F.result_pages()
        nav = X.ReturnPosition()
        nav.open("c2", "N-08", 1840)
        nav.back()
        # The delayed response: page one's cards mount first (stale render), then page two arrives.
        early = nav.mounted("", pages[""])
        self.assertEqual(early, {"state": "waiting", "cursor": "c2", "ignored": ""})
        late = nav.mounted("c2", pages["c2"])
        self.assertEqual(late, {"state": "restored", "focus": "N-08", "scroll": 1840, "cursor": "c2"})
        # Restored once: a later re-mount does not move focus again (no duplicate restore).
        self.assertEqual(nav.mounted("c2", pages["c2"]), {"state": "idle"})
        # Sibling: an independent navigator for page one is unaffected.
        other = X.ReturnPosition()
        other.open("", "N-02", 300)
        other.back()
        self.assertEqual(other.mounted("", pages[""])["focus"], "N-02")

    def test_a_replay(self):
        first = self.run_original()
        delayed = X.ReturnPosition()
        delayed.open("c2", "N-08", 1840)
        delayed.back()
        delayed.mounted("", F.result_pages()[""])
        again = self.run_original()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(again[1]["focus"], "N-08")


class TestGroupR29_3(unittest.TestCase):
    """R29-3 A missing notice cannot redirect to an unrelated tender."""

    def scenario(self):
        notices = F.detail_notices()
        return {
            "missing": X.open_detail("/notice/BCD-399?lot=02", notices),
            "near_reference": X.open_detail("/notice/NIT-21%2F2026-27?lot=01", notices),
            "missing_lot": X.open_detail(X.detail_link("UPP-302", "02"), notices),
            "present": X.open_detail(X.detail_link("BCD-301", "03"), notices),
            "identity": X.issuer_host_id(notices[0], REG, CH),
            "dates": X.dates(notices[0], "03"),
        }

    def test_group(self):
        s = self.scenario()
        self.assertEqual(s["missing"], {"state": "notice_not_found", "requested": "BCD-399", "notice": None,
                                        "lot": None, "message": "This notice is not in the selected edition.",
                                        "search": "/?q=BCD-399"})
        # A printed reference is not a notice ID: no reference lookup can redirect it.
        self.assertEqual((s["near_reference"]["state"], s["near_reference"]["notice"]), ("notice_not_found", None))
        self.assertEqual((s["missing_lot"]["state"], s["missing_lot"]["notice"], s["missing_lot"]["lot"]),
                         ("lot_not_found", "UPP-302", None))
        self.assertEqual((s["present"]["notice"], s["present"]["lot"]), ("BCD-301", "03"))
        opened = [v.get("notice") for k, v in s.items() if k in ("missing", "near_reference")]
        self.assertEqual(opened, [None, None])
        with self.assertRaises(Rejected) as refused:
            X.open_detail("/?tender=BCD-301", F.detail_notices())
        self.assertEqual(refused.exception.reason, "not_a_detail_link")
        self.assertEqual(digest(self.scenario()), digest(s))


if __name__ == "__main__":
    unittest.main()
