"""R35 exit (offline stand-in): deterministic extraction with paid AI off, test-counter caps, quality by file class."""
import tempfile
import unittest
from pathlib import Path

from v3.r35 import audit as Q
from v3.r35 import fixtures as F
from v3.r35 import spend as S
from v3.r35 import triage as T
from v3.r35.bundle import extract_bundle
from v3.r35.core import Ledger, Rejected, digest, dispatch
from v3.r35.eligibility import Eligibility
from v3.r35.limits import Allowances

DAY = "2026-11-30"
MIRROR_DAY = "2026-12-02"
AT = "2026-11-30T10:00:00Z"
REFERENCES = {  # synthetic, independently keyed reference values
    ("notice.pdf", "closing_date"): "30/11/2026 15:00", ("notice.pdf", "emd"): "INR 1,25,000.50",
    ("notice.pdf", "bid_amount"): "INR 4.523 crore", ("hindi-scan.pdf", "closing_date"): "३०/११/२०२६ १५:००",
    ("hindi-scan.pdf", "emd"): "₹१,२५,०००.५०", ("boq.xlsx", "boq_rate"): "INR 1,250.50"}


def editions(book, source, count, hour=1):
    for i in range(count):  # all observed during 2026-11-30 IST
        book.observe(F.edition(notice="%s-%03d" % (source, i), source=source,
                               observed_at="2026-11-30T%02d:%02d:00Z" % (hour + i // 60, i % 60)))


def run_exit(folder):
    root = Path(folder)
    bundle = F.bundle_zip([("notice.pdf", F.notice_pdf()), ("hindi-scan.pdf", F.hindi_scan_pdf(2)),
                           ("boq.xlsx", F.boq_xlsx())])
    extracted = extract_bundle(bundle)

    # Paid AI off: default configuration closes routing, approval, rights and money at once.
    excerpt = dict(revision="hindi-scan.pdf", pages=extracted["hindi-scan.pdf"]["ocr_pages"], fields=["emd"])
    gate = T.paid_gate(excerpt, None, None, AT)
    record = S.CostRecord(str(root / "cost.db"))
    hold = record.hold("X1", "hindi-scan.pdf", 50, {}, allowance=True)
    try:
        dispatch(lambda request: "ok", excerpt)
        refused = None
    except Rejected as error:
        refused = error.reason
    queue = T.ReviewQueue(str(root / "review.db"))
    for name, item in sorted(extracted.items()):
        for field, value in sorted(item["fields"].items()):
            if value is None:
                queue.add(name, field, [], "no_deterministic_reading")

    # Source and service caps with test counters.
    book = Eligibility(str(root / "eligible.db"))
    editions(book, "S1", 6)
    editions(book, "S2", 94, hour=3)
    caps = Allowances(str(root / "caps.db"))
    caps.load_day(book.day_counts(DAY))
    six = caps.reserve("S1-r000", "S1", DAY, AT)
    mirror = dict(day=MIRROR_DAY, sources={"S4": 100, "S5": 100}, service=100)  # one set of 100 seen twice
    caps.load_day(mirror)
    distinct = [caps.reserve("M-%03d" % i, "S4" if i < 10 else "S5", MIRROR_DAY, AT)["reason"] for i in range(16)]

    # Quality by file class with uncertain facts withheld.
    rows = []
    for (name, field), expected in sorted(REFERENCES.items()):
        item = extracted[name]
        rows.append(dict(sample=name, field=field, expected=expected, observed=item["fields"][field],
                         file_class=item["file_class"], locale="hi-IN" if name.startswith("hindi") else "en-IN"))
    (root / "audit").mkdir(exist_ok=True)
    audit, written = Q.freeze_audit(root / "audit", DAY, rows)
    classes = Q.release(audit)
    return dict(extracted=extracted, gate=gate, hold=hold, refused=refused, queue=queue.rows(),
                cost=record.rows(), counts=book.day_counts(DAY), six=six, distinct=distinct,
                usage=caps.usage(MIRROR_DAY), classes={f: c["state"] for f, c in classes.items()},
                quality=Q.by_file_class(audit, classes)), written


class TestExitR35(unittest.TestCase):
    """R35 exit: paid AI off, caps verified with counters, measured quality per file class, uncertain withheld."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def folder(self, name):
        path = Path(self.tmp.name) / name
        path.mkdir(exist_ok=True)
        return path

    def test_exit(self):
        got, written = run_exit(self.folder("first"))
        self.assertTrue(written)
        # Deterministic extraction (native text, workbook cells); the scan stays unresolved, never sent anywhere.
        self.assertEqual(got["extracted"]["notice.pdf"]["fields"],
                         dict(closing_date="30/11/2026 15:00 IST", emd="INR 1,25,000.50", bid_amount="INR 4,52,30,000"))
        self.assertEqual(got["extracted"]["boq.xlsx"]["fields"], dict(boq_rate="INR 1250.50"))
        self.assertEqual(got["extracted"]["hindi-scan.pdf"]["routes"], ["ocr", "ocr"])
        self.assertEqual(got["gate"]["reasons"],
                         ["model_routing_off", "paid_approval_missing", "processing_rights_missing"])
        self.assertEqual((got["hold"]["state"], got["hold"]["reason"]), ("denied", "spend_ceiling_zero"))
        self.assertEqual(got["refused"], "paid_ai_off")
        self.assertEqual([(r[0], r[1]) for r in got["queue"]], [("hindi-scan.pdf", "bid_amount"),
                                                                 ("hindi-scan.pdf", "closing_date"),
                                                                 ("hindi-scan.pdf", "emd")])
        self.assertEqual(got["cost"], [("X1", None, "hindi-scan.pdf", 50, "denied", "spend_ceiling_zero",
                                        "not_dispatched")])
        # Caps: six eligible allow zero; one hundred distinct allow fifteen, then the service cap holds.
        self.assertEqual((got["counts"]["sources"], got["counts"]["service"]), ({"S1": 6, "S2": 94}, 100))
        self.assertEqual(got["six"], dict(reserved=False, new=False, reason="source_cap_reached", cap=0))
        self.assertEqual(got["distinct"], [None] * 15 + ["service_cap_reached"])
        self.assertEqual(got["usage"]["service"], dict(eligible=100, reserved=15, cap=15))
        # Quality per file class; uncertain facts withheld; every class released (no wrong critical figure).
        self.assertEqual(got["classes"], dict(bid_amount="released", boq_rate="released", closing_date="released",
                                              emd="released"))
        quality = got["quality"]
        self.assertEqual({k: (v["accuracy"], v["wrong"], v["withheld"]) for k, v in quality.items()},
                         {"pdf-digital": ("3/3", 0, 0), "pdf-scan": ("0/2", 0, 2), "xlsx": ("1/1", 0, 0)})
        self.assertEqual(quality["pdf-scan"]["published"], {})
        self.assertEqual(quality["pdf-digital"]["published"]["notice.pdf:bid_amount"], "INR 45230000")
        # Rollback: routing is already off and ordinary extraction remains available.
        self.assertIn("model_routing_off", got["gate"]["reasons"])
        # Replay: identical digest in a fresh folder; same folder writes nothing twice.
        ledger = Ledger(Path(self.tmp.name) / "review.jsonl")
        self.assertTrue(ledger.record("review", "R35-exit", dict(original=digest(got))))
        again, _ = run_exit(self.folder("second"))
        self.assertEqual(digest(again), digest(got))
        same, rewritten = run_exit(self.folder("first"))
        self.assertFalse(rewritten)
        self.assertEqual((len(same["cost"]), len(same["queue"])), (1, 3))
        self.assertEqual(same["distinct"], ["already_reserved"] * 15 + ["service_cap_reached"])
        self.assertEqual(same["usage"], got["usage"])  # the replay never enlarges any allowance
        self.assertEqual((same["quality"], same["extracted"]), (got["quality"], got["extracted"]))
        self.assertFalse(ledger.record("review", "R35-exit", dict(original=digest(again))))


if __name__ == "__main__":
    unittest.main()
