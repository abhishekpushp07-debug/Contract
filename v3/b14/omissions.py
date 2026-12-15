"""B14 group 5 controls: misleading link successes, milestone-based status, dashboard gaps, archives and exceptions."""
import re

from v3.b14.common import Rejected, after_days, at, fold, path

_ERROR_PATH = re.compile(r"/errors?(?:/|\.aspx|$)", re.I)
_ERROR_TITLE = ("error", "त्रुटि", "page not found", "not found")
_SUBMISSION = ("submission", "last date", "बोली जमा", "जमा करने")
_OPENING = ("opening", "खोलने")
VALID_EMPTY = ("no records found", "कोई रिकॉर्ड नहीं")


def audit_links(departments, observations):
    """B14.21 Log final URL and title per department link; an /Errors landing fails even with HTTP 200."""
    links, counts = {}, {}
    for code, dept in sorted(departments.items()):
        seen = observations.get(dept["href"])
        if seen is None:
            row = {"final_url": None, "title": None, "status": None, "verdict": "unobserved"}
        else:
            if seen["status"] != 200:
                verdict = "http-%d" % seen["status"]
            elif _ERROR_PATH.search(path(seen["final_url"])) or any(w in fold(seen["title"]) for w in _ERROR_TITLE):
                verdict = "error-destination"
            elif fold(dept["label"]) not in fold(seen["body"]):
                verdict = "missing-content"
            else:
                verdict = "ok"
            row = {"final_url": seen["final_url"], "title": seen["title"], "status": seen["status"],
                   "verdict": verdict}
        links[code] = row
        counts[row["verdict"]] = counts.get(row["verdict"], 0) + 1
    return {"links": links, "counts": dict(sorted(counts.items())),
            "failed": sorted(c for c, r in links.items() if r["verdict"] != "ok")}


def _kind(label):
    text = fold(label)
    if any(w in text for w in _OPENING):
        return "opening"
    if any(w in text for w in _SUBMISSION):
        return "submission"
    return "other"


def active_status(rows, signed, now):
    """B14.22 Open needs a signed or listed submission cutoff after now and no cancellation; opening dates never count."""
    out = {}
    for row in sorted(rows, key=lambda r: r["t"]):
        dates = {}
        for item in row["dates"]:
            dates.setdefault(_kind(item["label"]), item["value"])
        record = signed.get(row["t"], {})
        cutoff = record.get("cutoff") or dates.get("submission")
        if record.get("cancelled"):
            state = "cancelled"
        elif cutoff is None:
            state = "unknown"
        else:
            state = "open" if at(cutoff) > at(now) else "closed"
        out[row["t"]] = {"section": row["section"], "submission": cutoff, "opening": dates.get("opening"),
                         "cutoff_source": "signed" if record.get("cutoff") else ("listing" if cutoff else None),
                         "state": state}
    return out


def compare_dashboard(dashboard, captured, capture_stages):
    """B14.23 Freeze time, period and stage; only a documented like-for-like difference is accepted as a miss."""
    missing = [k for k in ("captured_at", "period", "stages") if not dashboard.get(k)]
    if missing:
        raise Rejected("undocumented-filters", missing=missing)
    lo, hi = dashboard["period"]["from"], dashboard["period"]["to"]
    distinct, exclusions = set(), []
    for row in sorted(captured, key=lambda r: (r["tender_id"], r["published"], r["stage"])):
        if not lo <= row["published"] <= hi:
            exclusions.append({"id": row["tender_id"], "reason": "outside-period"})
        elif row["stage"] not in capture_stages:
            exclusions.append({"id": row["tender_id"], "reason": "stage-not-compared"})
        elif row["tender_id"] in distinct:
            exclusions.append({"id": row["tender_id"], "reason": "duplicate"})
        else:
            distinct.add(row["tender_id"])
    extra = sorted(set(dashboard["stages"]) - set(capture_stages))
    if extra and not dashboard.get("by_stage"):
        return {"verdict": "not-comparable", "reason": "stage-scope-differs", "dashboard_stages": dashboard["stages"],
                "captured": len(distinct), "exclusions": exclusions, "accepted_misses": None}
    comparable = (sum(dashboard["by_stage"].get(s, 0) for s in capture_stages) if dashboard.get("by_stage")
                  else dashboard["count"])
    dash_excluded = [{"stage": s, "count": dashboard["by_stage"][s], "reason": "stage-not-captured"} for s in extra]
    difference = comparable - len(distinct)
    return {"verdict": "compared", "window": {"at": dashboard["captured_at"], "from": lo, "to": hi,
                                              "stages": sorted(capture_stages)},
            "dashboard_count": dashboard["count"], "comparable": comparable, "captured": len(distinct),
            "exclusions": exclusions, "dashboard_exclusions": dash_excluded,
            "accepted_misses": max(difference, 0), "surplus": max(-difference, 0)}


def archive_coverage(samples, home="Bhopal"):
    """B14.24 Need a non-home district and a municipal buyer; report missing periods apart from verified empty ones."""
    kinds = {s["kind"] for s in samples if not (s["kind"] == "district" and s["name"] == home)}
    lacking = sorted({"district", "municipal"} - kinds)
    if lacking:
        raise Rejected("sample-incomplete", missing=lacking)
    out = {}
    for sample in sorted(samples, key=lambda s: s["buyer"]):
        listed, empty, gone = [], [], []
        for period, page in sorted(sample["periods"].items()):
            if page["status"] != 200:
                gone.append({"period": period, "reason": "http-%d" % page["status"]})
            elif page["rows"] > 0 and page.get("pages") and 1 == page["pages"][0] <= page["pages"][1]:
                listed.append(period)
            elif page["rows"] == 0 and fold(page.get("message", "")) in VALID_EMPTY:
                empty.append(period)
            else:
                gone.append({"period": period, "reason": "unvalidated-page"})
        out[sample["buyer"]] = {"kind": sample["kind"], "listed": listed, "verified_empty": empty, "missing": gone}
    return out


def _stale(source):
    """B14.25 A source is stale with a gap after its last clean verification or no verification by its period end."""
    verified = source["verified_at"]
    open_gaps = [g for g in source["gaps"] if verified is None or g["at"] > verified]
    end = source.get("period_end")
    if not open_gaps and not (end and (verified is None or verified[:10] < end)):
        return None
    reason = open_gaps[-1]["reason"] if open_gaps else "not verified by %s" % end
    return "verified %s; %s" % (verified[:10] if verified else "never", reason)


def exceptions(departments, routes, portal_orgs, aliases, audit, attachments, owners, today, local=None, days=14,
               stale=None):
    """B14.25 Each unmatched department, portal-only buyer, route gap, stale source and loose file gets an owner."""
    rows = []
    for code in sorted(departments):
        if not routes.get(code):
            rows.append(("unmatched-department", code, departments[code]["label"]))
    for org in sorted(portal_orgs):
        if aliases.get(org) not in departments:
            rows.append(("portal-only-buyer", org, org))
    for code in audit["failed"]:
        rows.append(("route-gap", code, "%s: %s" % (departments[code]["label"], audit["links"][code]["verdict"])))
    for source in sorted(stale or (), key=lambda s: s["id"]):
        note = _stale(source)
        if note:
            rows.append(("stale-source", source["id"], note))
    for item in sorted(attachments, key=lambda a: a["id"]):
        if item["state"] != "resolved":
            rows.append(("unresolved-attachment", item["id"], item["state"]))
    for kind, block in sorted((local or {}).items()):
        for miss in block["missing"]:
            rows.append(("unmatched-local-unit", miss["code"], "%s: %s" % (kind, miss["reason"])))
    out = []
    for kind, ident, note in rows:
        if not owners.get(kind):
            raise Rejected("no-owner", kind=kind, id=ident)
        out.append({"kind": kind, "id": ident, "note": note, "owner": owners[kind], "state": "open",
                    "retest": after_days(today, days)})
    counts = {}
    for row in out:
        counts[row["kind"]] = counts.get(row["kind"], 0) + 1
    return {"exceptions": out, "counts": dict(sorted(counts.items()))}


def route_gaps(departments, observations, routes, portal_orgs, aliases, attachments, owners, today):
    """B14-5 Audit every link, then return the named open route gaps from the exception register."""
    audit = audit_links(departments, observations)
    register = exceptions(departments, routes, portal_orgs, aliases, audit, attachments, owners, today)
    return {"gaps": [e for e in register["exceptions"] if e["kind"] == "route-gap"], "counts": register["counts"],
            "audit_counts": audit["counts"]}
