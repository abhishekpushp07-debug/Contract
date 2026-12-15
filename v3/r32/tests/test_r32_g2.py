"""R32 group 2 (format checks): A, B and A-prime runs on synthetic signatures and a bounded worker."""
import unittest

from inspection.limits import Budget
from inspection.report import _inspect

from v3.r32 import fixtures as F
from v3.r32 import formats as M
from v3.r32.core import digest, sha
from v3.r32.worker import BoundedWorker


def occ(oid, name, data):
    return dict(id=oid, name=name, data=data)


class Readers:
    """Counting stand-ins for document readers; records which bytes each one received."""

    def __init__(self):
        self.calls = []

    def table(self):
        def reader(kind):
            def read(data):
                self.calls.append((kind, sha(data)))
                return dict(kind=kind, bytes=len(data))
            return read
        return {k: reader(k) for k in ("pdf_text", "workbook", "archive", "drawing")}


class TestR32_06(unittest.TestCase):
    """R32.06 Workbook bytes under a .pdf name are isolated before any reader is chosen."""

    def run_original(self):
        return M.admit(occ("occ-boq", "rates.xlsx", F.rates_xlsx()))

    def test_a_original(self):
        decision = self.run_original()
        self.assertEqual((decision["outcome"], decision["reader"]), ("accepted", "workbook"))
        self.assertEqual((decision["declared"], decision["observed"]), ("xlsx", "xlsx"))
        self.assertEqual(decision["signature"], "504b030414000000")

    def test_b_changed(self):
        base = self.run_original()
        renamed = M.admit(occ("occ-boq", "rates.pdf", F.rates_xlsx()))
        self.assertEqual((renamed["outcome"], renamed["reason"]), ("isolated", "signature_mismatch"))
        self.assertEqual((renamed["declared"], renamed["observed"], renamed["reader"]), ("pdf", "xlsx", None))
        self.assertEqual(renamed["sha256"], base["sha256"])
        # The existing inspection module independently reports the same mismatch.
        report = _inspect(F.rates_xlsx(), "rates.pdf", "application/pdf", Budget({}), 1)
        self.assertIn("extension_mismatch", report["warnings"])
        # Sibling: a real PDF with a .pdf name is still accepted for the PDF reader.
        sibling = M.admit(occ("occ-nit", "nit.pdf", F.plain_pdf(2)))
        self.assertEqual((sibling["outcome"], sibling["reader"]), ("accepted", "pdf_text"))

    def test_a_replay(self):
        first = self.run_original()
        M.admit(occ("occ-boq", "rates.pdf", F.rates_xlsx()))
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR32_07(unittest.TestCase):
    """R32.07 An encrypted attachment is locked on its own while the others proceed."""

    def packet(self, corrigendum):
        return [occ("occ-nit", "nit.pdf", F.plain_pdf(2)), occ("occ-cor", "corrigendum.pdf", corrigendum),
                occ("occ-boq", "boq.xlsx", F.rates_xlsx())]

    def run_original(self, corrigendum=None):
        readers = Readers()
        results = M.dispatch(self.packet(corrigendum or F.plain_pdf(1)), readers.table())
        return results, readers

    def test_a_original(self):
        results, readers = self.run_original()
        self.assertEqual([r["outcome"] for r in results], ["accepted"] * 3)
        self.assertEqual([k for k, _ in readers.calls], ["pdf_text", "pdf_text", "workbook"])

    def test_b_changed(self):
        base, _ = self.run_original()
        results, readers = self.run_original(corrigendum=F.encrypted_pdf())
        locked = results[1]
        self.assertEqual((locked["occurrence"], locked["outcome"], locked["reason"]),
                         ("occ-cor", "locked", "encrypted_pdf"))
        self.assertNotIn("result", locked)
        self.assertEqual(readers.calls, [("pdf_text", sha(F.plain_pdf(2))), ("workbook", sha(F.rates_xlsx()))])
        # Siblings: the other two attachments have exactly the original decisions and results.
        self.assertEqual([results[0], results[2]], [base[0], base[2]])
        protected = M.admit(occ("occ-zip", "drawings.zip", F.PROTECTED))
        self.assertEqual((protected["outcome"], protected["reason"]), ("locked", "password_protected"))

    def test_a_replay(self):
        first, _ = self.run_original()
        self.run_original(corrigendum=F.encrypted_pdf())
        again, readers = self.run_original()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(readers.calls), 3)


class TestR32_08(unittest.TestCase):
    """R32.08 An executable disguised as a drawing never reaches a document reader."""

    def run_original(self, plan=None):
        readers = Readers()
        packet = [occ("occ-dwg", "site-plan.dwg", plan or F.drawing()), occ("occ-nit", "nit.pdf", F.plain_pdf(1))]
        return M.dispatch(packet, readers.table()), readers

    def test_a_original(self):
        results, readers = self.run_original()
        self.assertEqual([(r["outcome"], r["reader"]) for r in results],
                         [("accepted", "drawing"), ("accepted", "pdf_text")])
        self.assertEqual(readers.calls[0], ("drawing", sha(F.drawing())))

    def test_b_changed(self):
        base, _ = self.run_original()
        results, readers = self.run_original(plan=F.inert_executable())
        disguised = results[0]
        self.assertEqual((disguised["outcome"], disguised["reason"], disguised["observed"]),
                         ("quarantined", "executable_signature", "pe_executable"))
        self.assertEqual((disguised["declared"], disguised["reader"]), ("dwg", None))
        self.assertNotIn("drawing", [k for k, _ in readers.calls])
        self.assertNotIn(sha(F.inert_executable()), [s for _, s in readers.calls])
        # Sibling: the PDF beside it is read exactly as before.
        self.assertEqual(results[1], base[1])

    def test_a_replay(self):
        first, _ = self.run_original()
        self.run_original(plan=F.inert_executable())
        again, readers = self.run_original()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(readers.calls), 2)


class TestR32_09(unittest.TestCase):
    """R32.09 A parser over its page, memory or time limit leaves the worker free for the next job."""

    def run_original(self, worker=None):
        worker = worker or BoundedWorker(slots=1)
        return worker, worker.run("pdf_pages", F.plain_pdf(5))

    def test_a_original(self):
        worker, result = self.run_original()
        self.assertEqual((result["outcome"], result["pages_opened"]), ("done", 5))
        self.assertEqual(worker.busy, 0)

    def test_b_changed(self):
        worker, _ = self.run_original()
        capped = worker.run("pdf_pages", F.plain_pdf(5), pages=4)  # cap one below the page count
        self.assertEqual((capped["outcome"], capped["reason"], capped["pages_opened"]),
                         ("limit", "pages_limit", 4))
        self.assertEqual(worker.busy, 0)
        nxt = worker.run("pdf_pages", F.plain_pdf(2))
        self.assertEqual((nxt["outcome"], nxt["pages_opened"]), ("done", 2))
        memory = worker.run("synthetic_grow", b"", memory_bytes=512 * 2**20)
        self.assertEqual((memory["outcome"], memory["reason"]), ("limit", "memory_limit"))
        slow = worker.run("synthetic_spin", b"", seconds=0.5)
        self.assertEqual((slow["outcome"], slow["reason"]), ("limit", "time_limit"))
        # Sibling: after every limit the same slot runs the next job normally.
        after = worker.run("pdf_pages", F.plain_pdf(5))
        self.assertEqual((after["outcome"], after["pages_opened"], worker.busy), ("done", 5, 0))
        self.assertEqual([e["reason"] for e in worker.log],
                         [None, "pages_limit", None, "memory_limit", "time_limit", None])

    def test_a_replay(self):
        _, first = self.run_original()
        # B on a separate worker: the page cap stops the parser.
        w = BoundedWorker(slots=1)
        self.assertEqual(w.run("pdf_pages", F.plain_pdf(5), pages=4)["reason"], "pages_limit")
        # Fresh replay of the untouched original.
        worker, again = self.run_original()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(worker.log), 1)


class TestR32_10(unittest.TestCase):
    """R32.10 An unknown container is reported as unsupported next to its file occurrence."""

    def run_original(self, drawings=None):
        packet = [occ("occ-zip", "drawings.zip", drawings or F.archive([("plan.dwg", F.drawing())])),
                  occ("occ-nit", "nit.pdf", F.plain_pdf(1))]
        return [M.admit(o) for o in packet]

    def test_a_original(self):
        results = self.run_original()
        self.assertEqual([(r["outcome"], r["reader"]) for r in results],
                         [("accepted", "archive"), ("accepted", "pdf_text")])

    def test_b_changed(self):
        base = self.run_original()
        results = self.run_original(drawings=F.seven_zip())
        unknown = results[0]
        self.assertEqual((unknown["occurrence"], unknown["name"], unknown["outcome"], unknown["reason"]),
                         ("occ-zip", "drawings.zip", "unsupported", "unrecognised_signature"))
        self.assertEqual((unknown["declared"], unknown["observed"], unknown["signature"]),
                         ("zip", "unknown", "377abcaf271c0004"))
        self.assertEqual(unknown["sha256"], sha(F.seven_zip()))
        # Sibling: the PDF occurrence keeps its original decision.
        self.assertEqual(results[1], base[1])

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(drawings=F.seven_zip())
        self.assertEqual(digest(self.run_original()), digest(first))


class TestGroupR32_2(unittest.TestCase):
    """R32-2 Files whose name disagrees with their leading bytes never reach a reader."""

    def scenario(self):
        readers = Readers()
        packet = [occ("occ-1", "boq.pdf", F.rates_xlsx()), occ("occ-2", "layout.dwg", F.inert_executable()),
                  occ("occ-3", "nit.pdf", F.plain_pdf(2)), occ("occ-4", "rates.xlsx", F.rates_xlsx())]
        return M.dispatch(packet, readers.table()), readers

    def test_group_check(self):
        results, readers = self.scenario()
        self.assertEqual([(r["occurrence"], r["outcome"], r["reason"]) for r in results], [
            ("occ-1", "isolated", "signature_mismatch"), ("occ-2", "quarantined", "executable_signature"),
            ("occ-3", "accepted", None), ("occ-4", "accepted", None)])
        self.assertEqual([k for k, _ in readers.calls], ["pdf_text", "workbook"])
        again, readers2 = self.scenario()
        self.assertEqual(digest(again), digest(results))
        self.assertEqual(readers2.calls, readers.calls)


if __name__ == "__main__":
    unittest.main()
