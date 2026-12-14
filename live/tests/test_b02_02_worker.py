"""B02.02: an isolated read-only worker validates destinations before every real request."""
from copy import deepcopy
import json
import unittest

from network.boundary import resolve
from network.policy import Blocked
from live.worker import Worker, _Seams
from live.tests.support import (ADDRESSES, AGENT, AT, BODY, RESOURCES, Clock, FakeNet, ok,
                                profile, status, tripwire)


LINKING = BODY.replace(b"Bridge works", b'<a href="' + RESOURCES["external"].encode() + b'">BOQ</a>')
HEADERS = ["Accept-Encoding", "Connection", "Host", "User-Agent"]


class IsolatedWorker(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tripwire(self)
        self.net = FakeNet({RESOURCES["latest"]: ok(LINKING)})
        self.clock = Clock()
        self.worker = self.build(self.net)

    def build(self, net, spec=None):
        return Worker(spec or profile(), resolver=net.resolve, connect=net.connect,
                      clock=self.clock, system_clock=self.clock)

    async def test_fixed_listing_job_sends_one_plain_get_to_the_pinned_peer(self):
        outcome, body = await self.worker.run(dict(key="job-1", route="latest"))
        self.assertEqual(body, LINKING)
        expected = dict(job="job-1", route="latest", kind="listing", at=AT, status="received",
                        reason="received", http_status=200,
                        requests=[dict(url=RESOURCES["latest"], grant="portal", status=200)])
        self.assertEqual({k: outcome[k] for k in expected}, expected)
        self.assertEqual(set(outcome["gate"].values()), {"allow"})
        self.assertEqual(outcome["material"]["state"], "unprocessed")
        self.assertEqual(self.net.lookups, ["bids.example"])
        self.assertEqual(self.net.connections, [dict(address=ADDRESSES["bids.example"], port=443,
                                                     host="bids.example", tls=True)])
        self.assertEqual(self.net.wire, [dict(method="GET", url=RESOURCES["latest"],
                                              headers=HEADERS, agent=AGENT)])

    async def test_unapproved_document_host_receives_no_request_even_when_linked(self):
        # Pass condition: an unapproved document host receives no request,
        # even when an official listing links there.
        _, listing = await self.worker.run(dict(key="job-1", route="latest"))
        self.assertIn(RESOURCES["external"].encode(), listing)
        before = self.worker.routes.snapshot()
        for route in ("external", "foreign"):
            outcome, body = await self.worker.run(dict(key="doc-" + route, route=route))
            self.assertEqual((outcome["status"], outcome["reason"], body),
                             ("refused", "destination_review", None))
            # Publisher terms allow retrieval there. That alone never adds a destination.
            self.assertEqual(outcome["gate"]["access"], "allow")
            self.assertEqual(outcome["requests"], [])
        self.assertEqual(self.net.lookups, ["bids.example"])
        self.assertEqual(self.net.hosts(), ["bids.example"])
        self.assertEqual(len(self.net.connections), 1)
        self.assertEqual(self.worker.routes.snapshot(), before)
        self.assertEqual(list(self.worker.journal), ["job-1"])

    async def test_seams_recheck_each_hop_before_dns_and_connection(self):
        seams = _Seams(self.worker.profile["policy"]["grants"], self.net.resolve, self.net.connect)
        tls = object()
        calls = (lambda: seams.resolve("unlisted.example", 443),
                 lambda: seams.resolve("bids.example", 80),
                 lambda: seams.connect(ADDRESSES["unlisted.example"], 443,
                                       server_hostname="unlisted.example", ssl=tls),
                 lambda: seams.connect(ADDRESSES["cdn.example"], 443,
                                       server_hostname="bids.example", ssl=tls),
                 lambda: seams.connect(ADDRESSES["bids.example"], 443, server_hostname="bids.example"))
        for call in calls:
            with self.assertRaises(Blocked):
                await call()
        self.assertEqual((self.net.lookups, self.net.connections), ([], []))
        self.net.dns["bids.example"] = [ADDRESSES["cdn.example"]]
        outcome, body = await self.worker.run(dict(key="job-1", route="latest"))
        self.assertEqual((outcome["status"], outcome["reason"], body), ("blocked", "egress", None))
        self.assertEqual((self.net.connections, self.net.wire), ([], []))

    async def test_supplied_urls_and_unverified_sources_are_rejected_without_side_effects(self):
        before = self.worker.routes.snapshot()
        for job in (dict(key="job-1", route="external", url=RESOURCES["external"]),
                    dict(key="job-1", url=RESOURCES["external"]),
                    dict(key="job-1", route=RESOURCES["external"]),
                    dict(key="job 1", route="latest")):
            with self.subTest(job=job), self.assertRaises(ValueError):
                await self.worker.run(job)
        changes = (("onboarding", lambda p: p["onboarding"]["links"][0]["evidence"]
                    .update(kind="third_party")),
                   ("http entry", lambda p: p["allowlist"][0].update(origin="http://bids.example")),
                   ("anonymous agent", lambda p: p.update(agent="ContractV3/1")),
                   ("route url", lambda p: p["routes"]["latest"].update(url=RESOURCES["external"])))
        for label, change in changes:
            spec = profile()
            change(spec)
            with self.subTest(label), self.assertRaises(ValueError):
                self.build(self.net, spec)
        with self.assertRaises(ValueError):
            Worker(profile(), resolver=None, connect=self.net.connect, clock=self.clock,
                   system_clock=self.clock)
        self.assertEqual(self.worker.routes.snapshot(), before)
        self.assertEqual(self.worker.journal, {})
        self.assertEqual((self.net.lookups, self.net.connections, self.net.wire), ([], [], []))
        with self.assertRaises(AssertionError):
            await resolve("bids.example", 443)  # The tripwire guards the real resolver.

    async def test_replay_returns_the_recorded_outcome_without_a_second_request(self):
        first, body = await self.worker.run(dict(key="job-1", route="latest"))
        events = deepcopy(self.worker.routes.events)
        again, repeat = await self.worker.run(dict(key="job-1", route="latest"))
        self.assertEqual((again, repeat), (first, None))
        self.assertEqual(len(self.net.wire), 1)
        self.assertEqual(self.worker.routes.events, events)
        self.assertEqual(list(self.worker.journal), ["job-1"])
        with self.assertRaises(ValueError):
            await self.worker.run(dict(key="job-1", route="boq"))
        net = FakeNet(self.net.pages)
        fresh, fresh_body = await self.build(net).run(dict(key="job-1", route="latest"))
        self.assertEqual(json.dumps(fresh, sort_keys=True), json.dumps(first, sort_keys=True))
        self.assertEqual((fresh_body, net.wire), (body, self.net.wire))

    async def test_clock_skew_refuses_before_any_request_or_state_change(self):
        system = Clock()
        worker = Worker(profile(), resolver=self.net.resolve, connect=self.net.connect,
                        clock=self.clock, system_clock=system)
        before = worker.routes.snapshot()
        for seconds in (121, -242):
            system.advance(seconds=seconds)
            outcome, body = await worker.run(dict(key="job-1", route="latest"))
            self.assertEqual((outcome["status"], outcome["reason"], body),
                             ("refused", "clock_skew", None))
        self.assertEqual((self.net.lookups, self.net.wire), ([], []))
        self.assertEqual((worker.routes.snapshot(), worker.journal), (before, {}))
        system.advance(seconds=1)  # Exactly 120 seconds behind is still accepted.
        outcome, _ = await worker.run(dict(key="job-1", route="latest"))
        self.assertEqual((outcome["status"], len(self.net.wire)), ("received", 1))
        # The default system clock is real UTC time, far from this fixed test clock.
        default = Worker(profile(), resolver=self.net.resolve, connect=self.net.connect,
                         clock=self.clock)
        outcome, _ = await default.run(dict(key="job-2", route="latest"))
        self.assertEqual((outcome["reason"], len(self.net.wire)), ("clock_skew", 1))

    async def test_resolver_or_connector_errors_are_journaled_by_type_only(self):
        async def broken(*args, **kwargs):
            raise RuntimeError("synthetic private detail")

        for seam in ("resolver", "connect"):
            with self.subTest(seam):
                net = FakeNet({RESOURCES["latest"]: ok()})
                adapters = dict(dict(resolver=net.resolve, connect=net.connect), **{seam: broken})
                worker = Worker(profile(), clock=self.clock, system_clock=self.clock, **adapters)
                outcome, body = await worker.run(dict(key="job-1", route="latest"))
                self.assertEqual((outcome["status"], outcome["reason"], outcome["error"], body),
                                 ("blocked", "error", "RuntimeError", None))
                self.assertNotIn("private detail", json.dumps(outcome))
                self.assertEqual(set(worker.capacity.busy.values()), {0})
                self.assertEqual(list(worker.journal), ["job-1"])
                again, repeat = await worker.run(dict(key="job-1", route="latest"))
                self.assertEqual((again, repeat), (outcome, None))
                self.assertEqual(worker.routes.snapshot()["routes"]["latest"]["status"], "stopped")
                self.assertEqual(net.wire, [])

    async def test_access_challenge_stops_the_route_and_host_without_retry(self):
        pages = [status(code) for code in (401, 403, 407, 429, 451)]
        pages += [ok(b"<html>Enter the CAPTCHA shown</html>"), ok(b"<p>Your session has expired</p>")]
        for page in pages:
            with self.subTest(page=page[:12]):
                net = FakeNet({RESOURCES["latest"]: page, RESOURCES["corrigenda"]: ok()})
                worker = self.build(net)
                outcome, body = await worker.run(dict(key="job-1", route="latest"))
                self.assertEqual((outcome["status"], outcome["reason"], body),
                                 ("blocked", "access_challenge", None))
                self.clock.advance(120)
                for key, route, reason in (("job-2", "latest", "route_stopped"),
                                           ("job-3", "corrigenda", "host_stopped")):
                    later, _ = await worker.run(dict(key=key, route=route))
                    self.assertEqual((later["status"], later["reason"]), ("refused", reason))
                self.assertEqual(len(net.wire), 1)
                stop = worker.routes.snapshot()["hosts"]["bids.example"]
                self.assertEqual((stop["route"], stop["reason"]), ("latest", "access_challenge"))


if __name__ == "__main__":
    unittest.main()
