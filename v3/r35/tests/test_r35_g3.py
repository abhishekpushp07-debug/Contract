"""R35 group 3 (hard limits): A, B and A-prime runs on synthetic allowance counters."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from v3.r35.core import Ledger, OfflineStub, Rejected, diff, digest
from v3.r35.limits import Allowances, hard_cap, target_breach

DAY = "2026-11-30"
OTHER_DAY = "2026-12-02"
AT = "2026-11-30T10:00:00Z"


def counts(day, service=None, **sources):
    return dict(day=day, sources=sources, service=sum(sources.values()) if service is None else service)


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def caps(self, name, timeout=5.0):
        return Allowances(str(Path(self.tmp.name) / name), timeout=timeout)


def reserve_many(caps, source, day, start, count):
    return [caps.reserve("%s-r%03d" % (source, i), source, day, AT) for i in range(start, start + count)]


class TestR35_11(Case):
    """R35.11 Eleven assisted per hundred breach the 10 percent target at source or service level."""

    def run_original(self, caps):
        caps.load_day(counts(DAY, S1=100))
        caps.load_day(counts(OTHER_DAY, S1=100))
        reserve_many(caps, "S1", DAY, 0, 10)
        reserve_many(caps, "S1", OTHER_DAY, 100, 10)
        return caps.flags(DAY), caps.flags(OTHER_DAY)

    def test_a_original(self):
        self.assertEqual(self.run_original(self.caps("a.db")), ([], []))
        self.assertEqual((target_breach(10, 100), target_breach(11, 100)), (False, True))

    def test_b_changed(self):
        caps = self.caps("b.db")
        self.run_original(caps)
        eleventh = caps.reserve("S1-r010", "S1", DAY, AT)
        self.assertEqual(eleventh["reserved"], True)  # the target is a warning; the hard cap is 15
        self.assertEqual(caps.flags(DAY), ["service", "source:S1"])
        self.assertEqual(caps.flags(OTHER_DAY), [])  # sibling day unchanged
        # Service-level breach alone: two sources carry the same 100 revisions (service counts each once).
        caps.load_day(counts("2026-12-03", service=100, S4=100, S5=100))
        reserve_many(caps, "S4", "2026-12-03", 200, 6)
        reserve_many(caps, "S5", "2026-12-03", 300, 5)
        self.assertEqual(caps.flags("2026-12-03"), ["service"])

    def test_a_replay(self):
        first = self.run_original(self.caps("one.db"))
        other = self.caps("b2.db")
        self.run_original(other)
        other.reserve("S1-r010", "S1", DAY, AT)  # B: the eleventh reservation
        caps = self.caps("two.db")
        self.assertEqual(digest(self.run_original(caps)), digest(first))
        self.assertEqual(self.run_original(caps), first)  # same store replayed
        self.assertEqual(len(caps.reservations()), 20)  # no duplicate reservation


class TestR35_12(Case):
    """R35.12 floor(15% x N): six eligible allow no attempt, one hundred allow fifteen distinct revisions."""

    def run_original(self, caps, s1=7):
        caps.load_day(counts(DAY, S1=s1, S2=100))
        return caps.reserve("S1-r000", "S1", DAY, AT)

    def test_a_original(self):
        self.assertEqual(self.run_original(self.caps("a.db")), dict(reserved=True, new=True, reason=None))
        self.assertEqual([hard_cap(n) for n in (6, 7, 100, 106)], [0, 1, 15, 15])

    def test_b_changed(self):
        caps = self.caps("b.db")
        got = self.run_original(caps, s1=6)
        self.assertEqual(got, dict(reserved=False, new=False, reason="source_cap_reached", cap=0))
        self.assertEqual(caps.reservations(), [])
        results = reserve_many(caps, "S2", DAY, 0, 16)  # sibling source keeps its own fifteen
        self.assertEqual([r["reserved"] for r in results], [True] * 15 + [False])
        self.assertEqual(results[15]["reason"], "source_cap_reached")
        self.assertEqual(caps.reserve("S2-r000", "S2", DAY, AT)["new"], False)  # distinct revisions only
        self.assertEqual(caps.usage(DAY)["source:S2"], dict(eligible=100, reserved=15, cap=15))

    def test_a_replay(self):
        first = self.run_original(self.caps("one.db"))
        self.run_original(self.caps("two.db"), s1=6)
        caps = self.caps("three.db")
        self.assertEqual(digest(self.run_original(caps)), digest(first))
        self.assertEqual(self.run_original(caps)["new"], False)
        self.assertEqual(len(caps.reservations()), 1)


class TestR35_13(Case):
    """R35.13 Only one of two competing requests can take the last source and service slot."""

    def run_original(self, caps):
        caps.load_day(counts(DAY, S1=20))  # caps of 3 at both levels
        caps.load_day(counts(OTHER_DAY, S2=20))
        return reserve_many(caps, "S1", DAY, 0, 3)

    def test_a_original(self):
        caps = self.caps("a.db")
        got = self.run_original(caps)
        self.assertEqual([r["reserved"] for r in got], [True, True, True])
        self.assertEqual(caps.usage(DAY), {"service": dict(eligible=20, reserved=3, cap=3),
                                           "source:S1": dict(eligible=20, reserved=3, cap=3)})

    def test_b_changed(self):
        path = "b.db"
        caps = self.caps(path)
        caps.load_day(counts(DAY, S1=20))
        caps.load_day(counts(OTHER_DAY, S2=20))
        reserve_many(caps, "S1", DAY, 0, 2)
        rival = self.caps(path, timeout=0)
        seen = []
        last = caps.reserve("S1-r002", "S1", DAY, AT,
                            between=lambda: seen.append(rival.reserve("S1-r099", "S1", DAY, AT)))
        self.assertEqual(last, dict(reserved=True, new=True, reason=None))
        self.assertEqual(seen, [dict(reserved=False, new=False, reason="ledger_busy")])
        retried = rival.reserve("S1-r099", "S1", DAY, AT)
        self.assertEqual(retried, dict(reserved=False, new=False, reason="source_cap_reached", cap=3))
        self.assertEqual([r[0] for r in caps.reservations(DAY)], ["S1-r000", "S1-r001", "S1-r002"])
        self.assertEqual(caps.usage(DAY)["service"]["reserved"], 3)
        self.assertEqual(caps.usage(OTHER_DAY)["source:S2"], dict(eligible=20, reserved=0, cap=3))  # sibling

    def test_a_replay(self):
        first = self.run_original(self.caps("one.db"))
        other = self.caps("b2.db")  # B: two requests compete for the last slot
        other.load_day(counts(DAY, S1=20))
        other.load_day(counts(OTHER_DAY, S2=20))
        reserve_many(other, "S1", DAY, 0, 2)
        rival = self.caps("b2.db", timeout=0)
        other.reserve("S1-r002", "S1", DAY, AT, between=lambda: rival.reserve("S1-r099", "S1", DAY, AT))
        caps = self.caps("two.db")
        self.assertEqual(digest(self.run_original(caps)), digest(first))
        self.assertEqual([r["reason"] for r in self.run_original(caps)], ["already_reserved"] * 3)
        self.assertEqual(caps.usage(DAY)["service"]["reserved"], 3)  # no duplicate reservation


class TestR35_14(Case):
    """R35.14 A failed first attempt still consumes the revision's source and service allowance."""

    def run_original(self, caps, outcome="ok"):
        caps.load_day(counts(DAY, S1=20, S2=20))
        caps.reserve("S1-r000", "S1", DAY, AT)
        got = caps.attempt("S1-r000", "call-1", OfflineStub(outcome), dict(revision="S1-r000"))
        return got, caps.usage(DAY), caps.attempts()

    def test_a_original(self):
        got, usage, attempts = self.run_original(self.caps("a.db"))
        self.assertEqual(got, "ok")
        self.assertEqual((usage["source:S1"]["reserved"], usage["service"]["reserved"]), (1, 1))
        self.assertEqual(attempts, [("call-1", "S1-r000", "ok")])

    def test_b_changed(self):
        caps = self.caps("b.db")
        got, usage, attempts = self.run_original(caps, outcome="timeout")
        self.assertEqual(got, "timeout")
        self.assertEqual((usage["source:S1"]["reserved"], usage["service"]["reserved"]), (1, 1))
        self.assertEqual(attempts, [("call-1", "S1-r000", "timeout")])  # failure kept apart from usage
        with self.assertRaises(Rejected) as kept:
            caps.release("S1-r000")
        self.assertEqual(kept.exception.reason, "charged_attempt_kept")
        self.assertEqual(caps.reservations(DAY), [("S1-r000", "S1", DAY, "charged")])
        self.assertEqual(caps.usage(DAY)["source:S2"]["reserved"], 0)  # sibling source untouched
        with self.assertRaises(Rejected):
            caps.attempt("S1-r000", "call-1", OfflineStub(), {})  # the same call id is not charged twice
        self.assertEqual(caps.attempt("S1-r000", "call-2", lambda request: "ok", {}), "refused")  # paid AI off

    def test_a_replay(self):
        first = self.run_original(self.caps("one.db"))
        self.run_original(self.caps("two.db"), outcome="timeout")
        self.assertEqual(digest(self.run_original(self.caps("three.db"))), digest(first))


class TestR35_15(Case):
    """R35.15 An unavailable service counter blocks attempts even with spare source capacity."""

    def run_original(self, caps, drop_service=False):
        caps.load_day(counts(DAY, S1=40, S2=40))
        if drop_service:
            con = sqlite3.connect(caps.path)
            with con:
                con.execute("DELETE FROM counters WHERE scope='service'")
            con.close()
        return caps.reserve("S1-r000", "S1", DAY, AT)

    def test_a_original(self):
        self.assertEqual(self.run_original(self.caps("a.db")), dict(reserved=True, new=True, reason=None))

    def test_b_changed(self):
        caps = self.caps("b.db")
        got = self.run_original(caps, drop_service=True)
        self.assertEqual(got, dict(reserved=False, new=False, reason="service_counter_unavailable"))
        usage = caps.usage(DAY)
        self.assertEqual(usage["source:S1"], dict(eligible=40, reserved=0, cap=6))  # spare source capacity
        self.assertEqual(usage["source:S2"], dict(eligible=40, reserved=0, cap=6))  # sibling unchanged
        self.assertEqual(caps.reservations(), [])

    def test_a_replay(self):
        first = self.run_original(self.caps("one.db"))
        self.run_original(self.caps("two.db"), drop_service=True)
        caps = self.caps("three.db")
        self.assertEqual(digest(self.run_original(caps)), digest(first))
        self.assertEqual(self.run_original(caps)["new"], False)


class TestGroupR35_3(Case):
    """R35-3 Six eligible revisions allow zero attempts; one hundred allow at most fifteen distinct revisions."""

    def run_case(self, name):
        caps = self.caps(name + ".db")
        caps.load_day(counts(DAY, S1=6, S2=94))
        caps.load_day(counts(OTHER_DAY, service=100, S4=100, S5=100))  # mirrored: 100 distinct revisions
        six = caps.reserve("S1-r000", "S1", DAY, AT)
        s2 = reserve_many(caps, "S2", DAY, 0, 15)
        d2 = reserve_many(caps, "S4", OTHER_DAY, 0, 10) + reserve_many(caps, "S5", OTHER_DAY, 10, 6)
        retry = caps.reserve("S4-r000", "S4", OTHER_DAY, AT)
        return dict(six=six, s2=[r["reason"] for r in s2], d2=[r["reason"] for r in d2], retry=retry,
                    usage=caps.usage(DAY), usage2=caps.usage(OTHER_DAY), flags=caps.flags(OTHER_DAY),
                    distinct=len(caps.reservations(OTHER_DAY)))

    def test_group(self):
        ledger = Ledger(Path(self.tmp.name) / "review.jsonl")
        got = self.run_case("original")
        self.assertEqual(got["six"], dict(reserved=False, new=False, reason="source_cap_reached", cap=0))
        self.assertEqual(got["s2"], [None] * 14 + ["source_cap_reached"])  # floor(15% x 94) = 14
        self.assertEqual(got["d2"], [None] * 15 + ["service_cap_reached"])  # S5 had spare: 5 of 15
        self.assertEqual(got["usage2"]["source:S5"], dict(eligible=100, reserved=5, cap=15))
        self.assertEqual((got["distinct"], got["usage2"]["service"]["reserved"]), (15, 15))
        self.assertEqual(got["retry"]["new"], False)
        self.assertEqual(got["flags"], ["service"])
        self.assertTrue(ledger.record("diff", "R35-3", diff(got["usage"], got["usage2"])))
        self.assertTrue(ledger.record("review", "R35-3", dict(original=digest(got))))
        replay = self.run_case("replay")
        self.assertEqual(digest(replay), digest(got))
        self.assertFalse(ledger.record("review", "R35-3", dict(original=digest(replay))))
        self.assertEqual(len(ledger.rows()), 2)


if __name__ == "__main__":
    unittest.main()
