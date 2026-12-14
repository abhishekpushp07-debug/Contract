"""B25 group 4 (Goa): state department totals, works divisions, water agency buyers, district channels, corrigenda."""
from v3.b25.common import Rejected, party, ref_key

STATE_CONTROL = "state"
TOURISM_WORDS = ("tourism", "tourist", "promenade", "beach")
MATCH_FIELDS = ("issuer", "ref", "lot")


def department_total(directory, roster):
    """B25.16 Count state departments only after each directory entry joins its controlling authority."""
    state, outside, held = [], [], []
    for entry in directory:
        try:
            body = party(entry["name"], roster, "roster-entry")
        except Rejected as err:
            held.append({"name": entry["name"], "reason": err.reason})
            continue
        row = {"id": body["id"], "control": body["control"]}
        (state if body["control"] == STATE_CONTROL else outside).append(row)
    return {"state_departments": sorted(r["id"] for r in state), "state_total": len(state),
            "outside_state": sorted(outside, key=lambda r: r["id"]), "held": held}


def works_division(notice, divisions, places):
    """B25.17 The inviting engineer's division is read from the notice; coastal place names only fill the site list."""
    division = party(notice.get("inviting"), divisions, "inviting-division")
    text = notice["description"].casefold()
    sites = [{"name": name, "place": info["id"], "district": info["district"]}
             for name, info in sorted(places.items()) if name.casefold() in text]
    return {"notice": notice["id"], "division": division["id"], "department": division["department"],
            "sites": sites}


def agency_project(order, roster):
    """B25.18 The named purchaser is the buyer; purpose and beneficiary are classified in their own fields."""
    buyer = party(order.get("purchaser"), roster, "purchaser")
    beneficiary = party(order["beneficiary"], roster, "beneficiary") if order.get("beneficiary") else None
    purpose = order["purpose"].casefold()
    return {"order": order["id"], "buyer": buyer["id"], "buyer_kind": buyer["kind"],
            "beneficiary": beneficiary["id"] if beneficiary else None,
            "purpose_class": "tourism-infrastructure" if any(w in purpose for w in TOURISM_WORDS) else "other"}


def district_coverage(samples, observations, channels):
    """B25.19 Each Goa district row needs a dated observation of its own channel showing its sampled notice."""
    for obs in observations:
        if not obs.get("observed_on"):
            raise Rejected("undated-observation", channel=obs["channel"])
        if obs["channel"] not in channels.values():
            raise Rejected("unknown-channel", channel=obs["channel"])
    rows = {}
    for district, channel in sorted(channels.items()):
        mine = sorted(s["notice"] for s in samples if s["district"] == district)
        own = [o for o in observations if o["channel"] == channel]
        found = [n for n in mine if any(n in o["notices"] for o in own)]
        elsewhere = [n for n in mine if n not in found and any(n in o["notices"] for o in observations)]
        rows[district] = {"channel": channel, "samples": mine, "found": found, "found_elsewhere": elsewhere,
                          "observed_on": max((o["observed_on"] for o in own), default=None),
                          "status": "verified" if mine and found == mine else "unverified"}
    return rows


def apply_corrigendum(parent, corrigendum, documents):
    """B25.20 Apply a correction only when its linked document has the parent's issuer, reference and lot."""
    target = documents.get(corrigendum["link"])
    if target is None:
        raise Rejected("dangling-correction-link", corrigendum=corrigendum["id"])
    mismatch = [f for f in MATCH_FIELDS
                if (ref_key(target[f]) if f == "ref" else target[f]) != (ref_key(parent[f]) if f == "ref" else parent[f])]
    terms = dict(parent["terms"])
    if mismatch:
        return {"parent": parent["ref"], "corrigendum": corrigendum["id"], "applied": False,
                "mismatch": mismatch, "target_ref": target["ref"], "terms": terms}
    unknown = sorted(set(corrigendum["changes"]) - set(terms))
    if unknown:
        raise Rejected("unknown-term", corrigendum=corrigendum["id"], fields=unknown)
    terms.update(corrigendum["changes"])
    return {"parent": parent["ref"], "corrigendum": corrigendum["id"], "applied": True, "mismatch": [],
            "target_ref": target["ref"], "terms": terms}
