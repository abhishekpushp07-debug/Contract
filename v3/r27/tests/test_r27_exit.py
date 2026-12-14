"""R27 exit: one query over the checked-in archive sample, API pages against the website across two pages."""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import time
import unittest

from v3.r27 import consumers as W
from v3.r27 import contract as C
from v3.r27 import fixtures as F
from v3.r27.model import sha

ROOT = Path(__file__).resolve().parents[3]
PORT = 3127
FIRST = ["nlsiu-walkway-2023", "nlsiu-academic-2025", "bsbccl-nit04-2026", "iitk-boundary-38",
         "iitk-dec-47", "iitk-dec-48", "iitk-dec-49", "bsbccl-nit43-2026", "bsbccl-nit82-2025",
         "bsbccl-rfp14-2026", "diu-heritage-5098", "dumka-classrooms-10"]


def sample_checked():
    return {t["id"]: t["checked"] for t in json.loads(F.SAMPLE.read_bytes())}


class TestExitR27(unittest.TestCase):
    """R27-exit Same IDs, fields, order and source timestamps through the API and the website over two pages."""

    def run_original(self, query="edition=archive"):
        api = F.sample_api()
        desktop = W.Site(api).view(query, "desktop", pages=2)
        phone = W.Site(api).view(query, "phone", pages=2)
        return api, desktop, phone

    def test_exit(self):
        api, desktop, phone = self.run_original()
        pages = desktop["pages"]
        self.assertEqual([len(p["items"]) for p in pages], [12, 6])
        self.assertEqual(pages[0]["total"], 18)
        self.assertEqual([i["id"] for i in pages[0]["items"]], FIRST)
        for page in pages:
            C.conform(page, C.PAGE)
            self.assertEqual(page["edition"]["name"], "archive")
        ids = [i["id"] for p in pages for i in p["items"]]
        self.assertEqual(len(set(ids)), 18)
        for view in (desktop, phone):
            cards = W.read(view["html"])["cards"]
            self.assertEqual(W.compare(pages, cards), [])
            self.assertEqual([c["id"] for c in cards], ids)
            checked = sample_checked()
            self.assertEqual([c["checked"] for c in cards], [checked[i] for i in ids])
        self.assertEqual(phone["pages"], pages)
        text = self.run_original("edition=archive&q=building&page_size=8")[1]
        self.assertEqual([len(p["items"]) for p in text["pages"]], [8, 4])
        self.assertEqual(W.compare(text["pages"], W.read(text["html"])["cards"]), [])
        _, again, _ = self.run_original()
        self.assertEqual((again["html"], sha(json.dumps(again["pages"]).encode())),
                         (desktop["html"], sha(json.dumps(pages).encode())))


def _listening(port):
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


@unittest.skipUnless(os.environ.get("RUN_BROWSER") == "1", "Browser observation is opt-in (RUN_BROWSER=1)")
class TestBrowserR27(unittest.TestCase):
    """R27.21, R27.25 and R27-exit observed on the existing archive build with Playwright (own port)."""

    @classmethod
    def setUpClass(cls):
        cls.server = None
        if not (ROOT / ".next" / "BUILD_ID").exists() or not shutil.which("npx"):
            raise unittest.SkipTest("No production build or npx")
        if not _listening(PORT):
            cls.server = subprocess.Popen(["npx", "next", "start", "-H", "127.0.0.1", "-p", str(PORT)], cwd=ROOT,
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                          start_new_session=True)
            for _ in range(120):
                if _listening(PORT):
                    break
                time.sleep(0.5)
        out = subprocess.run(["node", "v3/r27/browser/compare.mjs", f"http://127.0.0.1:{PORT}"], cwd=ROOT,
                             capture_output=True, text=True, timeout=300, check=True)
        cls.observed = json.loads(out.stdout)

    @classmethod
    def tearDownClass(cls):
        if cls.server is not None:
            os.killpg(cls.server.pid, 15)
            cls.server.wait(timeout=30)

    def test_layouts(self):
        seen = self.observed["r27_21"]
        self.assertTrue(seen["equal"])
        self.assertEqual(len(seen["api_page1"]), 12)

    def test_cards(self):
        seen = self.observed["r27_25"]
        self.assertEqual([len(p) for p in seen["api_pages"]], [12, 6])
        self.assertTrue(seen["cards_match_api"])
        self.assertEqual(seen["swapped_pair"], ["iitk-dec-49", "iitk-dec-48"])
        self.assertEqual(seen["tied_deadline"], ["2026-12-19T17:00", "2026-12-19T17:00"])
        self.assertTrue(seen["swapped_cards_follow_api"] and seen["page_one_unchanged"])

    def test_exit(self):
        seen = self.observed["exit"]
        self.assertEqual([len(p) for p in seen["api_pages"]], [12, 2])
        self.assertTrue(seen["fields_equal"] and seen["phone_fields_equal"])


if __name__ == "__main__":
    unittest.main()
