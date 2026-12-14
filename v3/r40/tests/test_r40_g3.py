"""R40 group 3 (cost controls): A, B and A-prime runs on synthetic streams, files, pages, attempts and worker slots."""
import tempfile
import unittest

from v3.r40 import costs as C
from v3.r40.core import PrivateRecord, Rejected, digest, no_send

INV, COR = "bsbccl:invitation", "bsbccl:correction"
DAY = "2026-12-14"
F1, F2 = b"%PDF-1.7 synthetic notice\n" + bytes(974), b"%PDF-1.7 synthetic corrigendum\n" + bytes(369)
V1 = [b"page 1 synthetic invitation", b"page 2 synthetic schedule", b"page 3 synthetic BOQ"]
V2 = [V1[0], b"page 2 synthetic schedule, package 02 extended", V1[2]]


def cpu(page):
    return 100 + len(page)  # injected synthetic meter: deterministic milliseconds per page


def ok():
    return "ok"


def failed():
    return "failed"


class TestR40_11(unittest.TestCase):
    """R40.11 Each retry adds one request and the bytes it actually transferred to its channel."""

    def ledger(self):
        ledger = C.TransferLedger()
        C.with_retries(ledger, COR, [C.response(400)])
        return ledger

    def test_a_original(self):
        ledger = self.ledger()
        self.assertEqual(C.with_retries(ledger, INV, [C.response(1000, stop_after=0), C.response(1000)]), 1000)
        self.assertEqual(ledger.totals()[INV], {"requests": 2, "bytes": 1000})
        self.assertEqual([a["outcome"] for a in ledger.attempts[1:]], ["interrupted", "complete"])

    def test_b_changed(self):
        ledger = self.ledger()
        sibling = dict(ledger.totals()[COR])
        with self.assertRaises(Rejected) as bad:
            C.with_retries(ledger, INV, [C.response(1000, stop_after=0), C.response(1000, stop_after=512)])
        self.assertEqual(bad.exception.reason, "retries_exhausted")
        self.assertEqual(ledger.attempts[-1], {"channel": INV, "attempt": INV + "#2", "bytes": 512,
                                               "outcome": "interrupted"})
        self.assertEqual(ledger.totals()[INV], {"requests": 2, "bytes": 512})
        self.assertEqual(ledger.totals()[COR], sibling)

    def test_a_replay(self):
        def run():
            ledger = self.ledger()
            C.with_retries(ledger, INV, [C.response(1000, stop_after=0), C.response(1000)])
            return ledger
        first = run()
        self.test_b_changed()  # B in between: A' must not see it
        again = run()
        self.assertEqual(digest(again.attempts), digest(first.attempts))
        self.assertEqual(len(again.attempts), 3)


class TestR40_12(unittest.TestCase):
    """R40.12 Expired files leave retained storage but never reduce the volume originally collected."""

    def account(self):
        acc = C.StorageAccount()
        acc.put("notice-01", F1, "2027-01-01T00:00:00Z")
        acc.put("notice-02", F1, "2026-12-20T00:00:00Z")  # second reference to the same bytes
        acc.put("corrigendum-02", F2, "2026-12-31T00:00:00Z")
        return acc

    def test_a_original(self):
        self.assertEqual(self.account().report(DAY + "T12:00:00Z"),
                         {"intake_bytes": 2400, "intake_files": 3, "retained_bytes": 1400, "retained_objects": 2,
                          "expired_objects": 0})

    def test_b_changed(self):
        acc = self.account()
        acc.expire("corrigendum-02", DAY + "T00:00:00Z")
        got = acc.report(DAY + "T12:00:00Z")
        self.assertEqual(got, {"intake_bytes": 2400, "intake_files": 3, "retained_bytes": 1000, "retained_objects": 1,
                               "expired_objects": 1})
        acc.expire("notice-02", DAY + "T00:00:00Z")  # not the last reference: shared file stays retained
        self.assertEqual(acc.report(DAY + "T12:00:00Z")["retained_bytes"], 1000)
        self.assertFalse(acc.put("notice-01", F1, "2027-01-01T00:00:00Z"))
        with self.assertRaises(Rejected):
            acc.put("notice-01", F2, "2027-01-01T00:00:00Z")

    def test_a_replay(self):
        first = self.account()
        self.test_b_changed()  # B in between: A' must not see it
        again = self.account()
        self.assertFalse(again.put("notice-02", F1, "2026-12-20T00:00:00Z"))  # replayed intake adds nothing
        self.assertEqual(digest(again.report(DAY + "T12:00:00Z")), digest(first.report(DAY + "T12:00:00Z")))


class TestR40_13(unittest.TestCase):
    """R40.13 An unchanged notice replayed under another URL adds no OCR pages to the changed revision."""

    def account(self):
        acc = C.OcrAccount(cpu)
        first = acc.process("bsbccl-nit04-2026", "https://bsbccl.invalid/notice.pdf", V1)
        changed = acc.process("bsbccl-nit04-2026", "https://bsbccl.invalid/notice.pdf?v=2", V2)
        return acc, first, changed

    def test_a_original(self):
        acc, first, changed = self.account()
        self.assertEqual(acc.totals[first], {"pages": 3, "cpu_ms": 300 + sum(map(len, V1)), "cache_hits": 0})
        self.assertEqual(acc.totals[changed], {"pages": 1, "cpu_ms": 100 + len(V2[1]), "cache_hits": 2})

    def test_b_changed(self):
        acc, first, changed = self.account()
        before = dict(acc.totals[first])
        again = acc.process("bsbccl-nit04-2026", "https://mirror.bsbccl.invalid/files/notice-copy.pdf", V2)
        self.assertEqual(again, changed)  # same bytes, same revision, whatever the URL
        self.assertEqual(acc.totals[changed], {"pages": 1, "cpu_ms": 100 + len(V2[1]), "cache_hits": 5})
        self.assertEqual(sum(t["pages"] for t in acc.totals.values()), 4)
        self.assertEqual(acc.totals[first], before)
        self.assertEqual(len(acc.retrievals), 3)

    def test_a_replay(self):
        a1 = self.account()[0]
        self.test_b_changed()  # B in between: A' must not see it
        a2 = self.account()[0]
        self.assertEqual(digest(a2.totals), digest(a1.totals))
        self.assertEqual(len(a2.totals), 2)


class TestR40_14(unittest.TestCase):
    """R40.14 Failed simulated attempts still use revision and daily allowances; the spend ceiling stays zero."""

    def test_a_original(self):
        with no_send() as calls:
            ledger = C.AssistLedger()
            self.assertEqual(ledger.attempt("rev-2", DAY, ok), "ok")
        self.assertEqual(ledger.state("rev-2", DAY), {"revision": {"used": 1, "allowed": 2},
                                                      "day": {"used": 1, "allowed": 10}, "spent_inr": 0,
                                                      "ceiling_inr": 0})
        self.assertEqual(calls, {})

    def test_b_changed(self):
        with no_send() as calls:
            ledger = C.AssistLedger()
            self.assertEqual(ledger.attempt("rev-2", DAY, failed), "failed")
            self.assertEqual(ledger.attempt("rev-2", DAY, ok), "ok")
            with self.assertRaises(Rejected) as spent:
                ledger.attempt("rev-2", DAY, ok)
            with self.assertRaises(Rejected) as priced:
                ledger.attempt("rev-1", DAY, ok, quote_inr=1)
        self.assertEqual((spent.exception.reason, priced.exception.reason),
                         ("revision_allowance_exhausted", "spend_ceiling"))
        self.assertEqual(ledger.state("rev-2", DAY), {"revision": {"used": 2, "allowed": 2},
                                                      "day": {"used": 2, "allowed": 10}, "spent_inr": 0,
                                                      "ceiling_inr": 0})
        self.assertEqual(ledger.state("rev-1", DAY)["revision"], {"used": 0, "allowed": 2})  # sibling untouched
        self.assertEqual((C.AssistLedger().ceiling_inr, calls), (0, {}))

    def test_a_replay(self):
        first = C.AssistLedger()
        first.attempt("rev-2", DAY, ok)
        self.test_b_changed()  # B in between: A' must not see it
        again = C.AssistLedger()
        again.attempt("rev-2", DAY, ok)
        self.assertEqual(digest(again.attempts), digest(first.attempts))
        self.assertEqual(len(again.attempts), 1)


class TestR40_15(unittest.TestCase):
    """R40.15 With the optional OCR quota spent, notice and amendment checks are still admitted."""

    JOBS = [{"id": "ocr-1", "queue": "ocr", "pages": 2}, {"id": "ocr-2", "queue": "ocr", "pages": 2},
            {"id": "ocr-3", "queue": "ocr", "pages": 2}, {"id": "notice-1", "queue": "notice"},
            {"id": "amendment-1", "queue": "amendment"}]

    def run_jobs(self, **kw):
        pool = C.WorkerPool(**kw)
        return pool, [[job["id"], pool.admit(job)] for job in self.JOBS]

    def test_a_original(self):
        _, log = self.run_jobs()
        self.assertEqual(log, [["ocr-1", "admitted"], ["ocr-2", "admitted"], ["ocr-3", "waiting:reserved_for_core"],
                               ["notice-1", "admitted"], ["amendment-1", "admitted"]])

    def test_b_changed(self):
        _, first = self.run_jobs()
        pool, log = self.run_jobs(ocr_used=6)
        self.assertEqual(log[:3], [[f"ocr-{n}", "paused:optional_budget_exhausted"] for n in (1, 2, 3)])
        self.assertEqual(log[4], ["amendment-1", "admitted"])
        self.assertEqual(log[3], first[3])  # sibling notice check unchanged
        self.assertEqual((sorted(pool.running), pool.paused), (["amendment-1", "notice-1"], ["ocr-1", "ocr-2", "ocr-3"]))

    def test_a_replay(self):
        first = self.run_jobs()[1]
        self.test_b_changed()  # B in between: A' must not see it
        pool, again = self.run_jobs()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(pool.admit(self.JOBS[0]), "running")  # a repeated admission does not run twice
        self.assertEqual(len(pool.running), 4)


class TestGroupR40_3(unittest.TestCase):
    """R40-3 Spent optional OCR and model allowances do not stop basic notice and amendment collection."""

    def scenario(self, root):
        with no_send() as calls:
            pool = C.WorkerPool(ocr_used=6)
            transfers, storage, ocr, assist = C.TransferLedger(), C.StorageAccount(), C.OcrAccount(cpu), C.AssistLedger()
            assist.attempt("rev-2", DAY, failed)
            assist.attempt("rev-2", DAY, failed)
            decisions, refused = {}, None
            for job in TestR40_15.JOBS:
                decisions[job["id"]] = pool.admit(job)
                if decisions[job["id"]] != "admitted":
                    continue
                if job["queue"] == "ocr":
                    ocr.process("bsbccl-nit04-2026", "https://bsbccl.invalid/n.pdf", V2)
                    continue
                body = F1 if job["queue"] == "notice" else F2
                size = C.with_retries(transfers, f"bsbccl:{job['queue']}", [C.response(len(body))])
                storage.put(job["id"], body[:size], "2027-01-01T00:00:00Z")
            try:
                assist.attempt("rev-2", DAY, ok)
            except Rejected as exc:
                refused = exc.reason
            result = {"decisions": decisions, "transfers": transfers.totals(), "storage": storage.report(DAY + "T12:00:00Z"),
                      "ocr_pages": sum(t["pages"] for t in ocr.totals.values()), "assist_refused": refused,
                      "assist": assist.state("rev-2", DAY), "outbound": calls}
        rec = PrivateRecord(root)
        wrote = (rec.write("r40-3-diff", result),
                 rec.write("r40-3-review", {"check": "R40-3", "result": digest(result), "reviewer": "pending"}))
        return result, wrote

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            result, wrote = self.scenario(root)
            self.assertEqual(result["decisions"], {"ocr-1": "paused:optional_budget_exhausted",
                                                   "ocr-2": "paused:optional_budget_exhausted",
                                                   "ocr-3": "paused:optional_budget_exhausted",
                                                   "notice-1": "admitted", "amendment-1": "admitted"})
            self.assertEqual(result["transfers"], {"bsbccl:notice": {"requests": 1, "bytes": 1000},
                                                   "bsbccl:amendment": {"requests": 1, "bytes": 400}})
            self.assertEqual((result["storage"]["intake_bytes"], result["storage"]["retained_objects"]), (1400, 2))
            self.assertEqual((result["ocr_pages"], result["assist_refused"]), (0, "revision_allowance_exhausted"))
            self.assertEqual((result["assist"]["spent_inr"], result["assist"]["ceiling_inr"], result["outbound"]),
                             (0, 0, {}))
            self.assertEqual(wrote, (True, True))
            again, rewrote = self.scenario(root)
            self.assertEqual(digest(again), digest(result))
            self.assertEqual(rewrote, (False, False))


if __name__ == "__main__":
    unittest.main()
