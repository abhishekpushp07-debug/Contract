"""B02.03: every redirect is checked against the same policy as the first request."""
import json
import unittest

from network.policy import Blocked
from live.redirects import follows, scope
from live.worker import Worker
from live.tests.support import (CDN, FOREIGN, IDENTITY, RESOURCES, Clock, FakeNet, grant, moved,
                                ok, profile, tripwire, without)


PDF = b"%PDF-1.7 synthetic bill of quantities"
CHAIN = {RESOURCES["boq"]: moved(RESOURCES["cdn-boq"]),
         RESOURCES["cdn-boq"]: moved(RESOURCES["cdn-final"]),
         RESOURCES["cdn-final"]: ok(PDF)}
OFF_LIST = {
    "unapproved host": RESOURCES["external"],
    "host approved only for another source": RESOURCES["foreign"],
    "allowlisted path not declared for this route": RESOURCES["portal-other"],
    "unknown path on the permitted redirect host": CDN + "/files/boq-7-copy",
    "downgrade to plain HTTP": "http://cdn.example/files/boq-7-final",
}


def other_source():
    """A second reviewed source whose own allowlist does include the foreign host."""
    spec = profile()
    identity = dict(IDENTITY, tenant="south")
    for row in spec["onboarding"]["candidates"] + spec["onboarding"]["links"]:
        row.update(identity)
    spec["allowlist"] = [grant("other", FOREIGN, "/files/")]
    spec["routes"] = dict(foreign=dict(resource="foreign", kind="document", interval_minutes=60))
    return spec


class RedirectPolicy(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tripwire(self)
        self.clock = Clock()

    def build(self, pages, spec=None):
        net = FakeNet(pages)
        return net, Worker(spec or profile(), resolver=net.resolve, connect=net.connect,
                           clock=self.clock, system_clock=self.clock)

    async def test_fixed_declared_chain_is_rechecked_at_every_hop(self):
        net, worker = self.build(CHAIN)
        outcome, body = await worker.run(dict(key="doc-1", route="boq"))
        self.assertEqual((outcome["status"], body), ("received", PDF))
        self.assertEqual(outcome["requests"], [
            dict(url=RESOURCES["boq"], grant="files", status=302),
            dict(url=RESOURCES["cdn-boq"], grant="cdn", status=302),
            dict(url=RESOURCES["cdn-final"], grant="cdn", status=200)])
        self.assertEqual(net.lookups, ["bids.example", "cdn.example", "cdn.example"])
        self.assertEqual(len(net.connections), 3)

    async def test_permitted_first_redirect_cannot_authorise_a_later_one_off_the_list(self):
        # Pass condition: a permitted first redirect cannot authorise a later
        # redirect outside the approved destination list.
        for label, location in OFF_LIST.items():
            with self.subTest(label):
                net, worker = self.build(dict(CHAIN, **{RESOURCES["cdn-boq"]: moved(location)}))
                outcome, body = await worker.run(dict(key="doc-1", route="boq"))
                self.assertEqual((outcome["status"], outcome["reason"], body),
                                 ("blocked", "unexpected_redirect", None))
                self.assertEqual([r["status"] for r in outcome["requests"]], [302, 302])
                self.assertEqual(net.hosts(), ["bids.example", "cdn.example"])
                self.assertEqual(net.lookups, ["bids.example", "cdn.example"])
                self.assertEqual(len(net.connections), 2)
                state = worker.routes.snapshot()["routes"]["boq"]
                self.assertEqual((state["status"], state["last_success"]), ("stopped", None))
                self.assertIsNone(outcome["material"])
        # The other source does approve the foreign host and may fetch it directly.
        net, worker = self.build({RESOURCES["foreign"]: ok(PDF)}, other_source())
        outcome, body = await worker.run(dict(key="doc-1", route="foreign"))
        self.assertEqual((outcome["status"], body, net.hosts()), ("received", PDF, ["other.example"]))

    async def test_each_hop_needs_its_own_publisher_permission(self):
        spec = profile()
        spec["panel"] = without(spec["panel"], "retrieve", CDN)
        net, worker = self.build(CHAIN, spec)
        outcome, body = await worker.run(dict(key="doc-1", route="boq"))
        self.assertEqual((outcome["status"], outcome["reason"], body), ("blocked", "permission", None))
        self.assertEqual((net.lookups, net.hosts()), (["bids.example"], ["bids.example"]))

    async def test_declared_hop_outside_the_allowlist_is_refused_before_any_request(self):
        spec = profile()
        spec["routes"]["boq"]["redirects"] = ["cdn-boq", "foreign"]
        net, worker = self.build(CHAIN, spec)
        before = worker.routes.snapshot()
        outcome, body = await worker.run(dict(key="doc-1", route="boq"))
        self.assertEqual((outcome["status"], outcome["reason"], body),
                         ("refused", "destination_review", None))
        self.assertEqual((net.lookups, net.connections, net.wire), ([], [], []))
        self.assertEqual((worker.routes.snapshot(), worker.journal), (before, {}))
        policy, panel = worker.profile["policy"], worker.profile["panel"]
        with self.assertRaises(Blocked):
            scope(policy, panel, [RESOURCES["boq"], RESOURCES["cdn-boq"], RESOURCES["external"]])
        scoped = scope(policy, panel, [RESOURCES["boq"], RESOURCES["cdn-boq"]])
        self.assertEqual(scoped["policy"]["limits"]["redirects"], 1)
        self.assertEqual([g["path"] for g in scoped["policy"]["grants"]],
                         ["/files/boq-7", "/files/boq-7"])
        self.assertEqual(sorted(r["id"] for r in scoped["panel"]["resources"]), ["boq", "cdn-boq"])
        audit = dict(requests=[dict(url=RESOURCES["boq"]), dict(url=RESOURCES["portal-other"])])
        self.assertFalse(follows(audit, scoped["urls"]))
        self.assertTrue(follows(dict(requests=audit["requests"][:1]), scoped["urls"]))
        for bad in ("cdn-boq", ["boq"], ["cdn-boq", "cdn-boq"], ["missing"],
                    ["cdn-boq", "cdn-final", "mirror", "latest"]):
            spec = profile()
            spec["routes"]["boq"]["redirects"] = bad
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.build(CHAIN, spec)

    async def test_replay_of_a_stopped_chain_sends_nothing_new(self):
        pages = dict(CHAIN, **{RESOURCES["cdn-boq"]: moved(RESOURCES["external"])})
        net, worker = self.build(pages)
        first, _ = await worker.run(dict(key="doc-1", route="boq"))
        again, body = await worker.run(dict(key="doc-1", route="boq"))
        self.assertEqual((again, body, len(net.wire)), (first, None, 2))
        self.clock.advance(120)
        later, _ = await worker.run(dict(key="doc-2", route="boq"))
        self.assertEqual((later["status"], later["reason"], len(net.wire)),
                         ("refused", "route_stopped", 2))
        self.clock.advance(-120)
        fresh_net, fresh = self.build(pages)
        replay, _ = await fresh.run(dict(key="doc-1", route="boq"))
        self.assertEqual(json.dumps(replay, sort_keys=True), json.dumps(first, sort_keys=True))
        self.assertEqual(fresh_net.wire, net.wire)


if __name__ == "__main__":
    unittest.main()
