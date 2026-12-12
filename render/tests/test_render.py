"""Exercise the operator boundary with recordings other than the original cases."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from render import inspect
from render.cli import CASES, REPORT, main
from render.fixtures import event, fixture, frame, job, table
from render.proofs import corrupt, prove, verify


def custom(*events):
    trial = fixture(4)
    trial["jobs"] = [job(*events)]
    return trial


def first(trial):
    return inspect(trial)["jobs"][0]


class InspectionTests(unittest.TestCase):
    def test_closed_route_and_rights_before_process_start(self):
        with patch("render._run", side_effect=AssertionError):
            for action in ("listing", "extract", "retain"):
                trial = custom(frame(table()))
                trial["reviews"][0][action] = False
                self.assertEqual(first(trial)["reason"], "rights")
            trial = custom(frame(table()))
            trial["jobs"][0]["url"] += "/more"
            self.assertEqual(first(trial)["reason"], "route")
            trial["jobs"][0]["source_key"] = "unknown"
            self.assertEqual(first(trial)["requests"], 0)

    def test_invalid_scope(self):
        for url in ("https://remote.example/public/app.js", "https://wharf.example/x/../y",
                    "https://wharf.example/path?token=demo", "https://user@wharf.example/test"):
            trial = custom(frame(table()))
            trial["reviews"][0]["assets"] = [url]
            with self.assertRaises(ValueError):
                inspect(trial)
        for updates in ({"retain": 1}, {"limits": {"timeout_ms": True}},
                        {"consent": "accept-all"}, {"limits": {"requests": 65}}):
            trial = custom(frame(table()))
            trial["reviews"][0].update(updates)
            with self.assertRaises(ValueError):
                inspect(trial)

    def test_render_is_inert(self):
        for fragment in ('<script>alert(1)</script>', '<img src="https://third.example/x"/>',
                         '<table style="display:none"></table>', '<a onclick="x()">go</a>',
                         '<!DOCTYPE main>', '<form/>'):
            with self.assertRaises(ValueError):
                first(custom(frame(fragment + table())))

    def test_resource_and_action_safety(self):
        for attack, reason in (
            (event("request", method="POST", url="https://wharf.example/public/archive"), "unsafe-method"),
            (event("click", name="apply"), "unknown-control"),
            (event("focus", name="submit"), "submission"),
        ):
            outcome = first(custom(attack, frame(table())))
            self.assertEqual((outcome["reason"], outcome["rows"]), (reason, []))
        outcome = first(custom(event("request", method="GET", url="https://wharf.example/private"),
                               event("permission", name="camera"), frame(table())))
        self.assertEqual(outcome["trace"], ["resource-blocked", "permission-withheld"])

    def test_no_extraction_without_positive_landmark(self):
        for content in (table(""), table(busy="true"), table(complete="false"),
                        table('<tr inert=""><td>Hidden</td></tr>'),
                        table().replace(' aria-busy="false"', "")):
            outcome = first(custom(frame(content)))
            self.assertIsNone(outcome["count"])
            self.assertEqual(outcome["rows"], [])
            self.assertNotEqual(outcome["status"], "complete")

    def test_dialog_precedes_listing_and_later_events(self):
        for kind in ("sign-in", "challenge", "unknown"):
            dialog = f'<dialog open="" data-kind="{kind}">Stop</dialog>'
            outcome = first(custom(frame(table() + dialog), frame(table())))
            self.assertEqual((outcome["processed"], outcome["status"]), (["document"], "paused"))
            self.assertEqual(outcome["rows"], [])
        for n in (9, 23):
            trial = fixture(n)
            trial["reviews"][0].pop("consent" if n == 9 else "dismiss_notice")
            self.assertEqual(first(trial)["reason"], "unapproved-dialog")

    def test_duplicate_snapshot_and_boundaries(self):
        trial = custom(frame(table()), frame(table()))
        outcome = first(trial)
        self.assertEqual((outcome["status"], outcome["count"]), ("partial", 1))
        trial["reviews"][0]["limits"] = {"memory_bytes": 64}
        self.assertEqual(first(trial)["reason"], "memory-budget")
        trial = custom(frame(table(), at=125))
        trial["reviews"][0]["limits"] = {"timeout_ms": 125}
        self.assertEqual(first(trial)["reason"], "timeout")
        trial["jobs"][0]["events"].append(frame(table(), at=90))
        with self.assertRaises(ValueError):
            inspect(trial)

    def test_clean_worker_after_watchdog(self):
        trial = fixture(22)
        real = subprocess.Popen.communicate

        def expire(proc, *args, **kwargs):
            if not getattr(expire, "used", False):
                expire.used = True
                raise subprocess.TimeoutExpired("worker", 1)
            return real(proc, *args, **kwargs)

        with patch.object(subprocess.Popen, "communicate", expire):
            timed_out, valid = inspect(trial)["jobs"]
        self.assertEqual(timed_out["reason"], "timeout")
        self.assertEqual(valid["status"], "complete")
        self.assertNotEqual(timed_out["context"], valid["context"])

    def test_multilingual_cells_and_hidden_descendants(self):
        markup = ('<tr><td>जल विभाग</td><td hidden="">Ignored</td><td>'
                  '<a href="https://x.example/hidden?secret=secret">No. 19</a></td></tr>')
        outcome = first(custom(frame(table(markup), locale="hi-IN")))
        self.assertEqual(outcome["rows"], [dict(cells=["जल विभाग", "No. 19"], href=None)])
        self.assertEqual(outcome["locale"], "hi-IN")
        self.assertNotIn("secret", json.dumps(outcome))
        trial = fixture(14)
        event1 = trial["jobs"][0]["events"][0]
        event1["html"] = event1["html"].replace('lang="hi"', 'lang="en"')
        self.assertEqual(first(trial)["reason"], "locale-mismatch")

    def test_no_trace_material_survives(self):
        trial = custom(event("trace", headers={"Authorization": "canary-A", "X-Misc": "canary-B"}),
                       event("download", url="https://x.example/canary-C"), frame(table()))
        report = json.dumps(inspect(trial))
        self.assertNotIn("canary", report)
        self.assertNotIn("Authorization", report)

    def test_release_is_exact_and_complete(self):
        panel = fixture(26)
        for field, value in (("source_key", "other"), ("revision", "rules-9"), ("approved", False),
                             ("url", "https://wharf.example/another"), ("samples", {}),
                             ("samples", {"trial": panel["release"]["samples"]["trial"]})):
            trial = deepcopy(panel)
            trial["release"][field] = value
            self.assertFalse(inspect(trial)["retirement"]["eligible"])
        panel["release"]["samples"]["next"][0]["cells"] = ["life rings"]
        self.assertFalse(inspect(panel)["retirement"]["eligible"])

    def test_input_and_output_handling(self):
        with TemporaryDirectory() as root, redirect_stdout(StringIO()), redirect_stderr(StringIO()) as errors:
            source, result = Path(root) / "source.json", Path(root) / REPORT
            args = ["render", "inspect", "--input", str(source), "--out", root]
            for malformed in ('{"jobs":[],"jobs":[]}', '{"trial":"canary-secret"}', '{"jobs":Infinity}'):
                source.write_text(malformed)
                self.assertEqual(main(args), 1)
                self.assertFalse(result.exists())
                self.assertNotIn("canary", errors.getvalue())
            trial = fixture(11)
            source.write_text(json.dumps(trial))
            self.assertEqual(main(args), 0)
            self.assertEqual(json.loads(result.read_text()), inspect(trial))
            self.assertEqual(main(args), 1)

    def test_replay_and_mutations(self):
        cases = [index for n in range(1, 26) for index in CASES[f"C017.{n:02}"]]
        self.assertEqual(cases, list(CASES["all"]))
        self.assertEqual(CASES["C017.10"], (10, 11))
        for n in cases:
            with self.subTest(n=n):
                proof = prove(n)
                self.assertEqual(proof["result"], proof["replay"])
                data = json.dumps(proof["fixture"], ensure_ascii=False, sort_keys=True).encode()
                self.assertEqual(sha256(data).hexdigest(), proof["input_sha256"])
                self.assertTrue(proof["mutation_detected"])
                if n == 11:
                    changed, _ = corrupt(n, proof["fixture"], proof["decision"])
                    self.assertEqual(changed["jobs"][0]["details"], "public")
                    with self.assertRaisesRegex(AssertionError, "details"):
                        verify(n, changed)

    @unittest.skipUnless(os.environ.get("RENDER_CHROMIUM_TEST") == "1", "Optional offline Chromium check")
    def test_chromium(self):
        for n in (3, 8, 9, 10, 11, 14, 15, 16, 17, 23, 24):
            with self.subTest(n=n):
                trial = fixture(n)
                self.assertEqual(inspect(trial)["jobs"], inspect(trial, browser=True)["jobs"])


if __name__ == "__main__":
    unittest.main()
