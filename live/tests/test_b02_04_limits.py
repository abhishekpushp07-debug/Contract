"""B02.04: bytes and duration are limited per response, and host capacity is reserved for
critical correction checks."""
import asyncio
import json
import unittest
from unittest import mock

from network.rules import review
from live.limits import DEFAULTS, GRACE_SECONDS, MIB, HostCapacity, deadline
from live.worker import Worker
from live.tests.support import (AGENT, HANG, RESOURCES, STALL, Clock, Drip, FakeNet, ok, profile,
                                tripwire)


READ_MS, TOTAL_MS, BYTES = 300, 900, 1024
CORRECTION = b"<html><p>Corrigendum 2: bid due date extended</p></html>"
HOSTS = ["bids.example", "cdn.example", "mirror.example"]


def bounded():
    spec = profile()
    spec["limits"] = dict(document=dict(read_ms=READ_MS, total_ms=TOTAL_MS, body_bytes=BYTES))
    spec["hosts"] = {"bids.example": dict(slots=2, reserved=1)}
    return spec


class ResponseLimits(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tripwire(self)
        self.clock = Clock()

    def build(self, pages, spec=None):
        net = FakeNet(pages)
        self.addCleanup(lambda: [task.cancel() for task in net.tasks])
        return net, Worker(spec or bounded(), resolver=net.resolve, connect=net.connect,
                           clock=self.clock, system_clock=self.clock)

    async def test_fixed_document_at_the_byte_limit_is_received(self):
        net, worker = self.build({RESOURCES["boq"]: ok(b"x" * BYTES)})
        outcome, body = await worker.run(dict(key="doc-1", route="boq"))
        self.assertEqual((outcome["status"], len(body)), ("received", BYTES))
        self.assertEqual(worker.capacity.busy, dict.fromkeys(HOSTS, 0))
        for limits in DEFAULTS.values():  # Every kind default fits the network maxima.
            review(dict(source="s", revision="r", agent=AGENT, grants=[], limits=limits))
        self.assertLess(DEFAULTS["correction"]["total_ms"], DEFAULTS["document"]["total_ms"])

    async def test_oversized_or_stalled_download_stops_while_correction_keeps_reserve(self):
        # Pass condition: an oversized or stalled download stops within limits,
        # while the correction check keeps its reserved capacity.
        cases = (("oversized", ok(b"x" * (4 * BYTES)), "body_size", READ_MS),
                 ("stalled body", STALL, "read_timeout", READ_MS),
                 ("silent peer", HANG, "read_timeout", READ_MS),
                 ("slow drip", Drip(40, 0.03), "total_timeout", TOTAL_MS))
        loop = asyncio.get_running_loop()
        for label, page, reason, bound in cases:
            with self.subTest(label):
                net, worker = self.build({RESOURCES["boq"]: page, RESOURCES["latest"]: ok(),
                                          RESOURCES["corrigenda"]: ok(CORRECTION)})
                start = loop.time()
                download = asyncio.create_task(worker.run(dict(key="doc-1", route="boq")))
                if label != "oversized":
                    await asyncio.wait_for(net.stalled.wait(), 2)
                    self.assertEqual(worker.capacity.busy["bids.example"], 1)
                    listing, _ = await worker.run(dict(key="list-1", route="latest"))
                    self.assertEqual((listing["status"], listing["reason"]), ("deferred", "capacity"))
                    correction, text = await worker.run(dict(key="fix-1", route="corrigenda"))
                    self.assertEqual((correction["status"], text), ("received", CORRECTION))
                    self.assertFalse(download.done())
                outcome, body = await asyncio.wait_for(download, 5)
                elapsed = loop.time() - start
                self.assertEqual((outcome["status"], outcome["reason"], body), ("failed", reason, None))
                self.assertLess(elapsed, bound / 1000 + 0.5)
                self.assertLess(net.consumed, 200 + BYTES)
                self.assertNotIn(RESOURCES["latest"], [entry["url"] for entry in net.wire])
                self.assertEqual(worker.capacity.busy, dict.fromkeys(HOSTS, 0))
                state = worker.routes.snapshot()["routes"]["boq"]
                self.assertEqual((state["status"], state["last_success"]), ("active", None))

    async def test_listing_default_cap_is_exactly_two_mebibytes(self):
        net, worker = self.build({RESOURCES["latest"]: ok(b"x" * (2 * MIB))}, profile())
        outcome, body = await worker.run(dict(key="list-1", route="latest"))
        self.assertEqual((outcome["status"], outcome["reason"], len(body or b"")),
                         ("received", "received", 2 * MIB))
        net, worker = self.build({RESOURCES["latest"]: ok(b"x" * (2 * MIB + 1))}, profile())
        outcome, body = await worker.run(dict(key="list-1", route="latest"))
        self.assertEqual((outcome["status"], outcome["reason"], body), ("failed", "body_size", None))
        self.assertLess(net.consumed, 2 * MIB)
        self.assertEqual(worker.capacity.busy, dict.fromkeys(HOSTS, 0))
        self.assertEqual(DEFAULTS["listing"]["body_bytes"], 2 * MIB)

    async def test_backstop_deadline_stops_a_client_that_never_returns(self):
        spec = profile()
        spec["limits"] = dict(listing=dict(total_ms=300))
        calls = []

        async def never(*args, **kwargs):
            calls.append(args[0])
            await asyncio.Event().wait()

        net, worker = self.build({RESOURCES["latest"]: ok()}, spec)
        bound = deadline(dict(total_ms=300))
        self.assertEqual((bound, GRACE_SECONDS), (1.3, 1))
        loop = asyncio.get_running_loop()
        start = loop.time()
        with mock.patch("live.worker.retrieve", never):
            outcome, body = await asyncio.wait_for(worker.run(dict(key="list-1", route="latest")), 10)
        elapsed = loop.time() - start
        self.assertEqual((outcome["status"], outcome["reason"], body), ("failed", "stalled", None))
        self.assertEqual(calls, [RESOURCES["latest"]])
        self.assertGreaterEqual(elapsed, bound)
        self.assertLess(elapsed, bound + 0.5)
        self.assertEqual(worker.capacity.busy, dict.fromkeys(HOSTS, 0))
        self.assertEqual((net.lookups, net.wire), ([], []))
        replay, _ = await worker.run(dict(key="list-1", route="latest"))
        self.assertEqual((replay, calls), (outcome, [RESOURCES["latest"]]))

    async def test_raised_limits_or_full_reservations_are_rejected_without_side_effects(self):
        changes = (
            lambda p: p["limits"]["document"].update(body_bytes=DEFAULTS["document"]["body_bytes"] + 1),
            lambda p: p["limits"]["document"].update(read_ms=0),
            lambda p: p["limits"].update(archive=dict(read_ms=1)),
            lambda p: p["hosts"]["bids.example"].update(reserved=2),
            lambda p: p["hosts"].update({"unlisted.example": dict(slots=2, reserved=1)}),
        )
        for change in changes:
            spec = bounded()
            change(spec)
            with self.assertRaises(ValueError):
                self.build({}, spec)
        net, worker = self.build({RESOURCES["latest"]: ok()})
        self.assertTrue(worker.capacity.acquire(["bids.example"], "document"))
        before = worker.routes.snapshot()
        outcome, body = await worker.run(dict(key="list-1", route="latest"))
        self.assertEqual((outcome["status"], outcome["reason"], body), ("deferred", "capacity", None))
        self.assertEqual((net.lookups, net.wire), ([], []))
        self.assertEqual((worker.routes.snapshot(), worker.journal), (before, {}))
        worker.capacity.release(["bids.example"])
        outcome, _ = await worker.run(dict(key="list-1", route="latest"))
        self.assertEqual((outcome["status"], len(net.wire)), ("received", 1))

    def test_capacity_reserve_is_all_or_nothing(self):
        capacity = HostCapacity(["a.example", "b.example"], {"a.example": dict(slots=2, reserved=1),
                                                             "b.example": dict(slots=1, reserved=0)})
        self.assertTrue(capacity.acquire(["a.example", "b.example"], "document"))
        self.assertFalse(capacity.acquire(["a.example"], "listing"))
        self.assertFalse(capacity.acquire(["a.example", "b.example"], "correction"))
        self.assertEqual(capacity.busy, {"a.example": 1, "b.example": 1})
        self.assertTrue(capacity.acquire(["a.example"], "correction"))
        self.assertFalse(capacity.acquire(["a.example"], "correction"))
        capacity.release(["a.example"])
        capacity.release(["a.example", "b.example"])
        with self.assertRaises(ValueError):
            capacity.release(["a.example"])

    async def test_replay_of_a_stopped_download_sends_nothing_new(self):
        net, worker = self.build({RESOURCES["boq"]: STALL})
        first, _ = await worker.run(dict(key="doc-1", route="boq"))
        again, body = await worker.run(dict(key="doc-1", route="boq"))
        self.assertEqual((again, body, len(net.wire)), (first, None, 1))
        fresh_net, fresh = self.build({RESOURCES["boq"]: STALL})
        replay, _ = await fresh.run(dict(key="doc-1", route="boq"))
        self.assertEqual(json.dumps(replay, sort_keys=True), json.dumps(first, sort_keys=True))
        self.assertEqual(fresh_net.wire, net.wire)


if __name__ == "__main__":
    unittest.main()
