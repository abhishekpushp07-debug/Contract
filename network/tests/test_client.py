import asyncio
import ssl
import unittest
from unittest.mock import AsyncMock, Mock

from network import Credential, retrieve
from network.tests.test_boundary import IP, ORIGIN, policy


URL = ORIGIN + "/files/a"
CDN = "https://cdn.example"
OTHER = CDN + "/files/b"
OK = b"HTTP/1.1 200 OK\r\nContent-Length: 3\r\n\r\nBOQ"


def panel():
    snapshots, resources = [], []
    for n, (origin, url) in enumerate(((ORIGIN, URL), (CDN, OTHER))):
        item = {"owner": "Harbour", "class": "annex"}
        rule = dict(item, id="grant", action="retrieve", effect="allow", path="/files/",
                    start="2000-01-01T00:00:00Z", end="2099-01-01T00:00:00Z")
        snapshots.append(dict(id=f"terms{n}", origin=origin, observed_at=rule["start"],
                              rules=[rule], evidence="Synthetic", url=origin + "/terms",
                              robots=dict(url=origin + "/robots.txt", disallow=[])))
        resources.append(dict(item, id=f"file{n}", url=url))
    return dict(resources=resources, snapshots=snapshots)


def redirect(url):
    return f"HTTP/1.1 302 Found\r\nLocation: {url}\r\n\r\n".encode()


def stream(payload):
    reader, writer = asyncio.StreamReader(), Mock()
    reader.feed_data(payload)
    reader.feed_eof()
    writer.get_extra_info.side_effect = {"peername": (IP, 443), "ssl_object": True}.get
    writer.drain = AsyncMock()
    return reader, writer


class RetrievalTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.resolve = AsyncMock(return_value=[IP])
        self.connect = AsyncMock()
        self.spec = policy()
        self.spec["grants"].append(dict(self.spec["grants"][0], id="cdn", origin=CDN))
        self.panel = panel()

    async def get(self, url=URL, credential=None):
        return await retrieve(url, self.spec, self.panel, resolver=self.resolve,
                              connect=self.connect, credential=credential)

    async def test_redirect_checks_c005_for_each_resource(self):
        first = stream(redirect(OTHER))
        self.connect.return_value = first
        self.panel["snapshots"][1]["rules"][0]["effect"] = "bidder_only"
        audit, body = await self.get()
        self.assertEqual(audit["reason"], "permission")
        self.assertIsNone(body)
        self.resolve.assert_awaited_once_with("bids.example", 443)
        first[1].transport.abort.assert_called_once()

    async def test_ungranted_locators_never_reach_dns(self):
        self.spec["grants"].append(dict(self.spec["grants"][0], id="web", origin="http://bids.example"))
        for url in (URL + "?signature=sample", URL.replace("https:", "http:"), URL + "x"):
            audit, body = await self.get(url)
            self.assertEqual(audit["reason"], "permission")
            self.assertIsNone(body)
        self.resolve.assert_not_called()

    async def test_manual_redirect_and_credentials(self):
        first, second = stream(redirect(OTHER)), stream(OK)
        self.connect.side_effect = first, second
        audit, body = await self.get(credential=Credential(ORIGIN, "synthetic-value"))
        self.assertEqual(body, b"BOQ")
        self.assertEqual(audit["effective_url"], OTHER)
        self.assertEqual(audit["requests"][1]["permission"]["snapshot"], "terms1")
        self.assertIn(b"Authorization: Bearer synthetic-value", first[1].write.call_args.args[0])
        self.assertNotIn(b"Authorization", second[1].write.call_args.args[0])
        self.assertNotIn("synthetic-value", str(audit))

    async def test_tls_terminal(self):
        self.connect.side_effect = ssl.SSLCertVerificationError("synthetic error")
        audit, body = await self.get()
        self.assertEqual(audit["reason"], "tls")
        self.assertIsNone(body)
        self.assertEqual(self.connect.await_count, 1)
        self.assertNotIn("synthetic error", str(audit))

    async def test_redirect_checks_fresh_dns(self):
        self.resolve.side_effect = [[IP], ["127.0.0.1"]]
        self.connect.return_value = stream(redirect(OTHER))
        audit, body = await self.get()
        self.assertEqual(audit["reason"], "address")
        self.assertEqual(self.connect.await_count, 1)
        self.assertIsNone(body)

    async def test_strict_framing_returns_no_partial_bytes(self):
        self.spec["limits"]["body_bytes"] = 3
        for payload, reason in ((OK[:-1], "incomplete"),
                                (OK.replace(b": 3", b": 4"), "body_size"),
                                (OK.replace(b": 3", b": 3\r\nContent-Length: 3"), "headers"),
                                (OK.replace(b": 3", b": 3\r\nTransfer-Encoding: chunked"), "framing"),
                                (OK.replace(b": 3", b": 3\r\nContent-Encoding: gzip"), "framing"),
                                (OK.replace(b": 3", b": 3\r\nX: " + 8200*b"a"), "headers")):
            self.connect.return_value = stream(payload)
            audit, body = await self.get()
            self.assertEqual(audit["reason"], reason)
            self.assertIsNone(body)
            self.assertNotIn("sha256", audit)

    async def test_real_wait_cancellation_on_stalled_stream(self):
        reader, writer = stream(OK)
        reader.read = AsyncMock(side_effect=self.stall)
        self.connect.return_value = reader, writer
        self.spec["limits"]["read_ms"] = 20
        audit, body = await asyncio.wait_for(self.get(), 2)
        self.assertEqual(audit["reason"], "read_timeout")
        self.assertIsNone(body)
        writer.transport.abort.assert_called_once()

    async def stall(self, *args, **kwargs):
        await asyncio.Event().wait()

    async def test_real_wait_cancellation_on_dns_and_connect(self):
        for phase in ("resolve", "connect"):
            self.setUp()
            getattr(self, phase).side_effect = self.stall
            self.spec["limits"]["connect_ms"] = 100
            audit, body = await asyncio.wait_for(self.get(), 2)
            self.assertEqual(audit["reason"], "connect_timeout")
            self.assertIsNone(body)

    async def test_bare_origin_c005_permission_covers_only_root(self):
        self.spec["grants"][0]["path"] = "/"
        self.panel["resources"][0]["url"] = ORIGIN
        self.panel["snapshots"][0]["rules"][0]["path"] = "/"
        for url in (ORIGIN, ORIGIN + "/"):
            self.connect.return_value = stream(OK)
            audit, body = await self.get(url)
            self.assertEqual(body, b"BOQ")
            self.assertEqual(audit["effective_url"], ORIGIN + "/")
        for url in (ORIGIN + "/?a=b", ORIGIN + "/a", CDN + "/files/other"):
            audit, body = await self.get(url)
            self.assertEqual(audit["reason"], "permission")
            self.assertIsNone(body)
        self.panel["resources"].append(dict(self.panel["resources"][0], id="root", url=ORIGIN + "/"))
        with self.assertRaises(ValueError):
            await self.get(ORIGIN)
        self.assertEqual(self.connect.await_count, 2)

    async def test_early_upstream_timeouts_do_not_imply_total_timeout(self):
        self.spec["limits"].update(connect_ms=4000, read_ms=4000, total_ms=2000)
        for adapter in (self.resolve, self.connect):
            adapter.side_effect = TimeoutError()
            audit, body = await self.get()
            self.assertEqual(audit["reason"], "connect_timeout")
            self.assertIsNone(body)
            adapter.side_effect = None
        reader, writer = stream(OK)
        reader.read = AsyncMock(side_effect=TimeoutError())
        self.connect.return_value = reader, writer
        audit, body = await self.get()
        self.assertEqual(audit["reason"], "read_timeout")
        self.assertIsNone(body)
