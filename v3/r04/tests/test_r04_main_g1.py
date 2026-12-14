"""R04 group 1 (overlay reconciliation): A, B and A-prime runs on synthetic overlays in throwaway repositories."""
import json
import tempfile
import unittest
from pathlib import Path

from v3.r04 import main_fixtures as F
from v3.r04 import main_overlay as O
from v3.r04 import main_site as S
from v3.r04.main_common import read_jsonl, sha256, tree_digest, tree_listing

BASE_TREE = "d2faecb2dddf2eaf8b6dbd3b1b7de395d9ed1a60feb2ab6e7bbbb47d5a4c74c1"
ACCEPTED_TREE = "93af0d685b8a9a11b596a74330616dc07342abd0c8c8910f2a7d2084771d3276"
ACCEPTED_DIGEST = "2c866b5ac2f6d10815acbce126679738853cafdbb8bfdf9cc0112f92f6b1c899"


class _Tmp(unittest.TestCase):
    def fresh(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Path(tmp.name)

    def overlay(self):
        return F.overlay_repo(self.fresh())


def _reparent(fx, name, new_base, target):
    text = fx["patches"][name].read_text().replace("base-commit: " + fx["r2"], "base-commit: " + new_base)
    path = fx["patches"][name].parent / target
    path.write_text(text)
    return path


class TestR04_01(_Tmp):
    """R04.01 A Bihar overlay whose parent differs from the candidate commit leaves the candidate unchanged."""

    def run_original(self):
        fx = self.overlay()
        self.assertEqual(tree_digest(fx["candidate"]), BASE_TREE)
        return fx, O.stage_overlay(fx["candidate"], fx["manifest"], fx["patches"]["accepted"], fx["log"], fx["repo"])

    def test_a_original(self):
        fx, result = self.run_original()
        self.assertEqual(result["decision"], "applied")
        self.assertEqual(result["base"], fx["manifest"]["commit"])
        self.assertEqual(result["patch_digest"], ACCEPTED_DIGEST)
        self.assertEqual(result["tree_after"], ACCEPTED_TREE)
        self.assertEqual((fx["candidate"] / "app/bihar/preview.txt").read_text(), "Bihar preview (synthetic)\n")

    def test_b_changed(self):
        fx = self.overlay()
        sibling = O.stage_overlay(fx["candidate"], fx["manifest"], fx["patches"]["docs"], fx["log"], fx["repo"])
        self.assertEqual(sibling["decision"], "applied")
        before = tree_listing(fx["candidate"])
        page = (fx["candidate"] / "app/bihar/page.txt").read_bytes()
        moved = _reparent(fx, "accepted", fx["r1"], "0001-accepted-prev-release.patch")
        result = O.stage_overlay(fx["candidate"], fx["manifest"], moved, fx["log"], fx["repo"])
        self.assertEqual((result["decision"], result["reason"], result["relation"]),
                         ("rejected", "parent-mismatch", "older"))
        self.assertEqual(tree_listing(fx["candidate"]), before)
        self.assertEqual((fx["candidate"] / "app/bihar/page.txt").read_bytes(), page)
        self.assertFalse((fx["candidate"] / "app/bihar/preview.txt").exists())
        self.assertEqual((fx["candidate"] / "data/sample.txt").read_text(),
                         "synthetic archive records\nsynthetic note\n")
        unrelated = _reparent(fx, "accepted", "f" * 40, "0001-accepted-unknown.patch")
        self.assertEqual(O.stage_overlay(fx["candidate"], fx["manifest"], unrelated, fx["log"], fx["repo"])["relation"],
                         "unknown")
        self.assertEqual([r["decision"] for r in read_jsonl(fx["log"])], ["applied", "rejected", "rejected"])

    def test_a_replay(self):
        first = self.run_original()[1]
        fx, again = self.run_original()
        self.assertEqual({k: again[k] for k in ("decision", "tree_after", "patch_digest")},
                         {k: first[k] for k in ("decision", "tree_after", "patch_digest")})
        repeat = O.stage_overlay(fx["candidate"], fx["manifest"], fx["patches"]["accepted"], fx["log"], fx["repo"])
        self.assertEqual(repeat["decision"], "already-applied")
        self.assertEqual(len(read_jsonl(fx["log"])), 1)
        self.assertEqual(tree_digest(fx["candidate"]), ACCEPTED_TREE)


class TestR04_02(_Tmp):
    """R04.02 Both retry patches keep the earlier fix effective with one retry handler."""

    def reconcile(self, names):
        tmp = self.fresh()
        fx = F.retry_fixture(tmp)
        return O.reconcile_retry(fx["fixture"], [fx["patches"][n] for n in names], tmp / "run")

    def test_a_original(self):
        result = self.reconcile(["earlier"])
        self.assertEqual(result["decision"], "reconciled")
        self.assertEqual(result["observed"], {"registrations": 1, "perClick": 1, "staleAborted": True,
                                              "morePerClick": 1})

    def test_b_changed(self):
        only_earlier = self.reconcile(["earlier"])
        both = self.reconcile(["earlier", "later"])
        self.assertEqual(both["decision"], "reconciled")
        self.assertEqual(both["traced"], [0, 0])
        self.assertEqual(both["observed"], only_earlier["observed"])
        self.assertNotEqual(both["tree"], only_earlier["tree"])
        naive = self.reconcile(["earlier", "naive"])
        self.assertEqual(naive["decision"], "rejected")
        self.assertEqual(naive["reasons"], ["second-retry-handler", "extra-requests-per-click", "earlier-fix-lost"])
        self.assertEqual(naive["observed"]["perClick"], 2)
        self.assertEqual(naive["observed"]["morePerClick"], 1)
        self.assertEqual(self.reconcile([])["reasons"], ["earlier-fix-lost"])

    def test_a_replay(self):
        first = self.reconcile(["earlier"])
        self.reconcile(["earlier", "naive"])
        again = self.reconcile(["earlier"])
        self.assertEqual(again, first)


class TestR04_03(_Tmp):
    """R04.03 The same overlay offered under another filename adds no edits or files."""

    def test_a_original(self):
        fx = self.overlay()
        result = O.stage_overlay(fx["candidate"], fx["manifest"], fx["patches"]["accepted"], fx["log"], fx["repo"])
        self.assertEqual(result["decision"], "applied")
        self.assertEqual(len(tree_listing(fx["candidate"])), 5)
        self.assertEqual(len(read_jsonl(fx["log"])), 1)

    def test_b_changed(self):
        fx = self.overlay()
        O.stage_overlay(fx["candidate"], fx["manifest"], fx["patches"]["accepted"], fx["log"], fx["repo"])
        once = tree_listing(fx["candidate"])
        copy = fx["patches"]["accepted"].parent / "bihar-overlay-copy.patch"
        copy.write_text(fx["patches"]["accepted"].read_text().replace("Subject: [PATCH] Bihar overlay",
                                                                      "Subject: [PATCH] Bihar overlay resend"))
        result = O.stage_overlay(fx["candidate"], fx["manifest"], copy, fx["log"], fx["repo"])
        self.assertEqual(result["decision"], "already-applied")
        self.assertEqual(result["key"].split(":")[1], ACCEPTED_DIGEST)
        self.assertEqual(tree_listing(fx["candidate"]), once)
        self.assertEqual((fx["candidate"] / "app/bihar/page.txt").read_text().count("preview link"), 1)
        sibling = O.stage_overlay(fx["candidate"], fx["manifest"], fx["patches"]["docs"], fx["log"], fx["repo"])
        self.assertEqual(sibling["decision"], "applied")
        self.assertEqual(sibling["paths"], ["data/sample.txt"])
        self.assertEqual([r for r in tree_listing(fx["candidate"]) if r[0].startswith("app/")],
                         [r for r in once if r[0].startswith("app/")])
        self.assertEqual([r["decision"] for r in read_jsonl(fx["log"])], ["applied", "applied"])

    def test_a_replay(self):
        digests = []
        for _ in range(2):
            fx = self.overlay()
            O.stage_overlay(fx["candidate"], fx["manifest"], fx["patches"]["accepted"], fx["log"], fx["repo"])
            O.stage_overlay(fx["candidate"], fx["manifest"], fx["patches"]["accepted"], fx["log"], fx["repo"])
            digests.append((tree_digest(fx["candidate"]), len(read_jsonl(fx["log"]))))
        self.assertEqual(digests, [(ACCEPTED_TREE, 1), (ACCEPTED_TREE, 1)])


MARKER = "R04-MARKER-7f3a सुरक्षित"


class TestR04_04(_Tmp):
    """R04.04 A submitted synthetic report stays out of every anonymous page and API response."""

    def site(self, leaky=False):
        return S.SyntheticArchiveSite(S.ReportStore(self.fresh() / "private-reports"), leaky=leaky)

    def test_a_original(self):
        site = self.site()
        self.assertEqual(site.post_report("Broken link on the detail page. " + MARKER)[0], 201)
        result = S.scan_public(site.get, S.public_routes("R04-MARKER-7f3a", "bsbccl-nit43-2026"), MARKER)
        self.assertEqual((result["private"], result["hits"], result["routes"]), (True, [], 5))
        self.assertEqual(site.store.count(), 1)

    def test_b_changed(self):
        site = self.site()
        body = "Patna Civil Court notice " + MARKER
        site.post_report(body)
        routes = S.public_routes("Patna Civil Court", "bsbccl-nit43-2026")
        result = S.scan_public(site.get, routes, MARKER)
        self.assertTrue(result["private"])
        status, payload = site.get("/api/v1/tenders?q=Patna%20Civil%20Court")
        self.assertEqual((status, [r["id"] for r in json.loads(payload)["items"]]), (200, ["bsbccl-nit43-2026"]))
        leaky = self.site(leaky=True)
        leaky.post_report(body)
        caught = S.scan_public(leaky.get, routes, MARKER)
        self.assertEqual(caught["hits"], ["/", "/?q=Patna%20Civil%20Court",
                                          "/api/v1/tenders?q=Patna%20Civil%20Court", "/api/v1/tenders"])
        self.assertNotIn(MARKER, leaky.get("/api/v1/tenders")[1])

    def test_a_replay(self):
        runs = []
        for _ in range(2):
            site = self.site()
            site.post_report("Broken link on the detail page. " + MARKER)
            site.post_report("Broken link on the detail page. " + MARKER)
            runs.append((S.scan_public(site.get, S.public_routes("R04-MARKER-7f3a", "bsbccl-nit43-2026"),
                                       MARKER)["digest"], site.store.count()))
        self.assertEqual(runs[0], runs[1])
        self.assertEqual(runs[0][1], 1)


class TestR04_05(_Tmp):
    """R04.05 Every assembled file matches a reviewed hash or an explicitly approved merge."""

    def assembled(self):
        fx = self.overlay()
        for name in ("accepted", "docs"):
            O.stage_overlay(fx["candidate"], fx["manifest"], fx["patches"][name], fx["log"], fx["repo"])
        files = dict(tree_listing(fx["candidate"]))
        merged = {"data/sample.txt": files.pop("data/sample.txt")}
        review = {"files": dict(files, **{"data/sample.txt": fx["manifest"]["files"]["data/sample.txt"]}),
                  "synthetic": True}
        return fx, review, merged

    def test_a_original(self):
        fx, review, merged = self.assembled()
        result = O.join_review(fx["candidate"], review, merged)
        self.assertTrue(result["ok"])
        self.assertEqual({r["path"]: r["status"] for r in result["rows"]},
                         {"app/bihar/page.txt": "reviewed", "app/bihar/preview.txt": "reviewed",
                          "commands.json": "reviewed",
                          "data/sample.txt": "approved-merge", "lib/notices.txt": "reviewed"})

    def test_b_changed(self):
        fx, review, merged = self.assembled()
        first = O.join_review(fx["candidate"], review, merged)
        (fx["candidate"] / "data/sample.txt").write_text("synthetic archive records\nsynthetic note (edited)\n")
        result = O.join_review(fx["candidate"], review, merged)
        self.assertFalse(result["ok"])
        self.assertEqual(result["problems"], [("data/sample.txt", "unreviewed-content")])
        self.assertEqual([r for r in result["rows"] if r["path"] != "data/sample.txt"],
                         [r for r in first["rows"] if r["path"] != "data/sample.txt"])
        (fx["candidate"] / "app/bihar/merge-extra.txt").write_text("created by merge\n")
        self.assertIn(("app/bihar/merge-extra.txt", "unreviewed-file"),
                      O.join_review(fx["candidate"], review, merged)["problems"])
        (fx["candidate"] / "app/bihar/merge-link.txt").symlink_to("../../data/sample.txt")
        (fx["candidate"] / "app/linked-dir").symlink_to("../lib", target_is_directory=True)
        linked = O.join_review(fx["candidate"], review, merged)
        self.assertEqual([p for p in linked["problems"] if p[1] == "unreviewed-link"],
                         [("app/bihar/merge-link.txt", "unreviewed-link"), ("app/linked-dir", "unreviewed-link")])
        self.assertNotIn("app/linked-dir/notices.txt", [r["path"] for r in linked["rows"]])
        link_sha = sha256("link:../../data/sample.txt")
        listed = O.join_review(fx["candidate"], {"files": dict(review["files"], **{"app/bihar/merge-link.txt": link_sha})},
                               merged)
        self.assertNotIn(("app/bihar/merge-link.txt", "unreviewed-link"), listed["problems"])
        self.assertIn(("app/linked-dir", "unreviewed-link"), listed["problems"])

    def test_a_replay(self):
        fx, review, merged = self.assembled()
        first = O.join_review(fx["candidate"], review, merged)
        fx2, review2, merged2 = self.assembled()
        self.assertEqual(O.join_review(fx2["candidate"], review2, merged2)["digest"], first["digest"])
        self.assertEqual(O.join_review(fx2["candidate"], review2, merged2)["digest"], first["digest"])


class TestGroupR04_1(_Tmp):
    """R04-1 A second, older overlay is rejected before any candidate file changes."""

    def test_group_scenario(self):
        fx = self.overlay()
        accepted = O.stage_overlay(fx["candidate"], fx["manifest"], fx["patches"]["accepted"], fx["log"], fx["repo"])
        self.assertEqual(accepted["decision"], "applied")
        review = {"files": dict(tree_listing(fx["candidate"]))}
        self.assertTrue(O.join_review(fx["candidate"], review)["ok"])
        before = tree_listing(fx["candidate"])
        older = O.stage_overlay(fx["candidate"], fx["manifest"], fx["patches"]["older"], fx["log"], fx["repo"])
        self.assertEqual((older["decision"], older["reason"], older["relation"]), ("rejected", "parent-mismatch", "older"))
        self.assertEqual(tree_listing(fx["candidate"]), before)
        self.assertFalse((fx["candidate"] / "app/bihar/legacy.txt").exists())
        self.assertTrue(O.join_review(fx["candidate"], review)["ok"])
        again = O.stage_overlay(fx["candidate"], fx["manifest"], fx["patches"]["older"], fx["log"], fx["repo"])
        self.assertEqual(again["reason"], "parent-mismatch")
        self.assertEqual([r["decision"] for r in read_jsonl(fx["log"])], ["applied", "rejected"])
        replay = self.overlay()
        result = O.stage_overlay(replay["candidate"], replay["manifest"], replay["patches"]["accepted"],
                                 replay["log"], replay["repo"])
        self.assertEqual(result["tree_after"], accepted["tree_after"])


if __name__ == "__main__":
    unittest.main()
