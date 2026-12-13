from base64 import b64encode
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from telemetry import observe_source_run
from telemetry.cli import CASES, REPORT, main
from telemetry.fixtures import at, expand, fixture, job, panel, scope
from telemetry.proofs import replay


GOOD = """<main id="tenders"><table>
<tr><th>Reference</th><th>Title</th><th>Deadline</th></tr>
<tr><td>003</td><td>Machine repairs</td><td>2026-06-20 12:30 IST</td></tr>
</table></main>"""


def comparison(markup, status=200):
    data = panel("reservoir", "east")
    del data["jobs"]
    data["adapter_version"] = "drift-register-1"

    def capture(body, code, hour):
        raw = body.encode()
        return dict(source_key=data["access"]["source_key"], url=data["access"]["url"],
                    observed_at=at(hour + ":00"), fetched_at=at(hour + ":01"),
                    processed_at=at(hour + ":02"), http_status=code,
                    mime="text/html", body_b64=b64encode(raw).decode(), sha256=sha256(raw).hexdigest())

    data["comparison"] = dict(revision="archived-4", baseline=capture(GOOD, 200, "08"),
                              current=capture(markup, status, "09"))
    return data


class ListingTests(TestCase):
    def test_layout_change_despite_http_success(self):
        data = comparison(GOOD.replace("Reference", "Local code"))
        result = observe_source_run(data)
        self.assertEqual(result["evidence_basis"], "parsed_comparison")
        self.assertEqual(result["events"][-1]["status"], 200)
        self.assertEqual(result["incidents"][0]["kind"], "parser")
        self.assertIn("missing_column", result["events"][-1]["issues"])
        self.assertEqual(result["events"][-1]["disposition"], "quarantine")
        latest = result["feeds"]["listing"]["last_success"]
        self.assertEqual(latest["observed_at"], at("08:00"))
        self.assertEqual(latest["sha256"], sha256(GOOD.encode()).hexdigest())
        self.assertEqual(result["feeds"]["listing"]["age_seconds"], 14400)
        self.assertIsNone(result["feeds"]["listing"]["latest_rows"])
        self.assertEqual(result["revision"], "archived-4")
        for omitted in ("Machine repairs", "body_b64", "Local code", "2026-06-20"):
            self.assertNotIn(omitted, json.dumps(result))

    def test_only_visible_confirmed_empty_can_supply_zero(self):
        for body, status, outcome in (
            ('<main id="tenders"><p>No results</p></main>', 200, "confirmed_empty"),
            ("<html><body><form>Sign in</form></body></html>", 200, "access_boundary"),
            (GOOD.replace('id="tenders"', 'id="bids"'), 200, "template_changed"),
            (GOOD.replace("Machine repairs", ""), 200, "incomplete"),
            (GOOD, 503, "server_error"), (GOOD, 403, "permission_denied"),
        ):
            with self.subTest(outcome=outcome):
                result = observe_source_run(comparison(body, status))
                accepted = outcome == "confirmed_empty"
                self.assertEqual(result["last_successful_listing_at"], at("09:00" if accepted else "08:00"))
                self.assertEqual(result["events"][-1]["outcome"], outcome)
                self.assertEqual(result["events"][-1]["rows"], 0 if accepted else None)
                self.assertFalse(result["withdrawals"])

    def test_no_identity_release_or_digest_substitution(self):
        for key, invalid in (("url", "https://canal.example/elsewhere"), ("source_key", "wrong"),
                             ("sha256", "f" * 64), ("observed_at", at("07:40")),
                             ("processed_at", at("12:01"))):
            data = comparison(GOOD)
            data["comparison"]["current"][key] = invalid
            with self.subTest(field=key), self.assertRaises(ValueError):
                observe_source_run(data)
        data = comparison(GOOD)
        data["adapter_version"] = "R2"
        with self.assertRaises(ValueError):
            observe_source_run(data)

    def test_latest_success_by_observation_and_feed(self):
        data = panel()
        data["jobs"] = [
            job(data, "08:00", 1, observed=at("07:50")),
            job(data, "08:15", 2, observed=at("06:30")),
            job(data, "08:16", 3, 304),
            job(data, "08:20", 4, "unreachable"),
            job(data, "08:30", 5, feed="amendments"),
            job(data, "08:40", 6, 404, feed="documents"),
        ]
        result = observe_source_run(data)
        self.assertEqual(result["last_successful_listing_at"], at("07:50"))
        self.assertEqual(result["feeds"]["amendments"]["last_success"]["observed_at"], at("08:30"))
        self.assertIsNone(result["feeds"]["documents"]["last_success"])
        self.assertEqual(result["incidents"][-1]["kind"], "refresh")
        self.assertIsNone(result["feeds"]["listing"]["transport_outages"][0]["recovered_at"])
        self.assertNotIn("documents", result["operations"])

    def test_unknowns_and_breaks_in_streaks(self):
        data = panel()
        data["jobs"] = [job(data, "09:00", 1, result="empty_render"),
                        job(data, "09:05", 2, result="empty_render"), job(data, "09:10", 3, 429),
                        job(data, "09:15", 4, result="confirmed_empty", size=0)]
        data["operations"] = dict(scope(data), eligible_rows=0, cards=["unknown", "stale"])
        result = observe_source_run(data)
        self.assertEqual(result["feeds"]["listing"]["empty_streak"], 1)
        self.assertEqual(result["operations"]["eligible_rows"], dict(known=True, count=0))
        self.assertIsNone(result["feeds"]["documents"]["parse_success"]["percent"])
        self.assertEqual(result["operations"]["cards"]["unknown"], 1)


class ScopeTests(TestCase):
    def test_do_not_pool_denials_or_failures(self):
        a = fixture(10)
        b = panel(source="B")
        b["jobs"] = [job(b, "11:00", 1)]
        result = observe_source_run(b)
        self.assertEqual(result["denial_rate"]["percent"], 0)
        self.assertFalse(result["incidents"])
        self.assertEqual(observe_source_run(a)["denial_rate"]["percent"], 20)
        other_release = deepcopy(a)
        other_release["adapter_version"] = "R3"
        self.assertEqual(observe_source_run(other_release)["dimensions"], {"source": "A", "adapter": "R3"})
        a["jobs"].append(b["jobs"][0])
        with self.assertRaises(ValueError):
            observe_source_run(a)

    def test_reject_wrong_route_or_permission(self):
        data = fixture(3)
        other = panel(tenant="other")
        for part in ("access", "operations", "jobs"):
            for key, value in (("source_key", other["access"]["source_key"]), ("selector", "other"),
                               ("url", "https://canal.example/other")):
                altered = deepcopy(data)
                item = altered[part][0] if part == "jobs" else altered[part]
                item[key] = value
                with self.subTest(part=part, key=key), self.assertRaises(ValueError):
                    observe_source_run(altered)
        data["access"]["retention"] = "denied"
        with self.assertRaises(ValueError):
            observe_source_run(data)
        data = fixture(3)
        data["identity"]["links"][0]["evidence"]["kind"] = "third_party"
        with self.assertRaises(ValueError):
            observe_source_run(data)

    def test_reject_unordered_duplicate_or_contradictory_jobs(self):
        for defect in ("reversed", "duplicate", "status", "stage", "unknown", "count", "clock", "digest"):
            data = fixture(23)
            first, second = data["jobs"]
            if defect == "reversed":
                data["jobs"].reverse()
            elif defect == "duplicate":
                second["trace_id"] = first["trace_id"]
            elif defect == "status":
                second["status"] = 403
            elif defect == "stage":
                second["indexed_at"] = at("11:45")
            elif defect == "unknown":
                second["response"]["result"] = "looks_ok"
            elif defect == "count":
                second["response"]["rows"] = 0
            elif defect == "clock":
                first["response"]["processed_at"] = at("09:00")
            else:
                first["response"]["sha256"] = 123
            with self.subTest(defect=defect), self.assertRaises(ValueError):
                observe_source_run(data)

    def test_logs_are_minimized_and_sampling_is_real(self):
        data = fixture(16)
        data["jobs"][0]["headers"] = {"cOOkiE": "test-only", "X-Private": "test-only"}
        data["fetch_log"] = ["external-identity"]
        before = deepcopy(data)
        report = observe_source_run(data)
        self.assertEqual(data, before)
        self.assertEqual(sum(e["detail"] is not None for e in report["events"]), 2)
        self.assertEqual(report["events"][-1]["sample"], "critical")
        self.assertEqual(report["events"][0]["redacted_headers"], {"cookie": "[redacted]"})
        for value in ("external-identity", "test-only", "X-Private"):
            self.assertNotIn(value, json.dumps(report))
        data["jobs"][0]["headers"]["Cookie"] = "ambiguous"
        with self.assertRaises(ValueError):
            observe_source_run(data)

    def test_bound_input_and_ids(self):
        data = expand(fixture(14))
        self.assertEqual(len(set(data["fetch_log"])), 100_000)
        data["fetch_log"].append("one-more")
        with self.assertRaises(ValueError):
            observe_source_run(data)
        data = fixture(23)
        data["recursive"] = data
        with self.assertRaises(ValueError):
            observe_source_run(data)


class OperationsTests(TestCase):
    def test_mute_edges_and_approval(self):
        for clock, approved, muted in (("00:59", True, False), ("01:00", True, True),
                                        ("01:59", False, False), ("02:00", True, False)):
            data = fixture(20)
            data["now"] = at(clock)
            data["operations"]["route"]["maintenance"]["approved"] = approved
            route = observe_source_run(data)["operations"]["route"]
            self.assertEqual(route["muted"], muted)
            self.assertEqual(bool(route["local_mailbox"]), not muted)
            self.assertFalse(route["dispatched"])

    def test_document_silence_and_individual_files(self):
        data = fixture(19)
        ops = data["operations"]
        ops["route"]["feed"] = "documents"
        ops["documents"] = [dict(reference=f"item-{i}", kind="other", result=result)
                            for i, result in enumerate(("failed", "gated", "unknown", "missing"))]
        result = observe_source_run(data)
        self.assertEqual(result["operations"]["route"]["since"], at("00:00"))
        self.assertEqual(result["operations"]["documents"]["missing"], 1)
        self.assertEqual([i["kind"] for i in result["incidents"]],
                         ["attachment", "access", "refresh", "silence"])
        ops["documents"].append(ops["documents"][0])
        with self.assertRaises(ValueError):
            observe_source_run(data)

    def test_calendar_rollover_and_unmeasured_counts(self):
        data = fixture(22)
        data["now"] = at("18:31", "2026-03-15")
        ops = data["operations"]["activity"]
        ops["notices"] = None
        activity = observe_source_run(data)["operations"]["activity"]
        self.assertEqual(activity["basis"], "holiday")
        self.assertIsNone(activity["below_baseline"])
        ops["holidays"] = {}
        ops["notices"] = 2
        self.assertIn("below_baseline", observe_source_run(data)["warnings"])

    def test_acknowledgement_and_heartbeat_threshold(self):
        data = fixture(26)
        ops = data["operations"]
        ops["incident"]["acknowledged_at"] = at("11:10")
        ops["heartbeat"] = dict(last_at=at("11:55"), max_gap_seconds=300, tasks_before=0, tasks_now=1)
        self.assertFalse(observe_source_run(data)["incidents"])
        ops["heartbeat"]["last_at"] = at("11:54")
        self.assertEqual(observe_source_run(data)["warnings"], ["missing_heartbeat"])


class CommandTests(TestCase):
    def test_save_reload_reverse_keys_and_exact_mapping(self):
        with TemporaryDirectory() as root, redirect_stdout(StringIO()):
            self.assertEqual(main(["telemetry", "observe-source-run", "--case", "all", "--out", root]), 0)
            self.assertEqual(len(list(Path(root).iterdir())), 26)
            detected = set()
            for i in range(1, 27):
                case = f"P084.{i:02}"
                path = Path(root, case, REPORT)
                report = json.loads(path.read_text(), object_pairs_hook=lambda pairs: dict(reversed(pairs)))
                self.assertEqual(report["pocket"], f"C084.{i - (i > 3):02}")
                self.assertIn(i, CASES[report["pocket"]])
                self.assertEqual(CASES[case], (i,))
                self.assertEqual(report["result"], "pass")
                self.assertEqual(report["replay"], "pass")
                detected.add(report["mutation_detected"])
                encoded = json.dumps(report["fixture"], sort_keys=True, ensure_ascii=False).encode()
                self.assertEqual(sha256(encoded).hexdigest(), report["input_sha256"])
                result = replay(report["fixture"])
                self.assertEqual(report["decision"], result)
                self.assertFalse(result["live"] or result["fetch_allowed"] or result["publish_allowed"])
            self.assertEqual(len(detected), 26)
            self.assertEqual(CASES["C084.03"], (3, 4))

    def test_private_no_clobber_and_duplicate_fields(self):
        with TemporaryDirectory() as root, redirect_stdout(StringIO()), redirect_stderr(StringIO()) as errors:
            path = Path(root, "data")
            args = ["telemetry", "observe-source-run", "--input", str(path), "--out", root]
            path.write_text('{"now":"dummy-secret","now":1}')
            self.assertEqual(main(args), 1)
            self.assertNotIn("dummy-secret", errors.getvalue())
            self.assertFalse(Path(root, REPORT).exists())
            path.write_text(json.dumps(fixture(23)))
            self.assertEqual(main(args), 0)
            saved = Path(root, REPORT)
            self.assertEqual(saved.stat().st_mode & 0o777, 0o600)
            previous = saved.read_bytes()
            path.write_text(json.dumps(fixture(4)))
            self.assertEqual(main(args), 1)
            self.assertEqual(saved.read_bytes(), previous)
