"""B02.05: a blocked route stops, keeps its last success and prompts an immediate check of
an authorised alternative."""
from copy import deepcopy
import json
import unittest

from live.worker import Worker
from live.tests.support import (AT, BODY, MIRROR, RESOURCES, Clock, FakeNet, moved, ok, profile,
                                status, tripwire, without)


MIRRORED = b"<html><table><tr><td>Bridge works (mirror)</td></tr></table></html>"
BLOCKS = {
    "forbidden": (status(403), "access_challenge", 403, "bids.example"),
    "throttled": (status(429), "access_challenge", 429, "bids.example"),
    "captcha page": (ok(b"<form>Type the CAPTCHA</form>"), "access_challenge", 200, "bids.example"),
    "unexpected redirect": (moved(RESOURCES["external"]), "unexpected_redirect", 302, None),
}


def with_alternatives(*names):
    spec = profile()
    spec["routes"]["latest"]["alternatives"] = list(names)
    return spec


class BlockedRoutes(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tripwire(self)
        self.clock = Clock()

    def build(self, pages, spec=None):
        net = FakeNet(pages)
        return net, Worker(spec or with_alternatives("mirror"), resolver=net.resolve,
                           connect=net.connect, clock=self.clock, system_clock=self.clock)

    async def block(self, page, spec=None, mirror=ok(MIRRORED)):
        """Succeed once, then meet `page` on the next permitted check an hour later."""
        net, worker = self.build({RESOURCES["latest"]: [ok(), page], RESOURCES["mirror"]: mirror},
                                 spec)
        await worker.run(dict(key="t1", route="latest"))
        self.clock.advance(61)
        outcome, body = await worker.run(dict(key="t2", route="latest"))
        return net, worker, outcome, body

    async def test_fixed_success_records_the_last_good_time(self):
        net, worker = self.build({RESOURCES["latest"]: ok()})
        outcome, body = await worker.run(dict(key="t1", route="latest"))
        self.assertEqual((outcome["status"], outcome["alternative"], body), ("received", None, BODY))
        state = worker.routes.snapshot()["routes"]["latest"]
        self.assertEqual(state["last_success"], AT)
        self.assertEqual(state["health"], dict(lastAttempt=AT, lastSuccess=AT, result="success",
                                               httpStatus=200, retainedCount=1))
        self.assertEqual(net.hosts(), ["bids.example"])

    async def test_blocked_listing_keeps_last_good_time_and_checks_alternative_now(self):
        # Pass condition: a blocked listing preserves its last good time and
        # prompts an immediate permitted alternative check.
        for label, (page, reason, code, host) in BLOCKS.items():
            with self.subTest(label):
                self.clock = Clock()
                net, worker, outcome, body = await self.block(page)
                blocked_at = self.clock().strftime("%Y-%m-%dT%H:%M:%SZ")
                self.assertEqual((outcome["status"], outcome["reason"], outcome["http_status"]),
                                 ("blocked", reason, code))
                state = worker.routes.snapshot()["routes"]["latest"]
                self.assertEqual((state["status"], state["last_success"]), ("stopped", AT))
                health = state["health"]
                self.assertEqual((health["lastSuccess"], health["lastAttempt"], health["result"]),
                                 (AT, blocked_at, "failed"))
                self.assertEqual(health["records"], [dict(id=state["last_sha256"], checked=AT)])
                alternative = outcome["alternative"]
                self.assertEqual((alternative["route"], alternative["status"], alternative["at"]),
                                 ("mirror", "received", blocked_at))
                self.assertEqual(body, MIRRORED)
                self.assertEqual(net.hosts(), ["bids.example", "bids.example", "mirror.example"])
                self.assertEqual(worker.routes.snapshot()["hosts"].get("bids.example", {})
                                 .get("route"), "latest" if host else None)
                # The stopped route is never retried around, even after its interval.
                self.clock.advance(120)
                later, _ = await worker.run(dict(key="t3", route="latest"))
                self.assertEqual((later["status"], later["reason"], later["alternative"]),
                                 ("refused", "route_stopped", None))
                self.assertEqual(len(net.wire), 3)

    async def test_unauthorised_alternatives_are_skipped_without_side_effects(self):
        unrated = with_alternatives("mirror")
        unrated["panel"] = without(unrated["panel"], "listing", MIRROR)
        cases = (("same challenged host", with_alternatives("active"), "host_stopped"),
                 ("publisher cadence unknown", unrated, "cadence_unknown"))
        for label, spec, reason in cases:
            with self.subTest(label):
                self.clock = Clock()
                net, worker, outcome, body = await self.block(status(403), spec)
                self.assertEqual((outcome["alternative"], body), (None, None))
                self.assertEqual(outcome["skipped"], [dict(route=spec["routes"]["latest"]
                                                           ["alternatives"][0], reason=reason)])
                self.assertEqual(net.hosts(), ["bids.example", "bids.example"])
                state = worker.routes.snapshot()["routes"]
                self.assertEqual(state["latest"]["last_success"], AT)
                other = spec["routes"]["latest"]["alternatives"][0]
                self.assertEqual((state[other]["last_attempt"], state[other]["status"]),
                                 (None, "active"))
        # An alternative checked within its own interval is not checked again.
        self.clock = Clock()
        spec = with_alternatives("mirror")
        spec["routes"]["mirror"]["interval_minutes"] = 120
        net, worker = self.build({RESOURCES["latest"]: [ok(), status(403)],
                                  RESOURCES["mirror"]: ok(MIRRORED)}, spec)
        await worker.run(dict(key="t1", route="latest"))
        await worker.run(dict(key="m1", route="mirror"))
        self.clock.advance(61)
        outcome, _ = await worker.run(dict(key="t2", route="latest"))
        self.assertEqual(outcome["skipped"], [dict(route="mirror", reason="interval")])
        self.assertEqual(net.hosts(), ["bids.example", "mirror.example", "bids.example"])
        for bad in (["latest"], ["corrigenda"], ["mirror", "mirror"], ["missing"]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.build({}, with_alternatives(*bad))

    async def test_replay_of_a_blocked_listing_repeats_nothing(self):
        net, worker, first, body = await self.block(status(403))
        events = deepcopy(worker.routes.events)
        again, repeat = await worker.run(dict(key="t2", route="latest"))
        self.assertEqual((again, repeat), (first, None))
        self.assertEqual((len(net.wire), worker.routes.events), (3, events))
        self.clock = Clock()
        fresh_net, fresh, replay, fresh_body = await self.block(status(403))
        self.assertEqual(json.dumps(replay, sort_keys=True), json.dumps(first, sort_keys=True))
        self.assertEqual((fresh_body, fresh_net.wire), (body, net.wire))


if __name__ == "__main__":
    unittest.main()
