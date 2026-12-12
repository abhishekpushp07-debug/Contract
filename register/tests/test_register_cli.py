from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from register.cli import main
from register.demo import example, demo
from register.refresh import rehearse


class RegisterCLI(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / "run"
        self.args = ["coverage", "publish", "--out", str(self.out)]
        self.log = StringIO()

    def call(self, *extra):
        with redirect_stdout(self.log), redirect_stderr(self.log), patch(
                "socket.socket", side_effect=AssertionError("No network")):
            return main([*self.args, *extra])

    def test_paired_and_ordinary_selections(self):
        self.assertEqual(self.call("--case", "C010.01"), 0)
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["P010.01", "P010.02"])
        self.assertEqual(self.call("--case", "C010.25"), 0)
        path = self.out / "P010.26/public-coverage.json"
        original = path.read_bytes()
        self.assertEqual(self.call("--case", "P010.26"), 0)
        self.assertEqual(path.read_bytes(), original)
        with self.assertRaises(SystemExit):
            self.call("--case", "C010.26")
        with self.assertRaises(SystemExit):
            self.call("--case", "P010.00")

    def test_input_never_publishes_operator_contacts_or_local_overrides(self):
        self.assertEqual(self.call("--demo"), 0)
        self.assertEqual(json.loads((self.out / "public.json").read_text()), demo())
        path = self.root / "source.json"
        panel = example()[1]
        panel["dossiers"][0]["internal"] = {"owner": "withheld"}
        path.write_text(json.dumps(panel))
        self.assertEqual(self.call("--input", str(path)), 0)
        publication = self.out / "public-coverage.json"
        self.assertEqual(json.loads(publication.read_text()), demo())
        self.assertEqual(self.call("--input", str(publication)), 1)
        path.write_text('{"owner":"withheld","owner":"withheld"}')
        self.assertEqual(self.call("--input", str(path)), 1)
        self.assertNotIn("withheld", self.log.getvalue())
        self.assertEqual(json.loads(publication.read_text()), demo())

    def test_private_rehearsal_preserves_all_dates_and_excludes_other_kinds(self):
        directory = example()[0]
        url = directory.scopes["dumka-education"].official
        body = "d" * 64
        requests = [
            dict(kind="resource", url=url, at="2026-01-01T10:00:00Z", status=200, sha256=body),
            dict(kind="resource", url=url, at="2026-01-01T10:15:00Z", status=503),
            dict(kind="resource", url=url+"other", at="2026-01-01T10:20:00Z", status=200),
        ]
        notices = [dict(collector_id="dumka", source_url=url, primary_type="invitation",
                        source_body_sha256=body, id=f"n{i}", last_checked=f"2026-01-01T09:0{i}:00Z")
                   for i in range(7)]
        notices.append(dict(notices[0], id="a1", primary_type="amendment"))
        notices.append(dict(notices[0], id="n8", collector_id="other"))
        (self.root / "frozen").mkdir()
        (self.root / "frozen/http.json").write_text(json.dumps(requests[::-1]))
        (self.root / "explorer.json").write_text(json.dumps(dict(notices=notices)))
        opts = ["--refresh", str(self.root), "--source", "dumka", "--listing"]
        self.assertEqual(self.call(*opts, url), 0)
        report = json.loads((self.out / "retention.json").read_text())
        self.assertEqual(report["before"], report["after"]["records"])
        self.assertEqual(report["before_sha256"], report["after_sha256"])
        self.assertEqual(len(report["mutations_detected"]), 3)
        self.assertEqual(report["after"]["httpStatus"], 503)
        self.assertEqual(report["after"]["retainedCount"], 7)
        self.assertEqual(len({r["checked"] for r in report["after"]["records"]}), 7)
        self.assertEqual(self.call(*opts, url+"other"), 1)
        for key, value in [("source_url", url + "other"), ("id", "n1"),
                           ("source_body_sha256", "0"*64), ("primary_type", None)]:
            damaged = deepcopy(notices)
            damaged[0][key] = value
            with self.assertRaises(ValueError):
                rehearse(directory, "dumka", url, dict(notices=damaged), requests)
