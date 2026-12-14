"""R30 opt-in observation of the archive build on its own port (never edits app/ or lib/), judged by R30 controls."""
import json
import os
import re
import signal
import subprocess
import time
import urllib.request
from pathlib import Path

from v3.r30 import acceptance as P
from v3.r30 import design as D
from v3.r30 import timing as T

ROOT = Path(__file__).resolve().parents[2]
PORT = 3130
DEADLINE_MS = 31000  # the page's 30 s request timeout plus its 180 ms input debounce and one render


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


def observe(sections=("api", "design", "timing", "slow")):
    """R30 Start `next start` on 127.0.0.1:3130, run the probe, then stop only that server."""
    base = f"http://127.0.0.1:{PORT}"
    env = dict(os.environ, NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost")
    server = subprocess.Popen(["npx", "next", "start", "-H", "127.0.0.1", "-p", str(PORT)], cwd=ROOT, env=env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        if not _ready(base, time.monotonic() + 60):
            raise RuntimeError("archive server did not start")
        probe = subprocess.run(["node", str(Path(__file__).with_name("site_probe.cjs")), base, ",".join(sections)],
                               cwd=ROOT, env=env, capture_output=True, text=True, timeout=600)
        if probe.returncode:
            raise RuntimeError("probe failed: " + probe.stderr[-1500:])
        return json.loads(probe.stdout)
    finally:
        os.killpg(server.pid, signal.SIGTERM)
        server.wait(timeout=20)


def _hex(css_rgb):
    return "#" + "".join(f"{int(v):02x}" for v in re.findall(r"\d+", css_rgb)[:3])


def evaluate(seen):
    """R30 Run the offline controls on what the browser observed (contrast, layout, keyboard, timing, recovery)."""
    out = {}
    if "contrast" in seen:
        labels = [{"id": row["id"], "color": _hex(row["color"]), "font_px": row["fontPx"], "weight": row["weight"],
                   "element": tuple(row["element"]), "text_box": tuple(row["textBox"])}
                  for rows in seen["contrast"].values() for row in rows if row["textBox"]]
        glass = D.read_glass()
        out["contrast"] = {"plain": D.contrast_report(labels, glass),
                           "highlight": D.contrast_report(labels, glass, D.smallest(labels)),
                           "same_token": all(r["backgroundImage"].startswith("radial-gradient(75% 54% at 50% 0px")
                                             for rows in seen["contrast"].values() for r in rows)}
        layout = {}
        for width, variants in seen["layout"].items():
            for variant, data in variants.items():
                controls = [{"id": c["id"], "box": tuple(c["box"]),
                             "opens": data["opened"].get(c["id"], {"open": True})["open"] and not c["covered"]}
                            for c in data["controls"]]
                report = D.overlap_report(controls, int(width))
                t = data["trigger"]
                trigger = D.truncation_safe({"label": t["label"], "title": t["title"], "height": t["height"],
                                             "described_by_text": t["describedBy"], "white_space": t["whiteSpace"],
                                             "text_overflow": t["textOverflow"]})
                inside = sum(o.get("coveredInside", 0) + o.get("beyondRight", 0) for o in data["opened"].values())
                layout[f"{width}/{variant}"] = {"problems": report["problems"] + trigger["problems"],
                                                "dialog_problems": inside, "page_overflow": data["pageOverflow"]}
        out["layout"] = layout
        out["keyboard"] = D.keyboard_trace(seen["tabs"]["steps"])
        out["tab_cues"] = D.tab_cues(seen["tabs"]["cues"]["selected"], seen["tabs"]["cues"]["other"])
        motion = seen["motion"]
        moving = [a for step in motion["running"].values() for a in step]
        out["readability"] = D.readability({
            "reduced_motion": True, "text_scale": 2.0, "page_overflow_px": motion["overflow"],
            "elements": [{"id": a["target"], "clipped": False, "usable": True, "animating": True, "moves": a["moves"]}
                         for a in moving] + [{"id": c, "clipped": True, "usable": True, "animating": False}
                                             for c in motion["dialogClipped"] + motion["pageClipped"]]})
        out["fades_under_reduced_motion"] = sorted({a["target"] + ":" + ",".join(a["props"]) for a in moving})
        out["root_font_scaling"] = motion["rootFontDoubling"]
        wrap = seen["wrap"]
        fields = [{"field": k, "source": wrap["source"][k], **wrap["combined"][k],
                   "clips_y": wrap["combined"][k]["clamp"] != "none"} for k in ("title", "reference", "estimate")]
        out["wrap"] = D.wrap_check(fields)
        long_title = dict(wrap["long"], field="long_title", source=wrap["longTitle"], clips_y=True)
        out["wrap_long"] = D.wrap_check([long_title])
    if "nav" in seen:
        runs, n = [], 0
        for i, (cold, warm) in enumerate(zip(seen["nav"]["cold"], seen["nav"]["warm"])):
            runs.append({"run_id": f"N{i + 1}c", "context": f"C{i + 1}", "query": "museum", "warm": False,
                         "cached_assets": cold["cached"], "submit_ms": 0.0, "card_ms": cold["readyAt"]})
            runs.append({"run_id": f"N{i + 1}w", "context": f"C{i + 1}", "query": "museum", "warm": True,
                         "cached_assets": warm["cached"], "submit_ms": 0.0, "card_ms": warm["readyAt"]})
        out["first_card"] = T.first_card_times(runs)
        clock = ["page-performance"] * 4
        out["split"] = {name: [T.split_timing({"clocks": clock, "request_start": r["api"]["requestStart"],
                                               "response_start": r["api"]["responseStart"],
                                               "response_end": r["api"]["responseEnd"], "card_ready": r["card"]})
                               for r in seen["search"][name]] for name in ("plain", "delayed")}
        profile = dict(T.PROFILE_3G)
        trials = [{"trial": f"G{i + 1}", "profile": profile, "cache": seen["threeG"]["cache"],
                   "submit_ms": r["submit"], "action_ms": r["card"]} for i, r in enumerate(seen["threeG"]["trials"])]
        out["three_g"] = T.three_g_trials(trials)
        out["latency_3g"] = P.latency([{"trial": t["trial"], "submit_ms": t["submit_ms"], "usable_ms": t["action_ms"]}
                                       for t in trials])
        a = seen["assets"]
        out["assets"] = {"transferred": a["total"], "font_files": len(a["fontsLoaded"]),
                         "faces_declared": a["facesDeclared"], "faces_loaded": len(a["facesLoaded"]),
                         "script_bytes": a["scriptBytes"], "script_unexecuted": a["scriptBytes"] - a["scriptUsed"],
                         "devanagari_ready": a["devanagariReady"]}
    if "slow" in seen:
        def events(rows):
            return [{"t": r["t"], "kind": r["kind"]} for r in rows]
        out["slow"] = {name: T.slow_response(events(seen["slow"][name]), DEADLINE_MS)
                       for name in ("stream", "pause", "retry")}
        out["slow"]["panel"] = seen["slow"]["panel"]
    return out


if __name__ == "__main__":
    observed = observe()
    print(json.dumps({"seen": observed, "judged": evaluate(observed)}, ensure_ascii=False, indent=1))
