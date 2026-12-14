"""R40 group 2 controls: operations board (expected windows, lags, search latency, misses and conflicts, outages)."""
from datetime import timedelta
import re
from statistics import median

from .core import Rejected, seconds, stamp, utc

DATE_ONLY = re.compile(r"\d{4}-\d{2}-\d{2}")
INSTANT = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")


def verified(check):
    """R40 A check counts as a success only when it completed a full listing."""
    return check["ok"] is True and check.get("complete") is True


# R40.06 ------------------------------------------------------------------------------------------------------------
def expected_windows(channels, start, end):
    """R40.06 Expected check intervals for each channel between two UTC instants."""
    rows, last = [], utc(end)
    for ch in sorted(channels, key=lambda c: c["id"]):
        t = utc(start)
        while t < last:
            nxt = min(t + timedelta(minutes=ch["interval_minutes"]), last)
            rows.append({"channel": ch["id"], "source": ch["source"], "start": stamp(t), "end": stamp(nxt)})
            t = nxt
    return rows


def window_board(channels, checks, start, end):
    """R40.06 Left-join successful checks on channel ID and window bounds; unmatched windows stay listed as missed."""
    rows, per = [], {}
    for w in expected_windows(channels, start, end):
        hits = [c for c in checks if c["channel"] == w["channel"] and verified(c)
                and utc(w["start"]) <= utc(c["at"]) < utc(w["end"])]
        rows.append(dict(w, observed=len(hits), status="observed" if hits else "missed"))
        tally = per.setdefault(w["channel"], {"expected": 0, "observed": 0, "missed": 0})
        tally["expected"] += 1
        tally["observed" if hits else "missed"] += 1
    return {"windows": rows, "missed": [r for r in rows if r["status"] == "missed"], "channels": per}


# R40.07 ------------------------------------------------------------------------------------------------------------
def discovery_lag(records):
    """R40.07 Publisher-to-discovery minutes only from exact publisher instants; date-only records stay unknown."""
    rows, known = [], []
    for r in sorted(records, key=lambda r: r["id"]):
        published = r["published"]
        if INSTANT.fullmatch(published):
            minutes = seconds(published, r["discovered"]) / 60
            if minutes < 0:
                raise Rejected("discovered_before_publication", id=r["id"])
            rows.append({"id": r["id"], "basis": "exact", "lag_minutes": minutes})
            known.append(minutes)
        elif DATE_ONLY.fullmatch(published):
            rows.append({"id": r["id"], "basis": "date_only", "lag_minutes": None})
        else:
            raise Rejected("unparsed_publication_time", id=r["id"])
    stats = {"count": len(known), "unknown": len(rows) - len(known),
             "median_minutes": median(known) if known else None, "max_minutes": max(known) if known else None}
    return {"rows": rows, "minute_stats": stats}


# R40.08 ------------------------------------------------------------------------------------------------------------
def search_latency(observations, visibility, issued):
    """R40.08 Discovery-to-search seconds per revision from first observation, whatever is known about the issue time."""
    first_seen, first_found = {}, {}
    for o in observations:
        first_seen[o["revision"]] = min(first_seen.get(o["revision"], o["at"]), o["at"], key=utc)
    for v in visibility:
        first_found[v["revision"]] = min(first_found.get(v["revision"], v["at"]), v["at"], key=utc)
    rows = []
    for rev in sorted(first_seen):
        seen, found = first_seen[rev], first_found.get(rev)
        if found is not None and utc(found) < utc(seen):
            raise Rejected("searchable_before_observed", revision=rev)
        issue = issued.get(rev)
        rows.append({"revision": rev, "first_observed": seen, "first_searchable": found,
                     "search_delay_seconds": seconds(seen, found) if found else None,
                     "issue_time": issue, "issue_to_observation_seconds": seconds(issue, seen) if issue else None})
    return rows


# R40.09 ------------------------------------------------------------------------------------------------------------
class MissRegister:
    """R40.09 Append-only amendment misses (recovery time added later) beside a separate open-conflict register."""

    def __init__(self):
        self.misses, self.conflicts = {}, {}

    def miss(self, amendment_id, missed_at):
        self.misses.setdefault(amendment_id, {"amendment": amendment_id, "missed_at": missed_at, "recovered_at": None})

    def recover(self, amendment_id, at):
        row = self.misses.get(amendment_id)
        if row is None:
            raise Rejected("unknown_miss", amendment=amendment_id)
        if row["recovered_at"] is None:
            row["recovered_at"] = at

    def conflict(self, conflict_id, amendment_id, opened_at):
        self.conflicts.setdefault(conflict_id, {"conflict": conflict_id, "amendment": amendment_id,
                                                "opened_at": opened_at, "resolved_at": None})

    def resolve(self, conflict_id, at):
        if self.conflicts[conflict_id]["resolved_at"] is None:
            self.conflicts[conflict_id]["resolved_at"] = at

    def report(self):
        misses = [self.misses[k] for k in sorted(self.misses)]
        open_ = sorted(k for k, c in self.conflicts.items() if c["resolved_at"] is None)
        return {"historical_misses": misses, "missed": len(misses),
                "recovered": sum(1 for m in misses if m["recovered_at"]),
                "unrecovered": sorted(m["amendment"] for m in misses if not m["recovered_at"]),
                "open_conflicts": open_, "outstanding_conflicts": len(open_)}


# R40.10 ------------------------------------------------------------------------------------------------------------
def outages(checks, as_of):
    """R40.10 Outage intervals per source feed: open at the first failed check, closed only by a complete success."""
    out = []
    feeds = sorted({(c["source"], c.get("channel")) for c in checks}, key=lambda f: (f[0], f[1] or ""))
    for source, channel in feeds:
        current = None
        for c in sorted((c for c in checks if c["source"] == source and c.get("channel") == channel),
                        key=lambda c: utc(c["at"])):
            if not verified(c) and current is None:
                current = {"source": source, "channel": channel, "start": c["at"], "end": None, "partial_checks": 0}
            if current is not None and c["ok"] and not verified(c):
                current["partial_checks"] += 1
            if verified(c) and current is not None:
                current.update(end=c["at"], provisional=False, duration_seconds=seconds(current["start"], c["at"]))
                out.append(current)
                current = None
        if current is not None:
            current.update(provisional=True, duration_seconds=seconds(current["start"], as_of))
            out.append(current)
    return out


# R40-2 -------------------------------------------------------------------------------------------------------------
def board(channels, checks, start, end, stale_after_minutes):
    """R40-2 One row per source; a source with missed windows, an open outage or an old last success is stale."""
    windows = window_board(channels, checks, start, end)
    spans = outages(checks, end)
    rows = []
    for source in sorted({c["source"] for c in channels}):
        mine = [c for c in checks if c["source"] == source and verified(c)]
        last = max((c["at"] for c in mine), key=utc, default=None)
        missed = [w for w in windows["missed"] if w["source"] == source]
        open_ = [s for s in spans if s["source"] == source and s["provisional"]]
        age = seconds(last, end) // 60 if last else None
        stale = bool(missed or open_ or age is None or age > stale_after_minutes)
        rows.append({"source": source, "last_success": last, "age_minutes": age, "missed_windows": len(missed),
                     "open_outage": open_[0]["start"] if open_ else None, "state": "stale" if stale else "healthy"})
    rows.sort(key=lambda r: (r["state"] != "stale", r["source"]))
    stale = [r["source"] for r in rows if r["state"] == "stale"]
    return {"rows": rows, "stale": stale, "healthy": sorted(r["source"] for r in rows if r["state"] == "healthy"),
            "all_healthy": not stale}
