"""R30 group 4: cold/warm first-card times, timing split, asset pruning, slow responses and 3G trials."""
from v3.r30.core import Rejected

PROFILE_3G = {"latency_ms": 150, "down_kbps": 1600, "up_kbps": 750}  # the guide's pinned 3G profile
TARGET_MS = 1000
DEVANAGARI = (0x0900, 0x097F)


def first_card_times(runs):
    """R30.16 Separate cold and warm submit-to-first-usable-card times; a cold run may not reuse a cache."""
    seen, out = set(), {"cold": [], "warm": []}
    for run in runs:
        key = (run["context"], run["query"])
        if run["warm"]:
            if key not in seen:
                raise Rejected("warm_run_without_prior_load", run=run["run_id"])
        elif run["cached_assets"] or run["context"] in {c for c, _ in seen}:
            raise Rejected("cold_run_used_cache", run=run["run_id"])
        if run.get("card_ms") is None:
            raise Rejected("no_usable_card", run=run["run_id"])
        seen.add(key)
        out["warm" if run["warm"] else "cold"].append({"run_id": run["run_id"],
                                                       "ms": run["card_ms"] - run["submit_ms"]})
    return out


def split_timing(entry):
    """R30.17 Wait, transfer and render from one clock: requestStart, responseStart, responseEnd, card ready."""
    if len(set(entry["clocks"])) != 1:
        raise Rejected("mixed_clocks", clocks=sorted(set(entry["clocks"])))
    marks = [entry[k] for k in ("request_start", "response_start", "response_end", "card_ready")]
    if marks != sorted(marks):
        raise Rejected("non_monotonic_marks")
    rq, rs, re_, card = marks
    return {"wait": round(rs - rq, 1), "transfer": round(re_ - rs, 1), "render": round(card - re_, 1),
            "total": round(card - rq, 1)}


def prune_assets(assets, page_text, baseline):
    """R30.18 Drop fonts whose ranges miss the page text and scripts never executed; keep Hindi rendering."""
    chars = {ord(c) for c in page_text if not c.isspace()}
    kept, removed = [], []
    for asset in assets:
        if asset["kind"] == "font":
            used = any(lo <= c <= hi for c in chars for lo, hi in asset["ranges"])
        elif asset["kind"] == "script":
            used = asset["used_bytes"] > 0
        else:
            used = True
        (kept if used else removed).append(asset)
    rendering = {}
    for c in sorted(c for c in chars if DEVANAGARI[0] <= c <= DEVANAGARI[1]):
        faces = [a["family"] for a in kept if a["kind"] == "font" and any(lo <= c <= hi for lo, hi in a["ranges"])]
        rendering[chr(c)] = faces[0] if faces else None
    if rendering != baseline:
        raise Rejected("hindi_rendering_changed",
                       chars=sorted(k for k in set(rendering) | set(baseline) if rendering.get(k) != baseline.get(k)))
    return {"before": sum(a["bytes"] for a in assets), "after": sum(a["bytes"] for a in kept),
            "removed": [a["url"] for a in removed], "hindi_faces": sorted(set(rendering.values()))}


def slow_response(events, deadline_ms, progress_within_ms=1000):
    """R30.19/R30-4 A slow search shows progress and, past the deadline, stops with a recovery control."""
    events = sorted(events, key=lambda e: (e["t"], e["kind"]))
    kinds = [e["kind"] for e in events]
    shown = next((e["t"] for e in events if e["kind"] == "indicator_on"), None)
    card = next((e["t"] for e in events if e["kind"] == "card"), None)
    timeout = next((e["t"] for e in events if e["kind"] == "timeout"), None)
    recovery = next((e["t"] for e in events if e["kind"] == "recovery"), None)
    off = next((e["t"] for e in events if e["kind"] == "indicator_off"), None)
    progress = shown is not None and shown <= progress_within_ms
    if card is not None and card <= deadline_ms:
        verdict = "completed"
    elif timeout is not None and timeout <= deadline_ms and recovery is not None and off is not None:
        verdict = "timed_out_with_recovery"
    elif (off is None or off > deadline_ms) and (recovery is None or recovery > deadline_ms):
        verdict = "permanent_spinner"  # still spinning at the deadline; a later retry or late card never rescues it
    else:
        verdict = "no_recovery"
    ok = progress and verdict in ("completed", "timed_out_with_recovery")
    return {"progress_at": shown, "timeout_at": timeout, "recovery_at": recovery, "verdict": verdict,
            "later_api_retry_ok": "api_retry_ok" in kinds, "ok": ok}


def three_g_trials(trials, profile=PROFILE_3G, target_ms=TARGET_MS):
    """R30.20 Same 3G profile and cache state for every trial; disclose every submit-to-action time over target."""
    caches = {t["cache"] for t in trials}
    for trial in trials:
        if trial["profile"] != profile:
            raise Rejected("profile_changed", trial=trial["trial"])
    if len(caches) != 1:
        raise Rejected("cache_state_changed", caches=sorted(caches))
    rows = [{"trial": t["trial"], "ms": t["action_ms"] - t["submit_ms"],
             "miss": t["action_ms"] - t["submit_ms"] > target_ms} for t in trials]
    return {"profile": dict(profile), "cache": caches.pop(), "target_ms": target_ms, "rows": rows,
            "misses": [r["trial"] for r in rows if r["miss"]]}
