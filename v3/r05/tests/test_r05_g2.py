"""R05 group 2 (private restore): A, B and A-prime runs on synthetic private material only."""
import os
import stat
import tempfile
import unittest
from pathlib import Path

from v3.r05 import fixtures as F
from v3.r05 import private as V
from v3.r05.common import Rejected, digest

ROOT, SERVED = "vol/recovery/r05", "vol/www/site"


def private_chain(grant=()):
    root = F.private_root(grant)
    sub = V.restore_child(root, "restore-svc", "restore-readers", 0o750, directory=True)
    leaf = V.restore_child(sub, "restore-svc", "restore-readers", 0o640)
    return [root, sub, leaf]


class TestR05_06(unittest.TestCase):
    """R05.06 The public account cannot traverse or read the restricted restore root."""

    def run_original(self, grant=()):
        with tempfile.TemporaryDirectory() as tmp:
            real = Path(tmp) / "restricted"
            real.mkdir(mode=0o700)
            os.chmod(real, 0o750)
            mode = stat.S_IMODE(real.stat().st_mode)
        node = F.restricted_root(grant)
        node["mode"] = mode
        return V.check_restricted_root(ROOT, SERVED, node, F.PUBLIC_ACCOUNT, F.RESTORE_ACCOUNT), mode

    def test_a_original(self):
        result, mode = self.run_original()
        self.assertEqual(mode, 0o750)
        self.assertEqual(result, {"ok": True, "problems": []})
        inside = V.check_restricted_root(SERVED + "/recovery", SERVED, F.restricted_root(),
                                         F.PUBLIC_ACCOUNT, F.RESTORE_ACCOUNT)
        self.assertEqual(inside["problems"], ["inside_served_tree"])

    def test_b_changed(self):
        result, _ = self.run_original(grant=[("user", "web-public", "r-x")])
        self.assertEqual(result, {"ok": False, "problems": ["public_account_can_read"]})
        granted = F.restricted_root([("user", "web-public", "r-x")])
        self.assertEqual(V.effective(granted, F.RESTORE_ACCOUNT), 7)
        self.assertEqual(V.effective(F.restricted_root(), F.PUBLIC_ACCOUNT), 0)

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(grant=[("user", "web-public", "r-x")])
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR05_07(unittest.TestCase):
    """R05.07 An offline digest mismatch blocks only the affected private component."""

    def run_original(self):
        staged = F.staged_private()
        return V.verify_manifest(staged, F.manifest_for(F.staged_private()))

    def test_a_original(self):
        result = self.run_original()
        self.assertEqual(result["import"], ["checkpoint/bihar.json", "overlay/bihar.patch", "receipts/index.json"])
        self.assertEqual(result["blocked"], [])

    def test_b_changed(self):
        manifest = F.manifest_for(F.staged_private())
        staged = F.staged_private()
        raw = bytearray(staged["overlay/bihar.patch"])
        raw[3] ^= 0x01
        staged["overlay/bihar.patch"] = bytes(raw)
        result = V.verify_manifest(staged, manifest)
        self.assertEqual(result["blocked"], [{"name": "overlay/bihar.patch", "reason": "digest_mismatch"}])
        self.assertEqual(result["import"], ["checkpoint/bihar.json", "receipts/index.json"])
        self.assertEqual(staged["receipts/index.json"], F.staged_private()["receipts/index.json"])

    def test_a_replay(self):
        first = self.run_original()
        self.test_b_changed()
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR05_08(unittest.TestCase):
    """R05.08 An overlay from another Bihar checkpoint leaves restored files untouched."""

    def run_original(self):
        restored = F.restored_tree()
        result = V.apply_overlay(restored, F.checkpoint(restored), F.overlay(restored))
        return restored, result

    def test_a_original(self):
        restored, result = self.run_original()
        self.assertEqual(result["changed"], ["data/bihar.json"])
        self.assertIn(b'"rev": 2', result["preview"]["data/bihar.json"])
        self.assertIn(b'"rev": 1', restored["data/bihar.json"])

    def test_b_changed(self):
        restored = F.restored_tree()
        before = V.tree_hash(restored)
        previous = F.checkpoint(restored, cp_id="BR-CP-1")
        with self.assertRaises(Rejected) as refused:
            V.apply_overlay(restored, previous, F.overlay(restored, cp_id="BR-CP-2"))
        self.assertEqual(refused.exception.reason, "checkpoint_mismatch")
        self.assertEqual(V.tree_hash(restored), before)
        self.assertEqual(restored["lib/bihar.ts"], F.restored_tree()["lib/bihar.ts"])
        # Same checkpoint label but a different parent tree is refused as well.
        with self.assertRaises(Rejected) as stale:
            V.apply_overlay(restored, F.checkpoint(restored), F.overlay(restored, parent="0" * 64))
        self.assertEqual(stale.exception.reason, "parent_hash_mismatch")

    def test_a_replay(self):
        _, first = self.run_original()
        self.test_b_changed()
        _, again = self.run_original()
        self.assertEqual(again["tree"], first["tree"])


class TestR05_09(unittest.TestCase):
    """R05.09 Each opaque receipt reference resolves to its own case and digest."""

    def run_original(self):
        cases, store, index = F.receipts()
        return V.resolve_receipts(cases, store, index)

    def test_a_original(self):
        result = self.run_original()
        self.assertEqual(sorted(result), ["C1", "C2", "C3"])
        self.assertTrue(all(r["ok"] for r in result.values()))

    def test_b_changed(self):
        cases, store, index = F.receipts()
        before = digest({k: v.hex() for k, v in store.items()})
        cases["C2"] = "rcpt-c93"
        result = V.resolve_receipts(cases, store, index)
        self.assertEqual(result["C2"], {"ok": False, "reason": "case_mismatch", "belongs_to": "C3"})
        self.assertTrue(result["C1"]["ok"] and result["C3"]["ok"])
        self.assertEqual(result["C3"]["sha256"], index["rcpt-c93"]["sha256"])
        self.assertEqual(digest({k: v.hex() for k, v in store.items()}), before)

    def test_a_replay(self):
        first = self.run_original()
        self.test_b_changed()
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR05_10(unittest.TestCase):
    """R05.10 Restored private files stay unreadable outside the authorised group."""

    ACCOUNTS = [F.RESTORE_ACCOUNT, F.AUDITOR, F.OUTSIDER, F.PUBLIC_ACCOUNT]

    def chain(self, grant=()):
        return private_chain(grant)

    def run_original(self):
        return V.audit_leaf(self.chain(), self.ACCOUNTS, ["restore-readers"])

    def test_a_original(self):
        result = self.run_original()
        self.assertEqual(result, {"ok": True, "readers": ["audit-1", "restore-svc"], "unauthorised": []})

    def test_b_changed(self):
        first_chain = self.chain()
        result = V.audit_leaf(self.chain(grant=[("group", "outsiders", "r-x")]), self.ACCOUNTS, ["restore-readers"])
        self.assertFalse(result["ok"])
        self.assertEqual(result["unauthorised"], ["contractor-test"])
        self.assertIn("audit-1", result["readers"])
        self.assertNotIn("web-public", result["readers"])
        # A leaf restored earlier under the ungranted root is still closed to the outsider.
        self.assertFalse(V.can_read(first_chain, F.OUTSIDER))

    def test_a_replay(self):
        first = self.run_original()
        self.test_b_changed()
        self.assertEqual(digest(self.run_original()), digest(first))


class TestGroupR05_2(unittest.TestCase):
    """R05-2 A wrong checkpoint digest blocks importing the private component tied to it."""

    def scenario(self, wrong_digest=False):
        staged = F.staged_private()
        restored = F.restored_tree()
        cp = F.checkpoint(restored)
        if wrong_digest:
            cp["digest"] = "0" * 64
        root_ok = V.check_restricted_root(ROOT, SERVED, F.restricted_root(), F.PUBLIC_ACCOUNT, F.RESTORE_ACCOUNT)
        cases, store, index = F.receipts()
        receipts = V.resolve_receipts(cases, store, index)
        result = V.private_import(staged, F.manifest_for(staged), cp, F.overlay(restored), restored)
        leaf = private_chain()
        acl = V.audit_leaf(leaf, TestR05_10.ACCOUNTS, ["restore-readers"])
        return {"root": root_ok["ok"], "receipts": all(r["ok"] for r in receipts.values()), "acl": acl["ok"],
                "import": result, "restored": V.tree_hash(restored)}

    def test_group_scenario(self):
        good = self.scenario()
        self.assertEqual(good["import"]["blocked"], [])
        self.assertIsNotNone(good["import"]["overlay"])
        bad = self.scenario(wrong_digest=True)
        self.assertEqual(bad["import"]["blocked"],
                         [{"name": "overlay/bihar.patch", "reason": "checkpoint_digest_mismatch"}])
        self.assertIsNone(bad["import"]["overlay"])
        self.assertEqual(bad["import"]["import"], ["checkpoint/bihar.json", "receipts/index.json"])
        self.assertEqual(bad["restored"], good["restored"])
        self.assertTrue(bad["root"] and bad["receipts"] and bad["acl"])
        self.assertEqual(digest(self.scenario()), digest(good))
