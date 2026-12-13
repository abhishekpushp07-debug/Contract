from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from dispatch import deliver, from_watch
from dispatch.cli import CASES, REPORT, main
from dispatch.fixtures import fixture, run, receipt, clock
from dispatch.proofs import replay, reversed_input, validate


class Dispatch(unittest.TestCase):
    def test_recorded_order_and_restored_cursor(self):
        data = fixture(14)
        item = data["jobs"][0]
        data["receipts"].append(receipt(data, item, result="accepted", hm="10:03"))
        expected = deliver(data)
        self.assertEqual(expected["messages"][0]["delay_seconds"], 240)
        repeated = reversed_input(data)
        repeated["receipts"] *= 2
        repeated["jobs"][0]["runs"] *= 2
        self.assertEqual(deliver(repeated), expected)
        self.assertEqual(expected["metrics"]["attempts"], 1)
        self.assertEqual(expected["metrics"]["delivered"], 1)

    def test_stale_detached_and_contradictory_receipts(self):
        for bad in [dict(at=clock("10:00")), dict(at=clock("10:16")), dict(attempt=2),
                    dict(key="different"), dict(result="read"), dict(provider_id="Y")]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                panel = fixture(22)
                panel["receipts"][0].update(bad)
                deliver(panel)
        for bad in [dict(result="bounced"), dict(at=clock("10:12")), dict(result="accepted", at=clock("10:08"))]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                panel = fixture(22)
                panel["receipts"].append(dict(panel["receipts"][0], **bad))
                deliver(panel)
        panel = fixture(1)
        panel["receipts"].append(receipt(panel, panel["jobs"][0]))
        with self.assertRaisesRegex(ValueError, "Stale"):
            deliver(panel)
        panel["receipts"][0]["attempt"] = 2
        self.assertEqual(deliver(panel)["metrics"]["delivered"], 1)

    def test_provider_id_cannot_cross_recipients(self):
        panel = fixture(9)
        panel["policy"]["per_minute"] = 100
        for job in panel["jobs"]:
            job["runs"][0]["provider_id"] = "shared"
        with self.assertRaisesRegex(ValueError, "another send"):
            deliver(panel)

    def test_rate_window_releases_one_minute_later(self):
        panel = fixture(9)
        for i, job in enumerate(panel["jobs"]):
            job["runs"] += [run("10:02", provider=f"second{i}"), dict(run(), at="2026-03-01T10:01:59Z")]
        result = deliver(panel)
        self.assertEqual(result["metrics"]["attempts"], 14)
        self.assertEqual(sum(r["attempts"][0]["at"] == clock("10:02") for r in result["messages"]), 4)
        self.assertEqual(deliver(reversed_input(panel)), result)

    def test_correction_requires_delivered_same_recipient_and_lot(self):
        panel = fixture(18)
        panel["receipts"].clear()
        row = deliver(panel)["messages"][-1]
        self.assertEqual(row["status"], "held")
        self.assertEqual(row["checks"][0]["result"], "await_original")
        for bad in [dict(lot="A"), dict(tender="T8"), dict(original="missing"),
                    dict(subscriber="R2"), dict(previous="2026-03-06T08:30:00Z")]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                panel = fixture(18)
                panel["subscriptions"].append(dict(panel["subscriptions"][0], subscriber="R2"))
                panel["jobs"][1].update(bad)
                deliver(panel)

    def test_timeout_correction_and_opt_out(self):
        panel = fixture(18)
        first, correction = panel["jobs"]
        first["runs"] = [run("10:01", "timeout"), run("10:02")]
        correction["runs"] = [run("10:10", "unavailable"), run("10:11", provider="Y")]
        panel["subscriptions"][0]["revoked_at"] = clock("10:11")
        result = deliver(reversed_input(panel))
        a, b = result["messages"]
        self.assertIsNone(a["delay_seconds"])
        self.assertEqual(a["status"], "delivered")
        self.assertIn(a["key"], b["attempts"][0]["message"]["body"])
        self.assertEqual([c["result"] for c in b["checks"]], ["retry", "unsubscribed"])
        self.assertNotIn("retry_at", b)
        self.assertEqual(result["metrics"]["attempts"], 2)

    def test_opt_out_does_not_erase_late_confirmation(self):
        data = fixture(14)
        data["subscriptions"][0]["revoked_at"] = clock("10:02")
        outcome = deliver(data)
        self.assertEqual(outcome["metrics"]["delivered"], 1)
        self.assertEqual(outcome["metrics"]["attempts"], 1)

    def test_delay_cap_retry_limit_and_revocation(self):
        panel = fixture(1)
        panel["policy"].update(max_attempts=2, retry_seconds=120)
        item = panel["jobs"][0]
        item["runs"] += [run("10:03", "unavailable"), run("10:05")]
        report = deliver(panel)["messages"][0]
        self.assertEqual(report["reason"], "attempt_limit")
        self.assertEqual([a["at"] for a in report["attempts"]], [clock("10:01"), clock("10:03")])
        panel["subscriptions"][0].update(invalid_at=clock("10:03"))
        self.assertEqual(deliver(panel)["messages"][0]["status"], "invalid_route")
        panel["subscriptions"][0] = dict(subscriber="R1", consent_at=clock("09:31"))
        self.assertEqual(deliver(panel)["messages"][0]["status"], "no_consent")

    def test_quiet_hours_and_digest_do_not_yield_to_retry(self):
        panel = fixture(1)
        panel["policy"]["quiet"] = ["15:32", "06:00"]
        result = deliver(panel)["messages"][0]
        self.assertEqual(result["checks"][-1]["result"], "quiet")
        self.assertEqual(len(result["attempts"]), 1)
        panel = fixture(8)
        panel["policy"]["advance"] = "normal"
        self.assertEqual(deliver(panel)["messages"][0]["status"], "held")

    def test_expiry_and_supersession_rechecked(self):
        panel = fixture(1)
        panel["jobs"][0]["expires_at"] = clock("10:02")
        self.assertEqual(deliver(panel)["messages"][0]["status"], "expired")
        panel = fixture(17)
        panel["updates"][0]["at"] = clock("10:02")
        panel["jobs"][0]["runs"] = fixture(1)["jobs"][0]["runs"]
        result = deliver(panel)["messages"][0]
        self.assertEqual(result["status"], "superseded")
        self.assertEqual(len(result["attempts"]), 1)
        panel["updates"][0].update(version=1)
        with self.assertRaises(ValueError):
            deliver(panel)

    def test_bounds_and_evidence(self):
        for bad in [dict(access="private"), dict(transport="live"), dict(host="board.example@elsewhere"),
                    dict(issuer="District\nOffice"), dict(channel="fax"), dict(subscriptions=[]),
                    dict(jobs=[]), dict(jobs=[{}] * 257), dict(spend_paise=True), dict(token="unsupported")]:
            with self.subTest(bad=bad.keys()), self.assertRaises(ValueError):
                deliver(dict(fixture(3), **bad))
        for bad in [dict(path="/path?session=x"), dict(path="/../x"), dict(path="//other.example"),
                    dict(temporary_link="https://other.example/orders/3?session=x"), dict(version=0),
                    dict(at="2026-02-30T00:00:00Z"), dict(runs=[run()] * 33)]:
            panel = fixture(3)
            panel["jobs"][0].update(bad)
            with self.subTest(bad=bad.keys()), self.assertRaises(ValueError):
                deliver(panel)
        panel = fixture(1)
        panel["jobs"] *= 2
        with self.assertRaisesRegex(ValueError, "Duplicate event"):
            deliver(panel)

    def test_sms_overflow_no_truncation(self):
        panel = fixture(7)
        panel["policy"]["sms_limit"] = 160
        m = deliver(panel)["messages"][0]
        self.assertEqual(m["status"], "template_overflow")
        self.assertFalse(m["attempts"])

    def test_zero_denominator_and_offline_only(self):
        panel = dict(fixture(6), spend_paise=250)
        with patch("socket.socket", side_effect=AssertionError("Unexpected transport")):
            self.assertEqual(deliver(fixture(24))["metrics"]["attempts"], 1)
            metrics = deliver(panel)["metrics"]
        self.assertIsNone(metrics["cost"]["inr_per_delivery"])
        self.assertIsNone(metrics["bounce_percent"])


class Boundaries(unittest.TestCase):
    def test_amended_lot_through_watch(self):
        from datetime import datetime, timezone, timedelta
        from amendment import apply, changes_for
        from amendment.fixtures import fixture as amendment
        from watches import replay as match

        report = apply(amendment(2))
        scope = report["invitations"][0]["tree"]["parent"]["scope"]
        tender = scope["tender_id"]
        change, = changes_for(report, tender, "2")
        self.assertEqual(change["field"], "deadline")
        self.assertEqual(change["evidence"]["access"], "official_link_only")

        # Only reviewed schedule facts and a citation pass the public boundary.
        def snapshot(field):
            dt = datetime.fromisoformat(change[field]).replace(tzinfo=timezone(timedelta(minutes=330)))
            return dict(title="Depot works", sites=[], categories=[], estimate=None,
                        submission=dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"))

        source = scope["source_key"]
        route = dict(channel="local", consent_at="2026-05-01T00:00:00Z", offset=330, digest="18:00")
        rule = dict(tenant="east", subscriber="U1", sources=[source], route=route, watch="W1",
                    label="Depot", revision=1, since="2026-05-02T00:00:00Z", version=1, paused=False,
                    filters=dict(tender=tender, lot="2"), kinds=["submission"])
        event = dict(tenant="east", tender=tender, lot="2", at="2026-06-11T11:00:00Z", source=source,
                     evidence=change["event"], origin="publication", access="public",
                     before=snapshot("before"), after=snapshot("after"))
        panel = dict(rules=[rule], events=[event], as_of="2026-06-11T12:03:00Z")
        alert, = match(panel)["alerts"]
        options = dict(source=source, issuer="Canal Office", host="board.example", path="/east/change.pdf",
                       version=2, expires_at="2026-06-15T12:00:00Z")
        intent = from_watch(panel, alert["id"], **options)
        intent["as_of"] = "2026-06-11T12:31:00Z"
        intent["jobs"][0]["runs"] = [dict(run(), at=panel["as_of"]), dict(run(), at=alert["due_at"])]
        row = deliver(intent)["messages"][0]
        self.assertEqual([r["result"] for r in row["checks"]], ["held", "accepted"])
        self.assertEqual(row["key"], alert["id"])
        message = row["attempts"][0]["message"]
        self.assertIn("2026-07-09 14:00+05:30", message["body"])
        self.assertEqual(message["official"], change["evidence"]["url"])
        for modified in [dict(panel, preview=True), dict(panel, events=[dict(event, access="restricted")]),
                         dict(panel, rules=[dict(rule, paused=True)]),
                         dict(panel, rules=[dict(rule, route=dict(route, revoked_at=panel["as_of"]))])]:
            with self.assertRaises(ValueError):
                from_watch(modified, alert["id"], **options)
        with self.assertRaises(ValueError):
            from_watch(panel, alert["id"], **dict(options, source="another"))


class Files(unittest.TestCase):
    def test_saved_replay_and_case_mapping(self):
        self.assertEqual(CASES["C079.11"], (11, 12))
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()):
            self.assertEqual(main(["dispatch", "deliver", "--case", "all", "--out", folder]), 0)
            for i in range(1, 27):
                code = f"P079.{i:02}"
                path = Path(folder) / code / REPORT
                record = json.loads(path.read_bytes())
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                self.assertIn(i, CASES[record["pocket"]])
                self.assertEqual(record["case"], code)
                validate(i, record["decision"])
                for panel in [record["fixture"], reversed_input(record["fixture"])]:
                    saved = deepcopy(panel)
                    self.assertEqual(replay(panel), record["decision"])
                    self.assertEqual(saved, panel)

    def test_cli_no_overwrite_no_links_and_repeated_fields(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            root = Path(folder)
            source = root / "input"
            source.write_text(json.dumps(fixture(3)))
            dest = root / "out"
            args = ["dispatch", "deliver", "--input", str(source), "--out", str(dest)]
            self.assertEqual(main(args), 0)
            before = (dest / REPORT).read_bytes()
            self.assertNotIn(b"session", before)
            source.write_text(json.dumps(fixture(1)))
            self.assertEqual(main(args), 1)
            self.assertEqual((dest / REPORT).read_bytes(), before)
            alias = root / "link"
            alias.symlink_to(dest, target_is_directory=True)
            self.assertEqual(main(args[:-1] + [str(alias / "new")]), 1)
            source.write_text('{"a":1,"a":2}')
            self.assertEqual(main(args[:-1] + [str(root / "bad")]), 1)
