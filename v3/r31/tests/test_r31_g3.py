"""R31 group 3 (access policy): A, B and A-prime runs against per-file grants in the rights evaluator."""
import os
import tempfile
import unittest
from pathlib import Path

from documents.readers import read
from v3.r31 import access as A
from v3.r31 import fixtures as F
from v3.r31 import grants as G
from v3.r31.core import Rejected, digest, sha

ALL = sorted(F.FILES)


def entries(decisions):
    return [A.entry(fid, decisions) for fid in ALL]


def pages(body):
    return len(read(body)[1])


class TestR31_11(unittest.TestCase):
    """R31.11 A metadata-only grant shows the title but blocks retrieval and extraction."""

    REDUCED = {"D2": F.full_rules("D2", ("metadata", "display_title"))}

    def test_a_original(self):
        got = entries(F.access_decisions())
        self.assertEqual(A.retrieval_queue(got), ["B1", "D1", "D2", "S1", "S2"])
        d2 = got[ALL.index("D2")]
        self.assertEqual((d2["title"], d2["retrieval"], d2["extraction"]), ("General arrangement", "allow", "allow"))

    def test_b_changed(self):
        base = entries(F.access_decisions())
        got = entries(F.access_decisions(**self.REDUCED))
        d2 = got[ALL.index("D2")]
        self.assertEqual(d2, {"file": "D2", "title": "General arrangement", "metadata": "allow",
                              "retrieval": "blocked:no_grant", "extraction": "blocked:no_grant"})
        self.assertEqual(A.retrieval_queue(got), ["B1", "D1", "S1", "S2"])
        self.assertEqual(got[ALL.index("D1")], base[ALL.index("D1")])

    def test_a_replay(self):
        first = entries(F.access_decisions())
        entries(F.access_decisions(**self.REDUCED))
        again = entries(F.access_decisions())
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(A.retrieval_queue(again)), 5)


class TestR31_12(unittest.TestCase):
    """R31.12 Download without retention passes through a bounded volatile buffer and leaves no stored copy."""

    NO_RETAIN = {"D1": F.full_rules("D1", ("metadata", "display_title", "link", "retrieve", "extract"))}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Path(self.tmp.name)
        self.d1, self.b1 = F.drawing("Site plan"), F.rate_schedule()

    def tearDown(self):
        self.tmp.cleanup()

    def fetch(self, fid, body, decisions, limit=1 << 16):
        return A.fetch_to_sink(fid, [body[:200], body[200:]], decisions, self.store, limit, pages)

    def test_a_original(self):
        d = F.access_decisions()
        got = self.fetch("D1", self.d1, d)
        self.assertEqual((got["sink"], got["written"], got["sha256"]), ("store", True, sha(self.d1)))
        self.assertEqual((self.store / sha(self.d1)).read_bytes(), self.d1)
        self.assertEqual(os.listdir(self.store), [sha(self.d1)])

    def test_b_changed(self):
        d = F.access_decisions(**self.NO_RETAIN)
        sibling = self.fetch("B1", self.b1, d)
        got = self.fetch("D1", self.d1, d)
        self.assertEqual((got["sink"], got["written"], got["consumed"]), ("volatile", False, 1))
        self.assertEqual(got["sha256"], sha(self.d1))
        self.assertEqual(sorted(os.listdir(self.store)), [sha(self.b1)])
        self.assertEqual((sibling["sink"], (self.store / sha(self.b1)).read_bytes()), ("store", self.b1))
        with self.assertRaises(Rejected) as refused:
            self.fetch("D1", self.d1, d, limit=300)
        self.assertEqual(refused.exception.reason, "volatile_bound_exceeded")
        self.assertEqual(sorted(os.listdir(self.store)), [sha(self.b1)])

    def test_a_replay(self):
        first = self.fetch("D1", self.d1, F.access_decisions())
        self.fetch("D1", self.d1, F.access_decisions(**self.NO_RETAIN))
        again = self.fetch("D1", self.d1, F.access_decisions())
        self.assertEqual((again["sha256"], again["written"]), (first["sha256"], False))
        self.assertEqual(os.listdir(self.store), [sha(self.d1)])


class TestR31_13(unittest.TestCase):
    """R31.13 A legible scan with unresolved processing rights gets no OCR pages queued."""

    SCANS = [{"file": "S1", "url": G.ORIGIN + F.FILES["S1"][0], "pages": 3, "legible": True},
             {"file": "S2", "url": G.ORIGIN + F.FILES["S2"][0], "pages": 2, "legible": True}]
    UNRESOLVED = {"S1": F.full_rules("S1") + [G.rule("S1-extract-hold", "extract", F.FILES["S1"][0], "deny")]}

    def run_queue(self, decisions):
        queue = []
        return [A.queue_ocr(s, decisions, queue) for s in self.SCANS], queue

    def test_a_original(self):
        results, queue = self.run_queue(F.access_decisions())
        self.assertEqual(queue, [("S1", 1), ("S1", 2), ("S1", 3), ("S2", 1), ("S2", 2)])
        self.assertEqual([r["queued"] for r in results], [3, 2])
        elsewhere = dict(self.SCANS[0], url="https://mirror.invalid" + F.FILES["S1"][0])
        self.assertEqual(A.queue_ocr(elsewhere, F.access_decisions(), [])["reason"], "source_not_in_rights_record")

    def test_b_changed(self):
        base, _ = self.run_queue(F.access_decisions())
        results, queue = self.run_queue(F.access_decisions(**self.UNRESOLVED))
        self.assertEqual(results[0], {"file": "S1", "queued": 0, "reason": "conflict"})
        self.assertEqual(queue, [("S2", 1), ("S2", 2)])
        self.assertEqual(results[1], base[1])

    def test_a_replay(self):
        first, queue = self.run_queue(F.access_decisions())
        self.run_queue(F.access_decisions(**self.UNRESOLVED))
        again, queue2 = self.run_queue(F.access_decisions())
        self.assertEqual((digest(again), queue2), (digest(first), queue))
        self.assertEqual(A.queue_ocr(self.SCANS[0], F.access_decisions(), queue2)["queued"], 0)
        self.assertEqual(len(queue2), 5)


class TestR31_14(unittest.TestCase):
    """R31.14 A one-clause quote grant never opens whole-document redistribution."""

    def test_a_original(self):
        doc, d = F.conditions_doc(), F.access_decisions()
        got = A.quote(doc, doc["authorised"]["span"], d)
        self.assertEqual(got["text"], "Clause 4.2 Bid security of INR 50000 is required.")
        self.assertEqual(got["attribution"]["url"], G.ORIGIN + F.FILES["C1"][0])
        with self.assertRaises(Rejected) as refused:
            A.expose_document("C1", d)
        self.assertEqual((refused.exception.reason, refused.exception.detail["grant"]),
                         ("redistribution_pending", "no_grant"))

    def test_b_changed(self):
        doc, d = F.conditions_doc(), F.access_decisions()
        start, _ = doc["authorised"]["span"]
        extended = (start, doc["text"].index("90 days.") + len("90 days."))
        with self.assertRaises(Rejected) as refused:
            A.quote(doc, extended, d)
        self.assertEqual(refused.exception.reason, "excerpt_beyond_clause")
        with self.assertRaises(Rejected) as blocked:
            A.expose_document("C1", d)
        self.assertEqual(blocked.exception.reason, "redistribution_pending")
        self.assertEqual(A.quote(doc, doc["authorised"]["span"], d)["text"],
                         "Clause 4.2 Bid security of INR 50000 is required.")

    def test_a_replay(self):
        doc = F.conditions_doc()
        first = A.quote(doc, doc["authorised"]["span"], F.access_decisions())
        with self.assertRaises(Rejected):
            A.quote(doc, (doc["authorised"]["span"][0], len(doc["text"])), F.access_decisions())
        self.assertEqual(digest(A.quote(doc, doc["authorised"]["span"], F.access_decisions())), digest(first))


class TestR31_15(unittest.TestCase):
    """R31.15 A login page keeps the file listed with a visible restriction and is never parsed."""

    ITEMS = [{"ref": "DRG-01", "expected_type": "application/pdf", "access": "listed"},
             {"ref": "DRG-21", "expected_type": "application/pdf", "access": "listed"}]

    def run_responses(self, second_body, second_type="application/pdf"):
        calls = []

        def parse(body):
            calls.append(len(body))
            return read(body)[1]
        bodies = [(F.drawing("Site plan"), "application/pdf"), (second_body, second_type)]
        outcomes = [A.accept_response(item, 200, {"content-type": ctype}, body, parse)
                    for item, (body, ctype) in zip(self.ITEMS, bodies)]
        return outcomes, calls

    def test_a_original(self):
        outcomes, calls = self.run_responses(F.drawing("General arrangement"))
        self.assertEqual([(o["ref"], o["state"], o["access"], o["pages"]) for o in outcomes],
                         [("DRG-01", "parsed", "retrieved", 1), ("DRG-21", "parsed", "retrieved", 1)])
        self.assertEqual(len(calls), 2)

    def test_b_changed(self):
        base, _ = self.run_responses(F.drawing("General arrangement"))
        outcomes, calls = self.run_responses(F.LOGIN_FORM, "text/html")
        self.assertEqual([o["ref"] for o in outcomes], ["DRG-01", "DRG-21"])
        held = outcomes[1]
        self.assertEqual((held["state"], held["access"], held["parsed"], held["status"]),
                         ("restricted", "login_required", False, 200))
        self.assertEqual(len(calls), 1)
        self.assertEqual(outcomes[0], base[0])
        mislabelled, calls2 = self.run_responses(F.LOGIN_FORM, "application/pdf")
        self.assertEqual((mislabelled[1]["access"], len(calls2)), ("login_required", 1))

    def test_a_replay(self):
        first, _ = self.run_responses(F.drawing("General arrangement"))
        self.run_responses(F.LOGIN_FORM, "text/html")
        again, calls = self.run_responses(F.drawing("General arrangement"))
        self.assertEqual((digest(again), len(calls)), (digest(first), 2))


class TestGroupR31_3(unittest.TestCase):
    """R31-3 A link-only grant publishes the official link but authorises no local text extraction."""

    def scenario(self):
        d = F.access_decisions()
        queue = []
        scan = {"file": "K1", "url": G.ORIGIN + F.FILES["K1"][0], "pages": 2, "legible": True}
        return d, A.entry("K1", d), A.queue_ocr(scan, d, queue), queue

    def test_group(self):
        d, entry, ocr, queue = self.scenario()
        link = d[("K1", "link")]
        self.assertEqual((link["status"], link["manifest"]["official_url"]), ("allow", G.ORIGIN + F.FILES["K1"][0]))
        self.assertEqual((entry["retrieval"], entry["extraction"]), ("blocked:no_grant", "blocked:no_grant"))
        with self.assertRaises(Rejected) as refused:
            A.extract_text("K1", F.drawing("Annexure K"), d)
        self.assertEqual(refused.exception.reason, "extraction_not_permitted")
        self.assertEqual((ocr["queued"], ocr["reason"], queue), (0, "no_grant", []))
        self.assertEqual(A.extract_text("D1", F.drawing("Site plan"), d)[0][0], "Title block: Site plan")
        again = self.scenario()
        self.assertEqual(digest([again[1], again[2], again[3]]), digest([entry, ocr, queue]))


if __name__ == "__main__":
    unittest.main()
