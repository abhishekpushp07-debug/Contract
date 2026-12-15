"""R06 group 5 (recovery sign-off): synthetic fetched tree, behaviour snapshot, receipts, backups and handover."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from v3.r06 import recovery_signoff as S
from v3.r06 import remote as M
from v3.r06.common import commit_all, digest, git, init_repo, rev, write_files

PACKAGE = {"name": "synthetic-archive", "private": True, "engines": {"node": ">=22.18"},
           "scripts": {"build": "next build --webpack"}, "dependencies": {"next": "16.5.1"},
           "devDependencies": {"typescript": "5.9.3"}}
LOCK = {"lockfileVersion": 3, "packages": {
    "": {"name": "synthetic-archive"},
    "node_modules/next": {"version": "16.5.1", "bin": {"next": "dist/bin/next"}},
    "node_modules/typescript": {"version": "5.9.3", "bin": {"tsc": "bin/tsc"}}}}
MANIFEST = {"/page": "/", "/coverage/page": "/coverage", "/api/v1/tenders/route": "/api/v1/tenders",
            "/icon.svg/route": "/icon.svg", "/_not-found/page": "/_not-found"}
ENV = {"node": "22.23.5", "global_bins": ["next", "rimraf"]}


def fetched_tree(root, package=PACKAGE, lock=LOCK):
    write_files(root, {"package.json": json.dumps(package, indent=2), "package-lock.json": json.dumps(lock, indent=2),
                       "app/page.tsx": "// synthetic\n", "app/coverage/page.tsx": "// synthetic\n",
                       "app/api/v1/tenders/route.ts": "// synthetic\n", "app/icon.svg": "<svg/>"})
    return Path(root)


class _Tmp(unittest.TestCase):
    def fresh(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Path(tmp.name)


class TestR06_21(_Tmp):
    """R06.21 With the global build helper removed, the plan still builds from the lockfile alone."""

    def test_a_original(self):
        tree = fetched_tree(self.fresh())
        out = S.plan_isolated_build(tree, ENV)
        self.assertEqual((out["decision"], out["problems"], out["plan"]["tools"]),
                         ("isolated-plan", [], {"next": "lock:next@16.5.1"}))
        self.assertEqual(out["digest"], PLAN_DIGEST)
        self.assertEqual(S.inspect_routes(tree, MANIFEST), {"decision": "match", "missing": [], "unexpected": [],
                                                            "routes": 4})

    def test_b_changed(self):
        tree = fetched_tree(self.fresh())
        lock_bytes = (tree / "package-lock.json").read_bytes()
        out = S.plan_isolated_build(tree, {"node": "22.23.5", "global_bins": ["rimraf"]})
        self.assertEqual((out["decision"], out["digest"]), ("isolated-plan", PLAN_DIGEST))
        self.assertEqual((tree / "package-lock.json").read_bytes(), lock_bytes)  # sibling: lockfile untouched
        helper = dict(PACKAGE, scripts={"build": "rimraf .next && next build"})
        other = S.plan_isolated_build(fetched_tree(self.fresh(), helper), ENV)
        self.assertEqual((other["decision"], other["problems"]), ("blocked", ["unlocked-helper:rimraf"]))
        old_node = S.plan_isolated_build(tree, {"node": "20.11.0", "global_bins": []})
        self.assertEqual((old_node["decision"], old_node["problems"]), ("blocked", ["runtime-mismatch"]))
        ranged = dict(PACKAGE, dependencies={"next": "^16.5.1"})
        self.assertEqual(S.plan_isolated_build(fetched_tree(self.fresh(), ranged), ENV)["problems"], ["unpinned:next"])
        drifted = copy.deepcopy(LOCK)
        drifted["packages"]["node_modules/next"]["version"] = "16.5.0"  # lockfile disagrees with the exact pin
        self.assertEqual(S.plan_isolated_build(fetched_tree(self.fresh(), lock=drifted), ENV)["problems"],
                         ["unpinned:next"])
        exact = dict(PACKAGE, engines={"node": "22.23.5"})  # an exact runtime pin is accepted when it matches
        self.assertEqual(S.plan_isolated_build(fetched_tree(self.fresh(), exact), ENV)["problems"], [])
        self.assertEqual(S.plan_isolated_build(fetched_tree(self.fresh(), exact), {"node": "22.23.6"})["problems"],
                         ["runtime-mismatch"])
        manifest = {k: v for k, v in MANIFEST.items() if v != "/coverage"}
        self.assertEqual(S.inspect_routes(tree, manifest), {"decision": "mismatch", "missing": ["/coverage"],
                                                            "unexpected": [], "routes": 3})

    def test_a_replay(self):
        tree = fetched_tree(self.fresh())
        first = S.plan_isolated_build(tree, ENV)
        S.plan_isolated_build(tree, {"node": "20.11.0", "global_bins": []})
        self.assertEqual(S.plan_isolated_build(tree, ENV), first)


NOTICES = [
    {"id": "n-101", "title": "Construction of boundary wall, Block A", "district": "Patna", "issued": "2026-11-02"},
    {"id": "n-102", "title": "Construction of boundary wall, Block B", "district": "Patna", "issued": "2026-11-02"},
    {"id": "n-201", "title": "Repair of school roof", "district": "Gaya", "issued": "2026-10-15"},
]
ROOF, WALL = "/api/v1/tenders?q=roof", "/api/v1/tenders?q=boundary+wall"


def search(url, reverse_ties=False, notices=NOTICES):
    """Synthetic stand-in for the archive search: newest first, ties by ID."""
    words = parse_qs(urlsplit(url).query).get("q", [""])[0].lower().split()
    hits = [n for n in notices if all(w in n["title"].lower() for w in words)]
    hits.sort(key=lambda n: n["id"], reverse=reverse_ties)
    hits.sort(key=lambda n: n["issued"], reverse=True)
    return [{"id": n["id"], "fields": {k: v for k, v in n.items() if k != "id"}} for n in hits]


class TestR06_22(unittest.TestCase):
    """R06.22 Two notices with near-identical titles must come back in the reviewed ID order."""

    def test_a_original(self):
        out = S.compare_behaviour({ROOF: search(ROOF)}, search)
        self.assertEqual(out, {"decision": "same-as-reviewed", "problems": [], "queries": 1})

    def test_b_changed(self):
        snapshot = {ROOF: search(ROOF), WALL: search(WALL)}
        self.assertEqual([r["id"] for r in snapshot[WALL]], ["n-101", "n-102"])
        self.assertEqual(S.compare_behaviour(snapshot, search)["decision"], "same-as-reviewed")
        swapped = S.compare_behaviour(snapshot, lambda url: search(url, reverse_ties=True))
        self.assertEqual((swapped["decision"], swapped["problems"]), ("mismatch", ["order:" + WALL]))
        edited = [dict(n, district="Nalanda") if n["id"] == "n-102" else n for n in NOTICES]
        fields = S.compare_behaviour(snapshot, lambda url: search(url, notices=edited))
        self.assertEqual(fields["problems"], [f"fields:{WALL}:n-102"])  # sibling roof query still matches

    def test_a_replay(self):
        snapshot = {ROOF: search(ROOF)}
        first = S.compare_behaviour(snapshot, search)
        S.compare_behaviour({WALL: search(WALL)}, lambda url: search(url, reverse_ties=True))
        self.assertEqual(S.compare_behaviour(snapshot, search), first)


RESTRICTED = {"RST-SYN-01": {"storage": "restricted", "checkpoint": "CKPT-SYN-7", "restored_at": "2026-12-13T08:00:00Z",
                             "synthetic": True},
              "PUB-SYN-02": {"storage": "public", "checkpoint": "CKPT-SYN-7", "synthetic": True}}
PUBLIC_LOG = {"kind": "public-build-log", "ref": "build-log-synthetic.txt"}


def receipt(ref="RST-SYN-01"):
    return {"kind": "private-restore-receipt", "ref": ref, "digest": digest(RESTRICTED[ref])}


class TestR06_23(unittest.TestCase):
    """R06.23 A public build log alone never satisfies the separate private recovery requirement."""

    def test_a_original(self):
        out = S.verify_private_recovery([PUBLIC_LOG, receipt()], RESTRICTED, "CKPT-SYN-7")
        self.assertEqual(out, {"public_build": "present", "checkpoint": "CKPT-SYN-7",
                               "decision": "private-recovery-verified", "receipt": "RST-SYN-01"})

    def test_b_changed(self):
        out = S.verify_private_recovery([PUBLIC_LOG], RESTRICTED, "CKPT-SYN-7")
        self.assertEqual((out["decision"], out["reason"], out["label"], out["public_build"]),
                         ("not-satisfied", "no-private-receipt", "public-only", "present"))
        public_store = S.verify_private_recovery([PUBLIC_LOG, receipt("PUB-SYN-02")], RESTRICTED, "CKPT-SYN-7")
        self.assertEqual(public_store["reason"], "receipt-not-restricted")
        self.assertEqual(S.verify_private_recovery([receipt()], RESTRICTED, "CKPT-SYN-8")["reason"],
                         "checkpoint-mismatch")
        self.assertEqual(len(RESTRICTED), 2)  # sibling store unchanged

    def test_a_replay(self):
        first = S.verify_private_recovery([PUBLIC_LOG, receipt()], RESTRICTED, "CKPT-SYN-7")
        S.verify_private_recovery([PUBLIC_LOG], RESTRICTED, "CKPT-SYN-7")
        self.assertEqual(S.verify_private_recovery([PUBLIC_LOG, receipt()], RESTRICTED, "CKPT-SYN-7"), first)


def copies(blobs_second="vol-c"):
    return [{"component": "archive-db", "path": "a/db.bak", "volume": "vol-a", "verified_restorable": True},
            {"component": "archive-db", "path": "b/db.bak", "volume": "vol-b", "verified_restorable": True},
            {"component": "blobs", "path": "a/blobs.tar", "volume": "vol-a", "verified_restorable": True},
            {"component": "blobs", "path": "c/blobs.tar", "volume": blobs_second, "verified_restorable": True}]


class TestR06_24(unittest.TestCase):
    """R06.24 Two backup paths on one simulated volume leave a single location and a risk entry."""

    def test_a_original(self):
        out = S.backup_risk(copies())
        self.assertEqual(out, {"components": {"archive-db": ["vol-a", "vol-b"], "blobs": ["vol-a", "vol-c"]},
                               "risks": []})

    def test_b_changed(self):
        out = S.backup_risk(copies("vol-a"))
        self.assertEqual(out["risks"], [{"component": "blobs", "locations": ["vol-a"], "risk": "single-location"}])
        self.assertEqual(out["components"]["archive-db"], ["vol-a", "vol-b"])  # sibling component unaffected
        # A second-location copy that was never verified restorable does not count as a recoverable location.
        unverified = copies()
        unverified[3]["verified_restorable"] = False
        out = S.backup_risk(unverified)
        self.assertEqual(out["risks"], [{"component": "blobs", "locations": ["vol-a"], "risk": "single-location"}])
        self.assertEqual(out["components"], {"archive-db": ["vol-a", "vol-b"], "blobs": ["vol-a"]})

    def test_a_replay(self):
        first = S.backup_risk(copies())
        S.backup_risk(copies("vol-a"))
        self.assertEqual(S.backup_risk(copies()), first)


R1, R2, R3 = "1" * 40, "2" * 40, "3" * 40
INVENTORY = [{"revision": R1, "at": "2026-12-01T00:00:00Z", "recoverable": True},
             {"revision": R2, "at": "2026-12-10T00:00:00Z", "recoverable": True},
             {"revision": R3, "at": "2026-12-12T00:00:00Z", "recoverable": False}]
OWNER = "role: archive release steward (synthetic)"


class TestR06_25(unittest.TestCase):
    """R06.25 A handover checkpoint missing from the recovery set is refused; the last recoverable one is named."""

    def test_a_original(self):
        out = S.handover(R2, INVENTORY, OWNER, "redeploy " + R2[:12])
        self.assertEqual(out, {"decision": "handover-ready", "revision": R2, "next_owner": OWNER,
                               "last_recoverable": R2, "rollback": "redeploy 222222222222"})

    def test_b_changed(self):
        before = copy.deepcopy(INVENTORY)
        out = S.handover("9" * 40, INVENTORY, OWNER, "redeploy")
        self.assertEqual((out["decision"], out["reason"], out["last_recoverable"], out["next_owner"]),
                         ("rejected", "revision-not-recoverable", R2, OWNER))
        self.assertEqual(S.handover(R3, INVENTORY, OWNER, "redeploy")["reason"], "revision-not-recoverable")
        self.assertEqual(S.handover(R2, INVENTORY, "", "redeploy")["reason"], "no-next-owner")
        self.assertEqual(INVENTORY, before)  # sibling inventory unchanged

    def test_a_replay(self):
        first = S.handover(R2, INVENTORY, OWNER, "redeploy " + R2[:12])
        S.handover("9" * 40, INVENTORY, OWNER, "redeploy")
        self.assertEqual(S.handover(R2, INVENTORY, OWNER, "redeploy " + R2[:12]), first)


class TestGroupR06_5(_Tmp):
    """R06-5 A fresh public clone that rebuilds is labelled public-only until a private receipt verifies."""

    def test_group(self):
        root = self.fresh()
        upstream = init_repo(root / "upstream")
        fetched_tree(upstream)
        commit = commit_all(upstream, "public revision (synthetic)")
        tree_id = rev(upstream, "HEAD^{tree}")
        clone = M.fresh_fetch(upstream, "main", commit, tree_id, root / "clone")
        self.assertEqual(clone["decision"], "reproduced")
        self.assertEqual(S.plan_isolated_build(root / "clone", ENV)["decision"], "isolated-plan")
        risks = S.backup_risk(copies("vol-a"))["risks"]
        reproduced = clone["decision"] == "reproduced"
        public_only = S.recovery_label(reproduced, S.verify_private_recovery([PUBLIC_LOG], RESTRICTED, "CKPT-SYN-7"),
                                       risks)
        self.assertEqual(public_only["label"], "public-only")
        self.assertEqual(public_only["reason"], "no-private-receipt")
        full = S.recovery_label(reproduced, S.verify_private_recovery([PUBLIC_LOG, receipt()], RESTRICTED,
                                                                      "CKPT-SYN-7"), risks)
        self.assertEqual(full["label"], "full-private-recovery")
        self.assertEqual(len(full["risks"]), 1)  # the single-location risk stays visible
        self.assertEqual(S.recovery_label(reproduced, S.verify_private_recovery([PUBLIC_LOG], RESTRICTED,
                                                                                "CKPT-SYN-7"), risks), public_only)
        self.assertEqual(git(upstream, "rev-list", "--count", "HEAD").stdout.strip(), "1")


PLAN_DIGEST = "266e8f7d49fc24dcbc9034129ceb891363ebbf2dbd2c2220ff71dabe3e237a4b"

if __name__ == "__main__":
    unittest.main()
