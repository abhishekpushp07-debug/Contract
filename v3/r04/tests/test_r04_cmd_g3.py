"""R04 group 3 (command compatibility): R04.11-R04.15 and group check R04-3 on synthetic scratch."""
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest

from v3.r04 import cmd_compat, cmd_controls, cmd_probe

P10 = "3f56929bccbf13379ddafcea57524a442643fbf20d452d0dade8fad5196b1ed4"
P11 = "3181bf93ad7b2fb0ecaedcfb40aa7b996686b4e580fe4d69cddf344023d75e4a"
PAIR = "3ff2771a56cf4ecfc2ebe225ca760ee95b6742d60f486e3e0e0c49eeff3be0d6"
P01 = "5f59f273e3d25f6aeec935c48bf2589a66d01f9c5edef2656e53849a7f523d2b"


def scratch(test):
    temp = tempfile.TemporaryDirectory(prefix="r04cmd-")
    test.addCleanup(temp.cleanup)
    return Path(temp.name)


class TestR04_11(unittest.TestCase):
    """R04.11: legacy selectors, parsed arguments and target modules equal the base snapshot."""

    @classmethod
    def setUpClass(cls):
        cls.legacy = cmd_compat.load_legacy()
        cls.dispatcher = cmd_probe.tenderctl()

    def trace(self, phase, command, paired):
        argv = [*command.split(), "--case", f"{phase}.{paired:02}", "--out", "OUT"]
        return cmd_compat.dispatch_trace(argv, self.dispatcher)

    def test_a_original(self):
        groups = cmd_probe.groups()
        self.assertEqual(len(groups), 92)
        changed = [command for phase, command, paired in groups
                   if self.trace(phase, command, paired) != self.legacy["commands"][command]["dispatch"]
                   or cmd_compat.selectors(phase, command) != self.legacy["commands"][command]["selectors"]]
        self.assertEqual(changed, [])
        first = self.trace("C001", "coverage evaluate", 10)
        self.assertEqual(first["target"], "policy.cli")
        self.assertEqual(first["args"]["case"], "C001.10")
        self.assertEqual(cmd_compat.selectors("C001", "coverage evaluate")["C001.10"], [10, 11])

    def test_b_changed(self):
        # Original positional order with options reordered resolves exactly as the base did.
        legacy = self.legacy["commands"]["coverage evaluate"]["dispatch"]
        reordered = cmd_compat.dispatch_trace(["coverage", "evaluate", "--out", "OUT", "--case", "C001.10"],
                                              self.dispatcher)
        self.assertEqual(reordered, legacy)
        # Swapping the two positional words is not a legacy form: it fails before any action.
        swapped = cmd_compat.dispatch_trace(["evaluate", "coverage", "--case", "C001.10", "--out", "OUT"],
                                            self.dispatcher)
        self.assertEqual((swapped["target"], swapped["exit"]), (None, 2))
        # Sibling sharing the first word still resolves to its own module and arguments.
        sibling = self.trace("C010", "coverage publish", 1)
        self.assertEqual(sibling, self.legacy["commands"]["coverage publish"]["dispatch"])
        self.assertEqual(sibling["target"], "register.cli")

    def test_a_replay(self):
        first = json.dumps(self.trace("C001", "coverage evaluate", 10), sort_keys=True)
        again = json.dumps(self.trace("C001", "coverage evaluate", 10), sort_keys=True)
        self.assertEqual(sha256(first.encode()).hexdigest(), sha256(again.encode()).hexdigest())
        self.assertEqual(json.loads(again), self.legacy["commands"]["coverage evaluate"]["dispatch"])


class TestR04_12(unittest.TestCase):
    """R04.12: each of eight selectors reaches exactly one intended handler (public stand-ins)."""

    def test_a_original(self):
        result = cmd_controls.spy_dispatch(cmd_controls.EIGHT_STANDINS)
        self.assertEqual(len(result), 8)
        for selector, module in cmd_controls.EIGHT_STANDINS:
            self.assertEqual(result[selector], {"exit": 0, "calls": [module]}, selector)

    def test_b_changed(self):
        for shorter, intended, longer in cmd_controls.SHARED_PREFIX:
            result = cmd_controls.spy_dispatch([(shorter, intended)], extra_modules=[longer])
            self.assertEqual(result[shorter]["calls"], [intended], shorter)
            self.assertNotIn(longer, result[shorter]["calls"])
        # The longer sibling still reaches only its own handler.
        sibling = cmd_controls.spy_dispatch([("amendments discover-amendments", "amendments.cli")],
                                            extra_modules=["amendment.cli"])
        self.assertEqual(sibling["amendments discover-amendments"]["calls"], ["amendments.cli"])

    def test_a_replay(self):
        first = cmd_controls.spy_dispatch(cmd_controls.EIGHT_STANDINS)
        again = cmd_controls.spy_dispatch(cmd_controls.EIGHT_STANDINS)
        self.assertEqual(first, again)
        self.assertEqual(sum(len(v["calls"]) for v in again.values()), 8)


class TestR04_13(unittest.TestCase):
    """R04.13: two sets of legacy commands count the same byte buffer against the same limit."""

    FAMILIES = cmd_controls.EARLY_LEGACY + cmd_controls.LATER_LEGACY_STANDINS

    def trial(self, root, data, label):
        path = root / f"{label}.json"
        path.write_bytes(data)
        return {command: cmd_controls.limit_trial(command, path, root / f"out-{label}-{n}")
                for n, command in enumerate(self.FAMILIES)}

    def test_a_original(self):
        root = scratch(self)
        at = self.trial(root, cmd_controls.buffer(cmd_controls.LIMIT), "at")
        over = self.trial(root, cmd_controls.buffer(cmd_controls.LIMIT + 1), "over")
        for command in self.FAMILIES:
            self.assertEqual(at[command]["reader"], [(cmd_controls.LIMIT, cmd_controls.LIMIT)], command)
            self.assertEqual(over[command]["reader"], [(cmd_controls.LIMIT, "input-too-large")], command)
            for run in (at[command], over[command]):
                self.assertEqual((run["exit"], run["wrote"], run["leaks"]), (1, False, []), command)

    def test_b_changed(self):
        root = scratch(self)
        ascii_panel = cmd_controls.buffer(cmd_controls.LIMIT)
        hindi_panel = cmd_controls.buffer(cmd_controls.LIMIT + 2, last="क")
        self.assertEqual(hindi_panel, ascii_panel[:-3] + "क".encode() + ascii_panel[-2:])
        self.assertEqual(len(ascii_panel.decode()), len(hindi_panel.decode()))
        self.assertEqual(len(hindi_panel), cmd_controls.LIMIT + 2)
        hindi = self.trial(root, hindi_panel, "hindi")
        verdicts = {command: (run["exit"], tuple(run["reader"]), run["wrote"]) for command, run in hindi.items()}
        self.assertEqual(set(verdicts.values()), {(1, ((cmd_controls.LIMIT, "input-too-large"),), False)})
        # Unaffected sibling: the ASCII panel at the limit still passes the size gate everywhere.
        at = self.trial(root, ascii_panel, "sibling")
        self.assertEqual({tuple(run["reader"]) for run in at.values()}, {((cmd_controls.LIMIT, cmd_controls.LIMIT),)})

    def test_a_replay(self):
        root = scratch(self)
        first = self.trial(root, cmd_controls.buffer(cmd_controls.LIMIT + 1), "first")
        again = self.trial(root, cmd_controls.buffer(cmd_controls.LIMIT + 1), "again")
        self.assertEqual(json.dumps(first, sort_keys=True), json.dumps(again, sort_keys=True))
        self.assertFalse(any(path.name.startswith("out-") for path in root.iterdir()))


class TestR04_14(unittest.TestCase):
    """R04.14: a reused receipt destination keeps the earlier receipt; the pair is all-or-nothing."""

    def test_a_original(self):
        out = scratch(self) / "clean"
        code, stdout, stderr = cmd_controls.run_pair(out)
        self.assertEqual((code, stderr), (0, ""))
        self.assertEqual(stdout.count(" pass "), 2)
        self.assertEqual(cmd_controls.state(out), {
            "P001.10/": "dir", "P001.10/coverage-decision.json": P10,
            "P001.11/": "dir", "P001.11/coverage-decision.json": P11})
        self.assertEqual(cmd_controls.pair_digest(out), PAIR)

    def test_b_changed(self):
        root = scratch(self) / "trial"
        cmd_controls.run_pair(root, "P001.01")  # an unrelated earlier receipt in the same root
        marker = root / "P001.11" / "coverage-decision.json"
        marker.parent.mkdir(parents=True)
        marker.write_bytes(cmd_probe.MARKER)
        before = cmd_controls.state(root)
        for _attempt in range(2):
            code, stdout, stderr = cmd_controls.run_pair(root)
            self.assertEqual(code, 1)
            self.assertEqual(stdout, "")
            self.assertIn("destination-occupied", stderr)
            self.assertEqual(cmd_probe.leaks(stderr, root), [])
            self.assertEqual(cmd_controls.state(root), before)
        self.assertEqual(marker.read_bytes(), cmd_probe.MARKER)
        self.assertFalse((root / "P001.10").exists())
        self.assertEqual(before["P001.01/coverage-decision.json"], P01)

    def test_a_replay(self):
        base = scratch(self)
        first, again = base / "first", base / "again"
        cmd_controls.run_pair(first)
        code, _stdout, _stderr = cmd_controls.run_pair(again)
        self.assertEqual(code, 0)
        self.assertEqual(cmd_controls.pair_digest(again), cmd_controls.pair_digest(first))
        self.assertEqual(sorted(p.relative_to(again).as_posix() for p in again.rglob("*") if p.is_file()),
                         ["P001.10/coverage-decision.json", "P001.11/coverage-decision.json"])


class TestR04_15(unittest.TestCase):
    """R04.15: legacy inputs give the same exit codes and report fields as the base commands."""

    SAMPLE = (("C001", "coverage evaluate", 10), ("C013", "budget admit", 10), ("C021", "adapter replay", 19),
              ("C031", "identity resolve", 5), ("C071", "gazetteer apply-reference-release", 8),
              ("C089", "trail reconstruct", 5), ("C008", "rollout rank", 1), ("C050", "attachments audit", 11))

    @classmethod
    def setUpClass(cls):
        cls.legacy = cmd_compat.load_legacy()

    def test_a_original(self):
        diffs = {command: cmd_compat.compare(phase, command, paired, self.legacy, ["case_01", "pair"])
                 for phase, command, paired in self.SAMPLE}
        self.assertEqual({k: v for k, v in diffs.items() if v}, {})
        self.assertEqual(self.legacy["commands"]["coverage evaluate"]["outcomes"]["pair"]["exit"], 0)

    def test_b_changed(self):
        rejected = {}
        for phase, command, paired in cmd_probe.groups():
            rejected[command] = cmd_compat.compare(phase, command, paired, self.legacy,
                                                   ["invalid_panel", "unknown_selector"])
        self.assertEqual({k: v for k, v in rejected.items() if v}, {})
        self.assertEqual(len(rejected), 92)
        old = self.legacy["commands"]["coverage evaluate"]["outcomes"]["invalid_panel"]
        self.assertEqual((old["exit"], old["reports"]), (1, {}))
        # Unaffected sibling: a clean case of the same command still matches its base report.
        self.assertEqual(cmd_compat.compare("C001", "coverage evaluate", 10, self.legacy, ["case_01"]), [])
        # Not equivalent: with a different prior receipt at the second destination, the 17 commands recorded as
        # overwriting it at the base now exit 1 and keep it. This exit-code change still awaits acceptance.
        self.assertEqual(len(cmd_compat.OCCUPIED_BASE_OVERWRITE), 17)
        self.assertIn("coverage evaluate", cmd_compat.OCCUPIED_BASE_OVERWRITE)
        with tempfile.TemporaryDirectory(prefix="r04occ-") as temp:
            now = cmd_probe.probe_pair("C001", "coverage evaluate", 10, temp)["attempts"][0]
        self.assertEqual(cmd_compat.OCCUPIED_BASE, {"exit": 0, "marker_intact": False})
        self.assertEqual({"exit": now["exit"], "marker_intact": now["marker_intact"]}, {"exit": 1, "marker_intact": True})

    def test_a_replay(self):
        first = cmd_compat.outcome("C001", "coverage evaluate", ["--case", "C001.10", "--out", "{out}"])
        again = cmd_compat.outcome("C001", "coverage evaluate", ["--case", "C001.10", "--out", "{out}"])
        self.assertEqual(first, again)
        self.assertEqual(len(again["reports"]), 2)
        self.assertEqual(again, self.legacy["commands"]["coverage evaluate"]["outcomes"]["pair"])


class TestGroupR04_3(unittest.TestCase):
    """R04-3: every public command gives a safe error for an invalid selector or a linked path."""

    def test_group_scenario(self):
        failures = {}
        for phase, command, _paired in cmd_probe.groups():
            with tempfile.TemporaryDirectory(prefix="r04grp-") as temp:
                root = Path(temp)
                for name in ("in", "sel", "out"):
                    (root / name).mkdir()
                selector = cmd_probe.probe_selector(phase, command, root / "sel")
                inputs = cmd_probe.probe_input_links(phase, command, root / "in")
                real = root / "out" / "real"
                real.mkdir()
                (root / "out" / "link").symlink_to(real, target_is_directory=True)
                code, _o, err = cmd_probe.run(command, ["--case", f"P{phase[1:]}.01", "--out",
                                                        str(root / "out" / "link" / "run")])
                problems = []
                if selector["exit"] in (0, None) or selector["wrote"] or selector["leaks"]:
                    problems.append("selector")
                for label in ("parent", "leaf"):
                    run = inputs[label]
                    if run["exit"] in (0, None) or run["read_through_link"] or run["wrote"] or run["leaks"]:
                        problems.append(f"input-{label}")
                if code in (0, None) or any(real.iterdir()) or cmd_probe.leaks(err, root):
                    problems.append("output-parent")
                if problems:
                    failures[command] = problems
        self.assertEqual(failures, {})


if __name__ == "__main__":
    unittest.main()
