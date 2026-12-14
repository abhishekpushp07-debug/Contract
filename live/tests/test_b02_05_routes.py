"""B02.05: a blocked route stops, keeps its last success and prompts an immediate check of
an authorised alternative."""
from copy import deepcopy
import json
import unittest

from live import state
from live.profile import load
from live.routes import RouteBook
from live.worker import Worker
from live.tests.support import (AT, BODY, LATER, MIRROR, RESOURCES, Clock, FakeNet, moved, ok,
                                profile, status, tripwire, without)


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


    async def test_route_and_host_stops_survive_a_restart(self):
        net, worker, first, _ = await self.block(status(403))
        saved = worker.snapshot()
        text = json.dumps(saved)
        self.assertEqual(text, json.dumps(saved, sort_keys=True))  # Deterministic key order.
        self.assertEqual(worker.snapshot(), saved)
        self.assertEqual(saved["routes"]["latest"]["last_success"], AT)
        self.assertEqual(sorted(saved["hosts"]), ["bids.example"])
        fresh_net = FakeNet({url: ok() for url in RESOURCES.values()})
        restored = Worker(with_alternatives("mirror"), resolver=fresh_net.resolve,
                          connect=fresh_net.connect, clock=self.clock, system_clock=self.clock,
                          restore=json.loads(text))
        self.assertEqual(restored.snapshot(), saved)
        self.clock.advance(1)
        refusals = (("t3", "latest", "route_stopped"), ("a1", "active", "host_stopped"),
                    ("m2", "mirror", "interval"))
        for key, route, reason in refusals:
            outcome, body = await restored.run(dict(key=key, route=route))
            self.assertEqual((outcome["status"], outcome["reason"], body), ("refused", reason, None))
        replay, body = await restored.run(dict(key="t2", route="latest"))
        self.assertEqual((replay, body), (first, None))
        self.assertEqual((fresh_net.lookups, fresh_net.wire), ([], []))
        self.assertEqual(restored.snapshot(), saved)
        # Past its interval the authorised alternative is checked as usual.
        self.clock.advance(60)
        later, body = await restored.run(dict(key="m3", route="mirror"))
        self.assertEqual((later["status"], body, fresh_net.hosts()), ("received", BODY,
                                                                      ["mirror.example"]))

    async def test_malformed_or_foreign_snapshots_are_refused(self):
        net, worker, first, _ = await self.block(status(403))
        saved = worker.snapshot()
        pristine = deepcopy(saved)
        earlier = "2026-12-01T09:30:00Z"

        def edit(change):
            bad = deepcopy(saved)
            change(bad)
            return bad

        def resume(bad):
            bad["routes"]["latest"].update(status="active", stopped=None)

        def impossible(bad):  # Consistent with the log, but no such day.
            for event in bad["events"]:
                if event["route"] == "mirror":
                    event["at"] = "2026-13-41T09:00:00Z"
            bad["routes"]["mirror"]["last_attempt"] = "2026-13-41T09:00:00Z"

        bad_snapshots = {
            "not an object": [saved],
            "unknown format": edit(lambda b: b.update(version=2)),
            "extra field": edit(lambda b: b.update(note="x")),
            "another source": edit(lambda b: b.update(source="other-source")),
            "unknown route": edit(lambda b: b["routes"].update(gone=b["routes"]["latest"])),
            "resumed route": edit(resume),
            "resumed route and host": edit(lambda b: (resume(b), b["hosts"].clear())),
            "host stop dropped": edit(lambda b: b["hosts"].clear()),
            "cadence clock rolled back": edit(
                lambda b: b["routes"]["mirror"].update(last_attempt=earlier)),
            "timestamp text": edit(lambda b: b["routes"]["latest"].update(last_attempt="today")),
            "impossible date": edit(impossible),
            "forged health": edit(lambda b: b["routes"]["latest"]["health"].update(
                result="success", httpStatus=200)),
            "journal of another job": edit(lambda b: b["journal"].update(t9=b["journal"]["t2"])),
            "refusal journaled": edit(lambda b: b["journal"]["t2"].update(status="refused")),
            "error message journaled": edit(
                lambda b: b["journal"]["t2"].update(error="RuntimeError: detail")),
            "alternative not authorised": edit(
                lambda b: b["journal"]["t2"]["alternative"].update(route="active")),
            "tuple": edit(lambda b: b["routes"]["latest"].update(stopped=tuple(
                b["routes"]["latest"]["stopped"].items()))),
            "not a number": edit(lambda b: b["routes"]["latest"]["stopped"].update(
                http_status=float("nan"))),
            "integer key": edit(lambda b: b["hosts"].update({1: b["hosts"]["bids.example"]})),
        }
        for label, bad in bad_snapshots.items():
            with self.subTest(label), self.assertRaises(ValueError):
                Worker(with_alternatives("mirror"), resolver=net.resolve, connect=net.connect,
                       clock=self.clock, system_clock=self.clock, restore=bad)
        self.assertEqual((saved, len(net.wire)), (pristine, 3))
        restored = Worker(with_alternatives("mirror"), resolver=net.resolve, connect=net.connect,
                          clock=self.clock, system_clock=self.clock, restore=saved)
        self.assertEqual(restored.snapshot(), pristine)

    def test_regressed_clock_stops_the_route_instead_of_raising(self):
        digest = "a" * 64
        cases = (("failure", lambda book, at: book.fail("latest", at, "read_timeout", None),
                  None, None),
                 ("challenge", lambda book, at: book.stop("latest", at, "access_challenge", 403,
                                                          "bids.example"), 403, "bids.example"))
        for label, failure, code, host in cases:
            for at in ("2026-12-01T08:59:00Z", AT):  # Earlier than, or equal to, the success.
                with self.subTest(label, at=at):
                    book = RouteBook(["latest", "active"])
                    book.start("latest", AT)
                    book.succeed("latest", AT, digest)
                    health = deepcopy(book.state["latest"]["health"])
                    failure(book, at)
                    route = book.state["latest"]
                    self.assertEqual((route["status"], route["stopped"]),
                                     ("stopped", dict(at=at, reason="clock_regressed",
                                                      http_status=code)))
                    self.assertEqual((route["last_success"], route["health"]), (AT, health))
                    self.assertEqual(book.events[-1], dict(route="latest", at=at, event="stopped",
                                                           reason="clock_regressed",
                                                           http_status=code, host=host))
                    self.assertEqual(book.refusal("latest", ["bids.example"], LATER, 60),
                                     "route_stopped")
                    if host:
                        self.assertEqual(book.hosts[host]["reason"], "access_challenge")
                    # A restart keeps the stop.
                    profile_ = load(profile())
                    again, _ = state.restore(profile_, state.dump(profile_, book, {}))
                    self.assertEqual((again.state["latest"], again.hosts, again.events),
                                     (book.state["latest"], book.hosts, book.events))


if __name__ == "__main__":
    unittest.main()
