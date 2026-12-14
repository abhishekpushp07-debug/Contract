"""R36 group 1 (change channels): A, B and A-prime runs on synthetic routes, captures and channel events."""
import tempfile
import unittest

from v3.r36 import channels as C
from v3.r36 import fixtures as F
from v3.r36.core import PrivateRecord, Queue, Rejected, digest

PLANNED = {"R-EPROC", "R-BOARD", "R-BUYER", "R-NEWS"}


class TestR36_01(unittest.TestCase):
    """R36.01 The designated amendment portal stays the required check even when buyer copies exist."""

    def run_plan(self, planned):
        return C.required_checks(C.index_routes(F.rfp(), F.routes()), planned)

    def test_a_original(self):
        index = C.index_routes(F.rfp(), F.routes())
        self.assertEqual({k: (v["clause"], v["required"], v["secondary"]) for k, v in index.items()},
                         {"corrigendum": ("4.1", "R-EPROC", ["R-BUYER"]), "extension": ("4.2", "R-EPROC", ["R-BUYER"]),
                          "cancellation": ("4.3", "R-BOARD", ["R-NEWS"])})
        got = self.run_plan(PLANNED)
        self.assertEqual({k: v["checked"] for k, v in got.items()},
                         {"cancellation": True, "corrigendum": True, "extension": True})
        bad = dict(F.rfp(), clauses=[dict(F.rfp()["clauses"][0], route="R-BUYER")])
        with self.assertRaises(Rejected) as refused:
            C.index_routes(bad, F.routes())
        self.assertEqual(refused.exception.reason, "copy_not_designatable")

    def test_b_changed(self):
        base = self.run_plan(PLANNED)
        got = self.run_plan(PLANNED - {"R-EPROC"})
        self.assertEqual(got["corrigendum"], {"required": "R-EPROC", "checked": False, "secondary_seen": ["R-BUYER"],
                                              "gap": "designated_route_unchecked"})
        self.assertEqual(got["extension"]["gap"], "designated_route_unchecked")
        self.assertEqual(got["cancellation"], base["cancellation"])

    def test_a_replay(self):
        first = self.run_plan(PLANNED)
        self.run_plan(PLANNED - {"R-EPROC"})
        again = self.run_plan(PLANNED)
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(sorted(again), ["cancellation", "corrigendum", "extension"])


class TestR36_02(unittest.TestCase):
    """R36.02 A changed closing instant on a permitted detail page enters revision review."""

    def run_captures(self, closing, queue):
        out = [C.closing_review(F.detail(closing=closing), F.verified_closing(), queue, F.RULES),
               C.closing_review(F.detail("TND-2", "18 Dec 2026 17:00"), F.verified_closing(), queue, F.RULES)]
        return out

    def test_a_original(self):
        queue = Queue()
        self.assertEqual(self.run_captures("21 December 2026 15:00", queue), [None, None])
        self.assertEqual(queue.items, [])
        with self.assertRaises(Rejected) as refused:
            C.closing_review(F.detail(permitted=False), F.verified_closing(), queue, F.RULES)
        self.assertEqual(refused.exception.reason, "detail_not_permitted")

    def test_b_changed(self):
        queue = Queue()
        item, sibling = self.run_captures("21 December 2026 16:00", queue)
        self.assertEqual((item["kind"], item["tender"], item["field"], item["before"], item["after"]),
                         ("revision_review", "TND-1", "closing", "2026-12-21T09:30:00Z", "2026-12-21T10:30:00Z"))
        self.assertIsNone(sibling)
        self.run_captures("21 December 2026 16:00", queue)
        self.assertEqual(len(queue.items), 1)

    def test_a_replay(self):
        first_q = Queue()
        first = self.run_captures("21 December 2026 15:00", first_q)
        self.run_captures("21 December 2026 16:00", Queue())
        again_q = Queue()
        again = self.run_captures("21 December 2026 15:00", again_q)
        self.assertEqual(digest([again, again_q.items]), digest([first, first_q.items]))
        self.assertEqual(again_q.items, [])


class TestR36_03(unittest.TestCase):
    """R36.03 A new attachment version token prompts comparison even with an unchanged title."""

    FILES = [("BOQ-1", "v3", "Bill of quantities"), ("DRG-7", "r1", "Single line diagram")]

    def run_watch(self, second):
        queue = Queue()
        watch = C.VersionWatch(queue)
        for ref, token, title in self.FILES:
            watch.observe(ref, token, title)
        results = [watch.observe(ref, token, title) for ref, token, title in second]
        return results, queue, watch

    def test_a_original(self):
        results, queue, watch = self.run_watch(self.FILES)
        self.assertEqual(results, [None, None])
        self.assertEqual(queue.items, [])
        self.assertEqual(watch.tokens, {"BOQ-1": "v3", "DRG-7": "r1"})

    def test_b_changed(self):
        results, queue, watch = self.run_watch([("BOQ-1", "v4", "Bill of quantities"), self.FILES[1]])
        self.assertEqual((results[0]["kind"], results[0]["ref"], results[0]["before"], results[0]["after"],
                          results[0]["title"]), ("compare_file", "BOQ-1", "v3", "v4", "Bill of quantities"))
        self.assertIsNone(results[1])
        self.assertEqual(watch.tokens["DRG-7"], "r1")
        self.assertIsNone(watch.observe("BOQ-1", "v4", "Bill of quantities"))
        self.assertEqual(len(queue.items), 1)

    def test_a_replay(self):
        first = self.run_watch(self.FILES)
        self.run_watch([("BOQ-1", "v4", "Bill of quantities"), self.FILES[1]])
        again = self.run_watch(self.FILES)
        self.assertEqual(digest([again[0], again[1].items, again[2].tokens]),
                         digest([first[0], first[1].items, first[2].tokens]))
        self.assertEqual(again[1].items, [])


class TestR36_04(unittest.TestCase):
    """R36.04 A material change recorded only in meeting minutes enters the amendment review queue."""

    def test_a_original(self):
        queue = C.channel_queue(F.channel_events())
        self.assertEqual([(i["tender"], i["clause"], i["channel"]) for i in queue.items],
                         [("TND-2", "3.1", "bulletin"), ("TND-3", "2.4", "portal_alert"),
                          ("TND-2", "file:BOQ-2", "replacement_file")])
        with self.assertRaises(Rejected) as refused:
            C.channel_queue([{"id": "EV-X", "channel": "fax"}])
        self.assertEqual(refused.exception.reason, "no_reader_for_channel")

    def test_b_changed(self):
        base = C.channel_queue(F.channel_events())
        queue = C.channel_queue(F.channel_events(minutes_condition=True))
        minutes = [i for i in queue.items if i["channel"] == "minutes"]
        self.assertEqual([(i["tender"], i["clause"], i["source"], i["text"]) for i in minutes],
                         [("TND-1", "7.2", "EV-MIN-1", "Bank guarantee validity revised to 120 days")])
        self.assertEqual(digest([i for i in queue.items if i["channel"] != "minutes"]), digest(base.items))
        C.channel_queue(F.channel_events(minutes_condition=True), queue)
        self.assertEqual(len(queue.items), 4)

    def test_a_replay(self):
        first = C.channel_queue(F.channel_events())
        C.channel_queue(F.channel_events(minutes_condition=True))
        again = C.channel_queue(F.channel_events())
        self.assertEqual(digest(again.items), digest(first.items))
        self.assertEqual(len(again.items), 3)


class TestR36_05(unittest.TestCase):
    """R36.05 An inaccessible correction channel stays an explicit gap despite successful invitation checks."""

    def test_a_original(self):
        got = C.route_gaps(F.expected_routes(), F.access(), F.observations())
        self.assertEqual({t: (e["complete"], [c["route"] for c in e["covered"]]) for t, e in got.items()},
                         {"TND-1": (True, ["R-LIST", "R-EPROC"]), "TND-2": (True, ["R-LIST", "R-WRCORR"])})

    def test_b_changed(self):
        base = C.route_gaps(F.expected_routes(), F.access(), F.observations())
        got = C.route_gaps(F.expected_routes(), F.access(**{"R-EPROC": "deny"}), F.observations())
        self.assertEqual(got["TND-1"]["gaps"], [{"route": "R-EPROC", "purpose": "correction",
                                                 "reason": "no_authorised_access"}])
        self.assertEqual(got["TND-1"]["covered"], [{"route": "R-LIST", "purpose": "invitation"}])
        self.assertFalse(got["TND-1"]["complete"])
        self.assertEqual(got["TND-2"], base["TND-2"])

    def test_a_replay(self):
        first = C.route_gaps(F.expected_routes(), F.access(), F.observations())
        C.route_gaps(F.expected_routes(), F.access(**{"R-EPROC": "deny"}), F.observations())
        again = C.route_gaps(F.expected_routes(), F.access(), F.observations())
        self.assertEqual(digest(again), digest(first))


class TestGroupR36_1(unittest.TestCase):
    """R36-1 A portal publishing corrections on a separate channel from tenders is still watched and gapped."""

    def scenario(self, root, correction_checked):
        index = C.index_routes(F.rfp(), F.routes())
        planned = {"R-LIST", "R-BUYER", "R-BOARD"} | ({"R-EPROC"} if correction_checked else set())
        checks = C.required_checks(index, planned)
        obs = [o for o in F.observations() if correction_checked or o["route"] != "R-EPROC"]
        gaps = C.route_gaps(F.expected_routes(), F.access(), obs)
        events = [{"id": "EV-COR-1", "channel": "portal_alert", "tender": "TND-1", "clause": "4.1",
                   "text": "Corrigendum 1 posted on the corrigendum list"}] if correction_checked else []
        queue = C.channel_queue(events)
        record = PrivateRecord(root)
        diff = {"tender": "TND-1", "corrigendum_check": checks["corrigendum"], "gaps": gaps["TND-1"]["gaps"]}
        review = {"queue": queue.items, "synthetic": True}
        wrote = [record.write("diff-r36-1-" + str(correction_checked), diff),
                 record.write("review-r36-1-" + str(correction_checked), review)]
        return checks, gaps, queue, record, wrote

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            checks, gaps, queue, record, wrote = self.scenario(root, False)
            self.assertEqual(checks["corrigendum"]["gap"], "designated_route_unchecked")
            self.assertEqual(checks["corrigendum"]["secondary_seen"], ["R-BUYER"])
            self.assertEqual(gaps["TND-1"]["gaps"], [{"route": "R-EPROC", "purpose": "correction",
                                                      "reason": "not_observed"}])
            self.assertEqual(queue.items, [])
            checks2, gaps2, queue2, _, _ = self.scenario(root, True)
            self.assertIsNone(checks2["corrigendum"]["gap"])
            self.assertTrue(gaps2["TND-1"]["complete"])
            self.assertEqual([(i["tender"], i["channel"], i["source"]) for i in queue2.items],
                             [("TND-1", "portal_alert", "EV-COR-1")])
            # Replay the original unchanged: same digests, no duplicate private records.
            again = self.scenario(root, False)
            self.assertEqual(digest(again[0]), digest(checks))
            self.assertEqual(digest(again[1]), digest(gaps))
            self.assertEqual(again[4], [False, False])
            self.assertEqual(len(record.names()), 4)


if __name__ == "__main__":
    unittest.main()
