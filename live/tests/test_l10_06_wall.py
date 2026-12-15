"""L10.06 Bihar detail wall: `eproc2_fetch --detail-wall SECONDS` sets the time after which no preview is
started (default 120 s, at most 900 s), so the parallel live job can give the Bihar previews most of the
job instead of two minutes. Synthetic routes only; no test touches a network (the tripwire proves it)."""
import contextlib
import io
import json
from unittest.mock import patch

import _l06_support as f
import test_l08_01_details as t8
from live import eproc2_fetch as ef


def round_through_main(state, *args):
    """One round through main(argv) with the fake opener and clock. Returns (code, summary, opener)."""
    clock = f.Clock()
    opener = f.Opener(clock, t8.many_routes(30), 1.0)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = ef.main(["--state-dir", str(state), *args], opener=opener, sleep=clock.sleep, mono=clock.mono, clock=clock.clock)
    return code, json.loads(out.getvalue()), opener


class Fixed(f.Offline):
    def test_a_longer_wall_reads_every_preview_and_a_shorter_one_stops_exactly(self):
        code, summary, opener = round_through_main(self.state, "--max-details", "80", "--detail-wall", "470")
        self.assertEqual((code, summary["status"], summary["details"]), (0, "written", 30))
        self.assertEqual(t8.asked(opener), [str(910029 - i) for i in range(30)])  # newest first, all 30

    def test_the_default_wall_is_unchanged(self):
        self.assertEqual((ef.DETAIL_WALL, ef.MAX_DETAIL_WALL), (120.0, 900.0))
        code, summary, opener = round_through_main(self.state, "--max-details", "80")
        self.assertEqual((code, summary["details"], len(t8.asked(opener))), (0, 13, 13))  # as L08.01: 8 + 9k < 120

    def test_the_value_reaches_the_round_exactly(self):
        seen = []

        def fake(state_dir, **kw):
            seen.append((state_dir, kw["detail_wall"], kw["max_details"]))
            return 0, {"status": "written"}
        with patch.object(ef, "fetch", fake), contextlib.redirect_stdout(io.StringIO()):
            ef.main(["--state-dir", "S", "--detail-wall", "455.5", "--max-details", "80"], opener=object())
            ef.main(["--state-dir", "S"], opener=object())
            ef.main(["--state-dir", "S", "--detail-wall", "900"], opener=object())
        self.assertEqual(seen, [("S", 455.5, 80), ("S", 120.0, 20), ("S", 900.0, 20)])


class Refused(f.Offline):
    def test_a_bad_wall_is_refused_before_anything_and_nothing_changes(self):
        round_through_main(self.state, "--detail-wall", "470")
        before = f.files(self.dir)
        for bad in ("0", "-1", "nan", "inf", "-inf", "900.5", "1e9", "x", ""):
            with self.subTest(bad=bad):
                calls = []
                with patch.object(ef, "fetch", lambda *a, **k: calls.append(1)), \
                        contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stop:
                    ef.main(["--state-dir", str(self.state), "--detail-wall", bad])
                self.assertEqual((stop.exception.code, calls), (2, []))
                self.assertEqual(f.files(self.dir), before)


class Replay(f.Offline):
    def test_the_same_round_again_asks_for_nothing_new_and_writes_nothing(self):
        code, first, _ = round_through_main(self.state, "--max-details", "80", "--detail-wall", "470")
        self.assertEqual((code, first["details"]), (0, 30))
        before = f.files(self.dir)
        code, again, opener = round_through_main(self.state, "--max-details", "80", "--detail-wall", "470")
        self.assertEqual((code, again["status"]), (0, "too-soon"))  # one round per interval: nothing is asked
        self.assertEqual((opener.calls, f.files(self.dir)), ([], before))
