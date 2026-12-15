"""R31 group 1 (file discovery): A, B and A-prime runs on a synthetic detail page."""
import copy
import tempfile
import unittest
from pathlib import Path

from v3.r31 import discovery as D
from v3.r31 import fixtures as F
from v3.r31.core import Rejected, digest

REFS = ["NIT-1", "BOQ-1", "DRG-01", "DRG-21", "DRG-22"]


def listing(lots=None, decision=None):
    return D.read_attachments(F.detail_page(lots or F.base_lots()), decision or F.page_decision())


class TestR31_01(unittest.TestCase):
    """R31.01 The inventory keeps every listed row, including rows without a download link."""

    def test_a_original(self):
        got = listing()
        self.assertEqual(got["notice"], F.NOTICE)
        self.assertEqual(got["rows_seen"], 5)
        self.assertEqual([i["ref"] for i in got["items"]], REFS)
        self.assertEqual({i["link"] for i in got["items"]}, {"present"})
        self.assertEqual(got["items"][4]["locator"], F.NOTICE + "#lot=L2&row=2")
        with self.assertRaises(Rejected) as refused:
            listing(decision=F.page_decision(allow=False))
        self.assertEqual(refused.exception.reason, "detail_not_permitted")

    def test_b_changed(self):
        base = listing()
        got = listing(F.edit(F.base_lots(), "DRG-22", href=None))
        self.assertEqual(got["rows_seen"], 5)
        self.assertEqual([i["ref"] for i in got["items"]], REFS)
        last = got["items"][4]
        self.assertEqual((last["ref"], last["title"], last["url"], last["link"]),
                         ("DRG-22", "Culvert section", None, "absent"))
        self.assertEqual(digest(got["items"][:4]), digest(base["items"][:4]))

    def test_a_replay(self):
        first = listing()
        listing(F.edit(F.base_lots(), "DRG-22", href=None))
        again = listing()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again["items"]), 5)


class TestR31_02(unittest.TestCase):
    """R31.02 A permitted annexure edge resolves back to its own notice and clause."""

    EDGE = {"notice": F.NOTICE, "clause": F.NOTICE + "#clause-4.2", "annexure": "ANX-B"}

    def run_original(self):
        return D.resolve_annexure(self.EDGE, F.notices(), F.annexure_decisions())

    def test_a_original(self):
        got = self.run_original()
        self.assertEqual(got, {"annexure": "ANX-B", "path": "/docs/n1/annex-b.pdf",
                               "referred_by": {"notice": F.NOTICE, "clause": F.NOTICE + "#clause-4.2"}})
        with self.assertRaises(Rejected) as refused:
            D.resolve_annexure(self.EDGE, F.notices(), F.annexure_decisions(linkable=("anxc1", "anxb2")))
        self.assertEqual(refused.exception.reason, "route_not_permitted")

    def test_b_changed(self):
        crossed = dict(self.EDGE, clause=F.NOTICE2 + "#clause-7")
        with self.assertRaises(Rejected) as refused:
            D.resolve_annexure(crossed, F.notices(), F.annexure_decisions())
        self.assertEqual(refused.exception.reason, "clause_not_in_notice")
        sibling = D.resolve_annexure({"notice": F.NOTICE, "clause": F.NOTICE + "#clause-6.1", "annexure": "ANX-C"},
                                     F.notices(), F.annexure_decisions())
        self.assertEqual(sibling["path"], "/docs/n1/annex-c.pdf")
        own = D.resolve_annexure({"notice": F.NOTICE2, "clause": F.NOTICE2 + "#clause-7", "annexure": "ANX-B"},
                                 F.notices(), F.annexure_decisions())
        self.assertEqual((own["path"], own["referred_by"]["notice"]), ("/docs/n2/annex-b.pdf", F.NOTICE2))

    def test_a_replay(self):
        first = self.run_original()
        with self.assertRaises(Rejected):
            D.resolve_annexure(dict(self.EDGE, clause=F.NOTICE2 + "#clause-7"), F.notices(), F.annexure_decisions())
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR31_03(unittest.TestCase):
    """R31.03 Identically named drawings in two lots keep their own lot identifiers."""

    def test_a_original(self):
        inv = D.by_lot(listing())
        self.assertEqual(len(inv), 5)
        self.assertEqual(D.named(inv, "site-plan.pdf"), [("L1", "DRG-01")])
        self.assertEqual(D.named(inv, "layout.pdf"), [("L2", "DRG-21")])

    def test_b_changed(self):
        base = D.by_lot(listing())
        inv = D.by_lot(listing(F.edit(F.base_lots(), "DRG-21", file="site-plan.pdf")))
        self.assertEqual(len(inv), 5)
        self.assertEqual(D.named(inv, "site-plan.pdf"), [("L1", "DRG-01"), ("L2", "DRG-21")])
        second = inv[F.NOTICE + "|L2|DRG-21"]
        self.assertEqual((second["lot"], second["locator"], second["url"]),
                         ("L2", F.NOTICE + "#lot=L2&row=1", F.DOCS + "l2/drg-21.pdf"))
        first_key = F.NOTICE + "|L1|DRG-01"
        self.assertEqual(inv[first_key], base[first_key])

    def test_a_replay(self):
        first = D.by_lot(listing())
        D.by_lot(listing(F.edit(F.base_lots(), "DRG-21", file="site-plan.pdf")))
        again = D.by_lot(listing())
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again), 5)


class TestR31_04(unittest.TestCase):
    """R31.04 Each file keeps its printed revision with the matching printed publication date."""

    def run_original(self):
        got = listing()
        return got, D.version_pairs(got, F.RETRIEVED_AT)

    def test_a_original(self):
        got, records = self.run_original()
        self.assertEqual(D.verify_pairs(records, got), 5)
        self.assertEqual([(r["revision"], r["published_on"]) for r in records],
                         [("Rev 0", "2026-12-02"), ("Rev 1", "2026-12-05"), ("Rev A", "2026-12-02"),
                          ("Rev B", "2026-12-03"), ("Rev A", "2026-12-03")])
        self.assertEqual({r["retrieved_at"] for r in records}, {F.RETRIEVED_AT})

    def test_b_changed(self):
        got, records = self.run_original()
        before = digest(records)
        swapped = copy.deepcopy(records)
        swapped[3].update(published="14-12-2026", published_on="2026-12-14")
        with self.assertRaises(Rejected) as refused:
            D.verify_pairs(swapped, got)
        self.assertEqual(refused.exception.reason, "publication_date_mismatch")
        self.assertEqual(refused.exception.detail["locator"], F.NOTICE + "#lot=L2&row=1")
        self.assertEqual(D.verify_pairs(swapped[:3] + swapped[4:], got), 4)
        self.assertEqual(digest(records), before)

    def test_a_replay(self):
        _, first = self.run_original()
        self.test_b_changed()
        got, again = self.run_original()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(D.verify_pairs(again, got), 5)


class TestR31_05(unittest.TestCase):
    """R31.05 The first captured listing keeps its date and hash chain after a newer capture lands."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "listing.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_original(self):
        ledger = D.ListingLedger(self.path)
        entry = ledger.append("2026-12-14T10:00:00Z", listing())
        self.assertEqual((entry["seq"], entry["prev"], len(entry["entries"])), (1, None, 5))
        self.assertEqual(ledger.verify(), entry["sha256"])
        self.assertNotIn("url", entry["entries"][0])

    def test_b_changed(self):
        ledger = D.ListingLedger(self.path)
        first = ledger.append("2026-12-14T10:00:00Z", listing())
        line_one = self.path.read_bytes().splitlines()[0]
        second = ledger.append("2026-12-15T10:00:00Z", listing(F.edit(F.base_lots(), "BOQ-1", title="")))
        self.assertEqual((second["seq"], second["prev"]), (2, first["sha256"]))
        self.assertEqual(ledger.diff(1, 2), [{"lot": "L1", "ref": "BOQ-1", "field": "title",
                                              "before": "Bill of Quantities", "after": ""}])
        self.assertEqual(ledger.verify(), second["sha256"])
        self.assertEqual(self.path.read_bytes().splitlines()[0], line_one)
        self.assertEqual(ledger.entries()[0]["sha256"], first["sha256"])
        self.assertEqual(ledger.entries()[0]["captured_at"], "2026-12-14T10:00:00Z")
        # Tampering with the dated original must be detected, not silently accepted.
        tampered = Path(self.tmp.name) / "tampered.jsonl"
        lines = self.path.read_bytes().splitlines(keepends=True)
        lines[0] = lines[0].replace(b"Bill of Quantities", b"Bill of Materials", 1)
        tampered.write_bytes(b"".join(lines))
        with self.assertRaises(Rejected) as refused:
            D.ListingLedger(tampered).verify()
        self.assertEqual(refused.exception.reason, "ledger_entry_altered")
        self.assertEqual(refused.exception.detail, {"seq": 1})

    def test_a_replay(self):
        first = D.ListingLedger(self.path).append("2026-12-14T10:00:00Z", listing())
        other = D.ListingLedger(Path(self.tmp.name) / "replay.jsonl")
        again = other.append("2026-12-14T10:00:00Z", listing())
        self.assertEqual(again["sha256"], first["sha256"])
        repeat = other.append("2026-12-16T10:00:00Z", listing())
        self.assertEqual(repeat["seq"], 1)
        self.assertEqual(len(other.entries()), 1)


class TestGroupR31_1(unittest.TestCase):
    """R31-1 Two lots listing the same filename stay distinguishable through inventory, versions and ledger."""

    def scenario(self, root):
        lots = F.edit(F.edit(F.base_lots(), "DRG-01", file="drawing.pdf"), "DRG-21", file="drawing.pdf")
        got = listing(lots)
        inv = D.by_lot(got)
        records = D.version_pairs(got, F.RETRIEVED_AT)
        ledger = D.ListingLedger(Path(root) / "ledger.jsonl")
        entry = ledger.append("2026-12-14T10:00:00Z", got)
        return got, inv, records, ledger, entry

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            got, inv, records, ledger, entry = self.scenario(root)
            self.assertEqual(D.named(inv, "drawing.pdf"), [("L1", "DRG-01"), ("L2", "DRG-21")])
            twins = [r for r in records if r["ref"] in ("DRG-01", "DRG-21")]
            self.assertEqual([(r["locator"], r["revision"]) for r in twins],
                             [(F.NOTICE + "#lot=L1&row=3", "Rev A"), (F.NOTICE + "#lot=L2&row=1", "Rev B")])
            ledger_twins = [(e["lot"], e["ref"]) for e in entry["entries"] if e["filename"] == "drawing.pdf"]
            self.assertEqual(ledger_twins, [("L1", "DRG-01"), ("L2", "DRG-21")])
            # Replay the original unchanged: same digests, no duplicate ledger record.
            again = listing(F.edit(F.edit(F.base_lots(), "DRG-01", file="drawing.pdf"), "DRG-21", file="drawing.pdf"))
            self.assertEqual(digest(D.by_lot(again)), digest(inv))
            self.assertEqual(ledger.append("2026-12-15T10:00:00Z", again)["seq"], 1)
            self.assertEqual(len(ledger.entries()), 1)
            self.assertEqual(ledger.verify(), entry["sha256"])


if __name__ == "__main__":
    unittest.main()
