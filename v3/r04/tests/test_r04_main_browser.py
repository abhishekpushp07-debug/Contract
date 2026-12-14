"""R04 group 4 on the real local archive (opt-in: RUN_BROWSER=1); starts and stops its own server on port 3104."""
import json
import os
import signal
import subprocess
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from v3.r04 import main_site as S

ROOT = Path(__file__).resolve().parents[3]
PORT = 3104
BASE = f"http://127.0.0.1:{PORT}"
PROBE = ROOT / "v3" / "r04" / "main_site_probe.mjs"
MARKER = "R04-MARKER-7f3a सुरक्षित"


def _request(path, method="GET", data=None):
    req = urllib.request.Request(BASE + path, method=method, data=data)
    try:
        with urllib.request.urlopen(req, timeout=20) as res:
            return res.status, res.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()


@unittest.skipUnless(os.environ.get("RUN_BROWSER") == "1", "browser checks are opt-in (RUN_BROWSER=1)")
class TestR04SiteBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = subprocess.Popen(["npx", "next", "start", "-H", "127.0.0.1", "-p", str(PORT)], cwd=ROOT,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        for _ in range(120):
            try:
                if _request("/")[0] == 200:
                    break
            except OSError:
                time.sleep(0.5)
        else:
            cls.tearDownClass()
            raise RuntimeError("local archive did not start")
        result = subprocess.run(["node", str(PROBE), BASE, "all"], cwd=ROOT, capture_output=True, text=True,
                                timeout=400)
        if result.returncode:
            cls.tearDownClass()
            raise RuntimeError("probe failed: " + result.stderr[-800:])
        cls.trace = json.loads(result.stdout)
        if os.environ.get("R04_PROBE_OUT"):
            Path(os.environ["R04_PROBE_OUT"]).write_text(json.dumps(cls.trace, ensure_ascii=False, indent=1))

    @classmethod
    def tearDownClass(cls):
        try:
            os.killpg(cls.server.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        cls.server.wait(timeout=20)

    def test_r04_16_hindi_history(self):
        runs = self.trace["history"]
        for name, run in runs.items():
            self.assertTrue(S.history_check(run["query"], run["before"], run["after"])["survived"], name)
        self.assertEqual((runs["B"]["matches"], runs["B"]["openedId"]), (1, "meghalaya-crif-61"))
        self.assertEqual((runs["B2"]["matches"], runs["B2"]["opened"]), (6, 2))
        self.assertEqual(runs["A2"]["after"], runs["A"]["after"])

    def test_r04_17_scope_reload(self):
        buyer = "Bihar State Building Construction Corporation Ltd."
        for name, run in self.trace["scope"].items():
            expected = {"scope": "national" if run["national"] else "", "buyer": buyer}
            self.assertTrue(S.scope_check(expected, run["url"], run["controls"])["independent"], name)
        self.assertEqual(self.trace["scope"]["A2"], self.trace["scope"]["A"])

    def test_r04_18_stalled_retry(self):
        run = self.trace["stall"]["B"]
        self.assertEqual((run["calls"], run["late"]), (2, "fulfilled"))
        trace = {"retry_offered": run["retryOffered"], "rendered": run["rendered"]}
        self.assertTrue(S.stale_check(trace, ["r04-retry-payload"], ["r04-late-original"])["pass"])
        self.assertEqual(self.trace["stall"]["A2"]["rendered"], self.trace["stall"]["A"]["rendered"])

    def test_r04_19_bihar_fallback(self):
        runs = self.trace["fallback"]
        self.assertEqual(runs["A"]["alert"], "")
        for name in ("B", "B2"):
            run = runs[name]
            self.assertTrue(run["alert"].startswith("This tender is unavailable"), name)
            preview = run["path"]
            check = S.fallback_check(BASE, run["opened"], preview, [run["after"]["url"]])
            self.assertTrue(check["safe"], name)
            self.assertTrue(run["after"]["ids"])
        self.assertTrue(all(i.startswith("bsbccl-") for i in runs["B"]["after"]["ids"]))
        self.assertEqual(urlsplit(runs["B"]["after"]["url"]).path, "/worksites/in-br")
        self.assertEqual(runs["A2"]["after"], runs["A"]["after"])

    def test_r04_20_report_failure(self):
        runs = self.trace["report"]
        self.assertEqual((runs["A"]["reportStatus"], runs["B"]["reportStatus"]), (404, 503))
        for run in runs.values():
            self.assertTrue(run["detailOpened"])
        self.assertEqual(runs["B"]["searchIds"], runs["A"]["searchIds"])

    def test_r04_04_public_scan(self):
        self.assertEqual(_request("/api/v1/reports", "POST", json.dumps({"body": MARKER}).encode())[0], 404)
        self.assertEqual(_request("/api/v1/tenders", "POST", json.dumps({"body": MARKER}).encode())[0], 405)
        routes = S.public_routes("Patna Civil Court", "bsbccl-nit43-2026") + ["/coverage", "/portals",
                                                                            "/api/v1/buyers?q=Patna"]
        result = S.scan_public(_request, routes, MARKER)
        self.assertEqual((result["private"], result["routes"]), (True, 8))


if __name__ == "__main__":
    unittest.main()
