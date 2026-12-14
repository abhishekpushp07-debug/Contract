"""B22 group 1 (Delhi): buyer counts by controlling government, civic authority IDs, wards, hosts, corrections."""
from urllib.parse import urlsplit

from v3.b22.common import Rejected, chain, comparison, find, fold, government, in_window

DELHI = "gov:DL"


def delhi_buyers(notices, registry, window):
    """B22.01 Count distinct Delhi government buyers from each issuer's chain; the pin code is never consulted."""
    buyers, outside, out_of_window, delhi_pins = {}, [], [], 0
    for n in sorted(notices, key=lambda n: n["id"]):
        if not in_window(n["published"], window):
            out_of_window.append(n["id"])
            continue
        delhi_pins += n["pin"].startswith("110")
        g = government(registry, n["office"])
        if g["government"] == DELHI:
            buyers.setdefault(g["buyer"], []).append(n["id"])
        else:
            outside.append({"notice": n["id"], "government": g["government"], "buyer": g["buyer"],
                            "pin": n["pin"], "reason": "controlling-government-not-delhi"})
    return {"window": window["id"], "buyer_count": len(buyers), "buyers": buyers, "outside": outside,
            "out_of_window": out_of_window, "delhi_pin_notices": delhi_pins}


def resolve_authority(printed, on_date, authorities):
    """B22.02 One authority ID from the full printed legal name valid on the date; a bare acronym is refused."""
    key = fold(printed)
    hits = sorted(aid for aid, a in authorities.items()
                  if key in {fold(n) for n in a["names"]} and a["from"] <= on_date and (a["to"] is None or on_date <= a["to"]))
    if len(hits) == 1:
        return hits[0]
    acronym = sorted(aid for aid, a in authorities.items() if fold(a["acronym"]) == key)
    if acronym:
        raise Rejected("acronym-only", printed=printed, candidates=acronym)
    raise Rejected("authority-not-resolved", printed=printed, date=on_date, hits=hits)


def authority_records(notices, authorities):
    """B22.02 Key work references and purchase history by authority ID; a shared title never merges bodies."""
    records, history = {}, {}
    for n in sorted(notices, key=lambda n: (n["date"], n["id"])):
        aid = resolve_authority(n["issuer"], n["date"], authorities)
        key = f"{aid}|{comparison(n['ref'])}"
        if key in records:
            raise Rejected("duplicate-reference", key=key)
        records[key] = {"notice": n["id"], "authority": aid, "title": n["title"], "date": n["date"]}
        history.setdefault(aid, []).append(n["ref"])
    return {"records": records, "history": history, "authorities": sorted(history)}


def _ward_by_name(name, wards):
    hits = [wid for wid, w in wards.items() if fold(w["name"]) == fold(name)]
    if len(hits) != 1:
        raise Rejected("ward-not-resolved", ward=name)
    return hits[0]


def _ward_by_locality(address, wards):
    folded = fold(address)
    hits = sorted({wid for wid, w in wards.items() for loc in w["localities"] if fold(loc) in folded})
    return hits[0] if len(hits) == 1 else None


def civic_invitation(doc, wards, authorities):
    """B22.03 Body from the signature, ward from the schedule, filing address kept apart from both."""
    body_name = doc.get("signature", {}).get("body")
    if not body_name:
        raise Rejected("no-signing-body", invitation=doc["id"])
    body = resolve_authority(body_name, doc["date"], authorities)
    ward_name = doc.get("schedule", {}).get("work_ward")
    if not ward_name:
        raise Rejected("no-schedule-ward", invitation=doc["id"])
    ward = _ward_by_name(ward_name, wards)
    if wards[ward]["body"] != body:
        raise Rejected("ward-not-of-signing-body", invitation=doc["id"], ward=ward, body=body)
    filing = doc["delivery"]["filing_address"]
    filing_ward = _ward_by_locality(filing, wards)
    return {"invitation": doc["id"], "body": body, "officer": doc["signature"]["officer"], "ward": ward,
            "filing_address": filing, "filing_ward": filing_ward, "filing_in_work_ward": filing_ward == ward}


def civic_invitations(docs, wards, authorities):
    return {d["id"]: civic_invitation(d, wards, authorities) for d in sorted(docs, key=lambda d: d["id"])}


def _host_owner(host, registry):
    owners = sorted(eid for eid, row in registry.items() if host in row.get("domains", ()))
    return owners[0] if len(owners) == 1 else None


def hosted_buyer(notice, registry):
    """B22.04 Buyer = the inviting party named in the attached notice; the hosting domain is only the publication source."""
    party = notice.get("attachment", {}).get("inviting_party")
    if not party:
        raise Rejected("no-inviting-party", notice=notice["id"])
    found = find(party, registry)
    if len(found) != 1:
        raise Rejected("inviting-party-not-unique", notice=notice["id"], found=found)
    g = government(registry, found[0])
    host = urlsplit(notice["url"]).hostname
    owner = _host_owner(host, registry)
    return {"notice": notice["id"], "buyer": found[0], "government": g["government"],
            "publication_source": host, "host_owner": owner, "host_is_buyer": owner == found[0]}


def hosted_buyers(notices, registry):
    return {n["id"]: hosted_buyer(n, registry) for n in sorted(notices, key=lambda n: n["id"])}


def apply_correction(tenders, correction, registry):
    """B22.05 Change a closing only when the full department/division/branch chain and tender ID both match."""
    out = {t["id"]: {"office": t["office"], "path": chain(registry, t["office"]), "closing": t["closing"],
                     "applied": []} for t in tenders}
    target = out.get(correction["tender_id"])
    path = chain(registry, correction["office"])
    unmatched = []
    if target is None:
        unmatched.append({"correction": correction["id"], "reason": "tender-id-not-found"})
    elif target["path"] != path:
        unmatched.append({"correction": correction["id"], "reason": "issuer-path-mismatch",
                          "tender_path": target["path"], "correction_path": path})
    else:
        target["closing"] = correction["closing"]
        target["applied"].append(correction["id"])
    return {"tenders": out, "unmatched": unmatched}


def group_check(parts, registry, window):
    """B22-1 A central ministry with a Delhi pin, a GNCTD host and a GNCTD branch correction stays outside Delhi."""
    count = delhi_buyers(parts["notices"], registry, window)
    hosted = hosted_buyer(parts["hosted"], registry)
    corrected = apply_correction(parts["tenders"], parts["correction"], registry)
    ministry = parts["hosted"]["id"]
    return {"count": count, "hosted": hosted, "corrected": corrected,
            "ministry_outside_delhi": any(o["notice"] == ministry for o in count["outside"])
            and ministry not in [i for ids in count["buyers"].values() for i in ids]
            and hosted["government"] != DELHI and bool(corrected["unmatched"])}
