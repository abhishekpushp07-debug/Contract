"""Group check B02-1: an unapproved interval, a missing rights decision or an unexpected
redirect stops retrieval."""
import json
import unittest

from live.worker import Worker
from live.tests.support import (BODY, PORTAL, RESOURCES, Clock, FakeNet, moved, ok, profile,
                                tripwire, without)


PDF = b"%PDF-1.7 synthetic bill of quantities"
PAGES = {RESOURCES["latest"]: ok(), RESOURCES["boq"]: moved(RESOURCES["cdn-boq"]),
         RESOURCES["cdn-boq"]: moved(RESOURCES["cdn-final"]), RESOURCES["cdn-final"]: ok(PDF)}


def unresolved_robots():
    spec = profile()
    for snapshot in spec["panel"]["snapshots"]:
        snapshot.pop("robots")
    return spec


def fast_route():
    spec = profile()
    spec["routes"]["latest"]["interval_minutes"] = 15
    return spec


def panel_without(action):
    spec = profile()
    spec["panel"] = without(spec["panel"], action, PORTAL)
    return spec


class GroupCheck(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tripwire(self)
        self.clock = Clock()

    def build(self, spec=None, pages=PAGES):
        net = FakeNet(pages)
        return net, Worker(spec or profile(), resolver=net.resolve, connect=net.connect,
                           clock=self.clock, system_clock=self.clock)

    async def test_control_retrieves_listing_and_declared_chain(self):
        net, worker = self.build()
        listing, page = await worker.run(dict(key="t1", route="latest"))
        document, pdf = await worker.run(dict(key="d1", route="boq"))
        self.assertEqual([listing["status"], document["status"], page, pdf],
                         ["received", "received", BODY, PDF])
        self.assertEqual(len(net.wire), 4)

    async def test_unapproved_interval_stops_retrieval(self):
        net, worker = self.build(fast_route())
        outcome, body = await worker.run(dict(key="t1", route="latest"))
        self.assertEqual((outcome["status"], outcome["reason"], body), ("refused", "cadence_deny", None))
        self.assertEqual((net.lookups, net.wire), ([], []))
        net, worker = self.build()
        await worker.run(dict(key="t1", route="latest"))
        self.clock.advance(59)
        early, body = await worker.run(dict(key="t2", route="latest"))
        self.assertEqual((early["status"], early["reason"], body), ("refused", "interval", None))
        self.assertEqual(len(net.wire), 1)

    async def test_missing_rights_decision_stops_retrieval(self):
        cases = (("no retrieval grant", panel_without("retrieve"), "access_unknown"),
                 ("no listing grant", panel_without("listing"), "cadence_unknown"),
                 ("robots unresolved", unresolved_robots(), "access_unknown"))
        for label, spec, reason in cases:
            with self.subTest(label):
                net, worker = self.build(spec)
                outcome, body = await worker.run(dict(key="t1", route="latest"))
                self.assertEqual((outcome["status"], outcome["reason"], body), ("refused", reason, None))
                self.assertEqual((net.lookups, net.connections, net.wire), ([], [], []))
                self.assertEqual((worker.journal, worker.routes.events), ({}, []))

    async def test_unexpected_redirect_stops_retrieval(self):
        cases = (("listing to an allowlisted but undeclared page", "latest",
                  {RESOURCES["latest"]: moved(PORTAL + "/tenders/other")}, 1),
                 ("second hop off the approved list", "boq",
                  {RESOURCES["cdn-boq"]: moved(RESOURCES["external"])}, 2))
        for label, route, change, sent in cases:
            with self.subTest(label):
                net, worker = self.build(pages=dict(PAGES, **change))
                outcome, body = await worker.run(dict(key="r1", route=route))
                self.assertEqual((outcome["status"], outcome["reason"], body),
                                 ("blocked", "unexpected_redirect", None))
                self.assertEqual(len(net.wire), sent)
                self.assertNotIn("unlisted.example", net.lookups)
                self.assertEqual(worker.routes.snapshot()["routes"][route]["status"], "stopped")
                again, _ = await worker.run(dict(key="r1", route=route))
                self.assertEqual(json.dumps(again, sort_keys=True), json.dumps(outcome, sort_keys=True))
                self.assertEqual(len(net.wire), sent)


if __name__ == "__main__":
    unittest.main()
