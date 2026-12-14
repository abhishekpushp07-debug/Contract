"""B09 group 5 controls: frozen sector samples, department mirrors, site coverage, services and correction channels."""
import re

from taxonomy.rules import path as category_path  # reuse the repository's works/goods/services category chain

from v3.b09.common import Rejected, add_days, comparison, digest


def sector_samples(registers, local):
    """B09.21 Freeze each register's date and filters, then match issuer and package only within that sector."""
    out = {}
    for reg in registers:
        if not reg.get("date") or "filters" not in reg:
            raise Rejected("register-not-frozen", register=reg["register"])
        official = {(r["issuer"], comparison(r["package"])) for r in reg["rows"]}
        mine = {(r["issuer"], comparison(r["package"])) for r in local if r["sector"] == reg["sector"]}
        fmt = lambda keys: sorted("%s|%s" % k for k in keys)  # noqa: E731
        out[reg["sector"]] = {"register": reg["register"], "date": reg["date"], "filters": reg["filters"],
                              "frozen": digest({"date": reg["date"], "filters": reg["filters"],
                                                "rows": sorted(map(list, official))}),
                              "matched": len(official & mine), "official_only": fmt(official - mine),
                              "local_only": fmt(mine - official), "reconciled": official == mine}
    return out


def department_mirror(originals, mirrors):
    """B09.22 A department repost joins its enterprise original by buyer, tender ID and lot as extra evidence only."""
    table = {}
    for o in originals:
        key = (o["buyer"], comparison(o["tender_id"]), o["lot"])
        table[key] = {"original": o["url"], "mirrors": []}
    review = []
    for m in mirrors:
        if not m.get("buyer"):
            raise Rejected("mirror-without-buyer", url=m["url"])
        key = (m["buyer"], comparison(m["tender_id"]), m["lot"])
        if key not in table:
            review.append({"url": m["url"], "reason": "no-enterprise-original"})
        elif m["url"] not in table[key]["mirrors"]:
            table[key]["mirrors"] = sorted(table[key]["mirrors"] + [m["url"]])
    rows = {"%s|%s|lot %s" % k: dict(v, sources=1 + len(v["mirrors"])) for k, v in sorted(table.items())}
    return {"invitations": rows, "invitation_count": len(rows),
            "evidence_count": sum(v["sources"] for v in rows.values()), "review": review}


def site_coverage(roster, official, matches):
    """B09.23 Left-join matched official IDs from the site roster so a zero-match site stays visible."""
    sites = {(r["company"], r["site"]): {"official": 0, "matched": 0} for r in roster}
    eligible = {o["id"]: o for o in official if o["eligible"]}
    for o in eligible.values():
        if (o["company"], o["site"]) not in sites:
            raise Rejected("site-not-in-roster", company=o["company"], site=o["site"])
        sites[(o["company"], o["site"])]["official"] += 1
    for mid in sorted(matches):
        if mid not in eligible:
            raise Rejected("match-not-eligible", match=mid)
        o = eligible[mid]
        sites[(o["company"], o["site"])]["matched"] += 1
    companies = {}
    for (company, _), v in sites.items():
        c = companies.setdefault(company, {"official": 0, "matched": 0})
        c["official"] += v["official"]
        c["matched"] += v["matched"]
    return {"companies": companies, "sites": {"%s|%s" % k: v for k, v in sorted(sites.items())},
            "zero_match_sites": sorted("%s|%s" % k for k, v in sites.items() if v["official"] and not v["matched"])}


SERVICE_SCOPE = re.compile(r"\b(?:housekeeping|cleaning|sweeping|security guards?|manpower|catering)\b", re.I)
LABOUR_UNITS = {"man-month", "man-day", "shift", "month"}
GOODS_UNITS = {"each", "nos", "set"}


def service_class(notices):
    """B09.24 The primary deliverable in scope and price schedule decides services; the listing page never does."""
    out = {}
    for n in notices:
        units = {r["unit"] for r in n["price_schedule"]}
        service_scope = bool(SERVICE_SCOPE.search(n["scope"]))
        labour = bool(units) and units <= LABOUR_UNITS
        goods = bool(units) and units <= GOODS_UNITS
        if service_scope and labour:
            kind = "services"
        elif not service_scope and goods:
            kind = "goods"
        else:
            raise Rejected("deliverable-conflict", notice=n["id"], units=sorted(units))
        out[n["id"]] = {"class": kind, "category": category_path(kind, "T2"), "listed_on": n["listed_on"],
                        "basis": {"scope": n["scope"], "units": sorted(units)}}
    return out


def correction_channels(units, checks, amendments, as_of, review_days):
    """B09.25 A unit's correction route is verified only by its own dated check; a parent's amendment verifies nothing."""
    for c in checks:
        if not c.get("date"):
            raise Rejected("undated-check", unit=c["unit"], url=c["url"])
    out, log = {}, []
    for u in units:
        own = sorted(c["date"] for c in checks if c["unit"] == u["id"] and c["url"] == u["correction_route"])
        borrowed = [c["url"] for c in checks if c["unit"] == u["id"] and c["url"] != u["correction_route"]]
        parent_notes = sorted(a["ref"] for a in amendments if u["id"] in a.get("mentions", []) and a["unit"] != u["id"])
        if own:
            row = {"status": "verified", "last_check": own[-1], "reason": None}
        else:
            reason = "parent-correction-only" if borrowed or parent_notes else "no-dated-check"
            row = {"status": "unverified", "last_check": None, "reason": reason,
                   "next_review": add_days(as_of, review_days)}
            log.append({"unit": u["id"], "missing": "correction-check", "route": u["correction_route"],
                        "next_review": row["next_review"]})
        out[u["id"]] = dict(row, route=u["correction_route"], parent_amendments=parent_notes)
    return {"units": out, "log": log}


def audit_view(registers, local, roster, official, matches, originals, mirrors, units, checks, amendments, as_of):
    """B09-5 A parent-level pass never hides a subsidiary's missing notices, zero-match sites or untested corrections."""
    samples = sector_samples(registers, local)
    cover = site_coverage(roster, official, matches)
    mirror = department_mirror(originals, mirrors)
    corrections = correction_channels(units, checks, amendments, as_of, 7)
    return {"parent_pass": samples["group"]["reconciled"],
            "subsidiary_misses": {k: v["official_only"] for k, v in samples.items() if k != "group" and v["official_only"]},
            "zero_match_sites": cover["zero_match_sites"],
            "company_matched": {k: "%d/%d" % (v["matched"], v["official"]) for k, v in cover["companies"].items()},
            "invitation_count": mirror["invitation_count"],
            "unverified_corrections": sorted(k for k, v in corrections["units"].items() if v["status"] != "verified")}
