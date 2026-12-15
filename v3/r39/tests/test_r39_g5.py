"""R39 group 5 (case closure): A, B and A-prime runs on archive revisions, synthetic terms and case histories."""
import os
import tempfile
import unittest

from indexing import archive_revision, index_projection
from indexing.model import query

from v3.r39 import closure as C
from v3.r39 import fixtures as F
from v3.r39 import investigate as V
from v3.r39 import repair as R
from v3.r39.core import PrivateRecord, Rejected, digest

T = F.TENDER
WATER = "src-bihar-water-works"


def indexed(root):
    revs = [archive_revision(T, lot, n) for lot, n in (("01", 1), ("02", 1), ("02", 2), ("02", 3))]
    report = index_projection({"revisions": revs}, database=os.path.join(root, "search.sqlite"))
    writes = {(w["key"], w["revision"]): w for w in report["writes"]}
    return revs, writes, report["documents"]


def link(revs, writes, docs, lot, n, q):
    row = archive_revision(T, lot, n)
    doc = next(d for d in docs if d["lot"] == lot)
    scope = {k: row[k] for k in ("source_key", "tenant", "selector")}
    notice = {"citation": row["evidence"]["citation"], "tender_id": T, "lot": lot, "revision": n}
    result = next(r for r in query(docs, dict(scope, q=q)) if r["lot"] == lot)
    return notice, writes[(doc["key"], n)], result


class TestR39_21(unittest.TestCase):
    """R39.21 The recovery chain needs the cited notice, the indexed revision and the matching search hit."""

    def test_a_original(self):
        with tempfile.TemporaryDirectory() as root:
            revs, writes, docs = indexed(root)
            got = C.recovery_chain(*link(revs, writes, docs, "02", 3, "museum"), docs)
        self.assertEqual(got["status"], "verified")
        self.assertEqual(got["chain"]["citation"],
                         "https://bsbccl.bihar.gov.in/New_V/UploadedImage/PDF/13062026115809.pdf#page=1")
        self.assertEqual((got["chain"]["lot"], got["chain"]["revision"]), ("02", 3))

    def test_b_changed(self):
        with tempfile.TemporaryDirectory() as root:
            revs, writes, docs = indexed(root)
            notice, write, _ = link(revs, writes, docs, "02", 3, "museum")
            with self.assertRaises(Rejected) as dropped:
                C.recovery_chain(notice, write, None, docs)
            self.assertEqual((dropped.exception.reason, dropped.exception.detail), ("chain_incomplete",
                                                                                   {"link": "search_result"}))
            old = dict(notice, revision=2, citation=archive_revision(T, "02", 2)["evidence"]["citation"])
            with self.assertRaises(Rejected) as stale:
                C.recovery_chain(old, write, link(revs, writes, docs, "02", 3, "museum")[2], docs)
            self.assertEqual(stale.exception.reason, "revision_unverified")
            sibling = C.recovery_chain(*link(revs, writes, docs, "01", 1, "madrasa"), docs)
        self.assertEqual((sibling["status"], sibling["chain"]["lot"], sibling["chain"]["revision"]), ("verified", "01", 1))

    def test_a_replay(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            first = C.recovery_chain(*link(*indexed(a), "02", 3, "museum"), indexed(a)[2])
            again = C.recovery_chain(*link(*indexed(b), "02", 3, "museum"), indexed(b)[2])
        self.assertEqual(again["digest"], first["digest"])


ROADS = F.snapshot(F.ROADS, "roads-terms-1", "2026-11-01T00:00:00Z", owner="auth-bihar-roads")
JOBS = [{"job": "J-water-1", "source": WATER, "run_at": "2026-12-16T00:00:00Z", "queued_at": "2026-12-14T12:00:00Z"},
        {"job": "J-roads-1", "source": "src-roads", "run_at": "2026-12-16T00:00:00Z", "queued_at": "2026-12-14T12:00:00Z"}]


def run_jobs(snapshots):
    calls = []
    out = C.recheck_and_run(JOBS, snapshots, F.resources() + [F.resource("src-roads", F.ROADS, "auth-bihar-roads")],
                            lambda job: calls.append(job["job"]) or "pages-run")
    return out, calls


class TestR39_22(unittest.TestCase):
    """R39.22 A later refusal cancels a queued recovery and leaves a dated, cited exclusion."""

    def test_a_original(self):
        out, calls = run_jobs(F.terms() + [ROADS])
        self.assertEqual((calls, out["excluded"]), (["J-water-1", "J-roads-1"], []))

    def test_b_changed(self):
        out, calls = run_jobs(F.terms() + [F.revoke_water("2026-12-15T06:00:00Z"), ROADS])
        self.assertEqual(calls, ["J-roads-1"])  # sibling job still runs
        self.assertEqual(out["excluded"], [{"job": "J-water-1", "source": WATER, "reason": "prohibited",
                                            "date": "2026-12-16", "snapshot": "water-terms-2",
                                            "evidence": "synthetic terms note water-terms-2", "status": "cancelled"}])

    def test_a_replay(self):
        first, _ = run_jobs(F.terms() + [ROADS])
        run_jobs(F.terms() + [F.revoke_water(), ROADS])
        again, calls = run_jobs(F.terms() + [ROADS])
        self.assertEqual((digest(again), calls), (digest(first), ["J-water-1", "J-roads-1"]))


def diagnosed():
    inv = V.Investigation()
    for ref in ("CASE-mine", "CASE-other"):
        inv.open(ref, "2026-12-14T10:00:00Z")
        inv.assign(ref, "parse_error", "parser-maintenance", "2026-12-14T12:30:00Z")
    return inv


class TestR39_23(unittest.TestCase):
    """R39.23 Case status shows progress and safe dates, never internal evidence or other reporters."""

    EXPECTED = {"reference": "CASE-mine", "progress": "Under investigation", "opened_on": "2026-12-14",
                "updated_on": "2026-12-14"}

    def test_a_original(self):
        view = C.status_view("CASE-mine", diagnosed().cases["CASE-mine"])
        self.assertEqual(C.check_status(view), self.EXPECTED)

    def test_b_changed(self):
        inv = diagnosed()
        other = C.status_view("CASE-other", inv.cases["CASE-other"])
        inv.cases["CASE-mine"]["evidence_note"] = "internal: parser trace 7 and grouped report CASE-other"
        view = C.status_view("CASE-mine", inv.cases["CASE-mine"])
        self.assertEqual(view, self.EXPECTED)  # projection drops the note
        with self.assertRaises(Rejected) as leak:
            C.check_status(dict(view, evidence_note=inv.cases["CASE-mine"]["evidence_note"]))
        self.assertEqual((leak.exception.reason, leak.exception.detail), ("private_field", {"fields": ["evidence_note"]}))
        self.assertEqual(C.status_view("CASE-other", inv.cases["CASE-other"]), other)
        self.assertNotIn("CASE-mine", str(other))

    def test_a_replay(self):
        first = digest(C.status_view("CASE-mine", diagnosed().cases["CASE-mine"]))
        self.assertEqual(digest(C.status_view("CASE-mine", diagnosed().cases["CASE-mine"])), first)


VARIANTS = {WATER: ["works", "goods", "corrigenda"]}


def history():
    return [{"ref": "CASE-w", "source": WATER, "variant": "works", "reason": "parse_error", "state": "closed",
             "evidence": ["E-2026-12-03"], "variants_seen": ["works"]},
            {"ref": "CASE-b", "source": "src-bihar-buildings", "variant": "works", "reason": "collection_failure",
             "state": "closed", "evidence": ["E-2026-12-04"], "variants_seen": ["works"]}]


class TestR39_24(unittest.TestCase):
    """R39.24 A recurring miss reopens the original case with its evidence and flags sibling route variants."""

    def miss(self, variant):
        return {"source": WATER, "variant": variant, "reason": "parse_error", "evidence": "E-2026-12-20"}

    def test_a_original(self):
        got = C.reopen(history(), self.miss("works"), VARIANTS)
        self.assertEqual(got, {"status": "reopened", "case": "CASE-w", "evidence": ["E-2026-12-03", "E-2026-12-20"],
                               "variants_seen": ["works"], "flagged_variants": ["corrigenda", "goods"]})

    def test_b_changed(self):
        cases = history()
        sibling = digest(cases[1])
        got = C.reopen(cases, self.miss("goods"), VARIANTS)
        self.assertEqual((got["case"], got["evidence"], got["variants_seen"], got["flagged_variants"]),
                         ("CASE-w", ["E-2026-12-03", "E-2026-12-20"], ["works", "goods"], ["corrigenda", "works"]))
        self.assertEqual(digest(cases[1]), sibling)
        self.assertEqual(C.reopen(cases, dict(self.miss("goods"), reason="indexing_lag"), VARIANTS)["status"], "new_case")

    def test_a_replay(self):
        cases = history()
        first = C.reopen(cases, self.miss("works"), VARIANTS)
        again = C.reopen(cases, self.miss("works"), VARIANTS)
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(cases[0]["evidence"], ["E-2026-12-03", "E-2026-12-20"])  # no duplicate evidence


TIMES = {"intake_at": "2026-12-14T10:00:00Z", "diagnosed_at": "2026-12-14T12:30:00Z",
         "recovered_at": "2026-12-15T09:00:00Z", "recovery_verified": True}


class TestR39_25(unittest.TestCase):
    """R39.25 Intake-to-diagnosis and diagnosis-to-verified-recovery are separate; unfinished stays open."""

    def test_a_original(self):
        self.assertEqual(C.intervals(TIMES), {"intake_to_diagnosis": {"seconds": 9000, "open": False},
                                              "diagnosis_to_recovery": {"seconds": 73800, "open": False}})

    def test_b_changed(self):
        sibling = C.intervals(dict(TIMES, intake_at="2026-12-14T09:00:00Z"))
        got = C.intervals({k: v for k, v in TIMES.items() if k != "recovered_at"})
        self.assertEqual(got, {"intake_to_diagnosis": {"seconds": 9000, "open": False},
                               "diagnosis_to_recovery": {"seconds": None, "open": True}})
        self.assertEqual(C.intervals(dict(TIMES, recovery_verified=False))["diagnosis_to_recovery"],
                         {"seconds": None, "open": True, "note": "recovery_unverified"})
        self.assertEqual(C.intervals(dict(TIMES, intake_at="2026-12-14T09:00:00Z")), sibling)
        self.assertEqual(sibling["intake_to_diagnosis"]["seconds"], 12600)

    def test_a_replay(self):
        first = digest(C.intervals(TIMES))
        C.intervals({k: v for k, v in TIMES.items() if k != "recovered_at"})
        self.assertEqual(digest(C.intervals(TIMES)), first)


class TestGroupR39_5(unittest.TestCase):
    """R39-5 A refusal observed after a backfill was proposed cancels it; an older refusal does not."""

    APPROVAL = {"source": WATER, "start": "2026-12-02", "end": "2026-12-06", "max_requests": 3}

    def timeline(self, snapshots):
        inv = V.Investigation()
        inv.open("CASE-w", "2026-12-14T10:00:00Z")
        inv.assign("CASE-w", "collection_failure", "collection-operations", "2026-12-14T11:00:00Z")
        plan = R.plan_rescan({"source": WATER, "start": "2026-12-03", "end": "2026-12-06"}, self.APPROVAL,
                             F.terms(), F.resources(), "2026-12-14T12:00:00Z")  # proposed under the grant then
        job = {"job": "J-water-1", "source": WATER, "run_at": "2026-12-16T00:00:00Z"}
        out = C.recheck_and_run([job], snapshots, F.resources(), lambda j: len(plan["pages"]))
        try:
            C.recovery_chain({"citation": "c", "tender_id": T, "lot": "02", "revision": 3}, None, None, [])
            closable = "recovered"
        except Rejected as exc:
            closable = exc.reason
        if out["excluded"]:
            inv.close("CASE-w", "documented_exclusion", "2026-12-16T00:00:00Z", out["excluded"][0])
        case = inv.cases["CASE-w"]
        times = {"intake_at": case["opened_at"], "diagnosed_at": case["history"][0]["at"]}
        return {"plan": plan["pages"], "ran": out["ran"], "excluded": out["excluded"], "closable": closable,
                "status": C.check_status(C.status_view("CASE-w", case)), "intervals": C.intervals(times),
                "coverage": inv.coverage()}

    def scenario(self, root):
        refused = self.timeline(F.terms() + [F.revoke_water("2026-12-15T06:00:00Z")])
        regrant = F.snapshot(F.WATER, "water-terms-3", "2026-12-15T12:00:00Z", previous="water-terms-2")
        later_grant = self.timeline(F.terms() + [F.revoke_water("2026-12-15T06:00:00Z"), regrant])
        result = {"refused": refused, "later_grant": later_grant}
        rec = PrivateRecord(root)
        wrote = (rec.write("r39-5-diff", result),
                 rec.write("r39-5-review", {"check": "R39-5", "result": digest(result), "reviewer": "pending"}))
        return result, wrote

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            result, wrote = self.scenario(root)
            refused, later = result["refused"], result["later_grant"]
            self.assertEqual(refused["plan"], ["2026-12-03", "2026-12-04", "2026-12-05"])
            self.assertEqual((refused["ran"], refused["excluded"][0]["snapshot"], refused["excluded"][0]["date"]),
                             ([], "water-terms-2", "2026-12-16"))
            self.assertEqual(refused["closable"], "chain_incomplete")
            self.assertEqual(refused["status"]["progress"], "Closed: source not collected")
            self.assertEqual(refused["intervals"]["diagnosis_to_recovery"], {"seconds": None, "open": True})
            self.assertEqual(refused["coverage"], {"recovered": 0, "excluded": 1, "gaps_open": 1})
            self.assertEqual((later["ran"], later["excluded"]), ([{"job": "J-water-1", "result": 3}], []))
            self.assertEqual(later["status"]["progress"], "Under investigation")
            self.assertEqual(wrote, (True, True))
            again, rewrote = self.scenario(root)
            self.assertEqual(digest(again), digest(result))
            self.assertEqual(rewrote, (False, False))


if __name__ == "__main__":
    unittest.main()
