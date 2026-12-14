"""B18 group 3 controls: district branches, urban boards, utility GeM IDs, campus PDFs and district archives."""
import re
from collections import OrderedDict
from datetime import datetime

from gem.reader import NUMBER  # reuse the repository's exact GeM number pattern
from v3.b18.common import Rejected, fold, ist, ist_date

ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}


def check_routes(routes, observations, offices):
    """B18.11 Key checks by district and branch; a route counts only if its notice names that district's office."""
    out = OrderedDict()
    finals = {}
    for r in routes:
        finals.setdefault(r["url"], set()).add(r["district"])
    for r in routes:
        key = "%s|%s" % (r["district"], r["branch"])
        row = out.setdefault(key, {"state": "unverified", "via": None, "tried": []})
        seen = observations.get(r["url"]) or {"status": 0, "offices": []}
        want = fold(offices[r["branch"]] % r["district"])
        named = seen["status"] == 200 and want in [fold(o) for o in seen["offices"]]
        shared = sorted(finals[r["url"]] - {r["district"]})
        row["tried"].append({"source": r["source"], "url": r["url"], "named": named, "shared_with": shared})
        if named and row["state"] != "verified":
            row.update(state="verified", via=r["source"])
    return {"routes": dict(out), "verified": sum(1 for v in out.values() if v["state"] == "verified"),
            "unverified": [k for k, v in out.items() if v["state"] != "verified"]}


def expand_urban(menu, pages, renames, as_of):
    """B18.12 One route record per urban board; the final issuer must match the menu or a dated rename order."""
    out, finals = OrderedDict(), {}
    for item in menu:
        finals.setdefault(item["url"], []).append(item["board"])
    for item in menu:
        issuer, page_type = pages.get(item["url"], (None, "unavailable"))
        rename = next((r for r in renames if fold(r["old"]) == fold(issuer or "") and fold(r["new"]) == fold(item["name"])
                       and r["effective"] <= as_of), None)
        if page_type != "tender-list":
            state = "not-a-tender-page"
        elif fold(issuer) == fold(item["name"]):
            state = "verified"
        elif rename:
            state = "verified-via-rename"
        else:
            state = "issuer-mismatch"
        if fold(issuer or "") != fold(item["name"]) and not rename and state == "not-a-tender-page":
            state = "issuer-mismatch-not-a-tender-page"
        out[item["board"]] = {"url": item["url"], "issuer": issuer, "page_type": page_type, "state": state,
                              "order": rename["order"] if rename else None,
                              "shares_route_with": [b for b in finals[item["url"]] if b != item["board"]]}
    return {"boards": dict(out), "failed": [b for b, v in out.items() if not v["state"].startswith("verified")]}


def match_gem_ids(notices, register, suppliers):
    """B18.13 Extract GeM IDs verbatim per supplier, look each up alone and compare the buyer shown in the bid."""
    out = OrderedDict()
    for supplier, texts in notices.items():
        ids = [m.group(0) for t in texts for m in NUMBER.finditer(t)]
        rows = []
        for gid in ids:
            bid = register.get(gid)
            if bid is None:
                rows.append({"id": gid, "state": "unresolved-not-found"})
            elif fold(bid["buyer"]) != fold(suppliers[supplier]):
                rows.append({"id": gid, "state": "unresolved-buyer-differs", "buyer": bid["buyer"]})
            else:
                rows.append({"id": gid, "state": "matched", "title": bid["title"]})
        direct = sorted(set(re.findall(r"SYN-[A-Z]+-T-\d+", " ".join(texts))))
        out[supplier] = {"notices": len(texts), "direct": direct, "gem": rows,
                         "state": "no-notices-observed" if not texts else "observed"}
    unresolved = [{"supplier": s, **r} for s, v in out.items() for r in v["gem"] if r["state"] != "matched"]
    return {"suppliers": dict(out), "unresolved": unresolved}


def read_campus_notice(pages, listing_url):
    """B18.14 Header reference, call ordinal and campus clause with page numbers; letterhead city kept apart."""
    head = pages[0]
    found = re.search(r"Ref\.?\s*No\.?\s*[:\-]?\s*(T-\d+)", head)
    if not found:
        raise Rejected("no-header-reference")
    city = re.search(r",\s*([A-Z][a-z]+)\s*-\s*\d{6}", head)
    letterhead = city.group(1) if city else None
    call = campus = None
    for number, text in enumerate(pages, 1):
        c = re.search(r"\((first|second|third|fourth|fifth) call\)", text, re.I)
        if c and call is None:
            call = {"ordinal": ORDINALS[c.group(1).lower()], "page": number}
        k = re.search(r"campus,\s*([A-Z][a-z]+)", text)
        if k and campus is None:
            campus = {"city": k.group(1), "page": number}
    note = "campus-equals-letterhead-city" if campus and campus["city"] == letterhead else None
    return {"reference": found.group(1), "reference_page": 1, "call": call, "campus": campus,
            "letterhead_city": letterhead, "note": note, "listing_url": listing_url,
            "state": "needs-review" if note or not campus or not call else "recovered"}


def classify_listings(current, archive, as_of):
    """B18.15 Parse dates and type first; open status follows the last confirmed deadline, not the list it sits on."""
    out = OrderedDict()
    for source, rows in (("current", current), ("archive", archive)):
        for row in rows:
            if row["type"] not in ("EOI", "quotation", "tender"):
                raise Rejected("unknown-notice-type", id=row["id"])
            deadline = ist(row["deadline"])
            open_ = datetime.fromisoformat(deadline) > datetime.fromisoformat(as_of)
            flag = "listed-current-deadline-passed" if source == "current" and not open_ else None
            out[row["id"]] = {"type": row["type"], "list": source, "published": ist_date(row["published"]),
                              "deadline": deadline, "status": "open" if open_ else "closed", "flag": flag,
                              "archived": ist_date(row["archived"]) if row.get("archived") else None}
    return {"notices": dict(out), "open": sorted(k for k, v in out.items() if v["status"] == "open"),
            "flags": sorted(k for k, v in out.items() if v["flag"])}


def vijayanagara_check(routes, observations, offices, current, archive, as_of):
    """B18-3 Vijayanagara is verified on its own board's notice; the shared Ballari target never stands in."""
    checked = check_routes(routes, observations, offices)
    row = checked["routes"]["Vijayanagara|office"]
    lists = classify_listings(current, archive, as_of)
    via_ballari = [t for t in row["tried"] if "Ballari" in t["shared_with"]]
    return {"state": row["state"], "via": row["via"], "ballari_link_named_vijayanagara": any(t["named"] for t in via_ballari),
            "own_board_notices": lists["open"], "historical": sorted(k for k, v in lists["notices"].items()
                                                                    if v["status"] == "closed"),
            "branches": {b: checked["routes"]["Vijayanagara|" + b]["state"] for b in ("office", "panchayat", "police")},
            "ballari": {b: checked["routes"]["Ballari|" + b]["state"] for b in ("office", "panchayat", "police")},
            "record": {"visibility": "private", "review": "pending-v3-reviewer"}}
