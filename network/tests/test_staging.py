from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock

from frontier import Frontier
from network import DispatchQueue
from network.tests.test_boundary import IP, ORIGIN, policy
from network.tests.test_client import CDN, OTHER, URL, OK, panel, redirect, stream


class DispatchTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name) / "outbound.sqlite"
        self.frontier = Frontier(self.path.with_name("frontier.sqlite"))
        self.file = self.submit("file")
        self.notice = self.submit("notice")
        self.spec = dict(policy(), source=self.file["source_key"])
        self.spec["grants"].append(dict(id="cdn", origin=CDN, path="/files/", addresses=[IP]))
        self.withdrawn = dict(self.spec, revision="r2", grants=self.spec["grants"][:1])
        self.restored = dict(self.spec, revision="r3")
        self.queue = DispatchQueue(self.path, initial=self.spec)
        self.queue.stage(self.file, [OTHER])
        self.queue.stage(self.notice)
        self.resolve = AsyncMock(return_value=[IP])
        self.connect = AsyncMock()

    def submit(self, target, url=URL):
        job = dict(buyer="port", source_id="district", tenant="ferry",
                   kind="attachment", target=target, entry=url, request="attachment",
                   window="2000-01-01T00:00:00Z", expires="2099-01-01T00:00:00Z")
        return self.frontier.enqueue(job)["job"]

    async def dispatch(self, job):
        return await self.queue.dispatch(job["key"], panel(), resolver=self.resolve, connect=self.connect)

    async def test_withdraw_restart_reapprove_and_dispatch_frontier_jobs(self):
        decision = self.queue.replace("r1", self.withdrawn)
        self.assertEqual(decision["quarantine"], [self.file["key"]])
        self.queue = DispatchQueue(self.path)
        self.assertEqual(self.queue.snapshot()["jobs"], {self.file["key"]: "held",
                                                        self.notice["key"]: "pending"})
        first, second = self.frontier.claim("reader", "attachment", limit=2)
        with self.assertRaises(ValueError):
            await self.dispatch(first["job"])
        with self.assertRaises(ValueError):
            self.queue.release(self.file["key"], "r2")
        self.resolve.assert_not_called()
        self.connect.assert_not_called()
        self.connect.return_value = stream(OK)
        audit, body = await self.dispatch(second["job"])
        self.assertEqual(body, b"BOQ")
        self.assertEqual(audit["revision"], "r2")
        self.queue.replace("r2", self.restored)
        self.queue = DispatchQueue(self.path)
        self.assertEqual(self.queue.stage(self.file, [OTHER]), "held")
        self.assertEqual(self.queue.stage(self.notice), "completed")
        with self.assertRaises(ValueError):
            self.queue.release(self.file["key"], "r2")
        self.queue.release(self.file["key"], "r3")
        self.queue = DispatchQueue(self.path)
        self.connect.side_effect = stream(redirect(OTHER)), stream(OK)
        audit, body = await self.dispatch(first["job"])
        self.assertEqual(body, b"BOQ")
        self.assertEqual(audit["effective_url"], OTHER)
        self.assertEqual(audit["revision"], "r3")
        with self.assertRaises(ValueError):
            await self.dispatch(first["job"])

    async def test_same_host_directory_removal_cannot_fall_back_to_wider_grant(self):
        exact = dict(id="lot", origin=ORIGIN, path="/files/lot", addresses=[IP])
        revised = dict(self.spec, revision="r2", grants=self.spec["grants"]+[exact])
        self.queue.replace("r1", revised)
        lot = self.submit("lot", ORIGIN + "/files/lot")
        self.queue.stage(lot)
        decision = self.queue.replace("r2", self.restored)
        self.assertEqual(decision["quarantine"], [lot["key"]])
        self.queue = DispatchQueue(self.path)
        with self.assertRaises(ValueError):
            self.queue.release(lot["key"], "r3")
        with self.assertRaises(ValueError):
            await self.dispatch(lot)
        self.resolve.assert_not_called()
        self.connect.return_value = stream(OK)
        self.assertTrue((await self.dispatch(self.notice))[0]["complete"])

    async def test_withdraw_while_connecting_fences_old_attempt_even_after_release(self):
        stream_pair = stream(OK)

        async def change(*args, **kwargs):
            other = DispatchQueue(self.path)
            other.replace("r1", self.withdrawn)
            other.replace("r2", self.restored)
            other.release(self.file["key"], "r3")
            return stream_pair

        self.connect.side_effect = change
        audit, body = await self.dispatch(self.file)
        self.assertEqual(audit["reason"], "stale_dispatch")
        self.assertIsNone(body)
        stream_pair[1].write.assert_not_called()
        self.assertEqual(self.queue.snapshot()["jobs"][self.file["key"]], "pending")

    async def test_new_redirect_dependency_requires_review(self):
        self.connect.return_value = stream(redirect(OTHER))
        audit, body = await self.dispatch(self.notice)
        self.assertEqual(audit["reason"], "unstaged_route")
        self.assertIsNone(body)
        self.assertEqual(self.queue.snapshot()["jobs"][self.notice["key"]], "held")
        self.resolve.assert_awaited_once_with("bids.example", 443)

    async def test_stale_changes_and_scope_mismatches_do_not_mutate_queue(self):
        before = self.queue.snapshot()
        with self.assertRaises(ValueError):
            self.queue.replace("wrong", self.withdrawn)
        with self.assertRaises(ValueError):
            self.queue.stage(dict(self.notice, source_key="other"))
        with self.assertRaises(ValueError):
            self.queue.stage(self.file, [OTHER + "?signature=sample"])
        self.assertEqual(self.queue.snapshot(), before)

    async def test_withdraw_while_resolving_does_not_open_connection(self):
        async def change(*args):
            DispatchQueue(self.path).replace("r1", self.withdrawn)
            return [IP]

        self.resolve.side_effect = change
        audit, body = await self.dispatch(self.file)
        self.assertIsNone(body)
        self.assertEqual(audit["reason"], "stale_dispatch")
        self.connect.assert_not_called()
        self.assertEqual(self.queue.snapshot()["jobs"][self.file["key"]], "held")
