"""B22 group 4 (Ladakh): current channels, signed authorities, district-scoped numbers, council offices and
season extensions."""
from v3.b22.common import Rejected, comparison, find, fold, government, in_window

CURRENT = {"gov:LA", "gov:LAHDC-L", "gov:LAHDC-K"}


def ladakh_coverage(departments, channels, window):
    """B22.16 Coverage needs a dated department notice traced to a matching dated bid; legacy links stay leads."""
    bids = {comparison(b["ref"]): b for b in channels["bids"]}
    out = {}
    for dept in sorted(departments):
        trace = None
        for n in sorted(channels["notices"], key=lambda n: n["id"]):
            bid = bids.get(comparison(n["bid_ref"]))
            if (n["department"] == dept and in_window(n["dated"], window) and bid and bid.get("dated")
                    and in_window(bid["dated"], window)):
                trace = {"notice": n["id"], "bid": bid["ref"], "host": bid["host"]}
                break
        leads = sorted(link["url"] for link in channels["links"]
                       if link["department"] == dept and link["kind"] == "legacy")
        reason = None if trace else ("legacy-link-only" if leads else "no-current-channel")
        out[dept] = {"covered": trace is not None, "trace": trace, "historical_leads": leads, "reason": reason}
    return {"departments": out, "covered": sorted(d for d, v in out.items() if v["covered"])}


def ladakh_works(invitation, registry, prefixes):
    """B22.17 Current authority from the signed invitation; a legacy reference prefix is stored verbatim, never applied."""
    signer = find(invitation.get("signature") or "", registry)
    if len(signer) != 1:
        raise Rejected("no-signing-authority", invitation=invitation["id"], found=signer)
    first = invitation["reference"].split("/", 1)[0]
    return {"authority": signer[0], "government": government(registry, signer[0])["government"],
            "reference": invitation["reference"], "legacy_prefix": first if first in prefixes else None,
            "legacy_prefix_points_to": prefixes.get(first), "basis": "signed-invitation"}


def ladakh_works_all(invitations, registry, prefixes):
    return {i["id"]: ladakh_works(i, registry, prefixes) for i in sorted(invitations, key=lambda i: i["id"])}


def district_notices(notices, registry):
    """B22.18 Numbers are scoped by the issuer's district; postings merge only on the same signed original and issuer."""
    groups, records, conflicts = {}, {}, []
    for n in sorted(notices, key=lambda n: n["id"]):
        groups.setdefault(f"{registry[n['issuer']]['city']}|{comparison(n['serial'])}", []).append(n)
    for key, rows in sorted(groups.items()):
        originals = {(r["issuer"], r["signed_sha"]) for r in rows}
        if len(originals) > 1:
            conflicts.append({"key": key, "notices": [r["id"] for r in rows],
                              "reason": "same-district-number-different-original"})
            continue
        issuer, sha = originals.pop()
        records[key] = {"issuer": issuer, "signed_sha": sha,
                        "postings": [{"notice": r["id"], "board": r["board"]} for r in rows]}
    return {"records": records, "count": len(records), "conflicts": conflicts}


def council_purchase(row, registry):
    """B22.19 The council office named in the signing clause is the contracting office; the banner is evidence only."""
    named = [e for e in find(row["signing_clause"], registry)
             if registry[government(registry, e)["government"]]["level"] == "council"]
    if len(named) != 1:
        raise Rejected("no-council-office-in-signing-clause", purchase=row["id"], found=named)
    host = find(row["banner"], registry)
    return {"office": named[0], "council": government(registry, named[0])["government"], "ref": row["ref"],
            "evidence": {"banner": row["banner"], "host_office": host[0] if len(host) == 1 else None}}


def council_purchases(rows, registry):
    return {r["id"]: council_purchase(r, registry) for r in sorted(rows, key=lambda r: r["id"])}


_BID = ("bid", "submission", "tender closing", "opening of tender")
_SEASON = ("working season", "work season", "construction season", "completion period")


def classify(subject):
    """B22.20 Target of an extension clause by its subject: bid timetable, performance schedule or review."""
    text = fold(subject)
    bid, season = any(w in text for w in _BID), any(w in text for w in _SEASON)
    if bid and season:
        return "review:mixed-subject"
    return "bid_closing" if bid else "season_end" if season else "review:unclassified"


def apply_season_extensions(tenders, extensions):
    """B22.20 Season extensions move only the performance schedule; bid closing moves only on explicit bid wording."""
    out = {t["id"]: {"bid_closing": t["bid_closing"], "season_end": t["season"]["end"], "applied": {}}
           for t in tenders}
    review = []
    for ext in sorted(extensions, key=lambda e: e["id"]):
        target = classify(ext["subject"])
        if target.startswith("review:"):
            review.append({"extension": ext["id"], "reason": target.split(":", 1)[1]})
            continue
        out[ext["tender"]][target] = ext["new"]
        out[ext["tender"]]["applied"][ext["id"]] = target
    return {"tenders": out, "review": review}


def group_check(parts, registry, departments, prefixes, window):
    """B22-4 Legacy links, prefixes and district banners leave current Ladakh jurisdiction where the signature puts it."""
    coverage = ladakh_coverage(departments, parts["channels"], window)
    works = ladakh_works_all(parts["invitations"], registry, prefixes)
    purchases = council_purchases(parts["purchases"], registry)
    governments = [w["government"] for w in works.values()] + [p["council"] for p in purchases.values()]
    return {"coverage": coverage, "works": works, "purchases": purchases,
            "jurisdiction_current": all(g in CURRENT for g in governments)
            and "la:pwd" not in coverage["covered"]}
