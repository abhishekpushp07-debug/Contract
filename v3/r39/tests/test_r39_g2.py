"""R39 group 2 (intake safeguards): A, B and A-prime runs on synthetic reports, links, logs and sessions."""
import socket
import tempfile
import unittest
import urllib.request
from unittest import mock

from v3.r39 import fixtures as F
from v3.r39 import intake as I
from v3.r39.core import Clock, PrivateRecord, Rejected, digest

STAMPS = [f"2026-12-14T10:{m:02d}:00Z" for m in range(60)]
TOKEN = "SYNTHETIC-PRIVATE-0001"
PHONE = "+91 01234 56789"
EMAIL = "reporter@example.invalid"
NAME = "SYNTHETIC-PERSON-NAME"


def store(**kw):
    return I.CaseStore(Clock(*STAMPS), I.seeded_tokens(39), **kw)


def refused(s, session, form):
    try:
        s.submit(session, form)
    except Rejected as exc:
        return exc
    raise AssertionError("expected a refusal")


class TestR39_06(unittest.TestCase):
    """R39.06 Typed, bounded fields; each error is keyed to the offending field."""

    def test_a_original(self):
        s = store()
        got = s.submit("S1", F.form())
        self.assertEqual(got["status"], "received")
        long = refused(s, "S1", F.form(department="D" * 161))
        self.assertEqual((long.reason, long.detail["errors"]), ("invalid_report", {"department": "too_long"}))
        self.assertEqual(len(s.cases), 1)

    def test_b_changed(self):
        s = store()
        sibling = s.submit("S1", F.form())
        before = digest(s.cases[sibling["reference"]])
        bad = refused(s, "S2", F.form(district=["Saharsa"]))
        self.assertEqual(bad.detail["errors"], {"district": "expected_string"})  # only the offending field
        self.assertEqual(refused(s, "S2", F.form(district="Saharsa\x00")).detail["errors"],
                         {"district": "control_character"})
        self.assertEqual((len(s.cases), s.queue), (1, [sibling["reference"]]))
        self.assertEqual(digest(s.cases[sibling["reference"]]), before)
        self.assertIn('"fields": ["district"]', s.log.lines[1])

    def test_a_replay(self):
        def run():
            s = store()
            s.submit("S1", F.form())
            return s
        first, again = run(), run()
        self.assertEqual(digest(again.snapshot()), digest(first.snapshot()))
        self.assertEqual(again.log.lines, first.log.lines)
        self.assertEqual(len(again.cases), 1)


class TestR39_07(unittest.TestCase):
    """R39.07 Links are parsed, never fetched; token parameters, credentials and unsafe schemes are refused."""

    CLEAN = "https://water.bihar-example.invalid/tenders/list?page=2&authority=WRD"

    def test_a_original(self):
        s = store()
        got = s.submit("S1", F.form(url=self.CLEAN))
        self.assertEqual(s.queue, [got["reference"]])
        self.assertEqual(s.cases[got["reference"]]["report"]["url"], {"text": self.CLEAN, "verified": False})

    def test_b_changed(self):
        s = store()
        sibling = s.submit("S1", F.form(url=self.CLEAN))
        before = digest(s.snapshot())
        bad = refused(s, "S2", F.form(url=self.CLEAN + "&token=" + TOKEN))
        self.assertEqual(bad.detail["errors"], {"url": "token_parameter"})
        self.assertNotIn(TOKEN, str(bad.detail) + s.log.text() + str(s.snapshot()))
        for url, code in (("javascript:alert(1)", "unsafe_scheme"), ("ftp://water.bihar-example.invalid/n", "unsafe_scheme"),
                          ("https://synthetic:pw@water.bihar-example.invalid/", "embedded_credentials"),
                          ("https://water.bihar-example.invalid/a;jsessionid=" + TOKEN, "token_parameter"),
                          ("https://water.bihar-example.invalid/a#access_token=" + TOKEN, "token_parameter")):
            self.assertEqual(refused(s, "S3", F.form(url=url)).detail["errors"], {"url": code}, url)
        self.assertEqual(digest(s.snapshot()), before)  # nothing entered investigation
        self.assertEqual(s.queue, [sibling["reference"]])

    def test_a_replay(self):
        first, again = store(), store()
        first.submit("S1", F.form(url=self.CLEAN))
        again.submit("S1", F.form(url=self.CLEAN))
        self.assertEqual(digest(again.snapshot()), digest(first.snapshot()))
        self.assertEqual(again.submit("S1", F.form(url=self.CLEAN))["status"], "already_received")
        self.assertEqual(len(again.queue), 1)


class TestR39_08(unittest.TestCase):
    """R39.08 Logs carry event codes, opaque case IDs, field names and times only."""

    def test_a_original(self):
        s = store()
        got = s.submit("S1", F.form())
        self.assertEqual(s.log.lines, ['{"at": "2026-12-14T10:00:00Z", "case": "%s", "event": "case_received"}'
                                       % got["reference"]])
        self.assertEqual(I.personal_hits(s.log.text()), [])

    def test_b_changed(self):
        s = store()
        sibling = s.submit("S1", F.form())
        first_line = list(s.log.lines)
        text = "Works notices are missing. Call %s or write to %s, attention %s" % (PHONE, EMAIL, NAME)
        got = s.submit("S2", F.form(description=text, department="Example Rural Roads Department"))
        self.assertEqual(got["status"], "received")
        refused(s, "S3", F.form(description=text, district=[PHONE]))
        blob = s.log.text()
        self.assertEqual(I.personal_hits(blob, [PHONE, EMAIL, NAME, "01234"]), [])
        self.assertEqual(len(I.personal_hits(text, [NAME])), 3)  # the scanner does see them in the raw body
        self.assertEqual(s.log.lines[:1], first_line)  # sibling log line unchanged
        self.assertEqual(s.log.lines[2], '{"at": "2026-12-14T10:02:00Z", "event": "validation_failed", '
                                         '"fields": ["district"]}')
        for bad in (lambda: s.log.emit("case_received", at=STAMPS[0], case=sibling["reference"], body=text),
                    lambda: s.log.emit("free text " + PHONE),
                    lambda: s.log.emit("case_opened", at=STAMPS[0], case=EMAIL)):
            with self.assertRaises(Rejected):
                bad()

    def test_a_replay(self):
        first, again = store(), store()
        first.submit("S1", F.form())
        again.submit("S1", F.form())
        self.assertEqual(again.log.lines, first.log.lines)
        again.submit("S1", F.form())
        self.assertEqual([l.count("case_received") for l in again.log.lines], [1, 0])


class TestR39_09(unittest.TestCase):
    """R39.09 Repeats are grouped by a normalised fingerprint; new queue entries are rate-limited."""

    def test_a_original(self):
        s = store()
        got = s.submit("S1", F.form())
        self.assertEqual((got["status"], s.queue, s.repeats), ("received", [got["reference"]], {}))

    def test_b_changed(self):
        s = store()
        first = s.submit("S1", F.form())
        before = digest(s.cases[first["reference"]])
        spaced = F.form(department="  Example   Water Resources  Department ",
                        description="Works  notices since June   are not in search. ")
        again = s.submit("S1", spaced)
        self.assertEqual((again["reference"], again["status"]), (first["reference"], "already_received"))
        self.assertEqual((s.queue, s.repeats), ([first["reference"]], {first["reference"]: 1}))
        self.assertEqual(digest(s.cases[first["reference"]]), before)  # first submission kept as received
        other = s.submit("S2", spaced)  # another reporter: own reference, no new queue entry
        self.assertEqual((other["status"], s.grouped[other["reference"]]), ("grouped", first["reference"]))
        sibling = s.submit("S1", {"department": "Example Rural Roads Department"})
        self.assertEqual(s.queue, [first["reference"], sibling["reference"]])
        flood = store()
        for n in range(5):
            flood.submit("bot", {"department": f"Example Department {n}"})
        with self.assertRaises(Rejected) as limited:
            flood.submit("bot", {"department": "Example Department 5"})
        self.assertEqual((limited.exception.reason, len(flood.queue)), ("rate_limited", 5))
        self.assertEqual(flood.submit("person", {"department": "Example Department 6"})["status"], "received")

    def test_a_replay(self):
        first, again = store(), store()
        first.submit("S1", F.form())
        again.submit("S1", F.form())
        self.assertEqual(digest(again.snapshot()), digest(first.snapshot()))
        again.submit("S1", F.form())
        self.assertEqual((len(again.cases), len(again.queue)), (1, 1))


class TestR39_10(unittest.TestCase):
    """R39.10 Case access is checked before loading; a foreign reference looks like an unknown one."""

    def setUp(self):
        self.s = store()
        self.ref = self.s.submit("owner-session", F.form())["reference"]
        self.other = self.s.submit("other-session", {"department": "Example Rural Roads Department"})["reference"]

    def test_a_original(self):
        case = self.s.open_case("owner-session", self.ref)
        self.assertEqual((case["reference"], self.s.loads), (self.ref, 1))

    def test_b_changed(self):
        with self.assertRaises(Rejected) as foreign:
            self.s.open_case("other-session", self.ref)
        with self.assertRaises(Rejected) as unknown:
            self.s.open_case("other-session", "CASE-0000000000000000")
        self.assertEqual((foreign.exception.reason, foreign.exception.detail),
                         (unknown.exception.reason, unknown.exception.detail))
        self.assertEqual((foreign.exception.reason, self.s.loads), ("not_available", 0))  # nothing loaded
        self.assertNotIn(self.ref, self.s.log.lines[-1])
        self.assertEqual(self.s.open_case("other-session", self.other)["reference"], self.other)  # sibling access
        self.s.reviewers.add("inbox-reviewer")
        self.assertEqual(self.s.open_case("inbox-reviewer", self.ref)["reference"], self.ref)

    def test_a_replay(self):
        first = digest(self.s.open_case("owner-session", self.ref))
        again = digest(self.s.open_case("owner-session", self.ref))
        self.assertEqual(again, first)
        self.assertEqual((self.s.loads, len(self.s.cases)), (2, 2))


class TestGroupR39_2(unittest.TestCase):
    """R39-2 No submitted address is fetched through intake, dedup, logging or inbox review."""

    URLS = ["https://water.bihar-example.invalid/tenders/notice-15",
            "https://water.bihar-example.invalid/t?token=" + TOKEN,
            "javascript:alert(1)", "https://synthetic:pw@roads.bihar-example.invalid/"]

    def scenario(self, root):
        with mock.patch.object(socket.socket, "connect", side_effect=AssertionError("network")) as net, \
                mock.patch.object(urllib.request, "urlopen", side_effect=AssertionError("fetch")) as fetch:
            s = store(acquisition=[])
            s.reviewers.add("inbox-reviewer")
            outcomes = []
            for n, url in enumerate(self.URLS):
                try:
                    outcomes.append(s.submit(f"S{n}", F.form(url=url, district=None))["status"])
                except Rejected as exc:
                    outcomes.append(exc.detail["errors"]["url"])
            outcomes.append(s.submit("S0", F.form(url=self.URLS[0], district=None))["status"])
            opened = [s.open_case("inbox-reviewer", ref)["report"]["url"] for ref in s.queue]
            result = {"outcomes": outcomes, "opened": opened, "acquisition": s.acquisition,
                      "network": net.call_count + fetch.call_count, "log": s.log.lines}
        rec = PrivateRecord(root)
        wrote = (rec.write("r39-2-diff", result),
                 rec.write("r39-2-review", {"check": "R39-2", "result": digest(result), "reviewer": "pending"}))
        return result, wrote

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            result, wrote = self.scenario(root)
            self.assertEqual(result["outcomes"], ["received", "token_parameter", "unsafe_scheme",
                                                  "embedded_credentials", "already_received"])
            self.assertEqual(result["opened"], [{"text": self.URLS[0], "verified": False}])
            self.assertEqual((result["acquisition"], result["network"]), ([], 0))
            self.assertFalse(any("invalid" in line for line in result["log"]))
            self.assertEqual(wrote, (True, True))
            again, rewrote = self.scenario(root)
            self.assertEqual(digest(again), digest(result))
            self.assertEqual(rewrote, (False, False))


if __name__ == "__main__":
    unittest.main()
