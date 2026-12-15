"""B04.01 guards: each check on the token, the store files, the switch and the kill switch refuses exactly, and
changes nothing; the store is fsynced; a tick over 5000 sources is two writes and takes well under 3 seconds."""
import errno
import json
import os
import time
import unittest
from unittest.mock import patch

import _b04_1_support as s

s.arm()

from live.runner import KILL, Runner, make_token  # noqa: E402  (imported after the tripwire)

T0, SOURCE = s.T0, s.SOURCE
TOKEN_MODE = "Unauthorised: the token must be a 0600 file of this user"
CORRUPT = "Corrupt store: refusing to start fresh"


def never(source, lease):
    raise AssertionError("a check ran")


class TokenAndFiles(s.Store):
    def test_tripwire_fires(self):
        s.prove_tripwire(self)

    def test_make_token_never_overwrites_a_file(self):
        before = self.token.read_bytes()
        with self.assertRaises(FileExistsError):
            make_token(self.token)
        self.assertEqual(self.token.read_bytes(), before)

    def test_a_link_to_a_good_token_is_refused(self):
        link = self.tmp / "link.token"
        link.symlink_to(self.token)
        with self.assertRaisesRegex(ValueError, "^Unauthorised: no readable token file$"):
            Runner(self.dir, link)

    def test_a_token_too_short_or_too_long_is_refused(self):
        for size in (31, 4097):
            with self.subTest(size=size):
                path = self.tmp / f"t{size}"
                path.write_text("a" * size)
                path.chmod(0o600)
                with self.assertRaisesRegex(ValueError, "^Unauthorised: the token must hold 32 to 4096 bytes$"):
                    Runner(self.dir, path)
        exact = self.tmp / "t32"
        exact.write_text("a" * 32 + "\n")
        exact.chmod(0o600)
        self.assertEqual(Runner(self.dir, exact).worker, "runner")

    def test_a_token_with_a_second_name_is_refused(self):
        os.link(self.token, self.tmp / "second.token")
        with self.assertRaisesRegex(ValueError, f"^{TOKEN_MODE}$"):
            Runner(self.dir, self.token)

    @unittest.skipUnless(os.getuid() == 0, "only root can give a file to another user")
    def test_a_token_or_directory_of_another_user_is_refused(self):
        os.chown(self.token, 65534, -1)
        with self.assertRaisesRegex(ValueError, f"^{TOKEN_MODE}$"):
            Runner(self.dir, self.token)
        os.chown(self.token, 0, -1)
        os.chown(self.dir, 65534, -1)
        with self.assertRaisesRegex(ValueError, "state directory must be this user's"):
            Runner(self.dir, self.token)

    def test_a_group_writable_state_directory_is_refused(self):
        self.dir.chmod(0o770)
        with self.assertRaisesRegex(ValueError, "^Unauthorised: the state directory must be this user's and not group "
                                                "or world writable$"):
            Runner(self.dir, self.token)

    def test_a_shared_lock_file_is_refused_and_nothing_changes(self):
        (self.dir / "runner.lock").chmod(0o666)
        self.assert_rejected("^Unauthorised: runner.lock must be a 0600 file of this user$",
                             lambda: self.runner.enable("gem", True))

    def test_a_linked_store_is_refused_and_nothing_changes(self):
        real = self.dir / "elsewhere.json"
        os.replace(self.dir / "runner.json", real)
        (self.dir / "runner.json").symlink_to(real)
        before = real.read_bytes()
        with self.assertRaises(OSError) as caught:
            self.runner.enable("gem", True)
        self.assertEqual((caught.exception.errno, real.read_bytes()), (errno.ELOOP, before))

    def test_a_store_of_another_format_or_shape_is_refused(self):
        good = self.state()
        bad = dict(format=dict(good, format=2), keys=dict(format=1), epoch=dict(good, epoch="x"),
                   routes=dict(good, schedules={r: v for r, v in good["schedules"].items() if r != "awards"}))
        for name, state in bad.items():
            with self.subTest(store=name):
                (self.dir / "runner.json").write_text(json.dumps(state))
                code, doc = self.assert_no_write(lambda: self.cli("status"))
                self.assertEqual((code, doc), (3, dict(status="refused", reason=CORRUPT)))

    def test_enrolling_another_token_is_refused_and_nothing_changes(self):
        other = self.tmp / "other.token"
        make_token(other)
        self.assert_rejected("^Unauthorised: the store is enrolled to another token$",
                             lambda: Runner(self.dir, other).enrol())

    def test_the_switch_takes_only_true_or_false(self):
        for value in ("yes", 1, None):
            with self.subTest(value=value):
                self.assert_rejected("^The enable switch takes true or false only$",
                                     lambda: self.runner.enable("gem", value))

    def test_each_write_fsyncs_the_temporary_file_then_the_directory(self):
        calls, fsync, replace = [], os.fsync, os.replace

        def spy_fsync(fd):
            calls.append(("fsync", os.readlink(f"/proc/self/fd/{fd}")))
            fsync(fd)

        def spy_replace(source, target):
            calls.append(("replace", str(source), str(target)))
            replace(source, target)
        with patch("os.fsync", spy_fsync), patch("os.replace", spy_replace):
            self.runner.enable("gem", True)
        temp, store = str(self.dir / "runner.json.tmp"), str(self.dir / "runner.json")
        self.assertEqual(calls, [("fsync", temp), ("replace", temp, store), ("fsync", str(self.dir))])


class KillSwitch(s.Store):
    def test_stop_ends_a_tick_before_it_reads_the_store(self):
        (self.dir / "runner.json").write_text("not a store")
        (self.dir / KILL).write_text("")
        self.assertEqual(self.assert_no_write(lambda: self.runner.tick(T0, dict(notices=never))),
                         dict(status="stopped", stopped="kill-switch", at=T0, ran=[]))

    def test_stop_during_a_tick_frees_the_checks_it_will_not_run(self):
        ran = []

        def notices(source, lease):
            (self.dir / KILL).write_text("")
            ran.append("notices")
            return dict(found=1)
        result = self.runner.tick(T0, dict(notices=notices, changes=never, files=never))
        windows = {r["route"]: r["window"] for r in self.runner.status(T0)}
        self.assertEqual((ran, result), (["notices"], dict(status="stopped", stopped="kill-switch", at=T0, ran=[
            dict(key=f"{SOURCE}/notices", window=windows["notices"], epoch=1, result="committed"),
            dict(key=f"{SOURCE}/changes", window=windows["changes"], epoch=2, result="released"),
            dict(key=f"{SOURCE}/files", window=windows["files"], epoch=3, result="released")])))
        self.assertEqual([(r["route"], r["state"], r["error"]) for r in self.runner.status(T0)][:3], [
            ("notices", "done", None), ("changes", "overdue", dict(at=T0, epoch=2, error="kill-switch")),
            ("files", "overdue", dict(at=T0, epoch=3, error="kill-switch"))])


class Linear(s.Store):
    def test_a_tick_over_5000_sources_is_two_writes_and_quick(self):
        with self.runner._txn() as state:  # switch 5000 sources on in one write
            state["sources"].update({f"src-{n:04d}": dict(enabled=True) for n in range(5000)})
            state.changed = True
        rev = self.state()["rev"]
        began = time.perf_counter()
        result = self.runner.tick(T0, dict(notices=lambda source, lease: dict(found=1)))
        took = time.perf_counter() - began
        self.assertEqual((len(result["ran"]), len(result["overdue"])), (5001, 4 * 5001))
        self.assertEqual({e["result"] for e in result["ran"]}, {"committed"})
        self.assertEqual(self.state()["rev"], rev + 2)  # the claims, then one batch of commits
        self.assertLess(took, 3.0)


if __name__ == "__main__":
    unittest.main()
