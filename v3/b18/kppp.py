"""B18 group 2 controls: KPPP search proof, entity inventory, category samples, windows and legacy links."""
import re
from collections import OrderedDict

from taxonomy.rules import path as category_path  # reuse the repository's works/goods/services chain
from v3.b18.common import PageReader, Rejected, fold, ist_date, ref

REQUIRED = ("tender number", "title", "department", "bid submission end date")
CATEGORY = {"works": "works", "services": "services", "supplies": "goods", "goods": "goods", "auction": None}


def verify_search(response, export=None):
    """B18.06 A 200 page proves a search only with rendered result fields and a query date, or a dated grant export."""
    if export and export.get("dated") and export.get("grant") and export.get("sha256"):
        return {"state": "verified-export", "dated": export["dated"], "grant": export["grant"],
                "file": export["file"], "rows": export["rows"]}
    if response["status"] != 200:
        return {"state": "fetch-failure", "status": response["status"]}
    page = PageReader(response["html"])
    found = re.search(r"(\d{1,2}-\d{1,2}-\d{4})", page.text("query-date"))
    query_date = ist_date(found.group(1)) if found else None
    table = next((t for t in page.tables if all(h in [fold(x) for x in t["headers"]] for h in REQUIRED)), None)
    marker = fold(page.text("empty-result")) == "no records found"
    if table is None or query_date is None:
        reason = "shell-only" if not page.root_text and page.scripts else "missing-fields-or-date"
        return {"state": "unverified", "reason": reason, "status": 200, "scripts": page.scripts}
    headers = [fold(h) for h in table["headers"]]
    rows = [r for r in table["rows"] if len(r) == len(headers)]
    if not rows:
        return {"state": "verified-empty" if marker else "unverified",
                "reason": None if marker else "no-rows-no-marker", "query_date": query_date}
    refs = [r[headers.index("tender number")] for r in rows]
    return {"state": "verified-rendered", "query_date": query_date, "rows": len(rows), "refs": refs}


def inventory_entities(portal_orgs, directory):
    """B18.07 Full outer join of portal organisations and directory offices on code within the parent agency."""
    def key(agency, code, office):
        return (fold(agency), code if code else "name:" + fold(office))

    portal = OrderedDict()
    for org in portal_orgs:
        k = key(org["path"][1], org["code"], org["path"][2])
        if k in portal:
            raise Rejected("duplicate-code-in-parent", agency=org["path"][1], code=org["code"])
        portal[k] = org
    listed = OrderedDict((key(d["agency"], d["code"], d["office"]), d) for d in directory)
    matched = [{"agency": p["path"][1], "code": p["code"], "portal": p["path"][2], "directory": listed[k]["office"],
                "name_agrees": fold(p["path"][2]) == fold(listed[k]["office"])}
               for k, p in portal.items() if k in listed]
    by_code = {}
    for k in portal:
        by_code.setdefault(k[1], set()).add(portal[k]["path"][1])
    return {"matched": matched,
            "portal_only": [{"agency": p["path"][1], "name": p["path"][2], "code": p["code"]}
                            for k, p in portal.items() if k not in listed],
            "directory_only": [{"agency": d["agency"], "name": d["office"], "code": d["code"]}
                               for k, d in listed.items() if k not in portal],
            "codes_in_several_parents": {c: sorted(a) for c, a in sorted(by_code.items()) if len(a) > 1}}


def direction(terms):
    """B18.08 Read who pays: a forward sale (public body sells) or a purchase (public body buys)."""
    words = terms.lower()
    forward = re.search(r"highest (bid|bidder|offer)|\bh-?1\b|shall pay the bid|sale of|disposal|lifting", words)
    purchase = re.search(r"lowest|\bl-?1\b", words)
    if forward and not purchase:
        return "forward-sale"
    if purchase and not forward:
        return "purchase"
    return "unclear"


def sample_categories(queries, available=("works", "services", "supplies", "auction")):
    """B18.08 One recorded query per available type; forward sales are held for review, never counted as purchases."""
    seen = {q["category"]: q for q in queries}
    rows, held, purchases = [], [], []
    for q in queries:
        for item in q["results"]:
            way = direction(item["terms"])
            chain = category_path(CATEGORY[q["category"]], "T2") if CATEGORY[q["category"]] else None
            rows.append({"id": item["id"], "listed_as": q["category"], "category": chain, "direction": way})
            (purchases if way == "purchase" else held).append(item["id"])
    return {"unsampled": [c for c in available if c not in seen or not seen[c]["results"]],
            "queries": {c: seen[c]["query_at"] for c in available if c in seen}, "rows": rows,
            "purchases": sorted(purchases), "held_for_review": sorted(held)}


def reconcile_windows(windows):
    """B18.09 Reconcile each window's distinct references with its displayed total before combining overlaps."""
    out, combined, seen_bodies = OrderedDict(), set(), {}
    for w in windows:
        bodies = [tuple(p["refs"]) for p in w["pages"]]
        repeated = [[bodies.index(b) + 1, i + 1] for i, b in enumerate(bodies) if bodies.index(b) != i]
        refs = {r for p in w["pages"] for r in p["refs"]}
        expected_pages = -(-w["displayed_total"] // w["page_size"])
        signature = (w["from"], w["to"], tuple(bodies))
        state = "reconciled"
        if repeated or len(refs) < w["displayed_total"]:
            state = "truncated-needs-review"
        elif len(refs) > w["displayed_total"] or len(w["pages"]) != expected_pages:
            state = "count-mismatch"
        row = {"from": w["from"], "to": w["to"], "displayed": w["displayed_total"], "distinct": len(refs),
               "pages": len(w["pages"]), "repeated_pages": repeated, "state": state,
               "repeat_of": seen_bodies.get(signature)}
        seen_bodies.setdefault(signature, w["id"])
        if state == "reconciled":
            combined |= refs
        out[w["id"]] = row
    return {"windows": dict(out), "combined_distinct": len(combined),
            "excluded": [k for k, v in out.items() if v["state"] != "reconciled"]}


def audit_links(links, observations, current_rows):
    """B18.10 Log each link's redirect chain and final page; join legacy and current rows only on a shared reference."""
    current = {ref(r["ref"]): r["detail"] for r in current_rows}
    out = OrderedDict()
    for link in links:
        seen = observations[link["url"]]
        if seen["status"] >= 400:
            status = "unavailable"
        elif seen["page_type"] == "archive":
            status = "archive"
        elif seen["chain"]:
            status = "redirect"
        else:
            status = "live"
        common = ref(link["ref"]) in {ref(r) for r in seen["refs"]}
        joined = current.get(ref(link["ref"])) if common and seen["page_type"] == "tender-detail" else None
        out[link["id"]] = {"url": link["url"], "chain": seen["chain"], "final_type": seen["page_type"],
                           "status": status, "common_reference": common, "joined_detail": joined}
    finals = {}
    for k, v in out.items():
        final = v["chain"][-1][1] if v["chain"] else v["url"]
        finals.setdefault(final, []).append(k)
    return {"links": dict(out), "shared_final": {u: ids for u, ids in sorted(finals.items()) if len(ids) > 1}}


def register_claim(response, windows, queries, links, observations, current_rows, export=None):
    """B18-2 An empty register needs a verified search, reconciled zero windows and no live legacy row."""
    search = verify_search(response, export)
    wins = reconcile_windows(windows)
    sample = sample_categories(queries)
    audit = audit_links(links, observations, current_rows)
    live = sorted(k for k, v in audit["links"].items() if v["joined_detail"])
    zero = all(w["displayed"] == 0 and w["state"] == "reconciled" for w in wins["windows"].values())
    if search["state"] not in ("verified-empty", "verified-export"):
        claim, reason = "unverified", "search-not-proven:" + search.get("reason", search["state"])
    elif not zero:
        claim, reason = "not-empty", "windows-list-notices"
    elif live:
        claim, reason = "contradicted", "legacy-links-join-current-rows"
    else:
        claim, reason = "empty-register-proven", None
    return {"claim": claim, "reason": reason, "search": search["state"], "unsampled": sample["unsampled"],
            "live_joins": live, "record": {"visibility": "private", "review": "pending-v3-reviewer"}}
