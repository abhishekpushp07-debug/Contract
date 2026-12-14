"""Group check B03-4: what the site shows traces to its own printed wording; nothing guessed reaches it."""
import unittest

import _b03_4_support as support

support.arm()

from live.fields import site  # noqa: E402  (imported after the tripwire)


SOURCE, TENDER = support.SOURCE, support.TENDER
cell = support.cell
NOTICE = support.capture(
    "notice-v1",
    cell("published", "01-Apr-2026 10:00 AM", page=1, label="Published Date", locator="#published"),
    cell("submission_start", "02/04/2026 10:00", page=1, label="Bid Submission Start Date", locator="#start"),
    cell("closing", "20-Apr-2026 05:00 PM", page=1, label="Bid Submission End Date", locator="#closing"),
    cell("estimate", "Rs. 12.5 Lakh", page=1, label="Tender Value in ₹", locator="#value"),
    cell("estimate", "₹12,50,000", page=2, locator="nit.pdf#page=2", span=[880, 890]),
    cell("tender_fee", "₹1,180", page=1, label="Tender Fee in ₹", locator="#fee"),
    cell("emd", "-", page=1, label="EMD Amount in ₹", locator="#emd"))
CORRIGENDUM = support.capture(
    "corrigendum-1",
    cell("closing", "27/04/2026 17:00", page=1, label="Revised closing date", locator="#corrigendum-closing"),
    cell("emd", "Nil (exempted)", page=1, label="EMD Amount in ₹", locator="#corrigendum-emd"))
SHOWN = dict(issued="published", deadline="closing", estimate="estimate")


def printed(name):
    """(version, text) of every cell the reader assigned to this field."""
    return {(item["version"], c["text"]) for item in (NOTICE, CORRIGENDUM)
            for c in item["cells"] if c["field"] == name}


class GroupCheck(unittest.TestCase):
    def setUp(self):
        self.book = support.book()  # this source declares no numeric date order
        for item in (NOTICE, CORRIGENDUM):
            self.book.record(item)
        self.current = self.book.current(SOURCE, TENDER)

    def test_tripwire_fires(self):
        support.prove_tripwire(self)

    def test_every_shown_value_traces_to_its_own_wording_and_nothing_else_is_shown(self):
        self.assertEqual(site(self.current), dict(issued="2026-04-01", deadline="2026-04-27T17:00", timeZone="IST",
                                                  estimate=1_250_000))
        for key, name in SHOWN.items():
            with self.subTest(key=key):
                sources = self.current[name].sources
                self.assertTrue(sources)
                self.assertTrue({(s.version, s.text) for s in sources} <= printed(name))
                self.assertTrue(all(s.source_id == SOURCE and (s.page or s.locator) and s.rule for s in sources))
        deadline, = self.current["closing"].sources
        self.assertEqual((deadline.version, deadline.page, deadline.locator, deadline.text, deadline.rule),
                         (support.version("corrigendum-1"), 1, "#corrigendum-closing", "27/04/2026 17:00",
                          "date.unambiguous.v1"))
        self.assertEqual([s.text for s in self.current["estimate"].sources], ["Rs. 12.5 Lakh", "₹12,50,000"])
        held = {name: (f.state, f.reason) for name, f in self.current.items() if name not in SHOWN.values()}
        self.assertEqual(held, dict(submission_start=("unresolved", "ambiguous_date"), tender_fee=("amount", None),
                                    emd=("exempt", None)))
        self.assertEqual([f.state for f in self.book.history(SOURCE, TENDER, "emd")], ["unknown", "exempt"])

    def test_each_pocket_mutation_is_rejected_without_a_change(self):
        notice = NOTICE["cells"]
        mutations = (
            ("Version reused for different content",
             lambda: self.book.record(dict(NOTICE, cells=[*notice[:3], dict(notice[3], text="Rs. 1,2,50,000"),
                                                           *notice[4:]]))),
            ("Label names tender_fee, not estimate",
             lambda: self.book.record(support.capture("fee-as-estimate", dict(notice[5], field="estimate")))),
            ("Submission start after closing",
             lambda: self.book.record(support.capture("late-start", dict(notice[1], text="28-Apr-2026 10:00 AM")))),
            ("Conflicting profile for source", lambda: self.book.declare(dict(source_id=SOURCE, dates="dmy"))),
            ("Span does not fit the printed text",
             lambda: self.book.record(support.capture("short-span", dict(notice[4], span=[880, 889])))))
        for pattern, call in mutations:
            with self.subTest(pattern=pattern):
                support.assert_rejected(self, self.book, pattern, call)
        self.assertEqual(self.book.current(SOURCE, TENDER), self.current)

    def test_replay_writes_nothing(self):
        support.assert_replayed(self, self.book, [NOTICE, CORRIGENDUM, dict(NOTICE, cells=NOTICE["cells"][::-1])])


if __name__ == "__main__":
    unittest.main()
