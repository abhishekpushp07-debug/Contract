"""R05 group 1 (public restore): A, B and A-prime runs on synthetic inputs."""
import tempfile
import unittest
from pathlib import Path

from v3.r05 import fixtures as F
from v3.r05 import public as P
from v3.r05.common import digest


class TestR05_01(unittest.TestCase):
    """R05.01 Any existing path, dotfiles included, fails the clean-restore preflight."""

    def run_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "restore-root"
            root.mkdir()
            return P.preflight_empty(root)

    def test_a_original(self):
        result = self.run_original()
        self.assertEqual(result, {"ok": True, "reason": None, "entries": []})

    def test_b_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, sibling = Path(tmp) / "restore-root", Path(tmp) / "sibling-root"
            root.mkdir()
            sibling.mkdir()
            (root / ".env.local").write_bytes(b"SYNTHETIC_FLAG=1\n")
            result = P.preflight_empty(root)
            self.assertFalse(result["ok"])
            self.assertEqual(result["reason"], "restore_root_not_empty")
            self.assertEqual(result["entries"], [".env.local"])
            # The preflight only reports; the seeded file is left byte-identical.
            self.assertEqual((root / ".env.local").read_bytes(), b"SYNTHETIC_FLAG=1\n")
            self.assertEqual(P.preflight_empty(sibling)["ok"], True)

    def test_a_replay(self):
        first = self.run_original()
        self.test_b_changed()
        again = self.run_original()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(again["entries"], [])


class TestR05_02(unittest.TestCase):
    """R05.02 Only lockfile tuples may enter the restore, even from a local cache."""

    def run_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = F.write_modules(tmp)
            return P.plan_from_cache(F.lockfile(), F.cache()), P.compare_unpacked(F.lockfile(), P.unpacked_tuples(tree))

    def test_a_original(self):
        plan, unpacked = self.run_original()
        self.assertEqual(plan["admit"], ["@scope/gamma@0.3.0", "alpha@0.9.0", "alpha@1.0.0", "beta@2.1.0"])
        self.assertEqual(plan["refuse"], [])
        self.assertTrue(unpacked["ok"])
        self.assertEqual((unpacked["locked"], unpacked["unpacked"]), (5, 4))
        self.assertEqual(unpacked["skipped_optional"], ["node_modules/delta-other-os"])

    def test_b_changed(self):
        base_plan, base_unpacked = self.run_original()
        plan = P.plan_from_cache(F.lockfile(), F.cache() + [F.UNLISTED])
        self.assertEqual(plan["refuse"], [{"package": "left-pad@1.3.0", "reason": "unlisted_package"}])
        self.assertEqual(plan["admit"], base_plan["admit"])
        with tempfile.TemporaryDirectory() as tmp:
            tree = F.write_modules(tmp, extra=[("left-pad", "1.3.0")])
            found = P.unpacked_tuples(tree)
            report = P.compare_unpacked(F.lockfile(), found)
        self.assertFalse(report["ok"])
        self.assertEqual(report["unlisted"], ["node_modules/left-pad"])
        self.assertEqual((report["missing"], report["mismatched"]), ([], []))
        self.assertEqual(found["node_modules/beta/node_modules/alpha"], {"name": "alpha", "version": "0.9.0"})
        # A cached tarball with a locked name but another integrity is refused too.
        forged = dict(F.cache()[0], integrity="sha512-synthetic-forged")
        self.assertEqual(P.plan_from_cache(F.lockfile(), [forged])["refuse"][0]["reason"],
                         "integrity_or_version_not_locked")

    def test_a_replay(self):
        first = self.run_original()
        P.plan_from_cache(F.lockfile(), F.cache() + [F.UNLISTED])
        again = self.run_original()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again[0]["admit"]), 4)


class TestR05_03(unittest.TestCase):
    """R05.03 Public configuration comes from the documented example alone."""

    def run_original(self, inherited=F.OPERATOR_SHELL):
        reads = P.config_reads(F.SOURCES)
        return P.recreate_config(reads, F.EXAMPLE, F.BUILD_PROVIDED, inherited=inherited)

    def test_a_original(self):
        result = self.run_original()
        self.assertEqual(P.config_reads(F.SOURCES), ["CONTRACT_ARCHIVE", "CONTRACT_SNAPSHOT"])
        self.assertEqual(result["env"], {"CONTRACT_ARCHIVE": "sample"})
        self.assertEqual(result["unresolved"], [])
        # The operator's leaked CONTRACT_ARCHIVE=local is seen and ignored.
        self.assertEqual(result["ignored_inherited"], ["CONTRACT_ARCHIVE"])

    def test_b_changed(self):
        base = self.run_original()
        empty = self.run_original(inherited={})
        self.assertEqual(empty["env"], {"CONTRACT_ARCHIVE": "sample"})
        self.assertEqual(empty["digest"], base["digest"])
        self.assertEqual((empty["unresolved"], empty["ignored_inherited"]), ([], []))
        # A read that only the inherited shell could satisfy is now listed as unresolved.
        sources = dict(F.SOURCES, **{"lib/extra.ts": "process.env.ARCHIVE_MODE_HINT"})
        hint = P.recreate_config(P.config_reads(sources), F.EXAMPLE, F.BUILD_PROVIDED, inherited={})
        self.assertEqual(hint["unresolved"], ["ARCHIVE_MODE_HINT"])
        self.assertFalse(hint["ok"])
        self.assertEqual(P.example_values(F.EXAMPLE), {"CONTRACT_ARCHIVE": "sample"})

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(inherited={})
        again = self.run_original()
        self.assertEqual(digest(again), digest(first))


class TestR05_04(unittest.TestCase):
    """R05.04 The site starts from the public tree and runtime with no private mount."""

    def run_original(self):
        return P.launch_plan(F.container(with_private=True), F.REQUIRED_AT_START)

    def test_a_original(self):
        result = self.run_original()
        self.assertTrue(result["starts"])
        self.assertEqual(result["private_mounts"], ["private"])
        self.assertFalse(result["clean"])

    def test_b_changed(self):
        base_container = F.container(with_private=True)
        changed = F.container(with_private=False)
        result = P.launch_plan(changed, F.REQUIRED_AT_START)
        self.assertEqual(result, {"starts": True, "private_mounts": [], "private_reads": [], "missing": [],
                                  "clean": True})
        self.assertEqual(digest(changed["mounts"][:2]), digest(base_container["mounts"][:2]))
        # A start-up read of the private archive would be named and stop the launch.
        needs_private = P.launch_plan(changed, F.REQUIRED_AT_START + ["data/archive.local.json"])
        self.assertEqual(needs_private["private_reads"], ["data/archive.local.json"])
        self.assertFalse(needs_private["starts"])

    def test_a_replay(self):
        first = self.run_original()
        P.launch_plan(F.container(with_private=False), F.REQUIRED_AT_START)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR05_05(unittest.TestCase):
    """R05.05 A healthy service must also return the requested archive record."""

    def probe(self, swap=None, requested="syn-nit04"):
        records = F.archive_records()
        health, status, body = F.service(records, swap)(requested)
        return P.verify_detail(health, requested, status, body, records)

    def test_a_original(self):
        result = self.probe()
        self.assertTrue(result["ok"])
        self.assertEqual(result["projection"], digest(P.projection(F.archive_records()[0])))

    def test_b_changed(self):
        before = digest(F.archive_records())
        result = self.probe(swap={"syn-nit04": "syn-civil38"})
        self.assertEqual(result, {"ok": False, "reason": "wrong_record", "returned": "syn-civil38"})
        self.assertTrue(self.probe(swap={"syn-nit04": "syn-civil38"}, requested="syn-civil38")["ok"])
        self.assertEqual(digest(F.archive_records()), before)
        # The requested ID with a different reference, or a dropped lot, is not the source record either.
        records = F.archive_records()
        served = F.archive_records()
        served[0]["reference"] = "NIT-09/2025-26"
        health, status, body = F.service(served)("syn-nit04")
        self.assertEqual(P.verify_detail(health, "syn-nit04", status, body, records),
                         {"ok": False, "reason": "record_differs"})
        served = F.archive_records()
        served[0]["lots"] = served[0]["lots"][:1]
        health, status, body = F.service(served)("syn-nit04")
        self.assertEqual(P.verify_detail(health, "syn-nit04", status, body, records),
                         {"ok": False, "reason": "record_differs"})
        health, status, body = F.service(served)("syn-civil38")       # sibling record still verifies
        self.assertTrue(P.verify_detail(health, "syn-civil38", status, body, records)["ok"])

    def test_a_replay(self):
        first = self.probe()
        self.probe(swap={"syn-nit04": "syn-civil38"})
        self.assertEqual(digest(self.probe()), digest(first))


class TestGroupR05_1(unittest.TestCase):
    """R05-1 A missing package makes the clean-room run fail visibly before the service starts."""

    def restore(self, cache, root):
        calls = []
        records = F.archive_records()

        def service(requested):
            calls.append(requested)
            return F.service(records)(requested)
        result = P.clean_room_run(root, F.lockfile(), cache, F.EXAMPLE, P.config_reads(F.SOURCES),
                                  F.container(with_private=False), F.REQUIRED_AT_START, service,
                                  "syn-nit04", records, F.BUILD_PROVIDED)
        return result, calls

    def test_group_scenario(self):
        with tempfile.TemporaryDirectory() as tmp:
            good, calls = self.restore(F.cache(), Path(tmp) / "a")
            self.assertTrue(good["ok"])
            self.assertEqual([s for s, _ in good["steps"]], ["R05.01", "R05.02", "R05.03", "R05.04", "R05.05"])
            self.assertEqual(calls, ["syn-nit04"])
            without_beta = [c for c in F.cache() if c["name"] != "beta"]
            bad, bad_calls = self.restore(without_beta, Path(tmp) / "b")
            self.assertEqual((bad["ok"], bad["failed"], bad["error"]), (False, "R05.02", "missing_package: beta@2.1.0"))
            self.assertFalse(bad["service_started"])
            self.assertEqual(bad_calls, [])
            replay, _ = self.restore(F.cache(), Path(tmp) / "c")
            self.assertEqual(digest(replay), digest(good))
