"""B15 group 2 controls: organisation view, dated portal list, reference tracing, GeM change and the MCD PPP match."""
import re
from urllib.parse import urlsplit

from gem.reader import NUMBER  # reuse the repository's GeM bid-number grammar
from nic.reader import _prompt  # reuse the repository's session-expiry and access-prompt wording rules
from v3.b15.common import Rejected, fold, ref

EMPTY = re.compile(r"\bno (?:records?|organi[sz]ations?|data|tenders?) (?:found|available)\b", re.I)


def read_org_view(page, expected_headers, store, seen_at):
    """B15.06 An expiry or access message (even on HTTP 200) is unavailable; the last valid snapshot is kept."""
    prompt = _prompt([page.get("text", "")])
    if prompt:
        reason = "stale-session" if prompt == "stale_session" else "access-limited"
    elif page["status"] != 200:
        reason = "http-%d" % page["status"]
    elif page["headers"] != list(expected_headers):
        reason = "unexpected-headers"
    elif not page["rows"] and not EMPTY.search(page.get("text", "")):
        reason = "unconfirmed-empty"
    else:
        orgs = {}
        for _, name, count in page["rows"]:
            if name in orgs:
                raise Rejected("duplicate-organisation", name=name)
            orgs[name] = int(count)
        return {"status": "available", "reason": None,
                "store": {"snapshot": {"at": seen_at, "organisations": orgs}, "failures": list(store["failures"])}}
    failure = {"at": seen_at, "reason": reason, "http": page["status"]}
    return {"status": "unavailable", "reason": reason,
            "store": {"snapshot": store["snapshot"], "failures": list(store["failures"]) + [failure]}}


DATED_KINDS = ("dated-official-list", "authorised-export")


def compare_portal(snapshot, rows, expected):
    """B15.07 Map portal office paths to directory IDs both ways; completeness needs a dated list or authorised export."""
    if not snapshot.get("permitted"):
        raise Rejected("snapshot-not-permitted", observed=snapshot.get("observed"))
    directory = {fold(r["label"]): r["office"] for r in rows}
    matched, portal_only = {}, []
    for row in sorted(snapshot["rows"], key=lambda r: r["org_id"]):
        office = directory.get(fold(row["path"][1])) if len(row["path"]) > 1 else None
        if office:
            matched.setdefault(office, []).append({"org_id": row["org_id"], "path": list(row["path"])})
        else:
            portal_only.append({"org_id": row["org_id"], "path": list(row["path"])})
    directory_only = [o for o in sorted(expected) if o not in matched]
    if snapshot["kind"] in DATED_KINDS and snapshot.get("list_date"):
        completeness = {"declared": True, "as_of": snapshot["list_date"], "reason": None}
    else:
        completeness = {"declared": False, "as_of": None, "reason": "no-dated-list"}
    return {"observed": snapshot["observed"], "kind": snapshot["kind"], "matched": matched,
            "portal_only": portal_only, "directory_only": directory_only, "completeness": completeness}


def trace_references(ids, lookup, expected):
    """B15.08 Look up each portal ID on its own; confirm its issuer against the cited source or log a separate gap."""
    located, gaps = {}, []
    for tid in ids:
        result = lookup(tid)
        if result is None or result.get("status") != 200 or result.get("tender_id") != tid:
            why = "no-response" if result is None else "http-%s" % result.get("status") if result.get(
                "status") != 200 else "id-mismatch"
            gaps.append({"id": tid, "reason": "retrieval-failed:" + why})
            continue
        issuer = result["org_chain"].split("||")[0]
        want = expected[tid]
        if fold(issuer) != fold(want["issuer"]):
            gaps.append({"id": tid, "reason": "issuer-mismatch", "printed": issuer, "expected": want["issuer"]})
            continue
        located[tid] = {"issuer": issuer, "unit": result["org_chain"].split("||")[-1], "checked_against": want["source"]}
    return {"located": located, "gaps": gaps}


def _generic(url, page):
    return page is None or bool(page.get("homepage")) or not page.get("bid_number") or not urlsplit(
        url or "").path.strip("/")


def verify_gem_change(notice, fetch):
    """B15.09 The exact bid number and changed text must agree with a bid-specific GeM revision; a homepage cannot."""
    numbers = sorted({m.group(0) for m in NUMBER.finditer(notice["text"])})
    if len(numbers) != 1:
        raise Rejected("bid-number-count", found=numbers)
    number = numbers[0]
    page = fetch(notice["link"]) if notice.get("link") else None
    base = {"notice": notice["id"], "bid_number": number, "link": notice.get("link")}
    if _generic(notice.get("link"), page):
        return dict(base, state="unverified", reason="generic-gem-link")
    if page["bid_number"] != number:
        return dict(base, state="unverified", reason="bid-number-mismatch", page_bid=page["bid_number"])
    if fold(page["changed_text"]) not in fold(notice["text"]):
        return dict(base, state="unverified", reason="changed-text-differs")
    return dict(base, state="verified", reason=None, revision=page["revision"])


def match_ppp(notice, listing):
    """B15.10 Merge a civic PPP with a central listing only on buyer, reference and all facilities; issuer stays MCD."""
    own = {fold(f): f for f in notice["facilities"]}
    theirs = {fold(f): f for f in listing["facilities"]}
    checks = {"buyer": fold(listing["org_chain"].split("||")[0]) == fold(notice["buyer"]),
              "reference": ref(listing["reference"]) == ref(notice["reference"]),
              "facilities": set(own) == set(theirs) and len(own) == len(notice["facilities"])}
    out = {"notice": notice["id"], "issuer": notice["buyer"], "checks": checks,
           "facility_count": {"notice": len(own), "listing": len(theirs)},
           "missing": sorted(own[k] for k in set(own) - set(theirs)),
           "extra": sorted(theirs[k].strip() for k in set(theirs) - set(own))}
    if all(checks.values()):
        out.update(state="merged", routes=[notice["source"], listing["host"]], tender_id=listing["tender_id"])
    else:
        out.update(state="held", routes=[notice["source"]], tender_id=None,
                   reasons=[k + "-mismatch" for k, ok in checks.items() if not ok])
    return out


def worksite_filter(notices, juris, group=None, place=None):
    """B15-2 Filter by controlling government and by worksite independently; a Delhi address never implies GNCTD."""
    out = []
    for n in notices:
        if group and juris["buyers"][n["buyer"]]["group"] != group:
            continue
        if place and fold(place) not in fold(n["worksite"]):
            continue
        out.append(n["id"])
    return out
