"""R35 group 1 (exception triage): A, B and A-prime runs on a synthetic notice PDF."""
import json
import tempfile
import unittest
from pathlib import Path

from v3.r35 import fixtures as F
from v3.r35 import triage as T
from v3.r35.core import Ledger, OfflineStub, diff, digest

REQUESTED = ["closing_date", "emd", "bid_amount"]
REV = "N1@rev-1"
AT = "2026-11-30T06:00:00Z"


class TestR35_01(unittest.TestCase):
    """R35.01 A verified structured deadline is never re-read from the document."""

    def run_original(self, closing_verified=True):
        reader = T.DocumentReader(F.notice_pdf())
        return T.resolve_fields(REQUESTED, F.structured(closing_verified), reader), reader.calls

    def test_a_original(self):
        got, calls = self.run_original()
        self.assertEqual(got["resolved"]["closing_date"],
                         dict(value="30/11/2026 15:00 IST", via="structured", evidence="portal.invalid structured row 7"))
        self.assertEqual(got["parsed_fields"], ["bid_amount"])
        self.assertEqual(calls, [("bid_amount",)])  # one reader call, and closing date is not in it
        self.assertEqual(got["resolved"]["bid_amount"], dict(value="INR 4,52,30,000", via="document", evidence=None))

    def test_b_changed(self):
        base, _ = self.run_original()
        got, calls = self.run_original(closing_verified=False)
        self.assertEqual(got["parsed_fields"], ["closing_date", "bid_amount"])
        self.assertEqual(calls, [("closing_date", "bid_amount")])
        self.assertEqual(got["resolved"]["closing_date"], dict(value="30/11/2026 15:00 IST", via="document",
                                                               evidence=None))
        self.assertEqual(got["resolved"]["emd"], base["resolved"]["emd"])  # sibling field untouched
        self.assertEqual(got["resolved"]["emd"]["via"], "structured")

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(closing_verified=False)
        again = self.run_original()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(again[1], [("bid_amount",)])


class TestR35_02(unittest.TestCase):
    """R35.02 Pages with a reliable text layer stay off OCR when another page is a scan."""

    def run_original(self, body=None):
        return T.route_pages(body or F.notice_pdf())

    def test_a_original(self):
        routes = self.run_original()
        self.assertEqual([(r["page"], r["route"]) for r in routes], [(n, "native") for n in range(1, 6)])
        self.assertEqual(T.ocr_pages(routes), [])
        self.assertEqual(routes[2]["text"], "Closing date: 30/11/2026 15:00 IST\nBid opening: 01/12/2026 11:00 IST")
        damaged = T.route_pages(F.garbled_pdf())  # decoding quality is tested too: unmappable glyphs are not native
        self.assertEqual((damaged[0]["route"], damaged[0]["reasons"]), ("ocr", ["parser_warning", "corrupt_characters"]))

    def test_b_changed(self):
        base = self.run_original()
        routes = self.run_original(F.notice_pdf(scan_at=3))
        self.assertEqual([r["route"] for r in routes], ["native", "native", "ocr", "native", "native", "native"])
        self.assertEqual(T.ocr_pages(routes), [3])
        self.assertEqual((routes[2]["reasons"], routes[2]["text_layer"]), (["sparse_text"], "image_only"))
        native = [r["text_sha256"] for r in routes if r["route"] == "native"]
        self.assertEqual(native, [r["text_sha256"] for r in base])  # every searchable page keeps its text, no OCR

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(F.notice_pdf(scan_at=3))
        self.assertEqual(digest(self.run_original()), digest(first))


def flaky(page, record):
    if page == 3:
        raise T.ParserError("synthetic parser error")
    return T.native_parser(page, record)


class TestR35_03(unittest.TestCase):
    """R35.03 A failed third page is re-queued alone; neighbouring extracts are reused."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def store(self, name):
        return T.PageStore(str(Path(self.tmp.name) / name), "parser-1")

    def test_a_original(self):
        store = self.store("a.db")
        first = store.run(F.notice_pdf())
        self.assertEqual((first["parsed"], first["failed"], first["queue"]), ([1, 2, 3, 4, 5], [], []))
        again = store.run(F.notice_pdf())
        self.assertEqual((again["parsed"], again["reused"]), ([], [1, 2, 3, 4, 5]))
        self.assertEqual(again["extracts"], first["extracts"])

    def test_b_changed(self):
        clean = self.store("clean.db").run(F.notice_pdf())
        store = self.store("b.db")
        got = store.run(F.notice_pdf(), parser=flaky)
        self.assertEqual((got["failed"], got["queue"]), ([3], [3]))
        self.assertEqual(sorted(got["extracts"]), [1, 2, 4, 5])
        self.assertEqual(store.pending(F.notice_pdf()), [3])
        retry = store.run(F.notice_pdf())
        self.assertEqual((retry["parsed"], retry["reused"]), ([3], [1, 2, 4, 5]))
        for page in (1, 2, 4, 5):  # sibling extracts reused byte for byte
            self.assertEqual(retry["extracts"][page], clean["extracts"][page])
        self.assertEqual([row[2] for row in store.rows()], ["ok"] * 5)

    def test_a_replay(self):
        first = self.store("one.db").run(F.notice_pdf())
        self.store("other.db").run(F.notice_pdf(), parser=flaky)
        store = self.store("replay.db")
        again = store.run(F.notice_pdf())
        self.assertEqual(digest(again["extracts"]), digest(first["extracts"]))
        store.run(F.notice_pdf())
        self.assertEqual(len(store.rows()), 5)  # no duplicate extract rows


AGREE = {"bid_amount": ["INR 4,52,30,000", "INR 4.523 crore"], "emd": ["INR 1,25,000.50"]}


class TestR35_04(unittest.TestCase):
    """R35.04 Incompatible bid amount readings go to review and no public figure is exposed."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def run_original(self, name, readings=AGREE):
        queue = T.ReviewQueue(str(Path(self.tmp.name) / name))
        return T.settle(REV, readings, queue), queue

    def test_a_original(self):
        got, queue = self.run_original("a.db")
        self.assertEqual(got["public"], {"bid_amount": "INR 45230000", "emd": "INR 125000.5"})
        self.assertEqual(queue.rows(), [])

    def test_b_changed(self):
        base, _ = self.run_original("base.db")
        conflict = dict(AGREE, bid_amount=["INR 4,52,30,000", "INR 4,25,30,000"])
        got, queue = self.run_original("b.db", conflict)
        self.assertIsNone(got["public"]["bid_amount"])
        self.assertEqual(got["states"]["bid_amount"], "in_review:incompatible_readings")
        self.assertEqual(queue.rows(), [(REV, "bid_amount", json.dumps(conflict["bid_amount"]),
                                         "incompatible_readings")])
        self.assertEqual(got["public"]["emd"], base["public"]["emd"])  # sibling field still published
        T.settle(REV, conflict, queue)
        self.assertEqual(len(queue.rows()), 1)  # the same conflict is queued once

    def test_a_replay(self):
        first, _ = self.run_original("one.db")
        self.run_original("two.db", dict(AGREE, bid_amount=["INR 4,52,30,000", "INR 4,25,30,000"]))
        again, queue = self.run_original("three.db")
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(queue.rows(), [])


EXCERPT = dict(revision=REV, pages=[3], fields=["bid_amount"])
OTHER = dict(revision=REV, pages=[5], fields=["tender_fee"])
ROUTING_ON = {"model_routing": True}  # test-only switch; the default is off


def approval(excerpt, until="2026-12-01T00:00:00Z"):
    return dict(kind="paid_ai_use", excerpt=digest(excerpt), start="2026-11-29T00:00:00Z", until=until)


def rights(excerpt, purposes=("model_processing",)):
    return dict(excerpt=digest(excerpt), purposes=list(purposes), start="2026-11-01T00:00:00Z",
                until="2027-01-01T00:00:00Z")


class TestR35_05(unittest.TestCase):
    """R35.05 Paid processing needs a current explicit approval and processing rights; difficulty alone is nothing."""

    def run_original(self, approve=None):
        return T.paid_gate(EXCERPT, approve or approval(EXCERPT), rights(EXCERPT), AT, ROUTING_ON)

    def test_a_original(self):
        got = self.run_original()
        self.assertEqual((got["may_reserve"], got["reasons"]), (True, []))
        self.assertEqual(T.paid_gate(EXCERPT, approval(EXCERPT), rights(EXCERPT), AT)["reasons"],
                         ["model_routing_off"])  # default configuration never reaches reservation

    def test_b_changed(self):
        got = self.run_original(approval(EXCERPT, until="2026-11-30T05:00:00Z"))
        self.assertEqual((got["may_reserve"], got["reasons"]), (False, ["paid_approval_expired"]))
        hard_scan = T.paid_gate(dict(EXCERPT, difficulty="illegible"), None, None, AT, ROUTING_ON)
        self.assertEqual(hard_scan["reasons"], ["paid_approval_missing", "processing_rights_missing"])
        restricted = T.paid_gate(EXCERPT, approval(EXCERPT), rights(EXCERPT, ("display",)), AT, ROUTING_ON)
        self.assertEqual(restricted["reasons"], ["processing_rights_not_covering"])
        sibling = T.paid_gate(OTHER, approval(OTHER), rights(OTHER), AT, ROUTING_ON)
        self.assertEqual((sibling["may_reserve"], sibling["reasons"]), (True, []))  # other excerpt unaffected

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(approval(EXCERPT, until="2026-11-30T05:00:00Z"))
        self.assertEqual(digest(self.run_original()), digest(first))


def incomplete_scan():
    """R35-1 Notice whose cost page is an image-only scan, so the bid amount has no deterministic reading."""
    pages = [F.text_page(lines) for lines in F.NOTICE_PAGES]
    pages[1] = F.scan_page(seed=3)
    return F.text_pdf(pages)


class TestGroupR35_1(unittest.TestCase):
    """R35-1 An incomplete scan with no processing rights never reaches a model."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def run_case(self, name, grant):
        queue = T.ReviewQueue(str(Path(self.tmp.name) / (name + ".db")))
        stub = OfflineStub()
        excerpt = dict(revision=REV, pages=[2], fields=["bid_amount"])
        got = T.triage(incomplete_scan(), F.structured(), REQUESTED, revision=REV, queue=queue,
                       approval=approval(excerpt), grant=grant, at=AT, config=ROUTING_ON, dispatcher=stub,
                       reserve=lambda _: True)
        return got, queue.rows(), stub.calls

    def test_group(self):
        ledger = Ledger(Path(self.tmp.name) / "review.jsonl")
        got, queue, calls = self.run_case("original", None)
        self.assertEqual(got["routes"], [(1, "native"), (2, "ocr"), (3, "native"), (4, "native"), (5, "native")])
        self.assertEqual(got["resolved"]["closing_date"]["via"], "structured")  # structured first
        self.assertEqual(got["unresolved"], ["bid_amount"])
        self.assertEqual(got["gate"]["reasons"], ["processing_rights_missing"])
        self.assertEqual((got["model_calls"], calls), (0, []))
        self.assertEqual(queue, [(REV, "bid_amount", "[]", "no_deterministic_reading")])
        # Contrast: only a current processing grant for this exact excerpt opens the gate (still an offline stub).
        excerpt = dict(revision=REV, pages=[2], fields=["bid_amount"])
        contrast, _, contrast_calls = self.run_case("contrast", rights(excerpt))
        self.assertEqual((contrast["model_calls"], len(contrast_calls)), (1, 1))
        summary = dict(gate=got["gate"]["reasons"], calls=got["model_calls"], queue=len(queue))
        after = dict(gate=contrast["gate"]["reasons"], calls=contrast["model_calls"], queue=len(queue))
        self.assertTrue(ledger.record("diff", "R35-1", diff(summary, after)))
        self.assertTrue(ledger.record("review", "R35-1", dict(original=digest(got), model_calls=0)))
        replay, replay_queue, replay_calls = self.run_case("replay", None)  # original unchanged
        self.assertEqual(digest(replay), digest(got))
        self.assertEqual((replay_calls, replay_queue), ([], queue))
        self.assertFalse(ledger.record("review", "R35-1", dict(original=digest(replay), model_calls=0)))
        self.assertEqual(len(ledger.rows()), 2)


if __name__ == "__main__":
    unittest.main()
