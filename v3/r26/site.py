"""R26 opt-in observation of the existing archive build on its own local port (never edits app/ or lib/)."""
import json
import os
import signal
import subprocess
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PORT = 3126
REFERENCES = ["38/Civil/D3/2026-27", "NIT-04/2026-27", "PW/CE/CRF/23/2026/9",
              "NIT 04 / 2026-27", "nit04-2026-27", "38 / Civil / D3 / 2026-27"]


def _ready(base, deadline):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    while time.monotonic() < deadline:
        try:
            with opener.open(base + "/api/v1/tenders?q=probe", timeout=2) as reply:
                if reply.status == 200:
                    return True
        except OSError:
            time.sleep(0.5)
    return False


def observe(page_query="NIT 04 / 2026-27"):
    """R26 Start `next start` on 127.0.0.1:3126, run the probe, then stop only that server."""
    base = f"http://127.0.0.1:{PORT}"
    env = dict(os.environ, NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost")
    server = subprocess.Popen(["npx", "next", "start", "-H", "127.0.0.1", "-p", str(PORT)], cwd=ROOT, env=env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        if not _ready(base, time.monotonic() + 60):
            raise RuntimeError("archive server did not start")
        probe = subprocess.run(["node", str(Path(__file__).with_name("site_probe.mjs")), base,
                                json.dumps(REFERENCES), page_query],
                               cwd=ROOT, env=env, capture_output=True, text=True, timeout=120, check=True)
        seen = json.loads(probe.stdout)
        seen["api"] = {q: v["ids"] for q, v in seen["api"].items()}
        return seen
    finally:
        os.killpg(server.pid, signal.SIGTERM)
        server.wait(timeout=20)
