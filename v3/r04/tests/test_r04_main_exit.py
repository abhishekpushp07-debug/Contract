"""R04 exit (offline version): site, API and eight isolated tools from one synthetic candidate, commands and preview kept."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from v3.r04 import main_build as B
from v3.r04 import main_fixtures as F
from v3.r04 import main_overlay as O
from v3.r04 import main_packages as P
from v3.r04 import main_site as S
from v3.r04.main_common import digest, read_jsonl, sha256, tree_digest

ROUTES = ["/", "/api/v1/tenders?q=%E0%A4%A8%E0%A4%BF%E0%A4%B0%E0%A5%8D%E0%A4%AE%E0%A4%BE%E0%A4%A3",
          "/api/v1/tenders/bsbccl-nit43-2026"]


class TestExitR04(unittest.TestCase):
    """R04-exit One assembled candidate serves the site, API and eight isolated tools; commands and preview stay."""

    def scenario(self, drop=None):
        tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(tmp_dir.cleanup)
        tmp = Path(tmp_dir.name)
        fx = F.overlay_repo(tmp)
        cand = fx["candidate"]
        commands = (cand / "commands.json").read_bytes()
        staged = O.stage_overlay(cand, fx["manifest"], fx["patches"]["accepted"], fx["log"], fx["repo"])
        older = O.stage_overlay(cand, fx["manifest"], fx["patches"]["older"], fx["log"], fx["repo"])
        candidate = tree_digest(cand)
        review = O.join_review(cand, {"files": {p: s for p, s in fx["manifest"]["files"].items()
                                                if not p.startswith("app/bihar/")}},
                               {p: sha256((cand / p).read_bytes()) for p in staged["paths"]})
        site = S.SyntheticArchiveSite(S.ReadOnlyStore(tmp / "private-reports"))
        report = site.post_report("synthetic report")[0]
        pages = [site.get(route)[0] for route in ROUTES]
        tools = {}
        for name in P.TOOLS:
            work = tmp / "tools" / name
            work.mkdir(parents=True)
            if name != drop:
                (work / "input.json").write_text(json.dumps({"tool": name, "candidate": candidate, "synthetic": True}))
            run = subprocess.run([sys.executable, "-B", "-m", "v3.r04.main_packages", "tool", name,
                                  "--input", str(work / "input.json")], cwd=P.ROOT, capture_output=True, text=True,
                                 timeout=60)
            self.assertNotIn(str(tmp), run.stderr)
            tools[name] = (run.returncode, run.stdout.strip() or run.stderr.strip())
        built = B.clean_build(B.scratch_copy(cand, tmp / "build-input"), B.synthetic_builder)
        lock = sha256(b"synthetic lockfile")
        receipt = B.record_receipt(tmp / "receipts", fx["manifest"]["candidate"], B.source_manifest(cand),
                                   B.build_manifest(tmp / "build-input" / ".next", lock, built["source"]["digest"]),
                                   lock)
        return {"staged": staged["decision"], "older": older.get("reason"), "candidate": candidate,
                "review_ok": review["ok"], "report": report, "pages": pages, "tools": tools,
                "commands_kept": (cand / "commands.json").read_bytes() == commands,
                "preview": (cand / "app/bihar/preview.txt").read_text(), "receipt": receipt["decision"],
                "build": built["decision"],
                "log_rows": len(read_jsonl(fx["log"]))}

    def test_a_original(self):
        out = self.scenario()
        self.assertEqual((out["staged"], out["older"], out["review_ok"]), ("applied", "parent-mismatch", True))
        self.assertEqual((out["report"], out["pages"]), (503, [200, 200, 200]))
        self.assertEqual(len(out["tools"]), 8)
        for name, (code, text) in out["tools"].items():
            self.assertEqual(code, 0, name)
            self.assertEqual(json.loads(text)["candidate"], out["candidate"])
        self.assertEqual((out["commands_kept"], out["preview"], out["build"], out["receipt"]),
                         (True, "Bihar preview (synthetic)\n", "built", "recorded"))

    def test_b_changed(self):
        base = self.scenario()
        out = self.scenario(drop="capacity")
        self.assertEqual(out["tools"]["capacity"], (2, "capacity: missing input input.json"))
        self.assertEqual({k: v for k, v in out["tools"].items() if k != "capacity"},
                         {k: v for k, v in base["tools"].items() if k != "capacity"})
        self.assertEqual((out["pages"], out["commands_kept"], out["preview"]),
                         ([200, 200, 200], True, "Bihar preview (synthetic)\n"))

    def test_a_replay(self):
        first = self.scenario()
        again = self.scenario()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(again["log_rows"], 2)


if __name__ == "__main__":
    unittest.main()
