"""R06 group 2 (website record): controls judged on synthetic observations; RUN_BROWSER=1 drives the local build."""
import copy
import os
import socket
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from v3.r06 import website as W

ROOT = Path(__file__).resolve().parents[3]
PORT = 3106
# Synthetic observations shaped like the probe output (not a live record).
CARDS = ("bsbccl-nit04-2026", "nlsiu-academic-2025", "iitk-boundary-38")


def layout_obs(width, open_h=26.0, title=None):
    save_x = width - 64 if width < 700 else 1159
    actions = []
    for tender in CARDS:
        actions += [
            {"tender": tender, "action": "open", "x": 30, "y": 390, "w": min(414, width - 68), "h": open_h,
             "hit": True, "name": "View " + tender},
            {"tender": tender, "action": "save", "x": save_x, "y": 381, "w": 37, "h": 37, "hit": True,
             "name": "Save " + tender},
            {"tender": tender, "action": "source", "x": 30, "y": 384, "w": 120, "h": 31.5, "hit": True,
             "name": "Official notice · " + tender},
        ]
    return {"synthetic": True, "viewport": {"w": width, "h": 800}, "hindi_title": title, "actions": actions}


def hindi_phone():
    obs = layout_obs(320)
    obs["hindi_title"] = {"title": "भवन निर्माण कार्य हेतु निविदा सूचना (synthetic)", "lines": 3}
    obs["actions"][0]["h"] = 70.2
    return obs


def keyboard_obs(index, tender, restored=True):
    return {"synthetic": True, "start_index": index, "start_tender": tender, "mouse_used": False,
            "opened_tender": tender, "focus_after": {"tag": "BUTTON", "cls": "open-card", "url": "",
                                                     "tender": tender if restored else None}}


def timing_obs(response, delay=0, card=640):
    return {"synthetic": True, "network": "3G", "hydration_delay_ms": delay, "first_card_blank": False,
            "marks": {"first-card": card, "first-card-response": response}}


def timeout_obs(query, input_value, chips=(), retry=None):
    url = "/api/v1/tenders?" + query
    return {"synthetic": True, "requests": [url, retry or url],
            "shown": {"message": ["Search is unavailable"], "recovery": ["Try again"], "input": input_value,
                      "chips": list(chips)},
            "after": {"ids": ["bsbccl-nit04-2026"], "address": "?" + query}}


HI_QUERY = "q=%E0%A4%AD%E0%A4%B5%E0%A4%A8&district=Darbhanga"


class TestR06_06(unittest.TestCase):
    """R06.06 Tender actions stay visible and reachable at desktop and at 320 px with a three-line Hindi title."""

    def test_a_original(self):
        out = W.layout_decision(layout_obs(1280))
        self.assertEqual((out["decision"], out["problems"], out["cards"]), ("pass", [], 3))

    def test_b_changed(self):
        desktop = W.layout_decision(layout_obs(1280))
        out = W.layout_decision(hindi_phone())
        self.assertEqual((out["decision"], out["viewport"], out["title_lines"]), ("pass", 320, 3))
        pushed = hindi_phone()
        pushed["actions"][1]["x"] = 300  # a wrap that pushes Save past the 320 px edge must block
        self.assertEqual(W.layout_decision(pushed)["problems"], ["offscreen:bsbccl-nit04-2026:save"])
        covered = hindi_phone()
        covered["actions"][0]["hit"] = False  # another element sits on top of the wrapped Open action
        self.assertEqual(W.layout_decision(covered)["problems"], ["covered:bsbccl-nit04-2026:open"])
        tiny = hindi_phone()
        tiny["actions"][1]["h"] = 20  # Save shrinks below the 24 px target minimum
        self.assertEqual(W.layout_decision(tiny)["problems"], ["small-target:bsbccl-nit04-2026:save"])
        self.assertEqual(W.layout_decision(layout_obs(1280)), desktop)  # sibling viewport unchanged

    def test_a_replay(self):
        first = W.layout_decision(layout_obs(1280))
        W.layout_decision(hindi_phone())
        self.assertEqual(W.layout_decision(layout_obs(1280)), first)


class TestR06_07(unittest.TestCase):
    """R06.07 Starting on the third result, Enter opens it and closing restores focus to the same trigger."""

    def test_a_original(self):
        out = W.keyboard_decision(keyboard_obs(1, CARDS[0]))
        self.assertEqual((out["decision"], out["tender"]), ("pass", "bsbccl-nit04-2026"))

    def test_b_changed(self):
        out = W.keyboard_decision(keyboard_obs(3, CARDS[2]))
        self.assertEqual((out["decision"], out["start_index"], out["tender"]), ("pass", 3, "iitk-boundary-38"))
        lost = W.keyboard_decision(keyboard_obs(3, CARDS[2], restored=False))
        self.assertEqual((lost["decision"], lost["problems"]), ("blocked", ["focus-not-restored"]))
        wrong = keyboard_obs(3, CARDS[2])
        wrong["opened_tender"] = CARDS[1]  # Enter opened the neighbouring notice
        self.assertEqual(W.keyboard_decision(wrong)["problems"], ["opened-wrong-notice"])
        mouse = keyboard_obs(3, CARDS[2])
        mouse["mouse_used"] = True  # the journey is no longer keyboard-only
        self.assertEqual(W.keyboard_decision(mouse)["problems"], ["mouse-used"])
        self.assertEqual(W.keyboard_decision(keyboard_obs(1, CARDS[0]))["decision"], "pass")  # sibling

    def test_a_replay(self):
        first = W.keyboard_decision(keyboard_obs(1, CARDS[0]))
        W.keyboard_decision(keyboard_obs(3, CARDS[2], restored=False))
        self.assertEqual(W.keyboard_decision(keyboard_obs(1, CARDS[0])), first)


class TestR06_08(unittest.TestCase):
    """R06.08 With hydration delayed, the sample still ends at the first card response, not at its paint."""

    def test_a_original(self):
        out = W.timing_sample(timing_obs(2800))
        self.assertEqual((out["decision"], out["end_mark"], out["end"], out["hydration_gap"]),
                         ("sampled", "first-card-response", 2800, 2160))

    def test_b_changed(self):
        plain = W.timing_sample(timing_obs(2800))
        out = W.timing_sample(timing_obs(5243, delay=2500, card=688))
        self.assertEqual((out["end_mark"], out["end"], out["first_card"]), ("first-card-response", 5243, 688))
        self.assertGreaterEqual(out["hydration_gap"], 2500)
        self.assertEqual(W.timing_sample({"marks": {"first-card": 688}})["decision"], "incomplete")
        self.assertEqual(W.timing_sample(timing_obs(2800)), plain)  # sibling sample unchanged

    def test_a_replay(self):
        first = W.timing_sample(timing_obs(2800))
        W.timing_sample(timing_obs(5243, delay=2500, card=688))
        self.assertEqual(W.timing_sample(timing_obs(2800)), first)


class TestR06_09(unittest.TestCase):
    """R06.09 A timed-out Hindi query with a district filter shows recovery and retries the same query."""

    def test_a_original(self):
        out = W.timeout_decision(timeout_obs("q=building", "building"))
        self.assertEqual((out["decision"], out["query"]), ("pass", {"q": ["building"]}))

    def test_b_changed(self):
        out = W.timeout_decision(timeout_obs(HI_QUERY, "भवन", ["Remove Darbhanga district"]))
        self.assertEqual((out["decision"], out["query"]), ("pass", {"district": ["Darbhanga"], "q": ["भवन"]}))
        dropped = W.timeout_decision(timeout_obs(HI_QUERY, "भवन", retry="/api/v1/tenders?q=%E0%A4%AD%E0%A4%B5%E0%A4%A8"))
        self.assertEqual((dropped["decision"], dropped["problems"]), ("blocked", ["query-changed:district"]))
        bare = timeout_obs(HI_QUERY, "भवन")
        bare["shown"]["recovery"] = []  # timeout message without a Try again action
        self.assertEqual(W.timeout_decision(bare)["problems"], ["no-recovery-option"])
        moved = timeout_obs(HI_QUERY, "भवन")
        moved["after"]["address"] = "?q=x"  # the address bar lost the Hindi query and district
        self.assertEqual(W.timeout_decision(moved)["problems"], ["address-changed"])
        self.assertEqual(W.timeout_decision(timeout_obs("q=building", "building"))["decision"], "pass")

    def test_a_replay(self):
        first = W.timeout_decision(timeout_obs("q=building", "building"))
        W.timeout_decision(timeout_obs(HI_QUERY, "भवन"))
        self.assertEqual(W.timeout_decision(timeout_obs("q=building", "building")), first)


def synthetic_build(root, map_text='{"version":3,"sources":["app.ts"],"mappings":"AAAA"}'):
    files = {"static/chunks/app.js": "console.log('synthetic');\n", "static/chunks/app.js.map": map_text,
             "static/media/face.woff2": "synthetic font bytes", "server/app/index.html": "<p>synthetic</p>",
             "server/app/index.rsc": "0:synthetic\n"}
    for name, text in files.items():
        Path(root, name).parent.mkdir(parents=True, exist_ok=True)
        Path(root, name).write_text(text)
    return Path(root)


class TestR06_10(unittest.TestCase):
    """R06.10 A synthetic private receipt ID inside a source map blocks release approval."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def test_a_original(self):
        out = W.scan_public_assets(synthetic_build(self.tmp / "a"))
        self.assertEqual((out["decision"], out["files"], out["findings"]), ("clear", 5, []))
        self.assertEqual(out["inventory_digest"], SCAN_A_DIGEST)

    def test_b_changed(self):
        clean = W.scan_public_assets(synthetic_build(self.tmp / "a"))
        leaked = '{"version":3,"sourcesContent":["// receipt PRV-RCPT-00A1B2C3"],"mappings":"AAAA"}'
        out = W.scan_public_assets(synthetic_build(self.tmp / "b", leaked))
        self.assertEqual(out["decision"], "blocked")
        self.assertEqual(out["findings"], [{"path": "static/chunks/app.js.map", "marker": "synthetic-receipt-id",
                                            "offset": 43}])
        self.assertEqual(out["files"], 5)
        again = W.scan_public_assets(self.tmp / "a")  # sibling build untouched
        self.assertEqual(again, clean)

    def test_a_replay(self):
        first = W.scan_public_assets(synthetic_build(self.tmp / "a"))
        W.scan_public_assets(synthetic_build(self.tmp / "b", "PRV-RCPT-00A1B2C3"))
        again = W.scan_public_assets(self.tmp / "a")
        self.assertEqual(again, first)
        self.assertEqual(again["inventory_digest"], SCAN_A_DIGEST)


class TestGroupR06_2(unittest.TestCase):
    """R06-2 A blank 3G loader or an inaccessible control blocks website sign-off."""

    def test_group(self):
        with tempfile.TemporaryDirectory() as tmp:
            scan = W.scan_public_assets(synthetic_build(tmp))
        layouts = [layout_obs(1280), hindi_phone()]
        timings = [timing_obs(2800), timing_obs(5243, 2500, 688)]
        timeouts = [timeout_obs("q=building", "building"), timeout_obs(HI_QUERY, "भवन")]
        kb = keyboard_obs(3, CARDS[2])
        ready = W.signoff(layouts, kb, timings, timeouts, scan)
        self.assertEqual(ready, {"decision": "ready-for-review", "reasons": []})
        blank = copy.deepcopy(timings)
        blank[1]["marks"].pop("first-card")
        self.assertEqual(W.signoff(layouts, kb, blank, timeouts, scan),
                         {"decision": "blocked", "reasons": ["blank-loader"]})
        unnamed = copy.deepcopy(layouts)
        unnamed[1]["actions"][4]["name"] = ""
        self.assertEqual(W.signoff(unnamed, kb, timings, timeouts, scan)["reasons"],
                         ["inaccessible:no-name:nlsiu-academic-2025:save"])
        self.assertEqual(W.signoff(layouts, kb, timings, timeouts, scan), ready)


SCAN_A_DIGEST = "f2bffad8733a1086551a98faacc2905c47149adbc695ca285ff4b5499d6ce5a9"


def _listening(port):
    with socket.socket() as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


@unittest.skipUnless(os.environ.get("RUN_BROWSER") == "1", "browser checks are opt-in (RUN_BROWSER=1)")
class TestR06WebsiteLive(unittest.TestCase):
    """R06.06-R06.10 Drive the existing production build on port 3106 and apply the same controls."""

    @classmethod
    def setUpClass(cls):
        cls.server = None
        if not _listening(PORT):
            cls.server = subprocess.Popen(["npx", "next", "start", "-H", "127.0.0.1", "-p", str(PORT)], cwd=ROOT,
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                          start_new_session=True)
            for _ in range(120):
                if _listening(PORT):
                    break
                time.sleep(0.25)
        cls.base = f"http://127.0.0.1:{PORT}"

    @classmethod
    def tearDownClass(cls):
        if cls.server:
            os.killpg(cls.server.pid, 15)
            cls.server.wait(timeout=20)

    def test_live(self):
        probe = lambda name: W.run_probe(self.base, name)
        layouts = [probe("layout-desktop"), probe("layout-phone"), probe("layout-phone-hindi")]
        for obs in layouts:
            self.assertEqual(W.layout_decision(obs)["problems"], [], obs["viewport"])
        self.assertEqual(W.layout_decision(layouts[2])["title_lines"], 3)
        first, third = probe("keyboard-first"), probe("keyboard-third")
        self.assertEqual(W.keyboard_decision(first)["decision"], "pass")
        self.assertEqual(W.keyboard_decision(third)["decision"], "pass")
        plain, delayed = probe("timing"), probe("timing-delayed")
        a, b = W.timing_sample(plain), W.timing_sample(delayed)
        self.assertEqual((a["end_mark"], b["end_mark"]), ("first-card-response", "first-card-response"))
        self.assertGreater(b["hydration_gap"], a["hydration_gap"])
        en, hi = probe("timeout-en"), probe("timeout-hi")
        self.assertEqual(W.timeout_decision(en)["decision"], "pass")
        self.assertEqual(W.timeout_decision(hi)["query"], {"district": ["Darbhanga"], "q": ["भवन"]})
        self.assertEqual(W.timeout_decision(hi)["decision"], "pass")
        scan = W.scan_public_assets(ROOT / ".next")
        self.assertEqual(scan["decision"], "clear")
        self.assertEqual(W.signoff(layouts, third, [plain, delayed], [en, hi], scan)["decision"], "ready-for-review")


if __name__ == "__main__":
    unittest.main()
