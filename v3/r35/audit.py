"""R35 group 5: permission-cleared checked sample, stratified exact-match quality, cost measures and a dated audit."""
import json
import time
from pathlib import Path

from .core import Rejected, connect, digest
from .triage import canonical, ocr_pages, route_pages

KINDS = {"closing_date": "deadline", "opening_date": "deadline", "bid_amount": "amount", "emd": "amount",
         "tender_fee": "amount", "boq_rate": "amount"}
CRITICAL = ("closing_date", "bid_amount", "emd")


# R35.21 ---------------------------------------------------------------------------------------------------

def build_sample(candidates, grants, references, at):
    """R35.21 Join each candidate to a current processing grant and independent reference values, then freeze."""
    samples, excluded = [], []
    for item in sorted(candidates, key=lambda c: c["sample"]):
        grant = grants.get(item["sample"])
        refs = [r for r in references if r["sample"] == item["sample"]]
        if grant is None:
            reason = "processing_grant_missing"
        elif "processing" not in grant["purposes"]:
            reason = "processing_grant_not_covering"
        elif not grant["start"] <= at < grant["until"]:
            reason = "processing_grant_expired"
        elif not refs:
            reason = "reference_missing"
        elif any(r["checker"] in (item["extracted_by"], "") for r in refs):
            reason = "reference_not_independent"
        else:
            reason = None
        if reason:
            excluded.append(dict(sample=item["sample"], reason=reason))
            continue
        samples.append(dict(item, grant=grant["record"], references={r["field"]: r["value"] for r in refs},
                            checkers=sorted({r["checker"] for r in refs})))
    frozen = dict(frozen_at=at, samples=samples, excluded=excluded)
    return dict(frozen, digest=digest(frozen))


# R35.23 ---------------------------------------------------------------------------------------------------

def exact_match(field, expected, observed, locale="en-IN"):
    """R35.23 Exact equality of full dates and scaled decimal amounts after lossless normalisation."""
    kind = KINDS[field]
    want = canonical(kind, expected, locale)
    if want is None:
        raise Rejected("reference_unreadable", field=field)
    got = canonical(kind, observed, locale) if observed else None
    state = "unresolved" if got is None else "match" if got == want else "mismatch"
    return dict(field=field, state=state, expected=want, observed=got)


# R35.22 ---------------------------------------------------------------------------------------------------

def _devanagari(text):
    return any("ऀ" <= c <= "ॿ" for c in text)


def evidence_stratum(sample):
    """R35.22 Document type from page routes and language from the script of the checked values."""
    routes = sample["routes"]
    doc_type = "scan" if all(r == "ocr" for r in routes) else "digital" if all(r == "native" for r in routes) \
        else "mixed"
    language = "hi" if any(_devanagari(v) for v in sample["references"].values()) else "en"
    return doc_type, language


def stratify(samples, outcomes):
    """R35.22 Correct and checked field counts per (document type, language); labels never override evidence."""
    strata, conflicts = {}, []
    for sample in samples:
        stratum = evidence_stratum(sample)
        declared = (sample["declared"]["doc_type"], sample["declared"]["language"])
        if declared != stratum:
            conflicts.append(dict(sample=sample["sample"], declared="/".join(declared), observed="/".join(stratum)))
        rows = [o for o in outcomes if o["sample"] == sample["sample"]]
        entry = strata.setdefault("/".join(stratum), dict(samples=0, checked=0, correct=0, unresolved=0))
        entry["samples"] += 1
        entry["checked"] += len(rows)
        entry["correct"] += sum(o["state"] == "match" for o in rows)
        entry["unresolved"] += sum(o["state"] == "unresolved" for o in rows)
    for entry in strata.values():
        entry["accuracy"] = "%d/%d" % (entry["correct"], entry["checked"]) if entry["checked"] else None
    return dict(strata=dict(sorted(strata.items())), label_conflicts=conflicts)


# R35.24 ---------------------------------------------------------------------------------------------------

class Measures:
    """R35.24 CPU time, OCR pages and unresolved fields per sample and run, each with its own denominator."""

    def __init__(self, path):
        self.path = path
        with connect(path) as con:
            con.execute("CREATE TABLE IF NOT EXISTS runs (sample TEXT, run TEXT, pages INTEGER, ocr_pages INTEGER,"
                        " cpu_ms INTEGER, fields INTEGER, unresolved INTEGER, PRIMARY KEY (sample, run))")

    def measure(self, sample, run, body, fields, unresolved, *, ocr, clock=None, force_ocr=()):
        """R35.24 Route pages, run local OCR on routed (or forced) pages, and record the three measures apart."""
        clock = clock or (lambda: int(time.process_time() * 1000))
        start = clock()
        routes = route_pages(body)
        pages = sorted(set(ocr_pages(routes)) | set(force_ocr))
        for page in pages:
            ocr(page)
        row = (sample, run, len(routes), len(pages), clock() - start, fields, unresolved)
        with connect(self.path) as con:
            con.execute("INSERT OR IGNORE INTO runs VALUES (?, ?, ?, ?, ?, ?, ?)", row)
            stored = con.execute("SELECT * FROM runs WHERE sample=? AND run=?", (sample, run)).fetchone()
        return dict(zip(("sample", "run", "pages", "ocr_pages", "cpu_ms", "fields", "unresolved"), stored))

    def report(self, run):
        with connect(self.path) as con:
            rows = con.execute("SELECT sample, pages, ocr_pages, cpu_ms, fields, unresolved FROM runs WHERE run=?"
                               " ORDER BY sample", (run,)).fetchall()
        samples = len(rows)
        return dict(run=run, samples=samples,
                    cpu_ms=dict(total=sum(r[3] for r in rows), per="sample", denominator=samples),
                    ocr=dict(pages=sum(r[2] for r in rows), per="page", denominator=sum(r[1] for r in rows)),
                    exceptions=dict(unresolved=sum(r[5] for r in rows), per="field",
                                    denominator=sum(r[4] for r in rows)))


# R35.25 ---------------------------------------------------------------------------------------------------

def freeze_audit(directory, audit_date, rows):
    """R35.25 Write the dated field-level audit once: matches, wrong answers and unresolved fields together."""
    outcomes = []
    for row in sorted(rows, key=lambda r: (r["sample"], r["field"])):
        result = exact_match(row["field"], row["expected"], row["observed"], row.get("locale", "en-IN"))
        outcomes.append(dict(result, sample=row["sample"], file_class=row["file_class"],
                             expected_raw=row["expected"], observed_raw=row["observed"]))
    counts = {s: sum(o["state"] == s for o in outcomes) for s in ("match", "mismatch", "unresolved")}
    document = dict(audit_date=audit_date, outcomes=outcomes, counts=counts)
    document["digest"] = digest(document)
    path = Path(directory) / ("audit-%s.json" % audit_date)
    if path.exists():
        saved = json.loads(path.read_text(encoding="utf-8"))
        if saved["digest"] != document["digest"]:
            raise Rejected("audit_already_frozen", audit_date=audit_date)
        return saved, False
    with path.open("x", encoding="utf-8") as out:
        json.dump(document, out, ensure_ascii=False, sort_keys=True)
    return document, True


# R35-5 and exit -------------------------------------------------------------------------------------------

def release(audit, critical=CRITICAL):
    """R35-5 Per field class: a wrong critical figure blocks the class; unresolved values are withheld."""
    classes = {}
    for o in audit["outcomes"]:
        entry = classes.setdefault(o["field"], dict(checked=0, correct=0, wrong=[], withheld=[]))
        entry["checked"] += 1
        entry["correct"] += o["state"] == "match"
        if o["state"] == "mismatch":
            entry["wrong"].append(o["sample"])
        elif o["state"] == "unresolved":
            entry["withheld"].append(o["sample"])
    for field, entry in classes.items():
        if entry["wrong"]:
            entry["state"] = "blocked" if field in critical else "held"
        else:
            entry["state"] = "released"
    return dict(sorted(classes.items()))


def by_file_class(audit, classes):
    """R35 exit: measured quality per file class; only matched values of released field classes are published."""
    out = {}
    for o in audit["outcomes"]:
        entry = out.setdefault(o["file_class"], dict(checked=0, correct=0, wrong=0, withheld=0, published={}))
        entry["checked"] += 1
        entry["correct"] += o["state"] == "match"
        entry["wrong"] += o["state"] == "mismatch"
        entry["withheld"] += o["state"] == "unresolved"
        if o["state"] == "match" and classes[o["field"]]["state"] == "released":
            entry["published"]["%s:%s" % (o["sample"], o["field"])] = o["observed"]
    for entry in out.values():
        entry["accuracy"] = "%d/%d" % (entry["correct"], entry["checked"])
    return dict(sorted(out.items()))
