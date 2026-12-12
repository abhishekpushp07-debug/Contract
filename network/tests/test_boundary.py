import socket
import ssl
import unittest
from unittest.mock import AsyncMock, Mock

from network.boundary import dial, public
from network.policy import Blocked, parse
from network.rules import review


ORIGIN = "https://bids.example"
IP = "93.184.216.34"
V6 = "2606:2800:220:1:248:1893:25c8:1946"


def policy(**limits):
    grant = dict(id="documents", origin=ORIGIN, path="/files/", addresses=[IP])
    return dict(source="issuer", revision="r1", agent="Tender/1 (ops@bids.example)",
                grants=[grant], limits=limits)


class BoundaryTests(unittest.IsolatedAsyncioTestCase):
    def test_config_fails_closed(self):
        for limits in (dict(redirects=4), dict(read_ms=True), dict(total_ms=0),
                       dict(connect_ms=0.2), dict(body_bytes=10**9), dict(unsupported=1)):
            with self.assertRaises(ValueError):
                review(policy(**limits))
        for key, value in (("agent", "unknown"), ("agent", "a@b.example\nX: test"),
                           ("source", "bad?"), ("revision", ""), ("grants", {})):
            with self.assertRaises(ValueError):
                review(dict(policy(), **{key: value}))
        for addresses in ([], [IP, IP], ["127.0.0.1"]):
            spec = policy()
            spec["grants"][0]["addresses"] = addresses
            with self.assertRaises(ValueError):
                review(spec)

    def test_only_public_addresses(self):
        for ip in ("0.0.0.0", "10.0.0.1", "169.254.0.1", "100.64.0.1", "192.0.0.15",
                   "224.0.0.1", "127.0.0.1", "::1", "::ffff:127.0.0.1", "fe80::1%eth0",
                   "fc00::1", "2001:db8::1", "2002::1", "64:ff9b::1", "ff00::1", None):
            with self.subTest(ip=ip), self.assertRaises(Blocked):
                public(ip)

    async def test_reject_entire_mixed_answer_before_open(self):
        connector = AsyncMock()
        for answers in ([], [IP, "::1"], [V6, IP]):
            with self.assertRaises(Blocked):
                await dial(parse(ORIGIN, 100), policy()["grants"][0],
                           AsyncMock(return_value=answers), connector)
        connector.assert_not_called()

    async def test_exact_numeric_peer_and_verified_hostname(self):
        for address in (IP, V6):
            writer = Mock()
            writer.get_extra_info.side_effect = {"peername": (address, 443), "ssl_object": True}.get
            connector = AsyncMock(return_value=(None, writer))
            await dial(parse(ORIGIN, 100), dict(addresses=[address]),
                       AsyncMock(return_value=[address]), connector)
            args, options = connector.call_args
            self.assertEqual(args, (address, 443))
            self.assertEqual(options["flags"], socket.AI_NUMERICHOST)
            self.assertEqual(options["server_hostname"], "bids.example")
            self.assertTrue(options["ssl"].check_hostname)
            self.assertEqual(options["ssl"].verify_mode, ssl.CERT_REQUIRED)

    async def test_peer_mismatch_closes_before_write(self):
        writer = Mock()
        writer.get_extra_info.return_value = (V6, 443)
        with self.assertRaisesRegex(Blocked, "peer"):
            await dial(parse(ORIGIN, 100), dict(addresses=[IP]), AsyncMock(return_value=[IP]),
                       AsyncMock(return_value=(None, writer)))
        writer.close.assert_called_once()
        writer.write.assert_not_called()
