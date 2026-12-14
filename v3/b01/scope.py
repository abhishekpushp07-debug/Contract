"""B01 group 4 controls: procurement type, solicitation stages, sales versus purchases, frameworks and scope table."""
from v3.b01.common import Rejected, digest, within

KINDS = ("works", "supplies", "services")


# B01.16 -----------------------------------------------------------------------------------------------
def classify_contract(contract):
    """B01.16 Classify by the principal obligation's scope clause; ancillary lines keep their own clause refs."""
    principal = [c for c in contract["clauses"] if c.get("principal")]
    if len(principal) != 1 or principal[0]["kind"] not in KINDS:
        raise Rejected("no-single-principal-obligation", contract=contract["contract_id"])
    main = principal[0]
    ancillary = [{"clause": c["clause"], "kind": c["kind"], "value": c.get("value")}
                 for c in contract["clauses"] if not c.get("principal")]
    return {"contract_id": contract["contract_id"], "class": main["kind"], "supporting_clause": main["clause"],
            "ancillary": sorted(ancillary, key=lambda a: a["clause"])}


# B01.17 -----------------------------------------------------------------------------------------------
def link_stages(stages):
    """B01.17 Link EOI/RFQ/RFP stages under one project; eligibility and windows stay keyed by stage ID."""
    projects, rules = {}, {}
    for stage in stages:
        if stage["stage_id"] in rules:
            raise Rejected("duplicate-stage", stage_id=stage["stage_id"])
        if not stage["window"]["open"] < stage["window"]["close"]:
            raise Rejected("bad-window", stage_id=stage["stage_id"])
        projects.setdefault(stage["project_id"], []).append(stage["stage_id"])
        rules[stage["stage_id"]] = {"type": stage["type"], "project_id": stage["project_id"],
                                    "eligibility": dict(stage["eligibility"]), "window": dict(stage["window"]),
                                    "follows": stage.get("follows")}
    for sid, rule in rules.items():
        if rule["follows"] and rules.get(rule["follows"], {}).get("project_id") != rule["project_id"]:
            raise Rejected("cross-project-link", stage_id=sid)
    return {"projects": {k: sorted(v) for k, v in projects.items()},
            "stages": {sid: dict(r, digest=digest(r)) for sid, r in sorted(rules.items())}}


# B01.18 -----------------------------------------------------------------------------------------------
def route_category(notice):
    """B01.18 Read who pays whom and who may bid; the title word 'tender' never decides the category."""
    if notice["payer"] != "government" and notice["payee"] == "government":
        return "disposal"
    if notice["participation"] != "open":
        return "restricted"
    return "procurement-open"


def procurement_totals(notices):
    totals = {"procurement-open": 0, "disposal": 0, "restricted": 0}
    for notice in notices:
        totals[route_category(notice)] += 1
    return totals


# B01.19 -----------------------------------------------------------------------------------------------
def framework(parent, calloffs):
    """B01.19 Call-offs attach by cited agreement number inside the parent term; the parent never changes."""
    frozen = {"agreement_no": parent["agreement_no"], "type": parent["type"], "term": dict(parent["term"]),
              "scope": parent["scope"]}
    attached, exceptions = [], []
    for order in calloffs:
        if order["agreement_no"] != parent["agreement_no"]:
            exceptions.append({"order_id": order["order_id"], "reason": "different-agreement"})
        elif not within(order["delivery"], parent["term"]["start"], parent["term"]["end"]):
            exceptions.append({"order_id": order["order_id"], "reason": "delivery-outside-term"})
        else:
            attached.append(order["order_id"])
    return {"parent": dict(frozen, digest=digest(frozen)), "attached": attached, "exceptions": exceptions}


# B01.20 -----------------------------------------------------------------------------------------------
def scope_table(version, rows):
    """B01.20 Versioned scope table: excluded rows need reasons, undecided rows stay out; claim from included rows."""
    families, seen = [], set()
    for row in rows:
        if row["family"] in seen:
            raise Rejected("duplicate-family", family=row["family"])
        seen.add(row["family"])
        included = row.get("included")
        if included is False and not (row.get("rationale") or "").strip():
            raise Rejected("excluded-without-reason", family=row["family"])
        if included is None:
            row = dict(row, included=False, decision="undecided", rationale="awaiting scope decision")
        else:
            row = dict(row, decision="included" if included else "excluded")
        families.append(row)
    included = sorted(r["family"] for r in families if r["decision"] == "included")
    claim = "Coverage claim: " + ", ".join(included) + "."
    return {"version": version, "families": families, "claim": claim,
            "outside_claim": sorted(r["family"] for r in families if r["decision"] != "included"),
            "undecided": sorted(r["family"] for r in families if r["decision"] == "undecided"),
            "digest": digest(families)}


# B01-4 ------------------------------------------------------------------------------------------------
def open_bid_count(notices, stages):
    """B01-4 Count verified bids open to any contractor; sales, seller-only and disputed stages stay outside."""
    counted, outside = [], {}
    for notice in notices:
        category = route_category(notice)
        stage = stages["stages"].get(notice.get("stage_id"), {})
        if category != "procurement-open":
            outside[notice["notice_id"]] = category
        elif not notice.get("verified"):
            outside[notice["notice_id"]] = "unverified"
        elif stage.get("eligibility", {}).get("disputed"):
            outside[notice["notice_id"]] = "disputed-stage"
        else:
            counted.append(notice["notice_id"])
    return {"open": len(counted), "counted": counted, "outside": dict(sorted(outside.items()))}
