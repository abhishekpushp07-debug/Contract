"""B28 group 1 (Manipur): route health apart from provenance, works invitations, PHED vs clinical, civic index, extensions."""
import re

from v3.b28.common import Rejected, day, fold, moment, ref_key

WATER = ("water supply", "pipeline", "pump house", "overhead tank", "treatment plant")
CLINICAL = ("medicine", "surgical", "diagnostic", "reagent", "drug")


# ---------------------------------------------------------------- B28.01
def department_view(routes, records, window):
    """B28.01 Route health is its own table; a record is shown from its own verified department evidence."""
    health = {r["route"]: {"kind": r["kind"], "status": r["status"], "checked_at": r["checked_at"]}
              for r in routes if r["window"] == window}
    visible, held = [], []
    for rec in sorted(records, key=lambda r: r["id"]):
        ev = rec["evidence"]
        if ev["route"] not in health:
            raise Rejected("evidence-route-unknown", record=rec["id"], route=ev["route"])
        if ev["verified"] and health[ev["route"]]["kind"] == "department":
            visible.append({"id": rec["id"], "department": rec["department"], "ref": ref_key(rec["ref"]),
                            "evidence_url": ev["url"], "observed_at": ev["observed_at"]})
        else:
            held.append({"id": rec["id"], "reason": "not-independently-verified", "evidence_url": ev["url"]})
    statewide = sorted(k for k, v in health.items() if v["kind"] == "statewide")
    return {"window": window, "route_health": health, "visible": visible, "held": held,
            "statewide": {k: health[k]["status"] for k in statewide}}


# ---------------------------------------------------------------- B28.02
DIVISION = re.compile(r"Executive Engineer,\s*([^,]*Division[^,]*)")


def read_works_invitation(invitation, state_lookup=None):
    """B28.02 Division from the invitation header and sites from its schedule; the state lookup only cross-refers."""
    ref = ref_key(invitation["ref"])
    match = DIVISION.search(invitation["header"])
    if not match:
        raise Rejected("division-missing", ref=ref)
    sites = [{"sl": row["sl"], "site": row["site"], "district": row["district"]} for row in invitation["schedule"]
             if row.get("site")]
    if len(sites) != len(invitation["schedule"]):
        raise Rejected("schedule-site-missing", ref=ref)
    src = invitation["source"]
    if not src.get("issued_on") or not src.get("local"):
        raise Rejected("local-source-undated", ref=ref)
    day(src["issued_on"])
    cross = None
    if state_lookup is not None and ref_key(state_lookup["ref"]) == ref:
        cross = state_lookup["state_tender_id"]
    return {"ref": ref, "division": match.group(1).strip(), "sites": sites,
            "source": {"url": src["url"], "issued_on": src["issued_on"], "observed_at": src["observed_at"]},
            "state_cross_ref": cross, "state_lookup": "matched" if cross else "unavailable"}


# ---------------------------------------------------------------- B28.03
def _category(service):
    text = fold(service)
    water = any(w in text for w in WATER)
    clinical = any(w in text for w in CLINICAL)
    return "water" if water and not clinical else "clinical" if clinical and not water else None


def classify_health(orders, offices):
    """B28.03 Department code from the office register and category from the purchased service; headings are ignored."""
    rows, groups = [], {"water": [], "clinical": [], "review": []}
    expected = {"PHED": "water", "HFW": "clinical"}
    for order in sorted(orders, key=lambda o: o["id"]):
        office = offices.get(order["office"])
        if office is None:
            raise Rejected("office-unknown", order=order["id"], office=order["office"])
        category = _category(order["service"])
        bucket = category if category and expected.get(office["dept_code"]) == category else "review"
        rows.append({"id": order["id"], "ref": ref_key(order["ref"]), "office": order["office"],
                     "dept_code": office["dept_code"], "category": category, "group": bucket})
        groups[bucket].append(order["id"])
    return {"rows": rows, "groups": groups}


# ---------------------------------------------------------------- B28.04
def civic_index(notices, municipalities, checks):
    """B28.04 Index district-hosted civic notices under the signing municipality and reference; checks stay apart."""
    index, unresolved = {}, []
    for n in sorted(notices, key=lambda n: n["id"]):
        body = municipalities.get(n["signature"]["office"])
        if body is None:
            unresolved.append({"id": n["id"], "reason": "signatory-not-in-municipal-register",
                               "signed_by": n["signature"]["office"]})
            continue
        key = "%s|%s" % (body, ref_key(n["ref"]))
        if key in index:
            raise Rejected("civic-key-repeated", key=key, notice=n["id"])
        index[key] = {"id": n["id"], "municipality": body, "hosted_on": n["board"], "url": n["url"],
                      "availability": "available" if n["verified_on_board"] else "unverified",
                      "verified_at": n["verified_at"]}
    return {"index": index, "unresolved": unresolved,
            "checks": {k: checks[k]["status"] for k in sorted(checks)}}


# ---------------------------------------------------------------- B28.05
def apply_local_extensions(bids, extensions, state_feed):
    """B28.05 Extensions bind on (district, issuer, normalised number); the state amendment route is reported separately."""
    held = {}
    for b in bids:
        key = (b["district"], b["issuer"], ref_key(b["bid_no"]))
        held[key] = {"district": b["district"], "issuer": b["issuer"], "bid_no": ref_key(b["bid_no"]),
                     "deadline": b["deadline"], "history": [], "source": b["source"]}
    log, review = [], []
    for ext in sorted(extensions, key=lambda e: (e["issued_on"], e["id"])):
        bid = held.get((ext["district"], ext["issuer"], ref_key(ext["bid_no"])))
        if bid is None:
            review.append({"id": ext["id"], "reason": "no-matching-district-bid"})
            continue
        if moment(ext["new_deadline"]) <= moment(bid["deadline"]):
            review.append({"id": ext["id"], "reason": "not-an-extension"})
            continue
        bid["history"].append({"from": bid["deadline"], "to": ext["new_deadline"], "by": ext["id"]})
        bid["deadline"] = ext["new_deadline"]
        log.append({"extension": ext["id"], "bid_no": bid["bid_no"], "district": bid["district"],
                    "channel_observed": ext["channel"], "url": ext["url"], "issued_on": ext["issued_on"]})
    coverage = "checked" if state_feed["status"] == "available" else "unresolved"
    return {"bids": [held[k] for k in sorted(held)], "amendment_log": log, "review": review,
            "statewide_amendment_coverage": {"route": state_feed["route"], "status": coverage}}


# ---------------------------------------------------------------- B28-1
def group_check(fx):
    """B28-1 With every statewide route down, district and department notices stay available from their own sources."""
    view = department_view(fx["routes"], fx["records"], fx["window"])
    works = read_works_invitation(fx["invitation"], fx["state_lookup"])
    civic = civic_index(fx["civic"], fx["municipalities"], fx["checks"])
    ext = apply_local_extensions(fx["bids"], fx["extensions"], fx["state_feed"])
    available = sorted([v["id"] for v in view["visible"]] + [c["id"] for c in civic["index"].values()
                                                             if c["availability"] == "available"])
    state_gaps = sorted([k for k, v in view["statewide"].items() if v != "available"]
                        + (["state_register"] if civic["checks"]["state_register"] != "ok" else [])
                        + (["MN-STATE-AMEND"] if ext["statewide_amendment_coverage"]["status"] != "checked" else []))
    return {"available": available, "works": {"division": works["division"], "sites": len(works["sites"])},
            "district_deadlines": {b["district"]: b["deadline"] for b in ext["bids"]},
            "state_gaps": state_gaps, "statewide": view["statewide"], "state_lookup": works["state_lookup"],
            "state_register": civic["checks"]["state_register"],
            "amendment_coverage": ext["statewide_amendment_coverage"]["status"]}
