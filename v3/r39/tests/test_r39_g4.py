"""R39 group 4 (gap repair): A, B and A-prime runs on synthetic run ledgers and the archive's NIT-04 revisions."""
import os
import tempfile
import unittest

from indexing import archive_revision, index_projection

from v3.r39 import fixtures as F
from v3.r39 import repair as R
from v3.r39.core import PrivateRecord, Rejected, digest

T = F.TENDER
ISSUER = {"buyer": "host-bsbccl-bihar-gov-in", "reference": "NIT-04/2026-27"}  # verified-issuer stand-in
AT = "2026-12-14T12:00:00Z"
WATER = "src-bihar-water-works"


def rev(lot, n):
    return archive_revision(T, lot, n)


def seed(db, *pairs):
    index_projection({"revisions": [rev(lot, n) for lot, n in pairs]}, database=db)


def ledger(drop=()):
    rows = [{"source": WATER, "stage": "capture", "at": f"2026-12-0{d}T04:00:00Z", "ok": True} for d in range(1, 7)]
    for d, ok in ((1, True), (2, True), (3, False), (4, False), (6, True)):
        rows.append({"source": WATER, "stage": "parse", "at": f"2026-12-0{d}T04:05:00Z", "ok": ok})
    for d, ok in ((1, True), (2, True), (3, True), (4, False)):
        rows.append({"source": "src-bihar-buildings", "stage": "parse", "at": f"2026-12-0{d}T05:00:00Z", "ok": ok})
    return [r for r in rows if (r["stage"], r["at"]) not in drop]


class TestR39_16(unittest.TestCase):
    """R39.16 The last success and first failure at the same stage bound the start of the gap."""

    def test_a_original(self):
        self.assertEqual(R.bound_gap(ledger(), WATER),
                         {"source": WATER, "stage": "parse", "last_success": "2026-12-02T04:05:00Z",
                          "first_failure": "2026-12-03T04:05:00Z", "recovered_at": "2026-12-06T04:05:00Z",
                          "bounded": True})

    def test_b_changed(self):
        sibling = R.bound_gap(ledger(), "src-bihar-buildings")
        got = R.bound_gap(ledger(drop={("parse", "2026-12-02T04:05:00Z")}), WATER)
        self.assertEqual((got["stage"], got["last_success"], got["first_failure"]),
                         ("parse", "2026-12-01T04:05:00Z", "2026-12-03T04:05:00Z"))  # not the 12-03 capture
        none = R.bound_gap(ledger(drop={("parse", "2026-12-01T04:05:00Z"), ("parse", "2026-12-02T04:05:00Z")}), WATER)
        self.assertEqual((none["last_success"], none["bounded"]), (None, False))
        self.assertEqual(R.bound_gap(ledger(drop={("parse", "2026-12-02T04:05:00Z")}), "src-bihar-buildings"), sibling)
        self.assertEqual(sibling["first_failure"], "2026-12-04T05:00:00Z")

    def test_a_replay(self):
        first = digest(R.bound_gap(ledger(), WATER))
        R.bound_gap(ledger(drop={("parse", "2026-12-02T04:05:00Z")}), WATER)
        self.assertEqual(digest(R.bound_gap(ledger(), WATER)), first)


class TestR39_17(unittest.TestCase):
    """R39.17 Rescan pages are clipped to the approved window and stop when the request budget runs out."""

    APPROVAL = {"source": WATER, "start": "2026-12-02", "end": "2026-12-06", "max_requests": 3}

    def plan(self, **change):
        request = {"source": WATER, "start": "2026-12-03", "end": "2026-12-06", **change}
        return R.plan_rescan(request, self.APPROVAL, F.terms(), F.resources(), AT)

    def fetcher(self):
        calls = []
        return calls, lambda source, day: calls.append((source, day)) or [f"{source}/{day}"]

    def test_a_original(self):
        plan = self.plan()
        self.assertEqual((plan["pages"], plan["clipped"], plan["snapshot"]),
                         (["2026-12-03", "2026-12-04", "2026-12-05"], [], "water-terms-1"))
        calls, fetch = self.fetcher()
        run = R.run_rescan(plan, fetch, R.Budget(plan["max_requests"]))
        self.assertEqual((run["ran"], run["requests"], run["stopped"]), (plan["pages"], 3, None))

    def test_b_changed(self):
        sibling = digest(self.plan())
        plan = self.plan(end="2026-12-09")
        self.assertEqual((plan["end"], plan["pages"][-1], plan["clipped"]),
                         ("2026-12-06", "2026-12-05", [["2026-12-06", "2026-12-09"]]))
        calls, fetch = self.fetcher()
        run = R.run_rescan(plan, fetch, R.Budget(2))
        self.assertEqual((run["ran"], run["cursor"], run["stopped"], len(calls)),
                         (["2026-12-03", "2026-12-04"], 2, "budget_exhausted", 2))
        self.assertTrue(all(day < "2026-12-06" for _, day in calls))
        with self.assertRaises(Rejected) as other:
            self.plan(source="src-up-irrigation")
        self.assertEqual(other.exception.reason, "source_not_approved")
        with self.assertRaises(Rejected) as up:
            R.plan_rescan({"source": "src-up-irrigation", "start": "2026-12-03", "end": "2026-12-06"},
                          dict(self.APPROVAL, source="src-up-irrigation"), F.terms(), F.resources(), AT)
        self.assertEqual((up.exception.reason, up.exception.detail["why"]), ("route_not_permitted", "prohibited"))
        self.assertEqual(digest(self.plan()), sibling)

    def test_a_replay(self):
        first = digest(self.plan())
        self.plan(end="2026-12-09")
        self.assertEqual(digest(self.plan()), first)


class TestR39_18(unittest.TestCase):
    """R39.18 A recovered invitation brings its later amendments without duplicating known notices."""

    def test_a_original(self):
        with tempfile.TemporaryDirectory() as root:
            db = os.path.join(root, "search.sqlite")
            seed(db, ("01", 1))
            lot01 = index_projection({"revisions": []}, database=db)["documents"][0]["fingerprint"]
            got = R.recover(db, ISSUER, rev("02", 1), [rev("02", 3), rev("02", 2)])
            self.assertEqual(got["writes"], [(1, "indexed"), (2, "indexed"), (3, "indexed")])
            self.assertEqual(got["documents"], [(T, "01", 1), (T, "02", 3)])
            self.assertEqual(got["fingerprints"][(T, "01")], lot01)

    def test_b_changed(self):
        with tempfile.TemporaryDirectory() as root:
            db = os.path.join(root, "search.sqlite")
            seed(db, ("01", 1), ("02", 2))  # amendment 2 already indexed
            before = R.known(db)
            got = R.recover(db, ISSUER, rev("02", 1), [rev("02", 2), rev("02", 3)])
            self.assertEqual(got["writes"], [(1, "stale"), (2, "retry"), (3, "indexed")])
            self.assertEqual(got["documents"], [(T, "01", 1), (T, "02", 3)])  # one row per lot, no duplicate
            self.assertEqual(R.known(db)[(T, "01")], before[(T, "01")])
            forged = dict(rev("02", 3), buyer="host-mirror-example-invalid")
            with self.assertRaises(Rejected) as issuer:
                R.recover(db, ISSUER, rev("02", 1), [forged])
            self.assertEqual(issuer.exception.reason, "issuer_unverified")
            self.assertEqual(R.known(db), {(T, "01"): 1, (T, "02"): 3})

    def test_a_replay(self):
        def run(root):
            db = os.path.join(root, "search.sqlite")
            seed(db, ("01", 1))
            return R.recover(db, ISSUER, rev("02", 1), [rev("02", 3), rev("02", 2)]), db
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            first, _ = run(a)
            again, db = run(b)
            self.assertEqual(digest(again["report"]["documents"]), digest(first["report"]["documents"]))
            replay = R.recover(db, ISSUER, rev("02", 1), [rev("02", 2), rev("02", 3)])
            self.assertEqual(replay["writes"], [(1, "stale"), (2, "stale"), (3, "retry")])
            self.assertEqual(len(replay["documents"]), 2)


OFFICIAL_ARCHIVE = {"buyer": "host-bsbccl-bihar-gov-in",  # synthetic replica of the issuer facts
                    "lots": {"01": {"status": "open", "cutoff": "2026-06-10T09:30:00Z"},
                             "02": {"status": "open", "cutoff": "2026-06-22T09:30:00Z"}}}
OFFICIAL_SYN = {"buyer": "auth-bihar-roads",
                "lots": {"A1": {"status": "open", "cutoff": "2026-12-30T09:30:00Z"},
                         "A2": {"status": "open", "cutoff": "2026-12-30T09:30:00Z"},
                         "A3": {"status": "cancelled", "cutoff": "2026-12-30T09:30:00Z"}}}


def syn_row(*lots):
    return {"tender": "syn-r39-roads", "buyer": "auth-bihar-roads", "lots": {k: "2026-12-30T09:30:00Z" for k in lots}}


class TestR39_19(unittest.TestCase):
    """R39.19 The corrected search row matches the official buyer, current cutoffs and active lots."""

    def archive_row(self, root):
        db = os.path.join(root, "search.sqlite")
        seed(db, ("01", 1), ("02", 1), ("02", 2), ("02", 3))
        return R.search_row(index_projection({"revisions": []}, database=db)["documents"], T)

    def test_a_original(self):
        with tempfile.TemporaryDirectory() as root:
            row = self.archive_row(root)
        self.assertEqual(row["lots"], {"01": "2026-06-10T09:30:00Z", "02": "2026-06-22T09:30:00Z"})
        self.assertEqual(R.compare_projection(row, OFFICIAL_ARCHIVE)["verified"], True)
        self.assertEqual(R.compare_projection(syn_row("A1", "A2"), OFFICIAL_SYN),
                         {"tender": "syn-r39-roads", "verified": True, "problems": []})

    def test_b_changed(self):
        with tempfile.TemporaryDirectory() as root:
            row = self.archive_row(root)
        got = R.compare_projection(syn_row("A1", "A2", "A3"), OFFICIAL_SYN)
        self.assertEqual((got["verified"], got["problems"]), (False, ["inactive_lot_listed:A3"]))
        self.assertTrue(R.compare_projection(row, OFFICIAL_ARCHIVE)["verified"])  # sibling tender unaffected
        stale = dict(row, lots=dict(row["lots"], **{"02": "2026-06-15T09:30:00Z"}))
        self.assertEqual(R.compare_projection(stale, OFFICIAL_ARCHIVE)["problems"], ["cutoff_mismatch:02"])
        self.assertEqual(R.compare_projection(dict(row, buyer="host-mirror"), OFFICIAL_ARCHIVE)["problems"],
                         ["buyer_mismatch"])

    def test_a_replay(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            self.assertEqual(digest(self.archive_row(b)), digest(self.archive_row(a)))
        self.assertEqual(digest(R.compare_projection(syn_row("A1", "A2"), OFFICIAL_SYN)),
                         digest(R.compare_projection(syn_row("A1", "A2"), OFFICIAL_SYN)))


class TestR39_20(unittest.TestCase):
    """R39.20 A shared parser failure triggers permitted sample replays across the same parser and format."""

    def test_a_original(self):
        got = R.cohort_check(F.DEPARTMENTS, "auth-bihar-water", F.samples(auth_bihar_water=F.CHANGED))
        self.assertEqual(got, {"key": ["table-3", "html-table"],
                               "cohort": ["auth-bihar-buildings", "auth-bihar-roads", "auth-bihar-water"],
                               "failing": ["auth-bihar-water"], "passing": ["auth-bihar-buildings"],
                               "not_replayed": ["auth-bihar-roads"]})

    def test_b_changed(self):
        got = R.cohort_check(F.DEPARTMENTS, "auth-bihar-water",
                             F.samples(auth_bihar_water=F.CHANGED, auth_bihar_buildings=F.CHANGED))
        self.assertEqual((got["failing"], got["passing"]), (["auth-bihar-buildings", "auth-bihar-water"], []))
        self.assertNotIn("auth-up-irrigation", got["cohort"])  # other input format is not replayed
        self.assertEqual(got["not_replayed"], ["auth-bihar-roads"])  # no permitted sample
        self.assertEqual(R.parse_table(F.GOOD.format(r="R-1")), ["R-1"])
        with self.assertRaises(Rejected) as header:
            R.parse_table(F.CHANGED.format(r="R-1"))
        self.assertEqual(header.exception.detail["header"], ["Local code", "Title", "Deadline"])

    def test_a_replay(self):
        args = (F.DEPARTMENTS, "auth-bihar-water", F.samples(auth_bihar_water=F.CHANGED))
        first = digest(R.cohort_check(*args))
        self.assertEqual(digest(R.cohort_check(*args)), first)


class TestGroupR39_4(unittest.TestCase):
    """R39-4 A failed page and its resume never erase or duplicate known tenders."""

    APPROVAL = {"source": WATER, "start": "2026-12-02", "end": "2026-12-06", "max_requests": 4}

    def scenario(self, root, records):
        db = os.path.join(root, "search.sqlite")
        seed(db, ("01", 1), ("02", 1))
        before = R.known(db)
        plan = R.plan_rescan({"source": WATER, "start": "2026-12-03", "end": "2026-12-06"}, self.APPROVAL,
                             F.terms(), F.resources(), AT)
        failed = {"2026-12-04": 1}

        def fetch(source, day):
            if failed.get(day):
                failed[day] -= 1
                return None
            return {"2026-12-03": [rev("02", 2)], "2026-12-04": [rev("02", 3)], "2026-12-05": []}[day]
        budget = R.Budget(plan["max_requests"])
        first = R.run_rescan(plan, fetch, budget)
        w1 = R.ingest(db, first["rows"])
        mid = R.known(db)
        resumed = R.run_rescan(plan, fetch, budget, cursor=first["cursor"])
        w2 = R.ingest(db, resumed["rows"])
        again = R.ingest(db, first["rows"] + resumed["rows"])  # replaying pages adds nothing
        result = {"before": sorted(before.items()), "mid": sorted(mid.items()), "after": sorted(R.known(db).items()),
                  "first": [first["ran"], first["stopped"], first["cursor"]], "resumed": [resumed["ran"], resumed["stopped"]],
                  "writes": [w1, w2, again], "requests": budget.used}
        rec = PrivateRecord(records)
        wrote = (rec.write("r39-4-diff", result),
                 rec.write("r39-4-review", {"check": "R39-4", "result": digest(result), "reviewer": "pending"}))
        return result, wrote

    def test_group(self):
        with tempfile.TemporaryDirectory() as records:
            with tempfile.TemporaryDirectory() as root:
                result, wrote = self.scenario(root, records)
            self.assertEqual(result["first"], [["2026-12-03"], "page_failed", 1])
            self.assertEqual(result["resumed"], [["2026-12-04", "2026-12-05"], None])
            self.assertEqual(result["before"], [((T, "01"), 1), ((T, "02"), 1)])
            self.assertEqual(result["mid"], [((T, "01"), 1), ((T, "02"), 2)])
            self.assertEqual(result["after"], [((T, "01"), 1), ((T, "02"), 3)])  # nothing erased, one row per lot
            self.assertEqual(result["writes"], [[(2, "indexed")], [(3, "indexed")], [(2, "stale"), (3, "retry")]])
            self.assertEqual((result["requests"], wrote), (4, (True, True)))
            with tempfile.TemporaryDirectory() as root:
                again, rewrote = self.scenario(root, records)
            self.assertEqual(digest(again), digest(result))
            self.assertEqual(rewrote, (False, False))


if __name__ == "__main__":
    unittest.main()
