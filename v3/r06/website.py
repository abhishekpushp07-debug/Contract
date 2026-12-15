"""R06 group 2: website record controls that judge browser observations and scan the public build."""
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from v3.r06.common import digest, sha256

SYNTHETIC = True
MIN_TARGET = 24  # CSS px, the WCAG 2.2 minimum target size
REQUIRED_ACTIONS = ("open", "save", "source")
PROBE = Path(__file__).with_name("browser_probe.cjs")
# Generic markers; the real private receipt list stays in restricted storage and is passed in by the reviewer.
PRIVATE_MARKERS = {
    "synthetic-receipt-id": r"PRV-RCPT-[0-9A-F]{8}",
    "local-path": r"/(?:home|root|Users)/[A-Za-z0-9._-]+/",
    "private-key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "github-token": r"\bgh[pousr]_[A-Za-z0-9]{36}\b",
    "aws-key-id": r"\bAKIA[0-9A-Z]{16}\b",
}
PUBLIC_SERVER_SUFFIXES = (".html", ".rsc", ".body", ".meta", ".json", ".map")


def layout_decision(obs):
    """R06.06 Every card keeps open, save and source actions inside the viewport, large enough and on top."""
    problems, cards = [], {}
    for act in obs["actions"]:
        cards.setdefault(act["tender"], set()).add(act["action"])
        where = f'{act["tender"]}:{act["action"]}'
        if not act.get("present", True):
            problems.append("missing:" + where)
            continue
        vw = obs["viewport"]["w"]
        if act["x"] < 0 or act["x"] + act["w"] > vw + 0.5:
            problems.append("offscreen:" + where)
        if act["w"] < MIN_TARGET or act["h"] < MIN_TARGET:
            problems.append("small-target:" + where)
        if not act["hit"]:
            problems.append("covered:" + where)
        if not act.get("name", "").strip():
            problems.append("no-name:" + where)
    for tender, seen in sorted(cards.items()):
        problems += [f"missing:{tender}:{a}" for a in REQUIRED_ACTIONS if a not in seen]
    title = obs.get("hindi_title") or {}
    return {"decision": "blocked" if problems else "pass", "problems": problems,
            "viewport": obs["viewport"]["w"], "cards": len(cards), "title_lines": title.get("lines")}


def keyboard_decision(obs):
    """R06.07 A keyboard-only journey opens the chosen notice and returns focus to its own trigger."""
    problems = []
    if obs.get("mouse_used"):
        problems.append("mouse-used")
    if obs.get("opened_tender") != obs.get("start_tender"):
        problems.append("opened-wrong-notice")
    after = obs.get("focus_after") or {}
    if after.get("tender") != obs.get("start_tender") or "open-card" not in after.get("cls", ""):
        problems.append("focus-not-restored")
    if after.get("url"):
        problems.append("detail-still-open")
    return {"decision": "blocked" if problems else "pass", "problems": problems,
            "start_index": obs.get("start_index"), "tender": obs.get("start_tender")}


def timing_sample(obs):
    """R06.08 The timing sample ends at the first card response to input, never at first paint."""
    marks = obs.get("marks", {})
    if "first-card" not in marks:
        return {"decision": "blank-loader", "end_mark": None}
    if "first-card-response" not in marks:
        return {"decision": "incomplete", "end_mark": None, "first_card": marks["first-card"]}
    end, card = marks["first-card-response"], marks["first-card"]
    if end < card:
        return {"decision": "invalid-order", "end_mark": None}
    return {"decision": "sampled", "start": 0, "end": end, "end_mark": "first-card-response",
            "first_card": card, "hydration_gap": end - card, "network": obs.get("network"),
            "blank_first_card": bool(obs.get("first_card_blank"))}


def _params(url):
    return {k: sorted(v) for k, v in parse_qs(urlsplit(url).query, keep_blank_values=True).items()}


def timeout_decision(obs):
    """R06.09 A timed-out search offers recovery and the retry repeats the same decoded query."""
    problems = []
    shown = obs.get("shown", {})
    if "Search is unavailable" not in shown.get("message", []):
        problems.append("no-timeout-message")
    if "Try again" not in shown.get("recovery", []):
        problems.append("no-recovery-option")
    requests = obs.get("requests", [])
    if len(requests) < 2:
        return {"decision": "blocked", "problems": problems + ["no-retry-request"]}
    first, retry = _params(requests[0]), _params(requests[1])
    for key in sorted(set(first) | set(retry)):
        if first.get(key) != retry.get(key):
            problems.append("query-changed:" + key)
    if first.get("q", [""])[0] != shown.get("input"):
        problems.append("input-changed")
    after = obs.get("after", {})
    if _params("?" + after.get("address", "").lstrip("?")) != first:
        problems.append("address-changed")
    return {"decision": "blocked" if problems else "pass", "problems": problems, "query": first,
            "results_after_retry": len(after.get("ids", []))}


def public_inventory(build):
    build = Path(build)
    files = [p for p in (build / "static").rglob("*") if p.is_file()]
    files += [p for p in (build / "server" / "app").rglob("*")
              if p.is_file() and p.suffix in PUBLIC_SERVER_SUFFIXES]
    files += [p for p in build.rglob("*.map") if p.is_file() and p not in files and "cache" not in p.parts]
    return sorted(files)


def scan_public_assets(build, markers=None):
    """R06.10 Any private marker in a public asset (source maps and prerendered data included) blocks release."""
    compiled = {name: re.compile(pattern.encode()) for name, pattern in (markers or PRIVATE_MARKERS).items()}
    findings, listing = [], []
    for path in public_inventory(build):
        data = path.read_bytes()
        rel = path.relative_to(build).as_posix()
        listing.append([rel, sha256(data)])
        for name, pattern in compiled.items():
            for match in pattern.finditer(data):
                findings.append({"path": rel, "marker": name, "offset": match.start()})
    return {"decision": "blocked" if findings else "clear", "files": len(listing), "findings": findings,
            "inventory_digest": digest(listing)}


def signoff(layouts, keyboard, timings, timeouts, scan):
    """R06-2 Combine timing, layout, keyboard, timeout and asset-scan results; any problem holds sign-off."""
    reasons = []
    for obs in timings:
        sample = timing_sample(obs)
        if sample["decision"] != "sampled" or sample["blank_first_card"]:
            reasons.append("blank-loader" if sample["decision"] in ("blank-loader", "sampled") else
                           "timing-" + sample["decision"])
    for obs in layouts:
        reasons += ["inaccessible:" + p for p in layout_decision(obs)["problems"]]
    reasons += ["keyboard:" + p for p in keyboard_decision(keyboard)["problems"]]
    for obs in timeouts:
        reasons += ["timeout:" + p for p in timeout_decision(obs)["problems"]]
    if scan["decision"] != "clear":
        reasons.append("private-content")
    return {"decision": "blocked" if reasons else "ready-for-review", "reasons": sorted(set(reasons))}


def run_probe(base, scenario, timeout=150):
    """Drive the local build with Node Playwright (opt-in browser tests only)."""
    out = subprocess.run(["node", str(PROBE), base, scenario], capture_output=True, text=True, timeout=timeout,
                         cwd=PROBE.parents[2])
    if out.returncode:
        raise RuntimeError(f"probe {scenario} failed: {out.stderr.strip()[-400:]}")
    return json.loads(out.stdout)
