from base64 import b64decode
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from drift import diagnose
from drift.cli import CASES, FILE
from drift.fixtures import capture, comparison, fixture, table
from drift.proofs import prove


LABELS = ["Reference", "Title", "Submission End"]
ROWS = [["0008", "Quay", "2026-10-01 15:00 IST"]]
GOOD = table(LABELS, ROWS)
EMPTY = '<main id="tenders"><p>No results</p></main>'
RENAMED = GOOD.replace("Reference", "Bid Reference")
DOWN = "<p>Scheduled maintenance</p>"


def check_one(body, *, baseline=GOOD, tenant="port"):
    return diagnose(dict(checks=[comparison(baseline, body, tenant=tenant)]))["checks"][0]


def replay_day(check, day, body=None):
    source = check["current"]
    markup = b64decode(source["body_b64"]).decode() if body is None else body
    return capture(source["source_key"], source["url"], markup, day)


class Diagnosis(unittest.TestCase):
    def test_three_200_responses(self):
        checks = [comparison(GOOD, body) for body in (EMPTY, RENAMED, DOWN)]
        with patch("socket.socket", side_effect=AssertionError), patch("socket.getaddrinfo", side_effect=AssertionError):
            report = diagnose(dict(checks=checks))
        results = report["checks"]
        self.assertEqual([d["current"]["http_status"] for d in results], [200]*3)
        self.assertEqual([d["disposition"] for d in results], ["accept", "quarantine", "quarantine"])
        self.assertEqual(results[0]["current"]["state"], "confirmed_empty")
        self.assertIn(dict(code="missing_column", field="reference"), results[1]["current"]["issues"])
        self.assertEqual(results[2]["current"]["state"], "maintenance")
        for result in results:
            self.assertEqual(result["public"]["withdrawals"], [])
            self.assertEqual(result["public"]["last_good_sha256"], sha256(GOOD.encode()).hexdigest())
        self.assertFalse(report["fetch_allowed"] or report["publish_allowed"])

    def test_ambiguous_replacements_cannot_confirm_empty(self):
        for body in (table(LABELS, []), '<p>No results</p>', EMPTY.replace("<p>", '<p hidden="">'),
                     EMPTY.replace("tenders", "advertisements"), EMPTY.replace("</p>", "</p><p>Login</p>"),
                     EMPTY.replace("</main>", "<script></script></main>"),
                     EMPTY.replace("</main>", "<table></table></main>"),
                     EMPTY.replace("No results", "Nothing to display"), "<main>", "<!DOCTYPE main>" + EMPTY):
            with self.subTest(body=body):
                self.assertEqual(check_one(body)["disposition"], "quarantine")

    def test_boundaries_and_ordinary_tender_titles(self):
        for title in ("Annual road maintenance", "Password management software", "Sign in equipment"):
            self.assertEqual(check_one(GOOD.replace("Quay", title))["disposition"], "accept")
        for body in ("<p>Please log in to continue</p>", '<form><input type="password"></input></form>',
                     EMPTY.replace("</main>", "<p>Access denied</p></main>")):
            self.assertEqual(check_one(body)["current"]["state"], "access_boundary")
        self.assertEqual(check_one("<p>Service unavailable</p>")["current"]["state"], "maintenance")

    def test_scope_clocks_pin_and_input_limit(self):
        for name, value in (("source_key", "other"), ("observed_at", "2026-05-01T10:00:00Z"),
                            ("sha256", "0"*64), ("processed_at", None), ("http_status", True),
                            ("url", "https://bridge.example/coast/open"), ("body_b64", "A"*700000)):
            panel = fixture(1)
            panel["checks"][0]["current"][name] = value
            with self.subTest(field=name), self.assertRaises(ValueError):
                diagnose(panel)
        with self.assertRaises(ValueError):
            check_one(GOOD, baseline=EMPTY)
        with self.assertRaises(ValueError):
            diagnose(dict(checks=fixture(1)["checks"]*33))

    def test_scope_isolation(self):
        a = comparison(GOOD, GOOD, tenant="coast")
        b = comparison(GOOD, DOWN, tenant="harbour")
        results = diagnose(dict(checks=[b, a]))["checks"]
        self.assertEqual(results[0]["ticket"]["tenant"], "harbour")
        self.assertIsNone(results[1]["ticket"])
        b["current"] = a["current"]
        with self.assertRaises(ValueError):
            diagnose(dict(checks=[a, b]))

    def test_status_and_mime_overrule_syntactic_success(self):
        for name, value, state in (("http_status", 403, "access_boundary"), ("http_status", 503, "http_error"),
                                   ("mime", "application/pdf", "class_mismatch")):
            check = comparison(GOOD, EMPTY)
            check["current"][name] = value
            current = diagnose(dict(checks=[check]))["checks"][0]["current"]
            self.assertFalse(current["accepted"])
            self.assertEqual(current["state"], state)

    def test_repeated_rows_and_noncanonical_headers(self):
        self.assertTrue(check_one(table(LABELS, ROWS + [["14", "Bolts", ROWS[0][2]]]))["current"]["accepted"])
        for body in (table(LABELS, ROWS*2), GOOD.replace("Submission End", "Deadline"),
                     GOOD.replace("2026-10-01 15:00 IST", "01/02/2026"),
                     GOOD.replace("Title", "Reference"), GOOD.replace("0008", "A|B"),
                     GOOD.replace("Quay", " ")):
            self.assertEqual(check_one(body)["disposition"], "quarantine")

    def test_report_keeps_extra_source_labels_and_exact_ids(self):
        body = table([*LABELS, "Reach"], [[*ROWS[0], "  Upstream "]])
        result = check_one(body, baseline=body)["current"]
        self.assertTrue(result["accepted"])
        self.assertEqual(result["records"][0]["extra:Reach"], "  Upstream ")
        self.assertEqual(result["records"][0]["reference"], "0008")
        self.assertEqual(result["unmapped_columns"], [4])

    def test_summary_excludes_labels_values_and_signed_links(self):
        check = comparison(GOOD, GOOD.replace("Title", "SensitiveField").replace("Quay", "SensitiveValue"))
        check["retention"] = "summary"
        output = json.dumps(diagnose(dict(checks=[check])))
        self.assertNotIn("Sensitive", output)
        self.assertNotIn("0008", output)
        self.assertNotIn("body_b64", output)
        body = table([*LABELS, "Documents"], [[*ROWS[0], "/files/doc.pdf?secret=123"]])
        output = check_one(body)
        self.assertEqual(output["disposition"], "quarantine")
        self.assertNotIn("secret", json.dumps(output))

    def test_distribution_and_document_ratio_on_other_sizes(self):
        labels = [*LABELS, "Language", "Documents"]
        old = [[str(i), "Pump", ROWS[0][-1], "en" if i else "hi", f"/files/{i}"] for i in range(7)]
        new = [[str(i), "Pump", ROWS[0][-1], "hi", "/files/2" if i == 2 else ""] for i in range(7)]
        result = check_one(table(labels, new), baseline=table(labels, old))["current"]
        self.assertEqual(result["statistics"]["file_links"], dict(count=1, total=7, percent=14.29))
        self.assertEqual({x["code"] for x in result["issues"]}, {"language_shift", "link_drop"})


class Recovery(unittest.TestCase):
    def test_shadow_reorders_by_identity(self):
        panel = fixture(23)
        check = panel["checks"][0]
        golden = check["repair"]["goldens"]["current"]
        golden["records"].reverse()
        changes = [[row["reference"], row["title"], row["deadline"]] for row in golden["records"]]
        changes[2][1] = "New title"
        golden["records"][2]["title"] = "New title"
        check["current"] = replay_day(check, 4, table(["Bid Reference", *LABELS[1:]], changes))
        golden["sha256"] = check["current"]["sha256"]
        report = diagnose(panel)["checks"][0]["repair"]
        self.assertEqual(len(report["shadow_changes"]), 7)
        self.assertIn(dict(reference="BR-004", field="title", before="Bridge 4", after="New title"),
                      report["shadow_changes"])

    def test_bad_goldens_prevent_release(self):
        for which in ("baseline", "current"):
            panel = fixture(24)
            golden = panel["checks"][0]["repair"]["goldens"][which]
            golden["records"][0]["title"] = "Different"
            repair = diagnose(panel)["checks"][0]["repair"]
            self.assertFalse(repair["replay_passed"])
            self.assertIsNone(repair["shadow_changes"])
            self.assertEqual(repair["release"]["released"], [])
            golden["sha256"] = "1"*64
            with self.assertRaises(ValueError):
                diagnose(panel)

    def test_reviews_cannot_be_reused_across_records_or_builds(self):
        panel = fixture(24)
        approvals = panel["checks"][0]["repair"]["approvals"]
        approvals["reviews"].pop(1)
        report = diagnose(panel)["checks"][0]["repair"]
        self.assertEqual(report["release"]["held"], ["BR-002", "BR-006"])
        approvals["reviews"].append(approvals["reviews"][0])
        with self.assertRaises(ValueError):
            diagnose(panel)
        approvals["reviews"].pop()
        for key in ("sha256", "parser_version", "observed_at", "source_key", "selector", "url"):
            copy = deepcopy(panel)
            copy["checks"][0]["repair"]["approvals"][key] = "other"
            with self.assertRaises(ValueError):
                diagnose(copy)

    def test_clearance_follows_only_the_verified_capture_route(self):
        panel = fixture(24)
        check = panel["checks"][0]
        approvals = check["repair"]["approvals"]
        for name, day in (("baseline", 3), ("current", 4)):
            golden = check["repair"]["goldens"][name]
            records = golden["records"]
            for record in records:
                record["documents"] = dict(label="Notice", path="/files/notice.pdf")
            reference = "Reference" if name == "baseline" else "Bid Reference"
            body = table([reference, "Title", "Submission End", "Documents"],
                         [[r["reference"], r["title"], r["deadline"], r["documents"]["path"]] for r in records])
            check[name] = replay_day(check, day, body)
            golden["sha256"] = check[name]["sha256"]
        approvals["sha256"] = check["current"]["sha256"]
        expected = ["BR-001", "BR-002", "BR-003", "BR-004", "BR-005"]
        self.assertEqual(diagnose(panel)["checks"][0]["repair"]["release"]["released"], expected)
        for url in ("https://replacement.example/upland/open", "https://bridge.example/upland/new"):
            with self.subTest(url=url):
                moved = deepcopy(panel)
                changed = moved["checks"][0]
                for route in (changed["identity"]["candidates"][0], changed["identity"]["links"][0],
                              changed["baseline"], changed["current"]):
                    route["url"] = url
                with self.assertRaisesRegex(ValueError, "Unrelated clearance"):
                    diagnose(moved)
                changed["repair"]["approvals"]["url"] = url
                result = diagnose(moved)["checks"][0]["repair"]["release"]
                self.assertEqual(result["approval_scope"]["url"], url)
                self.assertEqual(result["released"], expected)
                self.assertEqual(result["held"], ["BR-006"])
        del approvals["url"]
        with self.assertRaisesRegex(ValueError, "Missing fields"):
            diagnose(panel)

    def test_complete_backfill_and_failed_replays(self):
        panel = fixture(26)
        check = panel["checks"][0]
        episodes = check["repair"]["incident"]["replays"]
        episodes.extend([replay_day(check, 5), replay_day(check, 6)])
        result = diagnose(panel)["checks"][0]["repair"]["incident"]
        self.assertTrue(result["closure_eligible"])
        self.assertEqual(result["closure_job"], "ready")
        episodes[1] = replay_day(check, 5, DOWN)
        result = diagnose(panel)["checks"][0]["repair"]["incident"]
        self.assertFalse(result["closure_eligible"])
        self.assertEqual(result["outstanding"], ["2026-05-05"])
        for replacement in (replay_day(check, 6), replay_day(check, 7), replay_day(check, 4, DOWN)):
            episodes[0] = replacement
            with self.assertRaises(ValueError):
                diagnose(panel)


class Operator(unittest.TestCase):
    def test_all_original_checks(self):
        self.assertEqual(CASES["C030.22"], (22, 23))
        self.assertEqual(CASES["C030.25"], (26,))
        for n in CASES["all"]:
            with self.subTest(n=n):
                case = prove(n)
                self.assertEqual(case["result"], "pass")
                self.assertIn(n, CASES[case["pocket"]])
                self.assertTrue(case["mutation_detected"])
                if n == 17:
                    self.assertNotIn("body_b64", json.dumps(case))

    def test_cli_private_exclusive_publish_and_json_rejections(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "panel.json"
            output = root / "out"
            cmd = [sys.executable, "-B", "./tenderctl", "drift", "diagnose",
                   "--input", str(source), "--out", str(output)]
            for invalid in ('{"checks":[],"checks":[]}', '{"checks": NaN}', "{"*1000):
                source.write_text(invalid, encoding="utf-8")
                self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
                self.assertFalse((output / FILE).exists())
            source.write_text(json.dumps(fixture(8)), encoding="utf-8")
            workers = [subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(2)]
            for worker in workers:
                worker.communicate(timeout=15)
            self.assertEqual(sorted(worker.returncode for worker in workers), [0, 1])
            path = output / FILE
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(path.read_text()), diagnose(fixture(8)))
