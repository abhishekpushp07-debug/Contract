"""R35 group 5 (quality audit): A, B and A-prime runs on a synthetic permission-cleared sample."""
import tempfile
import unittest
from pathlib import Path

from v3.r35 import audit as Q
from v3.r35 import fixtures as F
from v3.r35.core import Ledger, Rejected, diff, digest
from v3.r35.triage import route_pages

AT = "2026-11-30T10:00:00Z"
CANDIDATES = [
    dict(sample="S-EN-1", file_class="pdf-digital", extracted_by="pipeline",
         declared=dict(doc_type="digital", language="en")),
    dict(sample="S-HI-1", file_class="pdf-scan", extracted_by="pipeline",
         declared=dict(doc_type="scan", language="hi")),
    dict(sample="S-XL-1", file_class="xlsx", extracted_by="pipeline",
         declared=dict(doc_type="digital", language="en")),
]
REFERENCES = [
    F.reference("S-EN-1", "closing_date", "30/11/2026 15:00"),
    F.reference("S-EN-1", "emd", "INR 1,25,000.50"),
    F.reference("S-EN-1", "bid_amount", "INR 4,52,30,000"),
    F.reference("S-HI-1", "closing_date", "३०/११/२०२६ १५:००"),
    F.reference("S-HI-1", "emd", "₹१,२५,०००.५०"),
    F.reference("S-XL-1", "bid_amount", "INR 3,751.50"),
]


def grants(**overrides):
    out = {c["sample"]: F.grant(c["sample"]) for c in CANDIDATES}
    out.update(overrides)
    return out


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)


class TestR35_21(Case):
    """R35.21 Every frozen sample pairs a current processing grant with independently checked references."""

    def run_original(self, grant_map=None, references=REFERENCES):
        return Q.build_sample(CANDIDATES, grant_map or grants(), references, AT)

    def test_a_original(self):
        got = self.run_original()
        self.assertEqual([s["sample"] for s in got["samples"]], ["S-EN-1", "S-HI-1", "S-XL-1"])
        self.assertEqual(got["excluded"], [])
        self.assertEqual(got["samples"][1]["grant"], "GRANT-S-HI-1")
        self.assertEqual(got["samples"][1]["checkers"], ["checker-b"])
        self.assertEqual(got["samples"][1]["references"]["emd"], "₹१,२५,०००.५०")

    def test_b_changed(self):
        base = self.run_original()
        got = self.run_original(grants(**{"S-HI-1": F.grant("S-HI-1", until="2026-11-01T00:00:00Z")}))
        self.assertEqual(got["excluded"], [dict(sample="S-HI-1", reason="processing_grant_expired")])
        self.assertEqual([s["sample"] for s in got["samples"]], ["S-EN-1", "S-XL-1"])
        self.assertEqual([got["samples"][0], got["samples"][1]], [base["samples"][0], base["samples"][2]])
        self_checked = [dict(r, checker="pipeline") if r["sample"] == "S-XL-1" else r for r in REFERENCES]
        self.assertEqual(self.run_original(references=self_checked)["excluded"],
                         [dict(sample="S-XL-1", reason="reference_not_independent")])

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(grants(**{"S-HI-1": F.grant("S-HI-1", until="2026-11-01T00:00:00Z")}))
        again = self.run_original()
        self.assertEqual(again["digest"], first["digest"])


OUTCOMES = [dict(sample="S-EN-1", field="closing_date", state="match"),
            dict(sample="S-EN-1", field="emd", state="match"),
            dict(sample="S-EN-1", field="bid_amount", state="mismatch"),
            dict(sample="S-HI-1", field="closing_date", state="match"),
            dict(sample="S-HI-1", field="emd", state="unresolved")]


def frozen_samples(declared_hi=None):
    sample = Q.build_sample(CANDIDATES[:2], grants(), REFERENCES, AT)["samples"]
    sample[0]["routes"] = [r["route"] for r in route_pages(F.notice_pdf())]
    sample[1]["routes"] = [r["route"] for r in route_pages(F.hindi_scan_pdf())]
    if declared_hi:
        sample[1]["declared"] = declared_hi
    return sample


class TestR35_22(Case):
    """R35.22 Hindi scans and English digital documents keep separate counts and accuracy."""

    def run_original(self, declared_hi=None):
        return Q.stratify(frozen_samples(declared_hi), OUTCOMES)

    def test_a_original(self):
        got = self.run_original()
        self.assertEqual(got["strata"], {
            "digital/en": dict(samples=1, checked=3, correct=2, unresolved=0, accuracy="2/3"),
            "scan/hi": dict(samples=1, checked=2, correct=1, unresolved=1, accuracy="1/2")})
        self.assertEqual(got["label_conflicts"], [])

    def test_b_changed(self):
        base = self.run_original()
        got = self.run_original(dict(doc_type="digital", language="en"))  # Hindi scan mislabelled
        self.assertEqual(got["strata"], base["strata"])  # still two strata with their own counts
        self.assertEqual(got["label_conflicts"], [dict(sample="S-HI-1", declared="digital/en", observed="scan/hi")])
        self.assertEqual(got["strata"]["digital/en"]["samples"], 1)  # English stratum not inflated

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(dict(doc_type="digital", language="en"))
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR35_23(Case):
    """R35.23 A one-digit difference fails exact matching for amounts and dates."""

    def run_original(self, emd="₹1,25,000.50"):
        return [Q.exact_match("emd", emd, "INR 1,25,000.5"),
                Q.exact_match("bid_amount", "₹4.523 crore", "INR 4,52,30,000"),
                Q.exact_match("closing_date", "३०/११/२०२६ १५:००", "30/11/2026 15:00", "hi-IN")]

    def test_a_original(self):
        got = self.run_original()
        self.assertEqual([r["state"] for r in got], ["match", "match", "match"])
        self.assertEqual((got[0]["expected"], got[1]["expected"], got[2]["expected"]),
                         ("INR 125000.5", "INR 45230000", "2026-11-30T15:00"))

    def test_b_changed(self):
        base = self.run_original()
        got = self.run_original(emd="₹1,25,000.51")
        self.assertEqual(got[0], dict(field="emd", state="mismatch", expected="INR 125000.51",
                                      observed="INR 125000.5"))
        self.assertEqual(got[1:], base[1:])  # sibling comparisons unchanged
        self.assertEqual(Q.exact_match("closing_date", "30/11/2025", "30/11/2026")["state"], "mismatch")
        with self.assertRaises(Rejected):
            Q.exact_match("emd", "about INR 1 lakh", "INR 1,00,000")

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(emd="₹1,25,000.51")
        self.assertEqual(digest(self.run_original()), digest(first))


class FakeCPU:
    """R35.24 Deterministic CPU clock: local OCR of one page costs 40 ms; native reading is charged nothing."""

    def __init__(self):
        self.now = 0

    def __call__(self):
        return self.now

    def ocr(self, page):
        self.now += 40


class TestR35_24(Case):
    """R35.24 CPU time, OCR frequency and exception rate stay separately measurable for one sample."""

    def run_original(self, name, run="run-1", force=()):
        measures = Q.Measures(str(Path(self.tmp.name) / name))
        cpu = FakeCPU()
        row = measures.measure("S-EN-1", run, F.notice_pdf(scan_at=3), 5, 1, ocr=cpu.ocr, clock=cpu, force_ocr=force)
        other = measures.measure("S-HI-1", run, F.hindi_scan_pdf(), 2, 1, ocr=cpu.ocr, clock=cpu)
        return row, other, measures

    def test_a_original(self):
        row, _, measures = self.run_original("a.db")
        self.assertEqual((row["pages"], row["ocr_pages"], row["cpu_ms"], row["fields"], row["unresolved"]),
                         (6, 1, 40, 5, 1))
        report = measures.report("run-1")
        self.assertEqual((report["cpu_ms"], report["ocr"], report["exceptions"]),
                         (dict(total=80, per="sample", denominator=2), dict(pages=2, per="page", denominator=7),
                          dict(unresolved=2, per="field", denominator=7)))

    def test_b_changed(self):
        first, other, measures = self.run_original("b.db")
        cpu = FakeCPU()
        replay = measures.measure("S-EN-1", "run-2", F.notice_pdf(scan_at=3), 5, 1, ocr=cpu.ocr, clock=cpu,
                                  force_ocr=(1,))
        self.assertEqual((replay["ocr_pages"], replay["cpu_ms"]), (2, 80))
        self.assertEqual((replay["fields"], replay["unresolved"]), (first["fields"], first["unresolved"]))
        report = measures.report("run-2")
        self.assertEqual((report["ocr"]["pages"], report["ocr"]["denominator"]), (2, 6))
        self.assertEqual((report["exceptions"]["unresolved"], report["exceptions"]["denominator"]), (1, 5))
        self.assertEqual(measures.report("run-1")["ocr"], dict(pages=2, per="page", denominator=7))  # run-1 kept
        self.assertEqual(other["ocr_pages"], 1)  # sibling sample measured as before

    def test_a_replay(self):
        first = self.run_original("one.db")[:2]
        self.run_original("two.db", run="run-2", force=(1,))
        row, other, measures = self.run_original("three.db")
        self.assertEqual(digest((row, other)), digest(first))
        self.run_original("three.db")
        self.assertEqual(measures.report("run-1")["samples"], 2)  # no duplicate rows


ROWS = [dict(sample="S-EN-1", field="closing_date", expected="30/11/2026 15:00", observed="30/11/2026 15:00",
             file_class="pdf-digital"),
        dict(sample="S-EN-1", field="emd", expected="INR 1,25,000.50", observed="INR 1,25,000.50",
             file_class="pdf-digital"),
        dict(sample="S-EN-1", field="bid_amount", expected="INR 4,52,30,000", observed="INR 4,25,30,000",
             file_class="pdf-digital")]


class TestR35_25(Case):
    """R35.25 The dated audit keeps wrong answers and unresolved fields next to verified matches."""

    def run_original(self, folder, rows=ROWS):
        path = Path(self.tmp.name) / folder
        path.mkdir(exist_ok=True)
        return Q.freeze_audit(path, "2026-11-30", rows)

    def test_a_original(self):
        audit, written = self.run_original("a")
        self.assertTrue(written)
        self.assertEqual(audit["counts"], dict(match=2, mismatch=1, unresolved=0))
        wrong = [o for o in audit["outcomes"] if o["state"] == "mismatch"][0]
        self.assertEqual((wrong["expected"], wrong["observed"], wrong["observed_raw"]),
                         ("INR 45230000", "INR 42530000", "INR 4,25,30,000"))

    def test_b_changed(self):
        base, _ = self.run_original("base")
        cleared = [dict(r, observed=None) if r["field"] == "emd" else r for r in ROWS]
        with self.assertRaises(Rejected) as frozen:
            self.run_original("base", cleared)  # the dated audit cannot be rewritten
        self.assertEqual(frozen.exception.reason, "audit_already_frozen")
        audit, _ = self.run_original("b", cleared)
        emd = [o for o in audit["outcomes"] if o["field"] == "emd"][0]
        self.assertEqual((emd["state"], emd["expected"], emd["observed"]), ("unresolved", "INR 125000.5", None))
        self.assertEqual(audit["counts"], dict(match=1, mismatch=1, unresolved=1))
        keep = [o for o in audit["outcomes"] if o["field"] != "emd"]
        self.assertEqual(keep, [o for o in base["outcomes"] if o["field"] != "emd"])  # siblings preserved

    def test_a_replay(self):
        first, _ = self.run_original("one")
        self.run_original("two", [dict(r, observed=None) if r["field"] == "emd" else r for r in ROWS])
        again, written = self.run_original("one")
        self.assertEqual((again["digest"], written), (first["digest"], False))
        self.assertEqual(len(list((Path(self.tmp.name) / "one").iterdir())), 1)
        self.assertEqual(self.run_original("three")[0]["digest"], first["digest"])


GROUP_ROWS = ROWS[:2] + [
    dict(sample="S-HI-1", field="closing_date", expected="३०/११/२०२६ १५:००", observed="30/11/2026 15:00",
         file_class="pdf-scan", locale="hi-IN"),
    dict(sample="S-HI-1", field="emd", expected="₹१,२५,०००.५०", observed="INR 1,52,000.50", file_class="pdf-scan",
         locale="hi-IN"),
    dict(sample="S-XL-1", field="bid_amount", expected="INR 3,751.50", observed=None, file_class="xlsx"),
    dict(sample="S-XL-1", field="tender_fee", expected="INR 590", observed="INR 590", file_class="xlsx"),
]


class TestGroupR35_5(Case):
    """R35-5 A wrong critical figure blocks release of that field class."""

    def run_case(self, folder):
        path = Path(self.tmp.name) / folder
        path.mkdir()
        audit, _ = Q.freeze_audit(path, "2026-11-30", GROUP_ROWS)
        return audit, Q.release(audit)

    def test_group(self):
        ledger = Ledger(Path(self.tmp.name) / "review.jsonl")
        audit, classes = self.run_case("original")
        self.assertEqual({f: c["state"] for f, c in classes.items()},
                         dict(bid_amount="released", closing_date="released", emd="blocked", tender_fee="released"))
        self.assertEqual(classes["emd"]["wrong"], ["S-HI-1"])  # EN emd matched, but the class is blocked
        self.assertEqual(classes["bid_amount"]["withheld"], ["S-XL-1"])  # uncertain value withheld
        published = Q.by_file_class(audit, classes)
        self.assertNotIn("S-EN-1:emd", published["pdf-digital"]["published"])
        self.assertEqual(published["pdf-digital"]["published"], {"S-EN-1:closing_date": "2026-11-30T15:00"})
        fixed = [dict(r, observed="₹१,२५,०००.५०") if (r["sample"], r["field"]) == ("S-HI-1", "emd") else r
                 for r in GROUP_ROWS]
        path = Path(self.tmp.name) / "fixed"
        path.mkdir()
        contrast = Q.release(Q.freeze_audit(path, "2026-11-30", fixed)[0])
        self.assertEqual(contrast["emd"]["state"], "released")
        self.assertTrue(ledger.record("diff", "R35-5", diff({f: c["state"] for f, c in classes.items()},
                                                             {f: c["state"] for f, c in contrast.items()})))
        self.assertTrue(ledger.record("review", "R35-5", dict(original=audit["digest"])))
        replay, replay_classes = self.run_case("replay")
        self.assertEqual((replay["digest"], digest(replay_classes)), (audit["digest"], digest(classes)))
        self.assertFalse(ledger.record("review", "R35-5", dict(original=replay["digest"])))
        self.assertEqual(len(ledger.rows()), 2)


if __name__ == "__main__":
    unittest.main()
