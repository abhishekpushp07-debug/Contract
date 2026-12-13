from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from dispatch import deliver
from registry.model import encode
from sampling import freeze
from sampling.design import digest

from freshness import measure, replay
from freshness.cli import REPORT, _write
from freshness.examples import at, event, fixture, health, intent, log, panel, sample
from freshness.proofs import ERRORS, mutate, reverse_keys, validate


def pin(request):
    request["stage_timestamps"]["visibility_sha256"] = digest(request["visibility"])
    return request


def phase_exit():
    change = event(12)
    return panel([change], [log(change, at("10:20"), fetched_at=at("10:16"), indexed_at=at("10:19"))],
                 dispatch=[intent(change, at("10:20"), at("10:22"), at("10:29")),
                           intent(change, at("10:20"), at("10:23"), channel="sms")])


class Timing(unittest.TestCase):
    def test_phase_exit_and_channel_boundaries(self):
        request = phase_exit()
        original = deepcopy(request)
        report = measure(request["visibility"], request["stage_timestamps"])
        self.assertEqual(original, request)
        row = report["events"][0]
        self.assertEqual(row["visibility_to_publication"], dict(minimum_seconds=300,
                         maximum_seconds=1200, maximum_exclusive=True))
        email, sms = row["channels"]["email"], row["channels"]["sms"]
        self.assertEqual(email["publication_to_delivery_seconds"], 540)
        self.assertEqual(email["acceptance_to_delivery_seconds"], 420)
        self.assertEqual(email["visibility_to_delivery"], dict(minimum_seconds=840,
                         maximum_seconds=1740, maximum_exclusive=True))
        self.assertEqual(email["delivery"], "confirmed")
        self.assertEqual(email["index_to_acceptance_seconds"], 180)
        self.assertEqual(sms["delivery"], "unknown")
        self.assertIsNone(sms["visibility_to_delivery"])
        self.assertIsNone(sms["publication_to_delivery_seconds"])
        self.assertEqual(report["summary"]["channels"]["sms"]["confirmed"], 0)
        self.assertEqual(report["summary"]["channels"]["email"]["confirmed"], 1)
        self.assertEqual(report["summary"]["visibility_to_publication"]["total"], 1)
        self.assertEqual(report["summary"]["slo"]["n"], 0)
        self.assertIsNone(report["summary"]["slo"]["breach_percent"])
        self.assertEqual(report, replay(reverse_keys(request)))

    def test_latest_negative_and_earliest_positive(self):
        request = fixture(1)
        e = request["visibility"]["events"][0]
        e["probes"].insert(1, dict(at=at("10:06"), result="absent", reference="2"))
        e["probes"].insert(2, dict(at=at("10:08"), result="unavailable", reference="3"))
        e["probes"].append(dict(at=at("10:25"), result="present", reference="4"))
        row = replay(pin(request))["events"][0]
        self.assertEqual(row["visibility"]["uncertainty_seconds"], 540)
        self.assertEqual(row["visibility_to_publication"]["maximum_seconds"], 840)
        self.assertEqual(row["visibility_to_publication"]["minimum_seconds"], 300)
        self.assertIn("probe_unavailable", row["warnings"])
        e["probes"][-1]["result"] = "absent"
        with self.assertRaisesRegex(ValueError, "reappearing"):
            replay(pin(request))

    def test_positive_only_and_missing_logs(self):
        request = fixture(1)
        e = request["visibility"]["events"][0]
        e["probes"].pop(0)
        row = replay(pin(request))["events"][0]
        self.assertEqual(row["visibility_to_publication"]["minimum_seconds"], 300)
        self.assertIsNone(row["visibility_to_publication"]["maximum_seconds"])
        request["stage_timestamps"]["logs"] = []
        row = replay(request)["events"][0]
        self.assertIn("no_worker_log", row["warnings"])
        self.assertIsNone(row["visibility_to_publication"])
        del e["publisher"]
        e["probes"].clear()
        report = replay(pin(request))
        self.assertEqual(report["summary"]["visibility_counts"]["missing"], 1)
        self.assertEqual(report["events"][0]["visibility"]["day_basis"], "register_evidence")
        self.assertEqual(report["summary"]["visibility_to_publication"]["missing"], 1)

    def test_publication_within_polling_window(self):
        e = event()
        row = replay(panel([e], [log(e, at("10:11"))]))["events"][0]
        self.assertEqual(row["visibility_to_publication"], dict(minimum_seconds=0,
                         maximum_seconds=660, maximum_exclusive=True))
        with self.assertRaisesRegex(ValueError, "before source"):
            replay(panel([e], [log(e, at("10:00"))]))

    def test_clock_quality(self):
        for bad in ("10:32", "2026-06-01T10:32:00", "2026-06-01T10:32:00+00:60",
                    "2026-06-01T10:32:00-00:00", "2026-06-01T10:32:00+14:01",
                    "2026-06-31T10:32:00Z", "2026-07-03T10:32:00Z", 0, None):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                replay(panel([event()], [log(event(), bad)]))
        request = fixture(1)
        worker = request["stage_timestamps"]["logs"][0]
        worker.update(indexed_at=at("10:14"))
        with self.assertRaisesRegex(ValueError, "Reversed"):
            replay(request)
        worker.update(worker_offset_seconds=None)
        row = replay(request)["events"][0]
        self.assertIsNone(row["published_at"])
        self.assertIn("worker_clock_unknown", row["warnings"])
        worker.update(worker_offset_seconds=False)
        with self.assertRaises(ValueError):
            replay(request)

    def test_second_precision_and_offsets(self):
        e = event()
        e["probes"] = [dict(at="2026-06-01T16:59:59+05:30", result="transition", reference="Edge")]
        row = replay(panel([e], [log(e, "2026-06-01T07:30:08-04:00")]))["events"][0]
        self.assertEqual(row["visibility_to_publication"], dict(minimum_seconds=9,
                         maximum_seconds=9, maximum_exclusive=False))

    def test_quantile_support_and_slo(self):
        request = sample(range(100, 0, -1))
        summary = replay(request)["summary"]
        q = summary["visibility_to_publication"]["exact"]
        self.assertEqual([q[k]["seconds"] for k in ("p50", "p95", "p99")], [3000, 5700, 5940])
        self.assertEqual(summary["slo"]["breaches"], 85)
        self.assertIsNone(replay(sample(range(1, 20)))["summary"]["visibility_to_publication"]["exact"]["p95"]["rank"])
        request["stage_timestamps"]["logs"].pop()
        summary = replay(request)["summary"]
        self.assertEqual(summary["slo"]["excluded"], 1)
        self.assertIsNone(summary["visibility_to_publication"]["exact"]["p99"]["seconds"])

    def test_scope_and_pins(self):
        request = fixture(2)
        v, stages = request["visibility"], request["stage_timestamps"]
        v["events"][0]["evidence"] = "Other"
        with self.assertRaisesRegex(ValueError, "Changed"):
            replay(request)
        with self.assertRaisesRegex(ValueError, "Mismatched"):
            replay(pin(request))
        v["events"][0]["evidence"] = "Order1"
        stages["tenant"] = "Other"
        with self.assertRaisesRegex(ValueError, "Tenant"):
            replay(pin(request))
        stages["tenant"] = "demo"
        stages["recorder"] = v["reviewer"]
        with self.assertRaisesRegex(ValueError, "Independent"):
            replay(request)
        stages["recorder"] = "South"
        v["events"].append(deepcopy(v["events"][0]))
        with self.assertRaisesRegex(ValueError, "Repeated source"):
            replay(pin(request))
        v["events"].pop()
        design = v["frame"]["design"]
        design["allocation"][0]["ordinary"]["reserve"] = 30
        v["frame"] = freeze(design, v["seed"])
        with self.assertRaisesRegex(ValueError, "Unselected"):
            replay(pin(request))

    def test_malformed_and_unapproved(self):
        request = fixture(2)
        request["stage_timestamps"]["logs"][0].pop("reference")
        with self.assertRaises(ValueError):
            replay(request)
        request = fixture(1)
        request["visibility"]["frame"]["design"]["directory"]["sources"][0]["permission"] = "denied"
        with self.assertRaises(ValueError):
            replay(pin(request))
        request = fixture(1)
        request["visibility"]["events"][0]["probes"][1]["result"] = "timeout"
        with self.assertRaisesRegex(ValueError, "Unknown observation"):
            replay(pin(request))
        with self.assertRaises(ValueError):
            replay(dict(visibility={"events": [None] * 9000}, stage_timestamps={}))
        with self.assertRaises(ValueError):
            replay(dict(visibility={}, stage_timestamps={"secret": 0.1}))

    def test_c079_ambiguous_delivery_and_bounce(self):
        request = phase_exit()
        recorder = request["stage_timestamps"]["dispatch"][0]
        recorder["jobs"][0]["runs"][0] = dict(at=at("10:22"), outcome="timeout")
        message = replay(request)["events"][0]["channels"]["email"]
        self.assertEqual(message["delivery"], "confirmed")
        self.assertIsNone(message["acceptance_to_delivery_seconds"])
        self.assertIsNone(message["accepted_at"])
        self.assertEqual(message["publication_to_delivery_seconds"], 540)
        recorder["receipts"][0]["result"] = "bounced"
        message = replay(request)["events"][0]["channels"]["email"]
        self.assertEqual(message["delivery"], "bounced")
        self.assertIsNone(message["delivered_at"])
        self.assertIsNone(message["visibility_to_delivery"])

    def test_no_borrowed_receipts(self):
        for field, value in (("host", "other.example"), ("tenant", "other"), ("source", "other"),
                             ("channel", "sms"), ("as_of", "2026-07-01T23:59:59Z")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                request = phase_exit()
                request["stage_timestamps"]["dispatch"][0][field] = value
                replay(request)
        for field, value in (("evidence", "wrong"), ("version", 3), ("tender", "Pier11")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                request = phase_exit()
                request["stage_timestamps"]["dispatch"][0]["jobs"][0][field] = value
                replay(request)
        request = phase_exit()
        recorder = request["stage_timestamps"]["dispatch"][0]
        recorder["receipts"][0]["provider_id"] = "X"
        with self.assertRaises(ValueError):
            replay(request)
        request = phase_exit()
        recorder = request["stage_timestamps"]["dispatch"][0]
        recorder["receipts"].append(dict(recorder["receipts"][0]))
        message = replay(request)["events"][0]["channels"]["email"]
        self.assertEqual(message["acceptance_to_delivery_seconds"], deliver(recorder)["messages"][0]["delay_seconds"])
        self.assertEqual(replay(request)["summary"]["channels"]["email"]["confirmed"], 1)

    def test_c084_recovery_and_scope(self):
        request = fixture(20)
        metrics = request["stage_timestamps"]["health"][0]
        metrics["jobs"].pop()
        row = replay(request)["events"][0]
        self.assertIsNone(row["health"]["overlaps"][0]["recovered_at"])
        metrics["jobs"][0]["feed"] = "listing"
        self.assertIsNone(replay(request)["events"][0]["health"])
        e = event()
        row = replay(panel([e], [], health=[health()]))["events"][0]
        self.assertEqual(row["health"]["overlaps"], [])
        worker = log(e, at("13:20"), fetched_at=at("13:05"))
        delayed = replay(panel([e], [worker], health=[health()]))["events"][0]
        self.assertEqual(delayed["health"]["overlaps"][0]["seconds"], 3600)
        worker["fetched_at"] = at("10:16")
        held = replay(panel([e], [worker], health=[health()]))["events"][0]
        self.assertEqual(held["health"]["overlaps"], [])
        with self.assertRaisesRegex(ValueError, "Unmatched health"):
            replay(panel([event(sid="port")], [], health=[health()]))


class Command(unittest.TestCase):
    @staticmethod
    def command(*args):
        return subprocess.run(["./tenderctl", "freshness", "measure", *args], capture_output=True)

    def test_saved_sorted_and_reversed_examples(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            proc = self.command("--case", "all", "--out", root)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(len(list(root.iterdir())), 26)
            for n in range(1, 27):
                with self.subTest(n=n):
                    path = root / f"P095.{n:02}" / REPORT
                    saved = json.loads(path.read_bytes())
                    self.assertEqual(saved["pocket"], f"C095.{n - (n > 7):02}")
                    self.assertEqual(saved["input_sha256"], sha256(encode(saved["fixture"])).hexdigest())
                    for panel_data in (saved["fixture"], reverse_keys(saved["fixture"])):
                        self.assertEqual(encode(replay(panel_data)), encode(saved["decision"]))
                    validate(n, saved["decision"])
                    mutate(n, saved["decision"])
                    with self.assertRaisesRegex(ValueError, ERRORS[n][0]):
                        validate(n, saved["decision"])
            pair = self.command("--case", "C095.07", "--out", root / "pair")
            self.assertEqual(pair.returncode, 0)
            self.assertEqual(sorted(p.name for p in (root / "pair").iterdir()), ["P095.07", "P095.08"])

    def test_cli_file_and_non_replacement(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "private"
            source = root / "request.json"
            source.write_bytes(encode(phase_exit()))
            proc = self.command("--input", source, "--out", target)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            result = target / REPORT
            saved = result.read_bytes()
            self.assertEqual(json.loads(saved), measure(**phase_exit()))
            self.assertEqual(result.stat().st_mode & 0o777, 0o600)
            self.assertNotEqual(self.command("--input", source, "--out", target).returncode, 0)
            self.assertEqual(saved, result.read_bytes())
            link = root / "link"
            link.symlink_to(source)
            self.assertNotEqual(self.command("--input", link, "--out", root / "other").returncode, 0)
            link.unlink()
            link.symlink_to(target, target_is_directory=True)
            self.assertNotEqual(self.command("--input", source, "--out", link / "new").returncode, 0)
            source.write_bytes(b'{"visibility": {}, "visibility": {}}')
            self.assertNotEqual(self.command("--input", source, "--out", root / "other").returncode, 0)
            self.assertFalse((root / "other").exists())

    def test_concurrent_single_winner(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            def write(index):
                try:
                    _write(root, dict(index=index))
                    return index
                except FileExistsError:
                    return None
            with ThreadPoolExecutor(max_workers=6) as pool:
                winners = [item for item in pool.map(write, range(15)) if item is not None]
            self.assertEqual(winners, [json.loads((root / REPORT).read_bytes())["index"]])
            self.assertEqual(list(root.iterdir()), [root / REPORT])
