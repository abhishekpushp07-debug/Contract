import json
import os
import unittest
from unittest.mock import patch

from network.simulation import decide
from network.tests.test_boundary import IP, ORIGIN, policy


URL = ORIGIN + "/files/list"
FILE = dict(chunks=[dict(data="BOQ")])
OTHER = "https://other.example"


def trial(*steps, **limits):
    return dict(policy=policy(**limits), url=URL, dns={"bids.example": [IP]}, steps=list(steps))


class LocalChecks(unittest.TestCase):
    def test_late_dial_must_close_before_dispatch(self):
        result = decide(trial(dict(FILE, connect_ms=100), connect_ms=100))
        self.assertEqual(result["reason"], "connect_timeout")
        self.assertEqual(result["closed"], 1)
        self.assertFalse(result["wire"])

    def test_time_spans_dns_handshake_redirect_and_body(self):
        job = trial(dict(status=302, location="a", connect_ms=50),
                    dict(chunks=[dict(data="a", ms=30), dict(data="b", ms=30)]),
                    read_ms=40, total_ms=100)
        result = decide(job)
        self.assertEqual(result["reason"], "total_timeout")
        self.assertEqual(result["closed"], 2)
        self.assertFalse(result["received_bytes"])

    def test_every_redirect_check_precedes_lookup_and_dispatch(self):
        for location in ("http://bids.example/files/b", "/elsewhere/b", "https://other.example/a",
                         "file:///b", "https://bids.example:3000/files/b"):
            result = decide(trial(dict(status=302, location=location)))
            self.assertFalse(result["complete"])
            self.assertEqual(len(result["wire"]), 1)
            self.assertEqual(len(result["lookups"]), 1)

    def test_strip_bearer_permanently_after_origin_change(self):
        job = trial(dict(status=302, location=OTHER + "/files/a"),
                    dict(status=307, location=URL + "/2", signed=True), FILE)
        job.update(credential_origin=ORIGIN, signed=True)
        job["policy"]["grants"].append(dict(id="cdn", origin=OTHER, path="/files/", addresses=[IP]))
        job["dns"]["other.example"] = [IP]
        result = decide(job)
        self.assertTrue(result["complete"])
        self.assertEqual([item["authenticated"] for item in result["wire"]], [True, False, False])
        self.assertNotIn("MARKER", json.dumps(result))

    def test_no_dns_or_proxy_on_cli_path(self):
        job = dict(trial(FILE), url=URL + "?q=synthetic&sig=hide-me")
        with patch.dict(os.environ, HTTPS_PROXY="http://proxy.example"), \
                patch("socket.getaddrinfo", side_effect=AssertionError), \
                patch("asyncio.open_connection", side_effect=AssertionError):
            result = decide(job)
        self.assertTrue(result["complete"])
        self.assertEqual(result["wire"][0]["agent"], job["policy"]["agent"])
        self.assertEqual(result["connections"][0]["ip"], IP)
        self.assertEqual(result["effective_url"], URL + "?[redacted]")
        self.assertNotIn("hide-me", json.dumps(result))

    def test_initial_http_requires_own_rule_and_no_credential(self):
        job = dict(trial(FILE), url=URL.replace("https:", "http:"))
        self.assertEqual(decide(job)["reason"], "destination_review")
        job["policy"]["grants"][0]["origin"] = "http://bids.example"
        self.assertTrue(decide(job)["complete"])
        job["credential_origin"] = "http://bids.example"
        self.assertEqual(decide(job)["reason"], "credential_scope")
