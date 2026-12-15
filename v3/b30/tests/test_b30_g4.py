"""B30 group 4 (feed contract): A, B and A-prime runs on disclosure, revisions, precision, active view and schema gate."""
from v3.b30 import contract as C
from v3.b30 import fixtures as F
from v3.b30.common import canon, digest, review_record
from v3.b30.tests.base import B30Case

D16 = "9c908b1581b0580b034342bdbef04cf7298dc505dbb910124f15c259ee1915fe"
D17 = "31e38c2708be4ad0984de0d8730fe6a6b8b9068c93ed9da664034d14a5e0d294"
D18 = "a8f4594a0eb46d17d152505063543128d37d0ab19775c189bf79151cd260271a"
D19 = "379c9cf5f71c74e0950718b27d92b0a48f5bf975b7bef2723c08ee9e0e1c3cdf"
D20 = "ab81005ac524369e9de2dd6a49d847dce1fba03321e38511bd607884b9acbf79"
DG4 = "66f9efde2b9a8588e38636b0238b45c87e304277283858b029b9b36a3b65b024"
N41, N42, N43 = "SYN-FEED-0041", "SYN-FEED-0042", "SYN-FEED-0043"


def run_16(blank=False):
    return [C.public_fields(r) for r in F.feed_records(blank_exemption=blank)]


def run_17(cite_previous=False):
    return [C.deadline_chain(r) for r in F.feed_records(cite_previous=cite_previous)]


def run_18(date_only=False):
    return [C.endpoints(r) for r in F.feed_records(date_only_closing=date_only)]


def run_19(late=False):
    return C.active_view(F.feed_events(late))


def candidate(truncate=False):
    rows = [C.feed_row(r) for r in F.feed_records()]
    if truncate:
        rows[0]["revision"] = rows[0]["revision"][:-1]
    return {"id": "SYN-ED-FEED-0007", "schema": C.CONSUMER_SCHEMA["version"], "records": rows}


def known():
    return {rev["id"] for r in F.feed_records() for rev in r["revisions"]}


def run_20(truncate=False):
    return C.release(candidate(truncate), C.CONSUMER_SCHEMA, known(), "SYN-ED-FEED-0006")


def run_g4(missing=()):
    return C.group_check(F.g4_fixture(missing))


class TestB30_16(B30Case):
    """B30.16 A blank deposit stays unknown, a stated exemption stays exempt and restricted fields stay private."""

    def test_a_original(self):
        out = run_16()
        self.assertEqual([r["public"]["deposit"]["state"] for r in out], ["exempt", "amount", "unknown"])
        self.assertEqual(out[1]["public"]["deposit"], {"state": "amount", "value": "50000", "currency": "INR"})
        self.assertEqual(out[0]["private_fields"], ["internal_note", "officer_phone"])
        self.assertNotIn(b"SYN-RESTRICTED", canon(out))
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        original = run_16()
        out = run_16(blank=True)
        self.assertEqual(out[0]["public"]["deposit"], {"state": "unknown"})
        self.assertNotEqual(out[0]["public"]["deposit"], {"state": "amount", "value": "0", "currency": "INR"})
        self.assertEqual(out[1:], original[1:])
        self.assertEqual(out[0]["private_fields"], original[0]["private_fields"])

    def test_a_replay(self):
        again = self.assert_replay("b30-16", run_16, D16)
        self.assertEqual(again[0]["public"]["deposit"]["state"], "exempt")


class TestB30_17(B30Case):
    """B30.17 A corrected deadline resolves to the revision it cites and keeps the previous evidence identifiable."""

    def test_a_original(self):
        out = run_17()
        rec = F.feed_records()[0]
        self.assertEqual(out[0]["current"], {"value": "2026-12-20 15:00", "revision": rec["revisions"][1]["id"],
                                             "evidence": "evidence:SYN-CAP-4102"})
        self.assertEqual(out[0]["change_log"][0]["from"], {"value": "2026-12-18 15:00",
                                                           "revision": rec["revisions"][0]["id"],
                                                           "evidence": "evidence:SYN-CAP-4101"})
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        original = run_17()
        rec = F.feed_records(cite_previous=True)[0]
        err = self.rejected(C.deadline_chain, rec)
        self.assertEqual((err.reason, err.detail), ("cited-revision-mismatch", {
            "ref": "SYN/CPWD/EE/2026/41", "value": "2026-12-20 15:00", "cites": rec["revisions"][0]["id"],
            "carried": "2026-12-18 15:00"}))
        siblings = [C.deadline_chain(r) for r in F.feed_records(cite_previous=True)[1:]]
        self.assertEqual(siblings, original[1:])

    def test_a_replay(self):
        again = self.assert_replay("b30-17", run_17, D17)
        self.assertEqual(len(again[0]["change_log"]), 1)


class TestB30_18(B30Case):
    """B30.18 A date-only closing keeps day precision with no invented midnight timestamp."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual(out[0]["closing"], {"precision": "minute", "local": "2026-12-20T15:00+05:30",
                                             "utc": "2026-12-20T09:30:00Z"})
        self.assertEqual(out[1]["publication"], {"precision": "day", "date": "2026-12-06"})
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18()
        out = run_18(date_only=True)
        self.assertEqual(out[0]["closing"], {"precision": "day", "date": "2026-12-20"})
        self.assertNotIn(b"2026-12-20T", canon(out[0]))
        self.assertNotIn(b"18:30", canon(out[0]))
        self.assertEqual(out[0]["publication"], original[0]["publication"])
        self.assertEqual(out[1:], original[1:])

    def test_a_replay(self):
        again = self.assert_replay("b30-18", run_18, D18)
        self.assertEqual(again[0]["closing"]["precision"], "minute")


class TestB30_19(B30Case):
    """B30.19 Annulling after close drops the tender from live listings but keeps every past version."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual(out["active"], [N41, N42, N43])
        self.assertEqual([e["kind"] for e in out["history"][N41]], ["published", "corrigendum"])
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        out = run_19(late=True)
        self.assertEqual(out["active"], [N42, N43])
        self.assertEqual(out["history"][N41][:2], original["history"][N41])
        self.assertEqual(out["history"][N41][2]["kind"], "annulled")
        self.assertGreater(out["history"][N41][2]["at"], F.t("15:00", "2026-12-20"))
        self.assertEqual({k: out["history_digest"][k] for k in (N42, N43)},
                         {k: original["history_digest"][k] for k in (N42, N43)})
        unverified = F.feed_events(True)
        unverified[-1]["verified"] = False
        held = C.active_view(unverified)
        self.assertEqual((held["active"], held["pending"]), ([N41, N42, N43], {N41: [5]}))

    def test_a_replay(self):
        again = self.assert_replay("b30-19", run_19, D19)
        self.assertEqual(len(again["history"]), 3)


class TestB30_20(B30Case):
    """B30.20 A truncated revision ID fails consumer validation and the edition never reaches readers."""

    def test_a_original(self):
        out = run_20()
        self.assertEqual((out["released"], out["served"], out["errors"]), (True, "SYN-ED-FEED-0007", []))
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        out = run_20(truncate=True)
        self.assertEqual((out["released"], out["served"]), (False, "SYN-ED-FEED-0006"))
        self.assertEqual(out["errors"], [{"record": N41, "field": "revision", "reason": "malformed"}])
        others = {"id": "x", "schema": C.CONSUMER_SCHEMA["version"], "records": candidate(True)["records"][1:]}
        self.assertEqual(C.release(others, C.CONSUMER_SCHEMA, known(), "SYN-ED-FEED-0006")["errors"], [])
        unresolved = candidate()
        unresolved["records"][1]["revision"] = "rev-" + "0" * 16
        gate = C.release(unresolved, C.CONSUMER_SCHEMA, known(), "SYN-ED-FEED-0006")
        self.assertEqual(gate["errors"], [{"record": N42, "field": "revision", "reason": "unresolved"}])

    def test_a_replay(self):
        again = self.assert_replay("b30-20", run_20, D20)
        self.assertTrue(again["released"])


class TestGroupB30_4(B30Case):
    """B30-4 An absent rights rule withholds just its own notice while the edition still ships."""

    def test_group_check(self):
        full = run_g4()
        self.assertEqual((full["released"], full["records"], full["withheld"]), (True, [N41, N42, N43], []))
        out = run_g4(missing=(N42,))
        self.assertEqual(out["withheld"], [{"id": N42, "reason": "rights-no_grant"}])
        self.assertEqual((out["released"], out["served"], out["records"]), (True, "SYN-ED-FEED-0007", [N41, N43]))
        rows = [C.feed_row(r) for r in F.feed_records() if r["id"] != N42]
        self.assertEqual(out["rows_digest"], digest(rows))
        record = review_record("B30-4", full, out)
        self.assertEqual(record["changed"], ["records", "rows_digest", "withheld"])
        again = self.assert_replay("b30-g4", run_g4, DG4)
        self.assertEqual(again["withheld"], [])
