"""B09 group 2 controls: Coal India registers, NMDC and steel boards, works versus sales, sites and e-auctions."""
import re

from taxonomy.rules import path as category_path  # reuse the repository's works/goods/services category chain

from v3.b09.common import Rejected, comparison, decide


def _rows(snapshot):
    if not snapshot.get("date"):
        raise Rejected("undated-snapshot", issuer=snapshot["issuer"])
    return {(r["issuer"], comparison(r["reference"]), r["lot"]): r for r in snapshot["rows"]}


def compare_registers(group, subsidiaries):
    """B09.06 Compare the group register with each subsidiary register by issuer, reference and lot; keep both misses."""
    grouped = _rows(group)
    own = {}
    for snap in subsidiaries:
        for key, row in _rows(snap).items():
            if row["issuer"] != snap["issuer"]:
                raise Rejected("issuer-mismatch", snapshot=snap["issuer"], issuer=row["issuer"])
            own[key] = row
    fmt = lambda k: "%s|%s|lot %s" % k  # noqa: E731
    sub_only = {}
    for k in sorted(set(own) - set(grouped)):
        sub_only.setdefault(k[0], []).append(fmt(k))
    return {"group_date": group["date"], "subsidiary_dates": {s["issuer"]: s["date"] for s in subsidiaries},
            "matched": sorted(fmt(k) for k in set(grouped) & set(own)),
            "group_only": sorted(fmt(k) for k in set(grouped) - set(own)),
            "subsidiary_only": sub_only,
            "visible_misses": sum(len(v) for v in sub_only.values())}


def board_coverage(boards, register, terms, samples, at):
    """B09.07 Credit verified listings per board only after its own access decision and dated sample."""
    rights = decide(terms, boards, "metadata", at)
    per, credited = {}, {}
    for b in boards:
        sample = samples.get(b["id"])
        if sample is not None and not sample.get("date"):
            raise Rejected("undated-sample", board=b["id"])
        for listing in (sample or {}).get("listings", []):
            if listing["issuer"] != b["enterprise"]:
                raise Rejected("cross-board-listing", board=b["id"], ref=listing["ref"], issuer=listing["issuer"])
        access = rights[b["id"]]
        if not register.get(b["id"], {}).get("available", False):
            reason = "board-unavailable"
        elif access["status"] != "allow":
            reason = "access-" + access["status"]
        elif sample is None:
            reason = "no-dated-sample"
        else:
            reason = None
        count = len(sample["listings"]) if reason is None else 0
        per[b["id"]] = {"enterprise": b["enterprise"], "sector": b["sector"], "access": access["reason"],
                        "sample_date": sample["date"] if sample else None, "verified_listings": count,
                        "credit": "verified" if reason is None else "none", "reason": reason}
        if reason is None:
            credited[b["enterprise"]] = credited.get(b["enterprise"], 0) + count
    sectors = {}
    for b in boards:
        sectors.setdefault(b["sector"], {})[b["enterprise"]] = credited.get(b["enterprise"], 0)
    return {"boards": per, "credited": credited, "by_sector": sectors,
            "uncredited": sorted(b["id"] for b in boards if per[b["id"]]["credit"] == "none")}


ROAD = re.compile(r"\b(?:repair|repairs|maintenance|construction|strengthening)\b.*\b(?:haul|approach|access)?\s*roads?\b",
                  re.I)
MINERAL = re.compile(r"\b(?:sale|e-auction|auction)\b.*\b(?:coal|ore|fines|lumps|pellets)\b", re.I)
PAYER = {"enterprise": "enterprise-pays", "bidder": "enterprise-receives"}


def _direction(notice_id, payment):
    if not payment or payment.get("payer") not in PAYER or not payment.get("clause"):
        raise Rejected("payment-direction-unstated", notice=notice_id)
    return PAYER[payment["payer"]]


def classify_mining_notice(notice):
    """B09.08 Classify from scope and payment direction with its clause; the neighbouring listing never decides."""
    flow = _direction(notice["id"], notice.get("payment"))
    scope = notice["scope"]
    if flow == "enterprise-receives":
        if not MINERAL.search(scope):
            raise Rejected("direction-scope-conflict", notice=notice["id"])
        kind, category = "sale", None
    elif MINERAL.search(scope):
        raise Rejected("direction-scope-conflict", notice=notice["id"])
    elif ROAD.search(scope):
        kind, category = "works", category_path("road", "T2")
    else:
        kind, category = "unclassified", None
    return {"id": notice["id"], "kind": kind, "category": category, "procurement": flow == "enterprise-pays",
            "basis": notice["payment"]["clause"], "listed_on": notice["listed_on"]}


ROLES = {"mine", "plant", "washery", "siding"}


def site_rows(contract):
    """B09.09 One row per named site from the scope annexure; the corporate address stays a separate field."""
    if not contract.get("annexure"):
        raise Rejected("no-site-annexure", contract=contract["id"])
    rows = []
    for n, line in enumerate(contract["annexure"], 1):
        label, role, name, district = [p.strip() for p in line.split("|")]
        if role.lower() not in ROLES:
            raise Rejected("unknown-site-role", contract=contract["id"], role=role)
        rows.append({"site": label, "role": role.lower(), "name": name, "district": district or None,
                     "status": "cited" if district else "district-unstated", "source": "annexure line %d" % n})
    return {"contract": contract["id"], "sites": rows, "hq": dict(contract["hq"]),
            "worksite_districts": sorted({r["district"] for r in rows if r["district"]}),
            "by_role": {role: [r["name"] for r in rows if r["role"] == role] for role in sorted({r["role"] for r in rows})}}


def auction_direction(auctions):
    """B09.10 Outbound sales are kept apart; only auctions where the enterprise pays count as purchases."""
    rows = {}
    for a in auctions:
        flow = _direction(a["id"], a.get("terms"))
        rows[a["id"]] = {"goods": a["goods"], "direction": "purchase" if flow == "enterprise-pays" else "outbound-sale",
                         "basis": a["terms"]["clause"]}
    return {"auctions": rows, "purchase_count": sum(r["direction"] == "purchase" for r in rows.values()),
            "purchases": sorted(k for k, r in rows.items() if r["direction"] == "purchase"),
            "sales": sorted(k for k, r in rows.items() if r["direction"] == "outbound-sale")}


def mining_board_view(group, subsidiaries, notices, contracts, auctions):
    """B09-2 A mineral sale listed beside works never enters the works or purchase counts of the enterprise."""
    registers = compare_registers(group, subsidiaries)
    read = {n["id"]: classify_mining_notice(n) for n in notices}
    works = sorted(k for k, v in read.items() if v["kind"] == "works")
    sales = sorted(k for k, v in read.items() if v["kind"] == "sale")
    sites = {c["id"]: site_rows(c)["worksite_districts"] for c in contracts if c["id"] in works}
    auction = auction_direction(auctions)
    return {"works": works, "sales": sorted(sales + auction["sales"]), "sites": sites,
            "procurement_count": len(works) + auction["purchase_count"],
            "register_misses": registers["subsidiary_only"]}
