"""B09 group 4 controls: oil and gas routes, vendor panels, refinery packages, framework terms and shared platforms."""
import re

from values import normalize  # reuse the repository's amount and rate reader (lakh and crore included)

from v3.b09.common import Rejected, comparison, decide, scoped_key


def oil_routes(companies, terms, checks, at):
    """B09.16 Each company's route keeps its own access basis and last successful check; no board vouches for another."""
    urls = {}
    for c in companies:
        if c["url"] in urls:
            raise Rejected("route-shared", url=c["url"], companies=[urls[c["url"]], c["id"]])
        urls[c["url"]] = c["id"]
    rights = decide(terms, companies, "metadata", at)
    out = {}
    for c in companies:
        access = rights[c["id"]]
        last = checks.get(c["id"], {}).get("last_success")
        if access["status"] != "allow":
            status = access["status"]
        else:
            status = "verified" if last else "unchecked"
        out[c["id"]] = {"url": c["url"], "access_basis": access["snapshot"], "access": access["reason"],
                        "last_success": last, "status": status}
    return {"routes": out, "verified": sorted(k for k, v in out.items() if v["status"] == "verified")}


PANEL = re.compile(r"\b(?:empanelment|enlistment|vendor registration|registration of vendors|pre-qualification)\b",
                   re.I)
INDICATIVE = re.compile(r"[Ii]ndicative value of future orders:\s*(INR [0-9.,]+(?: crore| lakh)?)")


def _estimate(doc):
    return normalize(doc["estimate"], "estimate", "en-IN")["amount"] if doc.get("estimate") else None


def document_purpose(docs):
    """B09.17 A vendor panel stays qualification until a purchase is issued; future-order values stay indicative."""
    out = {}
    for d in docs:
        if not d.get("purpose"):
            raise Rejected("purpose-unstated", document=d["id"])
        hint = INDICATIVE.search(d.get("text", ""))
        value = normalize(hint.group(1), "amount", "en-IN")["amount"] if hint else None
        if d.get("purchase_order"):
            kind = "purchase"
        elif PANEL.search(d["purpose"]):
            kind = "qualification"
        else:
            raise Rejected("purpose-unclassified", document=d["id"])
        out[d["id"]] = {"type": kind, "mechanism": d["mechanism"], "panel": d.get("panel_ref"),
                        "indicative_future_orders": value, "estimate": _estimate(d) if kind == "purchase" else None,
                        "purchase_opportunity": kind == "purchase"}
    return {"documents": out, "purchases": sorted(k for k, v in out.items() if v["purchase_opportunity"])}


COVER = {"refinery": re.compile(r"Refinery:\s*([^|]+?)\s*\|"), "unit": re.compile(r"Process unit:\s*([^|]+?)\s*\|"),
         "package": re.compile(r"Package:\s*([A-Z0-9-]+)"), "work": re.compile(r"Work:\s*([^|]+?)\s*$")}


def refinery_packages(covers, schedules):
    """B09.18 Read refinery, unit and package off the cover and require the schedule with the same package and scope."""
    out = {}
    for c in covers:
        got = {k: (m.group(1) if (m := rx.search(c["text"])) else None) for k, rx in COVER.items()}
        if None in got.values():
            raise Rejected("cover-field-missing", cover=c["id"], fields=sorted(k for k, v in got.items() if v is None))
        sched = schedules.get(got["package"])
        if sched is None:
            raise Rejected("no-matching-schedule", package=got["package"])
        if comparison(sched["work"]).lower() != comparison(got["work"]).lower():
            raise Rejected("schedule-scope-mismatch", package=got["package"])
        out[got["package"]] = {"refinery": got["refinery"], "unit": got["unit"], "scope": comparison(got["work"]),
                               "schedule": sched["ref"], "items": sched["items"], "cover": c["id"]}
    return out


MINIMUM = re.compile(r"minimum (?:guaranteed )?(?:order )?quantity of ([0-9,]+) ([a-z]+)", re.I)


def framework_terms(agreement):
    """B09.19 Rates, ceiling and commitment are separate; only an explicit minimum clause fills the commitment."""
    ceiling = normalize(agreement["ceiling"], "amount", "en-IN")
    if ceiling["state"] != "number":
        raise Rejected("ceiling-unreadable", agreement=agreement["id"])
    rates = []
    for r in agreement["rates"]:
        read = normalize(r["rate"], "rate", "en-IN")
        if read["state"] != "number":
            raise Rejected("rate-unreadable", agreement=agreement["id"], item=r["item"])
        rates.append({"item": r["item"], "rate": read["amount"], "per": r["unit"]})
    found = [(c, m) for c in agreement["clauses"] if (m := MINIMUM.search(c))]
    committed = {"quantity": int(found[0][1].group(1).replace(",", "")), "unit": found[0][1].group(2),
                 "basis": found[0][0]} if found else None
    return {"agreement": agreement["id"], "rates": rates, "ceiling": ceiling["amount"], "committed": committed,
            "guaranteed_value": None, "commitment": "explicit-minimum" if committed else "none"}


def tenant_scopes(platform, tenants, terms, observations, plans, at):
    """B09.20 Rights and observation histories are keyed by platform, tenant and route and checked before each plan."""
    items = [{"id": "%s-%s" % (t["id"], r), "url": t["url"] + r + "/", "owner": t["owner"]}
             for t in tenants for r in t["routes"]]
    rights = decide(terms, items, "metadata", at)
    history = {}
    for o in observations:
        if not o.get("tenant") or not o.get("route"):
            raise Rejected("unscoped-observation", observation=o["id"])
        history.setdefault((o["platform"], o["tenant"], o["route"]), []).append(o["date"])
    scopes = {}
    for t in tenants:
        for route in t["routes"]:
            key = (platform, t["id"], route)
            decision = rights["%s-%s" % (t["id"], route)]
            scopes["%s|%s|%s" % key] = {"key": scoped_key("b09-scope", *key), "decision": decision["status"],
                                        "reason": decision["reason"], "basis": decision["snapshot"],
                                        "history": sorted(history.get(key, []))}
    planned = {}
    for p in plans:
        scope = scopes.get("%s|%s|%s" % (platform, p["tenant"], p["route"]))
        planned["%s|%s" % (p["tenant"], p["route"])] = (
            "refused:unknown-scope" if scope is None else
            "allowed" if scope["decision"] == "allow" else "refused:rights-" + scope["decision"])
    return {"scopes": scopes, "plans": planned}


def panel_view(docs, covers, schedules, agreement, platform_inputs):
    """B09-4 On a shared platform, a vendor panel keeps its qualification type next to packages and frameworks."""
    purpose = document_purpose(docs)
    packages = refinery_packages(covers, schedules)
    frame = framework_terms(agreement)
    scopes = tenant_scopes(*platform_inputs)
    return {"documents": {k: {"type": v["type"], "indicative_value": v["indicative_future_orders"]}
                          for k, v in purpose["documents"].items()},
            "purchase_count": len(purpose["purchases"]) + len(packages),
            "packages": sorted(packages), "framework_commitment": frame["commitment"],
            "plans": scopes["plans"]}
