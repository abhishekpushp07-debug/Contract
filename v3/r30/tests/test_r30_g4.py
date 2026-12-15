"""R30 group 4 (slow connections): A, B and A-prime runs on timing, assets, slow responses and 3G trials."""
import unittest

from v3.r30 import acceptance as P
from v3.r30 import fixtures as F
from v3.r30 import timing as T
from v3.r30.core import Rejected, digest


class TestR30_16(unittest.TestCase):
    """R30.16 Cold and warm runs report separate times to the first usable card."""

    def test_a_original(self):
        times = T.first_card_times(F.runs())
        self.assertEqual(times, {"cold": [{"run_id": "R1", "ms": 460.0}, {"run_id": "R2", "ms": 450.0}], "warm": []})

    def test_b_changed(self):
        times = T.first_card_times(F.runs(warm_second=True))
        self.assertEqual(times, {"cold": [{"run_id": "R1", "ms": 460.0}], "warm": [{"run_id": "R2", "ms": 310.0}]})
        reused = F.runs(warm_second=True)
        reused[1]["warm"] = False  # cached second run passed off as cold
        with self.assertRaises(Rejected) as refused:
            T.first_card_times(reused)
        self.assertEqual(refused.exception.reason, "cold_run_used_cache")
        self.assertEqual(F.runs(warm_second=True)[0], F.runs()[0])  # first run untouched

    def test_a_replay(self):
        first = T.first_card_times(F.runs())
        T.first_card_times(F.runs(warm_second=True))
        again = T.first_card_times(F.runs())
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again["cold"]), 2)


class TestR30_17(unittest.TestCase):
    """R30.17 Timing separates waiting and transfer from the delay before a card is usable."""

    def test_a_original(self):
        self.assertEqual(T.split_timing(F.timing_entry()),
                         {"wait": 162.5, "transfer": 17.5, "render": 46.0, "total": 226.0})

    def test_b_changed(self):
        before = T.split_timing(F.timing_entry())
        after = T.split_timing(F.timing_entry(render_delay=300.0))
        self.assertEqual((after["render"], after["total"]), (346.0, 526.0))
        self.assertEqual((after["wait"], after["transfer"]), (before["wait"], before["transfer"]))
        mixed = dict(F.timing_entry(render_delay=300.0), clocks=["page-timeOrigin"] * 3 + ["wall-clock"])
        with self.assertRaises(Rejected) as refused:
            T.split_timing(mixed)
        self.assertEqual(refused.exception.reason, "mixed_clocks")

    def test_a_replay(self):
        first = T.split_timing(F.timing_entry())
        self.assertEqual(T.split_timing(F.timing_entry(render_delay=300.0))["render"], 346.0)  # B between runs
        again = T.split_timing(F.timing_entry())
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(again["render"], 46.0)


class TestR30_18(unittest.TestCase):
    """R30.18 Dropping unused fonts and scripts cuts bytes while Hindi keeps its face."""

    def test_a_original(self):
        result = T.prune_assets(F.assets(), F.HINDI_PAGE, F.hindi_baseline())
        self.assertEqual((result["before"], result["after"], result["removed"]), (239700, 239700, []))
        self.assertEqual(result["hindi_faces"], ["Noto Sans Devanagari"])

    def test_b_changed(self):
        result = T.prune_assets(F.assets(latin_ext=True), F.HINDI_PAGE, F.hindi_baseline())
        self.assertEqual(result["removed"], ["/_next/static/media/inter-latin-ext.woff2"])
        self.assertEqual((result["before"], result["after"]), (324800, 239700))
        self.assertEqual(result["hindi_faces"], ["Noto Sans Devanagari"])
        no_hindi = [a for a in F.assets(latin_ext=True) if a.get("family") != "Noto Sans Devanagari"]
        with self.assertRaises(Rejected) as refused:
            T.prune_assets(no_hindi, F.HINDI_PAGE, F.hindi_baseline())
        self.assertEqual(refused.exception.reason, "hindi_rendering_changed")
        self.assertEqual(F.assets(latin_ext=True)[:4], F.assets())  # the other assets are unchanged

    def test_a_replay(self):
        first = T.prune_assets(F.assets(), F.HINDI_PAGE, F.hindi_baseline())
        pruned = T.prune_assets(F.assets(latin_ext=True), F.HINDI_PAGE, F.hindi_baseline())  # B between runs
        self.assertEqual(pruned["after"], 239700)
        again = T.prune_assets(F.assets(), F.HINDI_PAGE, F.hindi_baseline())
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(again["removed"], [])


class TestR30_19(unittest.TestCase):
    """R30.19 A slow response shows progress and offers recovery when the request times out."""

    def test_a_original(self):
        result = T.slow_response(F.stream_events(), 30000)
        self.assertEqual((result["verdict"], result["progress_at"], result["ok"]), ("completed", 0, True))

    def test_b_changed(self):
        result = T.slow_response(F.stream_events(paused=True), 30000)
        self.assertEqual((result["verdict"], result["timeout_at"], result["recovery_at"], result["ok"]),
                         ("timed_out_with_recovery", 30000, 30000, True))
        spinner = [e for e in F.stream_events(paused=True) if e["kind"] not in ("indicator_off", "recovery")]
        self.assertEqual(T.slow_response(spinner, 30000)["verdict"], "permanent_spinner")
        # Guard: progress shown only after 1.5 s fails even though the card arrives in time.
        late_indicator = [dict(e, t=1500) if e["kind"] == "indicator_on" else e for e in F.stream_events()]
        result = T.slow_response(late_indicator, 30000)
        self.assertEqual((result["verdict"], result["progress_at"], result["ok"]), ("completed", 1500, False))
        # Guard: a card after the deadline with no timeout or recovery is not a completed search.
        late_card = [{"t": 0, "kind": "indicator_on"}, {"t": 400, "kind": "chunk"},
                     {"t": 31000, "kind": "indicator_off"}, {"t": 31000, "kind": "card"}]
        self.assertEqual(T.slow_response(late_card, 30000)["verdict"], "permanent_spinner")
        self.assertEqual(T.slow_response(F.stream_events(), 30000)["verdict"], "completed")  # sibling trial

    def test_a_replay(self):
        first = T.slow_response(F.stream_events(), 30000)
        paused = T.slow_response(F.stream_events(paused=True), 30000)  # B between the two runs
        self.assertEqual(paused["verdict"], "timed_out_with_recovery")
        again = T.slow_response(F.stream_events(), 30000)
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(again["verdict"], "completed")


class TestR30_20(unittest.TestCase):
    """R30.20 Repeated trials on one 3G profile disclose every one-second target miss."""

    def test_a_original(self):
        result = T.three_g_trials(F.g3_trials())
        self.assertEqual((result["misses"], result["cache"], result["profile"]),
                         ([], "warm-assets", {"latency_ms": 150, "down_kbps": 1600, "up_kbps": 750}))

    def test_b_changed(self):
        before = T.three_g_trials(F.g3_trials())
        result = T.three_g_trials(F.g3_trials(delay_one=True))
        self.assertEqual(result["misses"], ["T4"])
        self.assertEqual(result["rows"][3], {"trial": "T4", "ms": 1001.0, "miss": True})
        self.assertEqual([r for i, r in enumerate(result["rows"]) if i != 3],
                         [r for i, r in enumerate(before["rows"]) if i != 3])
        changed = F.g3_trials(delay_one=True)
        changed[3]["profile"] = dict(changed[3]["profile"], latency_ms=40)
        with self.assertRaises(Rejected) as refused:
            T.three_g_trials(changed)
        self.assertEqual(refused.exception.reason, "profile_changed")

    def test_a_replay(self):
        first = T.three_g_trials(F.g3_trials())
        self.assertEqual(T.three_g_trials(F.g3_trials(delay_one=True))["misses"], ["T4"])  # B between runs
        again = T.three_g_trials(F.g3_trials())
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(again["misses"], [])


class TestGroupR30_4(unittest.TestCase):
    """R30-4 A permanent spinner fails even if a later API retry works."""

    def scenario(self):
        events = [{"t": 0, "kind": "indicator_on"}, {"t": 400, "kind": "chunk"}, {"t": 45000, "kind": "api_retry_ok"}]
        verdict = T.slow_response(events, 30000)
        # The later retry succeeds and finally draws a card at 45 s: the trial still fails as a permanent spinner.
        rescued = T.slow_response(events + [{"t": 45000, "kind": "indicator_off"}, {"t": 45000, "kind": "card"}], 30000)
        # An API retry that succeeds within the deadline is not a card: the page still only spins.
        early = T.slow_response([dict(e, t=20000) if e["kind"] == "api_retry_ok" else e for e in events], 30000)
        trial = {"trial": "S1", "submit_ms": 0.0, "usable_ms": None}
        try:
            P.latency([trial])
            counted = True
        except Rejected as refused:
            counted = refused.reason
        return {"verdict": verdict, "rescued": rescued, "early": early, "counted": counted}

    def test_group(self):
        first = self.scenario()
        self.assertEqual((first["verdict"]["verdict"], first["verdict"]["later_api_retry_ok"], first["verdict"]["ok"]),
                         ("permanent_spinner", True, False))
        self.assertEqual((first["rescued"]["verdict"], first["rescued"]["later_api_retry_ok"], first["rescued"]["ok"]),
                         ("permanent_spinner", True, False))
        self.assertEqual((first["early"]["verdict"], first["early"]["ok"]), ("permanent_spinner", False))
        self.assertEqual(first["counted"], "no_usable_mark")
        self.assertEqual(digest(self.scenario()), digest(first))


if __name__ == "__main__":
    unittest.main()
