"""B16 group 3 controls: civic routes, district archives, MHADA issuers, utility channels and issuer-document routes."""
import re

from v3.b16.common import Rejected, dmy, fold, host, sha

_IVIEW = re.compile(r"portal runtime error|\biview\b", re.I)
_SALE = re.compile(r"लिलाव|विक्री|auction|\bsale\b|upset price|हातची किंमत", re.I)
_PURCHASE = re.compile(r"खरेदी|पुरवठा|दरपत्रक|purchase|supply|\brates? invited\b", re.I)


def register_routes(offices, responses):
    """B16.11 A civic route is usable only with observed tender rows and no iView failure, even on HTTP 200."""
    routes, failures = {}, []
    for office in sorted(offices, key=lambda o: o["office"]):
        resp = responses.get(office["office"])
        if resp is None:
            state, latest = "unobserved", None
        elif _IVIEW.search(resp.get("text", "")):
            state, latest = "iview-failure", None
            failures.append({"office": office["office"], "kind": "iview-failure", "status": resp["status"],
                             "url": office["url"]})
        elif resp["status"] != 200:
            state, latest = "http-%d" % resp["status"], None
        elif not resp["rows"]:
            state, latest = "no-rows", None
        else:
            state = "usable"
            latest = max(resp["rows"], key=lambda r: (r["published"], r["id"]))
        routes[office["office"]] = {"kind": office["kind"], "url": office["url"], "state": state,
                                    "latest_row": latest}
    return {"routes": routes, "failures": failures,
            "usable": sorted(k for k, v in routes.items() if v["state"] == "usable")}


def transaction(terms):
    """B16.12 Read the transaction terms, not the title: a sale or auction is never a purchase."""
    sale, purchase = bool(_SALE.search(terms or "")), bool(_PURCHASE.search(terms or ""))
    if sale and not purchase:
        return "sale"
    if purchase and not sale:
        return "purchase"
    return "unclassified"


def district_notices(registers, lists):
    """B16.12 Pair districts with rural offices, read current and archive lists, alert only on purchases."""
    rural = {r["name"] for r in registers["rural"]["rows"]}
    out, alerts = {}, []
    for row in registers["districts"]["rows"]:
        name = row["name"]
        got = lists.get(name)
        entry = {"zp": name in rural, "current": None, "archive": None, "alerts": [], "excluded": []}
        if got is not None:
            for kind in ("current", "archive"):
                items = got.get(kind)
                entry[kind] = None if items is None else len(items)
                for item in items or []:
                    verdict = transaction(item["terms"])
                    if verdict == "purchase":
                        entry["alerts"].append(item["id"])
                        alerts.append({"id": item["id"], "district": name, "date": item["date"], "list": kind})
                    else:
                        entry["excluded"].append({"id": item["id"], "reason": verdict})
        entry["state"] = ("unchecked" if got is None else
                          "archive-unchecked" if entry["archive"] is None else
                          "current-unchecked" if entry["current"] is None else "checked")
        out[name] = entry
    return {"districts": out, "alerts": sorted(alerts, key=lambda a: a["id"]),
            "unchecked": sorted(k for k, v in out.items() if v["state"] != "checked")}


def map_menu(menu, issuers):
    """B16.13 Map a menu label to the office that signs its documents; the label alone decides nothing."""
    offices = {fold(i["office"]): i["issuer"] for i in issuers}
    out = {}
    for entry in menu:
        signed = set()
        for doc in entry["documents"]:
            office = doc["signed_by"].split(",", 1)[-1]
            signed.add(offices.get(fold(office)))
        signed.discard(None)
        out[entry["label"]] = sorted(signed)[0] if len(signed) == 1 else None
    return {"labels": out, "verified": sum(v is not None for v in out.values()),
            "unverified": sorted(k for k, v in out.items() if v is None)}


def quotation_keys(rows):
    """B16.13 Without a printed number, identify a quotation by issuer, date, scope and file; never by title."""
    keys, review = {}, []
    for row in rows:
        if row["number"]:
            key = "%s|%s" % (row["issuer"], row["number"])
        else:
            key = "%s|%s|%s|%s" % (row["issuer"], row["date"], sha(fold(row["scope"]))[:12], row["file_sha"][:12])
        if key in keys:
            review.append({"key": key, "titles": [keys[key]["title"], row["title"]]})
            continue
        keys[key] = {"title": row["title"], "date": row["date"], "numbered": bool(row["number"])}
    return {"quotations": keys, "count": len(keys), "possible_duplicates": review}


def utility_channels(transco_rows, rfx, notice, channels):
    """B16.14 Capture the grid RFx and end date; check the distribution bidding link as its own channel."""
    grid = [r for r in transco_rows if r["rfx"] == rfx]
    if len(grid) != 1:
        raise Rejected("rfx-not-unique", rfx=rfx, found=len(grid))
    row = grid[0]
    dest = host(notice["bidding_link"])
    known = channels.get("msedcl-bidding")
    return {"grid": {"rfx": row["rfx"], "zone": row["zone"], "office": row["office"], "end": dmy(row["end"]),
                     "channel": "mahatransco-rfx"},
            "distribution": {"notice": notice["notice"], "link": notice["bidding_link"], "host": dest,
                             "channel": "msedcl-bidding",
                             "state": "known-destination" if dest == known else "destination-changed-recheck"}}


_TYPES = (("rate-enquiry", re.compile(r"rate enquiry|दरपत्रक मागणी", re.I)),
          ("empanelment", re.compile(r"empanel|पॅनेल", re.I)),
          ("quotation", re.compile(r"quotation|कोटेशन", re.I)))
_REPLIES = (("sealed-by-hand", re.compile(r"sealed .*by hand|बंद लिफाफ", re.I)),
            ("email", re.compile(r"\bby email\b|ई-मेल", re.I)),
            ("portal", re.compile(r"through the portal", re.I)))


def _first(patterns, pages):
    for no, text in enumerate(pages, 1):
        for name, pattern in patterns:
            if pattern.search(text):
                return name, no
    return None, None


def classify_requests(docs):
    """B16.15 Record request type and reply method with the supporting page; an unknown reply stays unverified."""
    out = {}
    for doc in sorted(docs, key=lambda d: d["doc"]):
        kind, kind_page = _first(_TYPES, doc["pages"])
        reply, reply_page = _first(_REPLIES, doc["pages"])
        out[doc["doc"]] = {"type": kind, "type_page": kind_page, "reply": reply, "reply_page": reply_page,
                           "state": "verified" if kind and reply else "unverified"}
    return out


def place_local(notice, bodies, district_names):
    """B16-3 Place a local body by name, class and the district printed in the notice; a bare name is ambiguous."""
    found = re.search(r"जि\.\s*(\S+)", notice["office"])
    district = district_names.get(found.group(1).strip(" ,.")) if found else None
    cands = [b for b in bodies if fold(b["name"]) == fold(notice["local_name"]) and b["class"] == notice["class"]]
    if district:
        cands = [b for b in cands if b["district"] == district]
    if len(cands) == 1:
        return {"state": "placed", "code": cands[0]["code"], "district": cands[0]["district"]}
    return {"state": "ambiguous" if cands else "unplaced", "code": None, "district": None,
            "candidates": sorted(b["code"] for b in cands)}


def civic_procurement(notice, office, response, bodies, district_names):
    """B16-3 Verify an independent civic purchase: usable own route, purchase terms and a placed issuer."""
    route = register_routes([office], {office["office"]: response})["routes"][office["office"]]
    place = place_local(notice, bodies, district_names)
    listed = notice["id"] in {r["id"] for r in response["rows"]}
    kind = transaction(notice["terms"])
    ok = route["state"] == "usable" and listed and kind == "purchase" and place["state"] == "placed"
    return {"route": route["state"], "listed_on_own_page": listed, "transaction": kind, "place": place,
            "portal_ref": notice["portal_ref"], "independent": ok and notice["route"] == "civic-page"}
