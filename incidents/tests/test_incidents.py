from base64 import b64decode
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from incidents import handle, validate
from incidents.cli import CASES, REPORT, main
from incidents.fixtures import at, binding, example, expand, file_check, fixture, job, manifest, repair
from incidents.proofs import check, replay


def outage():
    panel = example()
    for notice, lot in (("N1", "L"), ("N2", "L"), ("N2", "K")):
        manifest(panel, at("07:00"), notice, lot)
    file_check(panel, at("06:30"), "parsed", "N1", "L")
    file_check(panel, at("07:01"), 503, "N1", "L")
    file_check(panel, at("07:02"), 404, "N2", "L")
    file_check(panel, at("07:03"), 503, "N2", "K")
    repair(panel, job(panel, at("10:10"), "parsed", "documents"))
    job(panel, at("10:43"), "parsed", "documents")
    file_check(panel, at("10:47"), "parsed", "N1", "L")
    file_check(panel, at("10:49"), "parsed", "N2", "K")
    return panel


def recovered():
    panel = outage()
    file_check(panel, at("11:00"), "parsed", "N2", "L")
    return panel


class Recovery(TestCase):
    def test_unchanged_response_alone_never_creates_an_incident(self):
        for feed in ("listing", "amendments", "documents", "file"):
            panel = example()
            if feed == "file":
                file_check(panel, at("06:00"), 304)
            else:
                job(panel, at("06:00"), 304, feed)
            with self.subTest(feed=feed), self.assertRaisesRegex(ValueError, "Need recorded failure"):
                handle(panel)

    def test_unchanged_before_outage_does_not_move_onset_or_extend_scope(self):
        panel = example()
        job(panel, at("06:00"), 304, "amendments")
        job(panel, at("06:15"), 304, "documents")
        file_check(panel, at("07:00"), 503)
        report = handle(panel)
        self.assertEqual(report["public"]["affected_feeds"], ["documents"])
        self.assertEqual(report["public"]["first_known_failure"], at("07:00"))
        self.assertEqual(report["public"]["coverage"]["amendments"],
                         dict(state="unknown", last_reliable_at=None))
        self.assertNotIn("amendments_monitoring", report["blockers"])
        self.assertNotIn("document_extent_unknown", report["blockers"])

    def test_unchanged_file_never_resets_or_clears_a_gap(self):
        panel = outage()
        trace = file_check(panel, at("11:02"), 304, "N2", "L")
        report = handle(panel)
        self.assertEqual(report["blockers"], ["unresolved_files"])
        self.assertEqual(report["file_gaps"][-1]["last_failure"], at("07:02"))
        self.assertIsNone(report["file_gaps"][-1]["rechecked_at"])
        panel["repair"]["verified_trace"] = trace
        with self.assertRaisesRegex(ValueError, "Unverified repair"):
            handle(panel)
        panel = recovered()
        prior = handle(panel)
        file_check(panel, at("11:02"), 304, "N2", "L")
        job(panel, at("11:05"), 304, "documents")
        report = handle(panel)
        self.assertEqual(report["public"], prior["public"])
        self.assertEqual(report["trends"], prior["trends"])

    def test_unchanged_listing_does_not_refresh_or_imply_projection_failure(self):
        panel = fixture(25)
        trace = job(panel, at("11:10"), 304)
        report = handle(panel)
        self.assertEqual(report["public"]["coverage"]["listing"]["last_reliable_at"], at("11:00"))
        self.assertEqual(report["trends"]["listing"]["successes"], 1)
        panel["projection"] = dict(binding(panel), previous_count=30, trace_id=trace)
        with self.assertRaisesRegex(ValueError, "Expected failed projection"):
            handle(panel)

    def test_repeated_template_failures_share_only_the_exact_tested_capture(self):
        for feed, other_bytes, closed in (("listing", False, True), ("listing", True, False),
                                           ("amendments", False, False)):
            panel = fixture(13)
            source = fixture(12) if other_bytes else panel
            body = b64decode(source["snapshots"][1]["body_b64"])
            job(panel, at("07:10"), "template_changed", feed, body)
            repair(panel, job(panel, at("09:05"), "parsed"))
            job(panel, at("09:45"), "parsed")
            if feed != "listing":
                job(panel, at("09:05"), "parsed", feed)
                job(panel, at("09:45"), "parsed", feed)
            panel["monitor"]["now"] = at("10:00")
            with self.subTest(feed=feed, other_bytes=other_bytes):
                report = handle(panel)
                self.assertEqual(report["regression"]["regression_passed"], True)
                self.assertEqual(report["status"], "closed" if closed else "open")
                self.assertEqual(report["blockers"], [] if closed else ["regression_required"])

    def test_superseding_review_must_postdate_latest_boundary_and_precede_replay(self):
        panel = example()
        job(panel, at("07:00"), 403)
        trace = job(panel, at("09:01"), "parsed")
        job(panel, at("09:41"), "parsed")
        repair(panel, trace)
        panel["repair"].update(repaired_at=at("08:10"), replayed_at=at("08:20"))
        panel["monitor"]["now"] = at("10:00")
        before = handle(panel)
        self.assertIn("source_owner_review", before["blockers"])
        self.assertEqual(before["classification"], "policy_access_review")
        panel["review"].update(since=at("08:05"), citation="new-review")
        result = handle(panel)
        self.assertEqual(result["classification"], before["classification"])
        self.assertNotIn("source_owner_review", result["blockers"])
        self.assertEqual(result["status"], "closed")
        self.assertEqual(result["public"]["first_known_failure"], at("07:00"))
        self.assertEqual(result["public"]["recovered_at"], at("09:41"))
        self.assertFalse(result["fetch_allowed"])
        for instant in ("06:59", "07:00", "08:21"):
            panel["review"]["since"] = at(instant)
            self.assertEqual(handle(panel)["status"], "open")
        panel["review"].update(since=at("08:05"), retrieval="unknown")
        self.assertIn("source_owner_review", handle(panel)["blockers"])
        panel["review"]["retrieval"] = "allowed"
        job(panel, at("09:42"), 401)
        self.assertIn("source_owner_review", handle(panel)["blockers"])

    def test_document_consent_diagnosis_survives_allowance_and_recovery(self):
        panel = fixture(9)
        original = handle(panel)
        self.assertEqual(original["classification"], "policy_access_review")
        self.assertIn("source_owner_review", original["blockers"])
        panel["review"].update(since=at("07:30"), citation="superseding-review")
        reviewed = handle(panel)
        self.assertEqual(reviewed["classification"], original["classification"])
        self.assertEqual(reviewed["public"]["documents"][0]["reason"], "gated")
        self.assertNotIn("source_owner_review", reviewed["blockers"])
        self.assertTrue(reviewed["public"]["gap_visible"])
        manifest(panel, at("06:40"))
        panel["manifests"][0]["held"] = ["prices"]
        repair(panel, file_check(panel, at("10:30"), "parsed"))
        file_check(panel, at("11:10"), "parsed")
        final = handle(panel)
        self.assertEqual(final["classification"], original["classification"])
        self.assertEqual(final["public"]["documents"][0]["reason"], "gated")
        self.assertFalse(final["public"]["gap_visible"])
        self.assertEqual(final["status"], "closed")
        self.assertFalse(final["fetch_allowed"])

    def test_superseding_review_cannot_precede_denial_processing(self):
        panel = fixture(9)
        panel["monitor"]["jobs"][-1]["response"]["processed_at"] = at("08:01")
        panel["review"]["since"] = at("08:00")
        self.assertIn("source_owner_review", handle(panel)["blockers"])

    def test_exact_target_only(self):
        for notice, lot, document, revision in (
                ("N1", "L", "prices", "R1"), ("N2", "K", "prices", "R1"),
                ("N2", "L", "prices", "R2"), ("N3", "L", "prices", "R1")):
            panel = outage()
            file_check(panel, at("11:00"), "parsed", notice, lot, document, revision)
            decision = handle(panel)
            self.assertEqual(decision["status"], "open")
            self.assertEqual(decision["public"]["unresolved_files"], 1)
            self.assertTrue(decision["public"]["gap_visible"])
            self.assertIsNone(decision["public"]["recovered_at"])
            self.assertEqual(decision["blockers"], ["unresolved_files"])
        panel = outage()
        panel["manifests"][1]["published"].append(dict(document="second", role="boq"))
        file_check(panel, at("11:00"), "parsed", "N2", "L", "second")
        self.assertEqual(handle(panel)["public"]["unresolved_files"], 1)

    def test_closure_and_subsequent_failure(self):
        panel = recovered()
        output = handle(panel)
        self.assertTrue(validate(panel, output))
        self.assertEqual(output["status"], "closed")
        self.assertFalse(output["public"]["gap_visible"])
        self.assertEqual(output["public"]["recovered_at"], at("11:00"))
        self.assertEqual(len(output["public"]["documents"]), 3)
        self.assertFalse(output["live"] or output["publish_allowed"] or output["dispatch_allowed"])
        file_check(panel, at("11:10"), 503, "N2", "L")
        reopened = handle(panel)
        self.assertTrue(reopened["public"]["gap_visible"])
        self.assertEqual(reopened["public"]["unresolved_files"], 1)
        self.assertIn("failure_after_repair", reopened["blockers"])

    def test_stale_file_is_not_replaced_by_active_route(self):
        panel = recovered()
        panel["monitor"]["now"] = at("12:01")
        job(panel, at("12:00"), "parsed", "documents")
        public = handle(panel)["public"]
        self.assertTrue(public["gap_visible"])
        self.assertTrue(all(g["stale"] and g["unresolved"] for g in public["documents"]))

    def test_later_success_does_not_move_recovery(self):
        panel = recovered()
        file_check(panel, at("11:10"), "parsed", "N2", "L")
        public = handle(panel)["public"]
        self.assertEqual(public["recovered_at"], at("11:00"))
        self.assertEqual(public["documents"][-1]["rechecked_at"], at("11:10"))

    def test_wrong_replay_interval(self):
        panel = fixture(15)
        panel["repair"]["replay_start"] = at("06:59")
        with self.assertRaises(ValueError):
            handle(panel)

    def test_pre_replay_receipt_is_not_a_recheck(self):
        panel = outage()
        panel["repair"]["replayed_at"] = at("10:48")
        panel["repair"]["verified_trace"] = panel["checks"][-1]["trace_id"]
        self.assertEqual(handle(panel)["public"]["unresolved_files"], 2)

    def test_missing_inventory_or_receipt_and_unknown_role(self):
        panel = recovered()
        del panel["manifests"]
        self.assertIn("manifest_required", handle(panel)["blockers"])
        panel = recovered()
        del panel["checks"][-1]["receipt"]
        self.assertEqual(handle(panel)["public"]["unresolved_files"], 1)
        panel = recovered()
        for item in panel["checks"]:
            item["role"] = "unknown"
        for item in panel["manifests"]:
            item["published"][0]["role"] = "unknown"
        self.assertEqual(handle(panel)["public"]["unresolved_files"], 3)

    def test_mixed_feed_and_gated_files(self):
        panel = recovered()
        job(panel, at("07:00"), 503, "amendments")
        job(panel, at("10:22"), "parsed", "listing")
        self.assertIn("amendments_monitoring", handle(panel)["blockers"])
        panel = example()
        file_check(panel, at("07:00"), 403)
        result = handle(panel)
        self.assertEqual(result["file_gaps"][0]["reason"], "gated")
        self.assertEqual(result["next_step"], "source_owner_review")

    def test_no_inferred_rights_or_access(self):
        for state in ("withdrawn", "unknown", "pending", "blocked"):
            panel = recovered()
            panel["review"]["retrieval"] = state
            output = handle(panel)
            self.assertFalse(output["fetch_allowed"])
            self.assertIn("source_owner_review", output["blockers"])
        panel = recovered()
        panel["review"]["until"] = panel["monitor"]["now"]
        self.assertIn("source_owner_review", handle(panel)["blockers"])

    def test_stale_trend_and_silence(self):
        panel = fixture(25)
        panel["monitor"]["now"] = at("12:10")
        job(panel, at("12:02"), "parsed")
        self.assertFalse(handle(panel)["trends"]["listing"]["stable"])
        panel["trend"] = dict(checks=2, window_minutes=60, ttl_minutes=62)
        self.assertEqual(handle(panel)["status"], "closed")

    def test_impact_never_extends_to_unseen_feed(self):
        panel = fixture(3)
        result = handle(panel)
        self.assertEqual(result["public"]["coverage"]["documents"],
                         dict(state="unknown", last_reliable_at=None))
        self.assertIsNone(result["public"]["coverage"]["listing"]["last_reliable_at"])
        self.assertIsNone(result["root_cause"])


class EvidenceTests(TestCase):
    def test_route_and_tenant_boundaries(self):
        for key in ("review", "checks", "manifests", "repair", "jobs"):
            panel = recovered()
            record = panel["monitor"]["jobs"][0] if key == "jobs" else panel[key]
            if type(record) is list:
                record = record[0]
            record["selector"] = "other-tenant"
            with self.assertRaises(ValueError):
                handle(panel)
        panel = recovered()
        for row in ("links", "candidates"):
            panel["monitor"]["identity"][row][0]["tenant"] = "inland"
        with self.assertRaises(ValueError):
            handle(panel)

    def test_bad_evidence_and_reused_trace(self):
        for change in ("pin", "receipt", "role", "trace", "time", "manifest", "job", "out_of_scope"):
            panel = recovered()
            target = panel["checks"][-1]
            if change == "pin":
                target["receipt"]["sha256"] = "0" * 64
            elif change == "receipt":
                target["receipt"]["citation"] = panel["checks"][-2]["receipt"]["citation"]
            elif change == "role":
                target["role"] = "drawing"
            elif change == "trace":
                panel["checks"].append(target)
            elif change == "time":
                panel["monitor"]["now"] = at("08:00")
            elif change == "manifest":
                panel["manifests"].append(panel["manifests"][0])
            elif change == "job":
                panel["monitor"]["jobs"][-1]["attempted_at"] = at("11:01")
            else:
                target["document"] = "unlisted"
            with self.subTest(change=change), self.assertRaises(ValueError):
                handle(panel)

    def test_invalid_config_and_no_observations(self):
        for setting in (True, None, -1, 1, 257):
            panel = fixture(20)
            panel["trend"]["checks"] = setting
            with self.assertRaises(ValueError):
                handle(panel)
        with self.assertRaises(ValueError):
            handle(example())
        with self.assertRaises(ValueError):
            handle({"payload": "a" * 4_194_304})
        panel = example()
        job(panel, at("07:00"), "parsed")
        with self.assertRaises(ValueError):
            handle(panel)

    def test_redaction_and_capture_binding(self):
        panel = expand(fixture(6))
        before = deepcopy(panel)
        output = json.dumps(handle(panel))
        self.assertEqual(before, panel)
        self.assertNotIn("fictional-test-cookie", output)
        self.assertNotIn(panel["snapshots"][0]["body_b64"], output)
        panel["snapshots"][0]["body_b64"] = "YXNt"
        with self.assertRaises(ValueError):
            handle(panel)

    def test_canary_scope(self):
        for change in ("excess", "duplicate", "unauthorized", "expired", "wrong_route"):
            panel = fixture(14)
            canary = panel["canary"]
            if change == "excess":
                canary["notices"].append("W6")
            elif change == "duplicate":
                canary["checks"][0]["trace_id"] = canary["checks"][1]["trace_id"]
            elif change == "unauthorized":
                canary["checks"][0]["notice"] = "W6"
            elif change == "expired":
                panel["review"]["until"] = at("07:30")
            else:
                canary["url"] = "https://port.example/other"
            with self.assertRaises(ValueError):
                handle(panel)

    def test_late_amendments_and_sample_uncertainty(self):
        panel = fixture(17)
        panel["amendments"][0]["published_at"] = at("08:00")
        self.assertFalse(handle(panel)["amendments"][0]["during_outage"])
        panel["amendments"][0]["published_at"] = at("08:03")
        with self.assertRaises(ValueError):
            handle(panel)
        panel = fixture(22)
        panel["sample"][0]["found"] = None
        output = handle(panel)["exposure"]
        self.assertEqual((output["missed"], output["evaluated"], output["unknown"]), (7, 49, 1))
        panel["sample"].append(panel["sample"][0])
        with self.assertRaises(ValueError):
            handle(panel)

    def test_history_requires_cause_and_ist_quarter(self):
        panel = fixture(23)
        panel["history"][0]["opened_at"] = "2026-03-31T18:29:59Z"
        panel["history"][1]["opened_at"] = "2026-03-31T18:30:00Z"
        self.assertEqual(handle(panel)["recurrence"]["occurrences"], 2)
        panel["history"][1]["cause"] = "another_cause"
        self.assertEqual(handle(panel)["recurrence"]["occurrences"], 1)
        del panel["checks"][0]["expired_link_review"]
        self.assertIsNone(handle(panel)["root_cause"])

    def test_only_prior_recipients(self):
        panel = fixture(19)
        panel["correction"]["prior_recipients"] = ["reader-z", "reader-y"]
        output = handle(panel)
        self.assertEqual(output["correction"]["recipients"], ["reader-y", "reader-z"])
        self.assertFalse(output["correction"]["sent"])
        self.assertNotIn("reader-z", json.dumps(output["public"]))
        panel["correction"]["prior_recipients"].append("reader-y")
        with self.assertRaises(ValueError):
            handle(panel)


class LocalReports(TestCase):
    def test_all_cases_from_disk(self):
        self.assertEqual(CASES["C088.07"], (7, 8))
        self.assertEqual(CASES["C088.25"], (26,))
        with TemporaryDirectory() as folder:
            self.assertEqual(main(["incidents", "handle", "--case", "all", "--out", folder]), 0)
            reports = sorted(Path(folder).glob("*/*.json"))
            self.assertEqual(len(reports), 26)
            mutations = set()
            for n, path in enumerate(reports, 1):
                raw = path.read_bytes()
                self.assertNotIn(b"fictional-test-cookie", raw)
                record = json.loads(raw)
                self.assertEqual(path.name, REPORT)
                self.assertEqual(record["pocket"], f"C088.{n-int(n>7):02}")
                self.assertEqual(record["case"], f"P088.{n:02}")
                encoded = json.dumps(record["fixture"], ensure_ascii=False, sort_keys=True).encode()
                self.assertEqual(record["input_sha256"], sha256(encoded).hexdigest())
                self.assertEqual(replay(record["fixture"]), record["decision"])
                check(record["decision"], record["expected"])
                mutations.add(record["mutation_detected"])
            self.assertEqual(len(mutations), 26)

    def test_caller_no_overwrite_or_duplicate_json(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "incident.json"
            args = ["incidents", "handle", "--input", str(path), "--out", folder]
            path.write_text('{"duplicate": true, "duplicate": false}')
            self.assertEqual(main(args), 1)
            path.write_text(json.dumps(recovered()))
            with ThreadPoolExecutor(2) as workers:
                self.assertEqual(sorted(workers.map(main, [args, args])), [0, 1])
            result = root / REPORT
            self.assertEqual(os.stat(result).st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(result.read_text()), handle(recovered()))
            self.assertEqual(main(args), 1)
