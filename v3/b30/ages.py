"""B30 group 2 (freshness policy): per-class age budgets, search lag, live badges, missed windows, last verified time."""
from datetime import timedelta

from .common import IST, ZONES, Rejected, instant, minutes, utc_text

CLASSES = ("notices", "files", "changes")
FAILED = ("timeout", "http-error", "login-shell", "parse-error")


def last_success(checks, source, kind=None):
    """B30.06 The latest successful check for a source (and resource class); failures never count."""
    ok = [c for c in checks if c["source"] == source and c["outcome"] == "ok" and (kind is None or c["class"] == kind)]
    return max(ok, key=lambda c: instant(c["at"])) if ok else None


def age_budgets(checks, budgets, now):
    """B30.06 Age per source and resource class against that class's own limit, from its last successful check."""
    clock = instant(now)
    for c in checks:
        if c["outcome"] != "ok" and c["outcome"] not in FAILED:
            raise Rejected("unknown-outcome", check=c["id"], outcome=c["outcome"])
    report = {}
    for source in sorted(budgets):
        report[source] = {}
        for kind in CLASSES:
            limit = budgets[source][kind]
            last = last_success(checks, source, kind)
            if last is None:
                report[source][kind] = {"last_success": None, "check": None, "age_minutes": None,
                                        "limit_minutes": limit, "expires_at": None, "state": "never-verified"}
                continue
            at = instant(last["at"])
            expires = at + timedelta(minutes=limit)
            report[source][kind] = {"last_success": utc_text(at), "check": last["id"],
                                    "age_minutes": minutes(clock, at), "limit_minutes": limit,
                                    "expires_at": utc_text(expires), "state": "fresh" if clock <= expires else "stale"}
    return report


def search_lag(edition, results, target_minutes):
    """B30.07 Private search lag only on an edition measured after R27 and R29; production clocks stay apart."""
    missing = [p for p in ("R27", "R29") if p not in edition["after"]]
    production = [r["id"] for r in results if r["clock"] == "production"]
    if missing:
        return {"edition": edition["id"], "measurable": False, "reason": "prerequisite-missing", "missing": missing,
                "rows": [], "production": {"ids": production, "status": "separate-not-measured"}}
    rows = []
    for r in results:
        if r["clock"] != "private" or r["edition"] != edition["id"]:
            continue
        found, visible = instant(r["discovered_at"]), instant(r["searchable_at"])
        row = {"id": r["id"], "discovery_to_search": minutes(visible, found)}
        published = r.get("issuer_published_at")
        if not published:
            row.update(collection=None, publish_to_search=None, target="pending", pending="issuer-time-missing")
        elif "T" not in published:
            row.update(collection=None, publish_to_search=None, target="pending", pending="date-only-publication")
        else:
            start = instant(published)
            total = minutes(visible, start)
            row.update(collection=minutes(found, start), publish_to_search=total, pending=None,
                       target="met" if total <= target_minutes else "over-target")
        rows.append(row)
    return {"edition": edition["id"], "measurable": True, "reason": None, "missing": [], "rows": rows,
            "production": {"ids": production, "status": "separate-not-measured"}}


def render_card(record, display_at):
    """B30.08 Derive the live badge at display time; dated facts and permitted links render regardless."""
    live = instant(display_at) <= instant(record["verified_until"])
    return {"id": record["id"], "live": live,
            "badge": "Live, verified %s" % record["verified_at"] if live else None,
            "facts": [{"label": f["label"], "value": f["value"], "as_of": f["as_of"]} for f in record["facts"]],
            "links": [{"label": link["label"], "url": link["url"]} for link in record["links"] if link["permitted"]]}


def window_log(schedule, runs, now):
    """B30.09 One row per scheduled window; a catch-up is appended to the missed row, never replaces its reason."""
    clock = instant(now)
    by_window = {w["window"]: w for w in schedule}
    rows = {w["window"]: {"window": w["window"], "start": w["start"], "status": "pending", "run": None,
                          "reason": None, "recoveries": []} for w in schedule}
    for r in sorted(runs, key=lambda r: instant(r["at"])):
        if "recovers" in r:
            row = rows.get(r["recovers"])
            if row is None or row["status"] not in ("missed", "missed-recovered"):
                raise Rejected("recovery-without-missed-run", run=r["run"], window=r["recovers"])
            row["recoveries"].append({"run": r["run"], "at": r["at"], "outcome": r["outcome"],
                                      "linked_missed_run": row["run"], "linked_reason": row["reason"]})
            if r["outcome"] == "ok":
                row["status"] = "missed-recovered"
            continue
        if r["window"] not in by_window:
            raise Rejected("window-unknown", run=r["run"], window=r["window"])
        row = rows[r["window"]]
        row.update(run=r["run"], status="on-time" if r["outcome"] == "ok" else "missed",
                   reason=None if r["outcome"] == "ok" else r["reason"])
    for w in schedule:
        row = rows[w["window"]]
        if row["status"] == "pending" and clock > instant(w["end"]):
            row.update(status="missed", reason="no-run-recorded")
    ordered = [rows[w["window"]] for w in schedule]
    return {"windows": ordered, "missed": [r["window"] for r in ordered if r["status"].startswith("missed")],
            "recovered": [r["window"] for r in ordered if r["status"] == "missed-recovered"]}


def last_verified(checks, source, zone):
    """B30.10 Last verified instant with the source zone and an IST view; failed retries never move it."""
    if zone not in ZONES:
        raise Rejected("zone-unknown", source=source, zone=zone)
    last = last_success(checks, source)
    after = [c["id"] for c in checks if c["source"] == source and c["outcome"] != "ok"
             and (last is None or instant(c["at"]) > instant(last["at"]))]
    if last is None:
        return {"source": source, "verified_at": None, "source_zone": zone, "source_local": None, "ist": None,
                "failed_since": after}
    at = instant(last["at"])
    return {"source": source, "verified_at": utc_text(at), "source_zone": zone,
            "source_local": at.astimezone(ZONES[zone]).strftime("%Y-%m-%d %H:%M ") + zone,
            "ist": at.astimezone(IST).strftime("%d %b %Y, %H:%M IST"), "failed_since": after}


def group_check(fx):
    """B30-2 Failed requests after a success leave every class clock, badge, window row and verified time unmoved."""
    checks = fx["checks"]
    ages = age_budgets(checks, fx["budgets"], fx["now"])
    src = fx["source"]
    notices = ages[src]["notices"]
    card = render_card(dict(fx["card"], verified_at=notices["last_success"], verified_until=notices["expires_at"]),
                       fx["now"])
    return {"ages": ages, "card": card, "windows": window_log(fx["schedule"], fx["runs"], fx["now"]),
            "verified": last_verified(checks, src, fx["zone"]),
            "lag": search_lag(fx["edition"], fx["results"], fx["target"])}
