"""B29 group 3 controls: buyer-first draw, ledger exclusions, press leads, vendor leads, missing-department reports."""
import hashlib
from urllib.parse import urlsplit

from rights import evaluate  # reuse the dated, per-action permission engine for vendor review rights
from v3.b29.common import Rejected, digest, norm, ref_key

NON_TENDER_BASES = ("direct-purchase", "emergency-nomination", "rate-contract-call-off")
VENDOR_AT_DEFAULT = "2026-11-20T12:00:00Z"


# B29.11 -----------------------------------------------------------------------------------------------
def _stratum(row):
    return "%s/%s" % (row["size"], row["rurality"])


def freeze_draw(frame, exports, quotas, seed, closed_at):
    """B29.11 Draw a stratified buyer-first sample outside every monitored export and freeze its weights."""
    monitored = sorted({b for rows in exports.values() for b in rows})
    eligible = [r for r in frame if r["buyer"] not in monitored]
    selected = {}
    for stratum, quota in sorted(quotas.items()):
        pool = sorted((r for r in eligible if _stratum(r) == stratum),
                      key=lambda r: hashlib.sha256(("%s|%s" % (seed, r["buyer"])).encode()).hexdigest())
        if len(pool) < quota:
            raise Rejected("stratum-short", stratum=stratum, quota=quota, available=len(pool))
        selected[stratum] = sorted(r["buyer"] for r in pool[:quota])
    return {"seed": seed, "closed_at": closed_at, "quotas": dict(sorted(quotas.items())), "quota_digest": digest(quotas),
            "frame_digest": digest(frame), "excluded_monitored": monitored, "selected": selected,
            "denominator": sum(len(v) for v in selected.values())}


def buyer_first_round(frame, exports, quotas, seed, closed_at, finds):
    """B29.11 Buyers found after the draw closes go to current gaps and the next frame; the frozen draw is untouched."""
    frozen = freeze_draw(frame, exports, quotas, seed, closed_at)
    known = {r["buyer"] for r in frame}
    gaps, queue = [], []
    for find in finds:
        if find["found_at"] <= closed_at:
            raise Rejected("frame-edited-before-close", buyer=find["buyer"])
        if find["buyer"] in known:
            continue
        gaps.append({"buyer": find["buyer"], "found_at": find["found_at"], "source": find["source"],
                     "status": "current-omission"})
        queue.append({"buyer": find["buyer"], "stratum": _stratum(find), "queued_for": "next-draw"})
    return {"frozen": frozen, "frozen_digest": digest(frozen), "denominator": frozen["denominator"],
            "current_gaps": gaps, "next_frame": queue}


# B29.12 -----------------------------------------------------------------------------------------------
def ledger_denominator(rows, windows):
    """B29.12 Ledger rows join earlier bid windows; only a documented procurement basis excludes an unmatched row."""
    closed = {ref_key(w["ref"]): w for w in windows}
    matched, misses, excluded = [], [], []
    for row in rows:
        win = closed.get(ref_key(row["ref"])) if row.get("ref") else None
        if win and win["closed"] <= row["date"]:
            matched.append({"id": row["id"], "ref": ref_key(row["ref"]), "window_closed": win["closed"]})
            continue
        basis = row.get("basis") or {}
        if basis.get("kind") in NON_TENDER_BASES and basis.get("document"):
            excluded.append({"id": row["id"], "basis": basis["kind"], "document": basis["document"]})
            continue
        reason = "window-after-ledger-date" if win else ("no-reference" if not row.get("ref") else "no-prior-window")
        misses.append({"id": row["id"], "reason": reason})
    return {"denominator": len(matched) + len(misses), "matched": matched, "candidate_misses": misses,
            "excluded": excluded}


# B29.13 -----------------------------------------------------------------------------------------------
def press_leads(clips, notices):
    """B29.13 One source per original press item; each is traced to a signed issuer notice by office and date."""
    by_item = {c["item"]: c for c in clips}
    origins = {}
    for clip in clips:
        root = clip.get("translation_of") or clip.get("syndicated_from") or clip["item"]
        entry = origins.setdefault(root, {"origin": root, "clippings": [], "office": None, "date": None})
        entry["clippings"].append(clip["id"])
        first = by_item.get(root, clip)
        entry.update(publisher=first["publisher"], edition=first["edition"], language=first["language"],
                     office=first["office"], date=first["quoted_date"])
    for entry in origins.values():
        hits = [n["id"] for n in notices if n["signed"] and norm(n["office"]) == norm(entry["office"])
                and n["date"] == entry["date"]]
        entry["traced_to"] = hits[0] if len(hits) == 1 else None
        entry["status"] = "traced" if len(hits) == 1 else ("ambiguous" if hits else "untraced")
        entry["clippings"].sort()
    return {"sources": len(origins), "leads": [origins[k] for k in sorted(origins)]}


# B29.14 -----------------------------------------------------------------------------------------------
def vendor_leads(leads, terms, at):
    """B29.14 A vendor lead counts only with a current review grant and an independent confirmation."""
    report = evaluate({"snapshots": terms, "resources": [dict(lead["resource"]) for lead in leads],
                       "requests": [{"id": lead["id"], "resource": lead["resource"]["id"], "action": "metadata",
                                     "at": at} for lead in leads]})
    decided = {d["id"]: d["status"] for d in report["decisions"]}
    rows = {}
    for lead in leads:
        allowed = decided[lead["id"]] == "allow"
        confirmed = bool(lead.get("confirmation")) and lead["confirmation"]["result"] == "confirmed"
        state = "observed" if allowed and confirmed else ("permitted-unconfirmed" if allowed else "unobserved")
        rows[lead["id"]] = {"buyer": lead["buyer"], "rights": decided[lead["id"]], "confirmed": confirmed,
                            "observation": state}
    return {"observed": sum(r["observation"] == "observed" for r in rows.values()), "leads": rows}


# B29.15 -----------------------------------------------------------------------------------------------
def _under(host, parent):
    return host == parent or host.endswith("." + parent)


def missing_department(reports, gazette, directory, parents):
    """B29.15 Submitted URLs are quarantined; office and route proof come only from dated official sources."""
    out = {}
    for rep in reports:
        key = (norm(rep["office"]), rep["jurisdiction"])
        gz = [g["notification"] for g in gazette if (norm(g["office"]), g["jurisdiction"]) == key]
        dr = [d["edition"] for d in directory if (norm(d["office"]), d["jurisdiction"]) == key]
        parent = parents.get(rep["jurisdiction"])
        site = rep["website"]
        host = urlsplit(site["url"]).hostname or ""
        quarantine = sorted(rep["submitted_urls"])
        if site["kind"] == "official" and parent and _under(host, parent["host"]):
            route = {"status": "verified-parent-site", "url": site["url"], "parent": parent["host"]}
        else:
            route = {"status": "rejected", "reason": "supplied-page-not-proof", "url": None}
            quarantine = sorted(set(quarantine) | {site["url"]})
        office = "confirmed" if (gz or dr) else "unconfirmed"
        out[rep["id"]] = {"office": office, "gazette": gz, "directory": dr, "route": route,
                          "quarantine": [{"url": u, "status": "quarantined-unfetched"} for u in quarantine],
                          "government_route": route["status"] == "verified-parent-site"}
    return dict(sorted(out.items()))


# B29-3 ------------------------------------------------------------------------------------------------
def group_check(fx):
    """B29-3 The discovery score is fixed at the draw close; later recoveries are reported apart from it."""
    rnd = buyer_first_round(fx["frame"], fx["exports"], fx["quotas"], fx["seed"], fx["closed_at"], fx["late_finds"])
    sampled = sorted(b for v in rnd["frozen"]["selected"].values() for b in v)
    timely = sorted({f["buyer"] for f in fx["finds"] if f["buyer"] in sampled and f["found_at"] <= fx["closed_at"]})
    late = sorted({f["buyer"] for f in fx["finds"] if f["buyer"] in sampled and f["found_at"] > fx["closed_at"]})
    ledger = ledger_denominator(fx["ledger"], fx["windows"])
    press = press_leads(fx["clippings"], fx["issuer_notices"])
    vendor = vendor_leads(fx["vendor_leads"], fx["vendor_terms"], VENDOR_AT_DEFAULT)
    reports = missing_department(fx["reports"], fx["gazette"], fx["directory"], fx["parents"])
    return {"frozen_score": {"found": len(timely), "denominator": rnd["denominator"],
                             "text": "%d of %d" % (len(timely), rnd["denominator"])},
            "missed_at_freeze": [b for b in sampled if b not in timely], "recovered_late": late,
            "current_gaps": [g["buyer"] for g in rnd["current_gaps"]],
            "ledger_misses": [m["id"] for m in ledger["candidate_misses"]], "press_sources": press["sources"],
            "vendor_observed": vendor["observed"],
            "unverified_routes": [k for k, v in reports.items() if not v["government_route"]]}

