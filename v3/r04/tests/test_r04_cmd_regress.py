"""R04.14/R04-3 regressions on the real commands: occupied pair, links, races and changed bytes."""
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import safeio
from v3.r04 import cmd_compat, cmd_controls, cmd_probe

P10 = "3f56929bccbf13379ddafcea57524a442643fbf20d452d0dade8fad5196b1ed4"
P11 = "3181bf93ad7b2fb0ecaedcfb40aa7b996686b4e580fe4d69cddf344023d75e4a"
PAIR = "3ff2771a56cf4ecfc2ebe225ca760ee95b6742d60f486e3e0e0c49eeff3be0d6"


def scratch(test):
    temp = tempfile.TemporaryDirectory(prefix="r04reg-")
    test.addCleanup(temp.cleanup)
    return Path(temp.name)


def clean_pair_bytes(root):
    cmd_controls.run_pair(root / "reference")
    return {case: (root / "reference" / case / cmd_controls.PAIR_REPORT).read_bytes() for case in cmd_controls.PAIR_CASES}


class TestPairRegressions(unittest.TestCase):
    """C001.10 has two outputs, P001.10 and P001.11; neither may replace or half-publish."""

    def assert_rejected(self, root, before, stderr):
        self.assertEqual(cmd_controls.state(root), before)
        self.assertFalse((root / "P001.10").exists())
        self.assertEqual(cmd_probe.leaks(stderr, root), [])

    def test_occupied_second_destination_twice(self):
        root = scratch(self) / "out"
        target = root / "P001.11" / cmd_controls.PAIR_REPORT
        target.parent.mkdir(parents=True)
        target.write_bytes(cmd_probe.MARKER)
        before = cmd_controls.state(root)
        for _attempt in range(2):
            code, stdout, stderr = cmd_controls.run_pair(root)
            self.assertEqual((code, stdout), (1, ""))
            self.assert_rejected(root, before, stderr)

    def test_one_changed_byte_in_other_paired_report(self):
        base = scratch(self)
        reference = clean_pair_bytes(base)
        for label, payload in (("changed", reference["P001.11"][:-2] + b"!\n"), ("empty", b"")):
            root = base / label
            target = root / "P001.11" / cmd_controls.PAIR_REPORT
            target.parent.mkdir(parents=True)
            target.write_bytes(payload)
            before = cmd_controls.state(root)
            code, _stdout, stderr = cmd_controls.run_pair(root)
            self.assertEqual(code, 1, label)
            self.assert_rejected(root, before, stderr)
            self.assertEqual(target.read_bytes(), payload)

    def test_identical_other_report_follows_each_family_contract(self):
        base = scratch(self)
        reference = clean_pair_bytes(base)
        # coverage evaluate always tolerated an identical replay: the copy is kept, never rewritten.
        root = base / "identical"
        target = root / "P001.11" / cmd_controls.PAIR_REPORT
        target.parent.mkdir(parents=True)
        target.write_bytes(reference["P001.11"])
        inode = target.stat().st_ino
        code, _stdout, stderr = cmd_controls.run_pair(root)
        self.assertEqual((code, stderr), (0, ""))
        self.assertEqual((target.stat().st_ino, target.read_bytes()), (inode, reference["P001.11"]))
        self.assertEqual(cmd_controls.pair_digest(root), PAIR)
        # identity resolve never accepted an existing destination; an identical copy is still refused.
        cmd_probe.run("identity resolve", ["--case", "C031.05", "--out", str(base / "identity-ref")])
        twin = base / "identity" / "P031.06" / "canonical-identity.json"
        twin.parent.mkdir(parents=True)
        twin.write_bytes((base / "identity-ref" / "P031.06" / "canonical-identity.json").read_bytes())
        before = cmd_controls.state(base / "identity")
        code, _stdout, stderr = cmd_probe.run("identity resolve", ["--case", "C031.05", "--out", str(base / "identity")])
        self.assertEqual(code, 1)
        self.assertEqual(cmd_controls.state(base / "identity"), before)
        self.assertEqual(cmd_probe.leaks(stderr, base), [])

    def test_collision_between_planning_and_publication(self):
        root = scratch(self) / "out"
        competitor = b'{"synthetic": true, "writer": "competitor"}\n'

        def arrive(plan):
            (root / "P001.11" / cmd_controls.PAIR_REPORT).write_bytes(competitor)

        with mock.patch.object(safeio, "BEFORE_PUBLISH", arrive):
            code, stdout, stderr = cmd_controls.run_pair(root)
        self.assertEqual((code, stdout), (1, ""))
        self.assertEqual(cmd_probe.leaks(stderr, root), [])
        self.assertEqual(cmd_controls.state(root), {
            "P001.11/": "dir", "P001.11/coverage-decision.json": sha256(competitor).hexdigest()})
        self.assertEqual((root / "P001.11" / cmd_controls.PAIR_REPORT).read_bytes(), competitor)

    def test_two_concurrent_writers(self):
        base = scratch(self)
        # A no-replace family: exactly one writer publishes, the other is refused with nothing left behind.
        results, first, leaks = cmd_controls.concurrent_pair(base / "identity", "identity resolve", "C031.05")
        self.assertEqual((sorted(results.values()), leaks), ([0, 1], []))
        self.assertEqual(cmd_controls.inodes(base / "identity"), first)
        self.assertEqual(sorted(first), ["P031.05/canonical-identity.json", "P031.06/canonical-identity.json"])
        self.assertEqual(sorted(cmd_controls.state(base / "identity")),
                         ["P031.05/", "P031.05/canonical-identity.json", "P031.06/", "P031.06/canonical-identity.json"])
        # The replay-tolerant family: both finish, the second rewrites nothing and adds nothing.
        root = base / "coverage"
        results, first, leaks = cmd_controls.concurrent_pair(root)
        self.assertEqual((sorted(results.values()), leaks), ([0, 0], []))
        self.assertEqual(cmd_controls.inodes(root), first)
        self.assertEqual(cmd_controls.state(root), {
            "P001.10/": "dir", "P001.10/coverage-decision.json": P10,
            "P001.11/": "dir", "P001.11/coverage-decision.json": P11})

    def test_linked_report_leaf_and_parent(self):
        base = scratch(self)
        victim = base / "victim.json"
        victim.write_bytes(cmd_probe.MARKER)
        leaf = base / "leaf"
        (leaf / "P001.10").mkdir(parents=True)
        (leaf / "P001.10" / cmd_controls.PAIR_REPORT).symlink_to(victim)
        code, _stdout, stderr = cmd_controls.run_pair(leaf)
        self.assertEqual(code, 1)
        self.assertEqual(victim.read_bytes(), cmd_probe.MARKER)
        self.assertFalse((leaf / "P001.11").exists())
        real = base / "real"
        real.mkdir()
        (base / "link").symlink_to(real, target_is_directory=True)
        code, _stdout, stderr = cmd_controls.run_pair(base / "link" / "run")
        self.assertEqual(code, 1)
        self.assertEqual(list(real.iterdir()), [])
        self.assertIn("linked-path", stderr)
        self.assertEqual(cmd_probe.leaks(stderr, base), [])


class TestEveryCommandPair(unittest.TestCase):
    """All 92 public commands reject an occupied second destination without a half pair."""

    def test_all_commands_occupied_pair(self):
        legacy = cmd_compat.load_legacy()["commands"]
        failures = {}
        for phase, command, paired in cmd_probe.groups():
            second = f"P{phase[1:]}.{paired + 1:02}"
            names = sorted(k.split("/", 1)[1] for k in legacy[command]["outcomes"]["pair"]["reports"]
                           if k.startswith(second + "/"))
            with tempfile.TemporaryDirectory(prefix="r04all-") as temp:
                root = Path(temp) / "out"
                target = root / second / names[0]
                target.parent.mkdir(parents=True)
                target.write_bytes(cmd_probe.MARKER)
                before = cmd_controls.state(root)
                code, _stdout, stderr = cmd_probe.run(command, ["--case", f"{phase}.{paired:02}", "--out", str(root)])
                if (code in (0, None) or cmd_controls.state(root) != before
                        or cmd_probe.leaks(stderr, temp)):
                    failures[command] = code
        self.assertEqual(failures, {})


class TestSharedWriters(unittest.TestCase):
    """The shared receipt writers used by input mode refuse replacement and linked parents."""

    def writers(self):
        from adapter.cli import _write_new
        from identity.cli import _write
        from policy.cli import write_report
        return {"policy.write_report": write_report, "identity._write": _write, "adapter._write_new": _write_new}

    def test_no_replace_and_no_link(self):
        base = scratch(self)
        real = base / "real"
        real.mkdir()
        (base / "link").symlink_to(real, target_is_directory=True)
        for name, writer in self.writers().items():
            target = base / name / "report.json"
            target.parent.mkdir()
            target.write_bytes(cmd_probe.MARKER)
            with self.assertRaises(ValueError) as caught:
                writer(target, {"synthetic": True})
            self.assertEqual(str(caught.exception), "destination-occupied")
            self.assertEqual(target.read_bytes(), cmd_probe.MARKER)
            self.assertEqual(sorted(p.name for p in target.parent.iterdir()), ["report.json"])
            with self.assertRaises(ValueError):
                writer(base / "link" / name / "report.json", {"synthetic": True})
            self.assertEqual(list(real.iterdir()), [])
            fresh = base / "fresh" / name / "report.json"
            writer(fresh, {"synthetic": True})
            self.assertEqual(fresh.read_bytes(), b'{\n  "synthetic": true\n}\n')
            inode = fresh.stat().st_ino
            if name == "policy.write_report":
                writer(fresh, {"synthetic": True})  # identical replay: nothing is rewritten
            else:
                with self.assertRaises(FileExistsError):
                    writer(fresh, {"synthetic": True})
            self.assertEqual(fresh.stat().st_ino, inode)


if __name__ == "__main__":
    unittest.main()
