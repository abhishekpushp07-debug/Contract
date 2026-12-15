"""R35 group 2 (eligible revisions): A, B and A-prime runs on a synthetic eligibility ledger."""
import tempfile
import unittest
from pathlib import Path

from v3.r35 import fixtures as F
from v3.r35.core import Ledger, diff, digest
from v3.r35.eligibility import Eligibility
from v3.r35.limits import Allowances, hard_cap

DAY = "2026-11-30"
NEXT = "2026-12-01"
AMENDED = dict(closing="07/12/2026 15:00 IST")


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def ledger(self, name):
        return Eligibility(str(Path(self.tmp.name) / name))


class TestR35_06(Case):
    """R35.06 One new notice and one material amendment are two eligible revisions, however often replayed."""

    def run_original(self, book):
        first = book.observe(F.edition())
        amendment = book.observe(F.edition(observed_at="2026-11-30T08:00:00Z", **AMENDED))
        book.observe(F.edition(notice="N2", source="S2"))
        return [first, amendment], book.day_counts(DAY)

    def test_a_original(self):
        (first, amendment), counts = self.run_original(self.ledger("a.db"))
        self.assertEqual([(r["counted"], r["kind"]) for r in (first, amendment)],
                         [(True, "new"), (True, "material_change")])
        self.assertEqual((counts["sources"], counts["service"]), ({"S1": 2, "S2": 1}, 3))

    def test_b_changed(self):
        book = self.ledger("b.db")
        (_, amendment), before = self.run_original(book)
        again = book.observe(F.edition(observed_at="2026-11-30T09:00:00Z", **AMENDED))
        self.assertEqual((again["revision"], again["counted"], again["kind"]),
                         (amendment["revision"], False, "material_change"))
        after = book.day_counts(DAY)
        self.assertEqual(after["sources"]["S1"], 2)
        self.assertEqual(after["sources"]["S2"], before["sources"]["S2"])  # sibling notice unchanged
        self.assertEqual(after, before)

    def test_a_replay(self):
        first = self.run_original(self.ledger("one.db"))
        book = self.ledger("two.db")
        self.run_original(book)
        book.observe(F.edition(observed_at="2026-11-30T09:00:00Z", **AMENDED))
        self.assertEqual(digest(self.run_original(self.ledger("three.db"))), digest(first))
        replayed = self.run_original(book)  # same ledger: nothing counted again
        self.assertEqual([r["counted"] for r in replayed[0]], [False, False])
        self.assertEqual(replayed[1], first[1])


class TestR35_07(Case):
    """R35.07 Polls, identical copies and parser reruns add no eligible revision."""

    def run_original(self, book):
        out = [book.observe(F.edition()),
               book.observe(F.edition(poll_time="2026-11-30T05:15:00Z")),  # repeated poll
               book.observe(F.edition(location=F.BASE + "mirror/n1.html")),  # unchanged copy elsewhere
               book.observe(F.edition(notice="N2", source="S2"))]
        return [r["counted"] for r in out], book.day_counts(DAY)

    def test_a_original(self):
        counted, counts = self.run_original(self.ledger("a.db"))
        self.assertEqual(counted, [True, False, False, True])
        self.assertEqual(counts["sources"], {"S1": 1, "S2": 1})

    def test_b_changed(self):
        book = self.ledger("b.db")
        _, before = self.run_original(book)
        polls = book.polls()
        rerun = book.observe(F.edition(parser_build="p2", poll_time="2026-11-30T06:00:00Z"))
        self.assertFalse(rerun["counted"])
        self.assertEqual(book.polls(), polls + 1)  # the rerun is logged as an observation only
        self.assertEqual(book.day_counts(DAY), before)  # S1 still 1, sibling S2 still 1

    def test_a_replay(self):
        first = self.run_original(self.ledger("one.db"))
        book = self.ledger("two.db")
        self.run_original(book)
        book.observe(F.edition(parser_build="p2", poll_time="2026-11-30T06:00:00Z"))  # B: parser rerun
        self.assertEqual(digest(self.run_original(self.ledger("three.db"))), digest(first))
        self.assertEqual(self.run_original(book), ([False] * 4, first[1]))  # same ledger: no duplicate count


class TestR35_08(Case):
    """R35.08 Five attachments under one amended notice contribute one eligible revision."""

    def run_original(self, book, files=4):
        original = book.observe(F.edition())
        amended = book.observe(F.edition(observed_at="2026-11-30T08:00:00Z",
                                         attachments=[F.attachment(n) for n in range(1, files + 1)], **AMENDED))
        return original, amended, book.day_counts(DAY)

    def test_a_original(self):
        book = self.ledger("a.db")
        original, amended, counts = self.run_original(book)
        self.assertEqual(len(book.files(amended["revision"])), 4)
        self.assertEqual((counts["sources"], counts["service"]), ({"S1": 2}, 2))

    def test_b_changed(self):
        book = self.ledger("b.db")
        original, amended, before = self.run_original(book)
        fifth = book.observe(F.edition(observed_at="2026-11-30T09:00:00Z",
                                       attachments=[F.attachment(n) for n in range(1, 6)], **AMENDED))
        self.assertEqual((fifth["revision"], fifth["counted"]), (amended["revision"], False))
        self.assertEqual(book.files(amended["revision"]), ["annex-%d.pdf" % n for n in range(1, 6)])
        self.assertEqual(book.day_counts(DAY), before)  # still S1 2: one original plus one amendment
        self.assertEqual(book.files(original["revision"]), [])  # sibling revision has no attachments

    def test_a_replay(self):
        first = self.run_original(self.ledger("one.db"))
        self.run_original(self.ledger("two.db"), files=5)
        self.assertEqual(digest(self.run_original(self.ledger("three.db"))), digest(first))


class TestR35_09(Case):
    """R35.09 A retry after midnight IST stays charged to the revision's original day."""

    def run_original(self, book, retry_at="2026-11-30T18:25:00Z"):  # 23:55 IST
        late = book.observe(F.edition(notice="N9", observed_at="2026-11-30T18:20:00Z"))  # 23:50 IST
        return late, book.retry("S1", late["revision"], retry_at)

    def test_a_original(self):
        late, charged = self.run_original(self.ledger("a.db"))
        self.assertEqual((late["ist_day"], charged), (DAY, DAY))

    def test_b_changed(self):
        book = self.ledger("b.db")
        late, charged = self.run_original(book, retry_at="2026-11-30T18:35:00Z")  # 00:05 IST next day
        self.assertEqual(charged, DAY)
        again = book.observe(F.edition(notice="N9", observed_at="2026-11-30T18:40:00Z"))  # re-poll after midnight
        self.assertEqual((again["counted"], again["ist_day"]), (False, DAY))
        self.assertEqual(book.day_counts(NEXT), dict(day=NEXT, sources={}, service=0))  # next day untouched
        self.assertEqual(book.day_counts(DAY)["sources"], {"S1": 1})
        self.assertEqual(book.retries(), [("S1", late["revision"], "2026-11-30T18:35:00Z", DAY)])

    def test_a_replay(self):
        first = self.run_original(self.ledger("one.db"))
        self.run_original(self.ledger("two.db"), retry_at="2026-11-30T18:35:00Z")
        book = self.ledger("three.db")
        self.assertEqual(digest(self.run_original(book)), digest(first))
        self.run_original(book)
        self.assertEqual(len(book.retries()), 1)  # no duplicate retry charge


def fill(book, source, count, start=0):
    for i in range(start, start + count):
        book.observe(F.edition(notice="%s-%03d" % (source, i), source=source,
                               observed_at="2026-11-30T%02d:%02d:00Z" % (1 + i // 60, i % 60)))


class TestR35_10(Case):
    """R35.10 A source with six revisions keeps six while the service total reaches 100."""

    def run_original(self, book):
        fill(book, "S1", 6)
        return book.day_counts(DAY)

    def test_a_original(self):
        counts = self.run_original(self.ledger("a.db"))
        self.assertEqual((counts["sources"], counts["service"]), ({"S1": 6}, 6))
        self.assertEqual(hard_cap(counts["sources"]["S1"]), 0)

    def test_b_changed(self):
        book = self.ledger("b.db")
        self.run_original(book)
        fill(book, "S2", 50)
        fill(book, "S3", 44)
        counts = book.day_counts(DAY)
        self.assertEqual(counts["sources"], {"S1": 6, "S2": 50, "S3": 44})
        self.assertEqual(counts["service"], 100)
        self.assertEqual((hard_cap(counts["sources"]["S1"]), hard_cap(counts["service"])), (0, 15))

    def test_a_replay(self):
        first = self.run_original(self.ledger("one.db"))
        book = self.ledger("two.db")
        self.run_original(book)
        fill(book, "S2", 94)
        self.assertEqual(digest(self.run_original(self.ledger("three.db"))), digest(first))
        self.assertEqual(self.run_original(book)["sources"]["S1"], 6)  # replay into the same ledger adds nothing


class TestGroupR35_2(Case):
    """R35-2 A retry after midnight cannot enlarge yesterday's allowance."""

    def run_case(self, name):
        book = self.ledger(name + ".db")
        caps = Allowances(str(Path(self.tmp.name) / (name + "-caps.db")))
        fill(book, "S1", 6)
        late = book.observe(F.edition(notice="N9", observed_at="2026-11-30T18:20:00Z"))  # 7th, at 23:50 IST
        counts = book.day_counts(DAY)
        caps.load_day(counts)
        first = caps.reserve(late["revision"], "S1", late["ist_day"], "2026-11-30T18:21:00Z")
        before = dict(eligible=counts["sources"]["S1"], cap=hard_cap(counts["sources"]["S1"]),
                      used=caps.usage(DAY)["source:S1"]["reserved"])
        # Retry after IST midnight: same edition re-polled by a new parser build, then a reservation retry.
        book.observe(F.edition(notice="N9", observed_at="2026-11-30T18:35:00Z", parser_build="p2"))
        day = book.retry("S1", late["revision"], "2026-11-30T18:35:00Z")
        retry = caps.reserve(late["revision"], "S1", day, "2026-11-30T18:35:00Z")
        other = caps.reserve(book.observe(F.edition(notice="S1-000", source="S1"))["revision"], "S1", DAY,
                             "2026-11-30T18:36:00Z")
        after = dict(eligible=book.day_counts(DAY)["sources"]["S1"], cap=caps.usage(DAY)["source:S1"]["cap"],
                     used=caps.usage(DAY)["source:S1"]["reserved"])
        return dict(first=first, retry=retry, other=other, day=day, before=before, after=after,
                    next_day=book.day_counts(NEXT), next_usage=caps.usage(NEXT))

    def test_group(self):
        ledger = Ledger(Path(self.tmp.name) / "review.jsonl")
        got = self.run_case("original")
        self.assertEqual(got["first"], dict(reserved=True, new=True, reason=None))
        self.assertEqual(got["day"], DAY)
        self.assertEqual(got["retry"], dict(reserved=True, new=False, reason="already_reserved"))
        self.assertEqual(got["other"]["reason"], "source_cap_reached")  # yesterday's single slot is used
        self.assertEqual(got["before"], dict(eligible=7, cap=1, used=1))
        self.assertEqual(got["after"], got["before"])  # allowance not enlarged
        self.assertEqual((got["next_day"]["service"], got["next_usage"]), (0, {}))  # and none opened today
        self.assertTrue(ledger.record("diff", "R35-2", diff(got["before"], got["after"])))
        self.assertTrue(ledger.record("review", "R35-2", dict(original=digest(got))))
        replay = self.run_case("replay")
        self.assertEqual(digest(replay), digest(got))
        self.assertFalse(ledger.record("review", "R35-2", dict(original=digest(replay))))
        self.assertEqual(len(ledger.rows()), 2)


if __name__ == "__main__":
    unittest.main()
