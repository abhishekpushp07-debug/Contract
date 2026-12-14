"""B28 exit (offline): four state directories and local channels, then the 28-state and eight-UT reconciliation."""
from rights import evaluate  # reuse the dated, per-action permission engine for route rights

from v3.b28 import india, manipur, mizoram, nagaland, tripura

STATES = ("MN", "MZ", "NL", "TR")
KINDS = ("directory", "local")


def route_rights(routes, terms, at):
    """B28-exit A route counts only with current link and metadata grants."""
    asks = [{"id": "%s--%s" % (r["resource"]["id"], a), "resource": r["resource"]["id"], "action": a, "at": at}
            for r in routes for a in ("link", "metadata")]
    report = evaluate({"snapshots": terms, "resources": [r["resource"] for r in routes], "requests": asks})
    decided = {d["id"]: d["status"] for d in report["decisions"]}
    table = {}
    for r in routes:
        table.setdefault(r["state"], {})[r["kind"]] = {a: decided["%s--%s" % (r["resource"]["id"], a)]
                                                       for a in ("link", "metadata")}
    return table


def local_evidence(fx):
    """B28-exit Notices each state's local channel yields through its group control."""
    mn = fx["mn"]
    view = manipur.department_view(mn["routes"], mn["records"], mn["window"])
    civic = manipur.civic_index(mn["civic"], mn["municipalities"], mn["checks"])
    sample = mizoram.admit_to_sample(fx["mz"]["notices"])
    boards = nagaland.inventory_boards(fx["nl"]["boards"])
    scans = nagaland.read_scans(fx["nl"]["scans"])
    notice = tripura.confirm_from_notice(fx["tr"]["notice"], fx["tr"]["summary"], fx["tr"]["observed_at"])
    return {"MN": {"notices": len(view["visible"]) + len(civic["index"]), "detail": "department and civic notices"},
            "MZ": {"notices": sample["count"], "detail": "admitted invitations"},
            "NL": {"notices": len(scans["read"]) + len(scans["review_queue"]),
                   "detail": "%d boards inventoried" % boards["count"]},
            "TR": {"notices": 1 if notice["issuing_office"] else 0, "detail": notice["issuing_office"]}}


def run(fx):
    """B28-exit Verify four directories and local channels, then reconcile 28 states and eight UTs before any India-wide claim."""
    rights = route_rights(fx["routes"], fx["terms"], fx["at"])
    local = local_evidence(fx)
    states = {}
    for st in STATES:
        granted = all(v == "allow" for kind in KINDS for v in rights[st][kind].values())
        ok = granted and local[st]["notices"] > 0
        states[st] = {"rights": rights[st], "local_notices": local[st]["notices"], "local_detail": local[st]["detail"],
                      "status": "verified" if ok else "unverified"}
    unverified = [st for st in STATES if states[st]["status"] != "verified"]
    rec = india.reconcile_india(fx["master"], fx["states_ref"], fx["uts_ref"])
    named_gaps = ["unverified-state:" + st for st in unverified] + rec["gaps"]
    measured = [code for code in rec["measured"] if code not in unverified]
    return {"states": states, "unverified": unverified,
            "reconciliation": {"rows": rec["rows"], "states": rec["states"], "uts": rec["uts"], "status": rec["status"]},
            "measured": measured, "measured_count": len(measured), "named_gaps": named_gaps,
            "india_statement": "permitted-offline" if not named_gaps else "withheld",
            "status": "offline-verified" if not named_gaps else "incomplete"}
