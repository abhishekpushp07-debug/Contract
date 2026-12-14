"""B24 exit (offline): a government and a local route per jurisdiction, an island delivery, authorities and scripts."""
from rights import evaluate  # reuse the dated, per-action permission engine for route rights

from v3.b24 import bengal, islands, jharkhand, odisha, regional

JURISDICTIONS = ("AN", "JH", "OD", "WB")
KINDS = ("government", "local")


def verify_routes(routes, terms, at):
    """B24-exit A route counts only with current link and metadata rights and a dated public result for its area."""
    asks = [{"id": "%s--%s" % (r["resource"]["id"], action), "resource": r["resource"]["id"], "action": action, "at": at}
            for r in routes for action in ("link", "metadata")]
    report = evaluate({"snapshots": terms, "resources": [r["resource"] for r in routes], "requests": asks})
    decided = {d["id"]: d["status"] for d in report["decisions"]}
    out = {}
    for route in sorted(routes, key=lambda r: r["resource"]["id"]):
        rid = route["resource"]["id"]
        rights = {a: decided["%s--%s" % (rid, a)] for a in ("link", "metadata")}
        access = islands.qualify_route(route["trace"], area=route["jurisdiction"])
        ok = all(v == "allow" for v in rights.values()) and access["access"] == "verified"
        out.setdefault(route["jurisdiction"], {})[route["kind"]] = {
            "route": rid, "rights": rights, "access": access["access"], "reason": access["reason"],
            "evidence": access.get("evidence"), "status": "verified" if ok else "unverified"}
    return out


def run(fx):
    """B24-exit Combine routes, an island delivery example, distinct authorities and preserved scripts."""
    routes = verify_routes(fx["routes"], fx["terms"], fx["at"])
    gaps = ["%s/%s" % (j, k) for j in JURISDICTIONS for k in KINDS
            if routes.get(j, {}).get(k, {}).get("status") != "verified"]
    supply = islands.read_supply_schedule(fx["supply_table"])
    island = [regional.assign_island(n, fx["islands"]) for n in fx["island_notices"]]
    roster = jharkhand.build_roster(fx["jh_candidates"], fx["jh_parents"])
    joined = bengal.join_copies(fx["wb_signed"], fx["wb_copies"])
    language = bengal.merge_language_copies(fx["wb_language"])
    annexure = odisha.transcribe_annexure(fx["od_annexure"])
    authorities = {"jh_roster": [b["id"] for b in roster["roster"]], "jh_outside": [b["id"] for b in roster["excluded"]],
                   "wb_buyers": joined["buyers"]}
    scripts = {"bn": sorted({f["printed"] for c in language for f in c["files"] if f["lang"] == "bn"}),
               "or": annexure["source_glyphs"]}
    delivered = [r for r in island if r["status"] == "assigned"]
    problems = list(gaps)
    if not delivered or not supply["consignments"]:
        problems.append("island-delivery-example")
    if len(joined["buyers"]) < 2 or not authorities["jh_outside"]:
        problems.append("authorities-collapsed")
    if not scripts["bn"] or "ODIA" not in annexure["scripts"]:
        problems.append("scripts-lost")
    return {"routes": routes, "gaps": gaps,
            "island_delivery": {"schedule": [(r["consignment"], r["deliver_to"], r["island"], r["ship_from"])
                                             for r in supply["consignments"]],
                                "assigned": [(r["ref"], r["island"]) for r in delivered],
                                "unresolved": [r["ref"] for r in island if r["status"] == "unresolved"]},
            "authorities": authorities, "scripts": scripts, "problems": problems,
            "status": "offline-verified" if not problems else "incomplete"}
