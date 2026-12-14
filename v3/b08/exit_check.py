"""B08 exit (offline): a direct NHAI chain, a separate IHMCL case, an issuer-only change, an annulment, one other authority."""
from v3.b08 import airwater as W
from v3.b08 import corridors as C
from v3.b08 import nhai as N
from v3.b08 import roads as R
from v3.b08 import urban as U


def exit_check(attribution, chain, bid, ihmcl_rfp, change, archive, other):
    """B08-exit Verify each leg from its own evidence and withhold geography or channel claims that do not reconcile."""
    nits, edition, signatures = attribution
    who = N.attribute_issuers(nits, edition, signatures)
    offices, links, corridor = chain
    tree = R.corridor_roles(offices, links, corridor, [])["office_chain"]
    notice, target = bid
    joined = R.join_bid_link(notice, target)
    direct = who["nits"]["NIT-NHAI-1"]
    direct_ok = (direct["issuer"] == "LEGAL-NHAI" and direct["office"] in tree and tree[direct["office"]][-1] ==
                 "NHAI-HQ" and joined["transaction_verified"] and notice["issuer"] == direct["office"])
    sub = who["nits"]["NIT-IHMCL-1"]
    rfp, clause, channels, postings = ihmcl_rfp
    roles = N.channel_roles(rfp, clause, channels)
    checks_ = N.route_checks(roles, postings)
    ihmcl_ok = sub["issuer"] == "LEGAL-IHMCL" and who["separately_evidenced"] and \
        roles["amendment"]["host"] != roles["submission"]["host"]
    record, corrigendum, copies = change
    moved = C.join_corrigendum(record, corrigendum, copies)
    portal_values = {c["submission_end"] for c in copies}
    issuer_only = (moved["current"] == corrigendum["after"] and moved["current"] not in portal_values and
                   corrigendum["issuer"] == sub["issuer"])
    rows, annulled, window_end = archive
    review = C.archive_review(annulled, rows, window_end)
    query, notices, terms, at, first, candidate, hosts = other
    airport = W.resolve_airport_notice(query, notices, terms, at)
    second = U.accept_second_example(first, candidate, hosts)
    other_ok = second["issuer"] not in ("LEGAL-NHAI", "LEGAL-IHMCL") and second["reference"] == airport["tender_id"]
    checks = {"direct_nhai_chain": direct_ok, "separate_ihmcl": ihmcl_ok, "issuer_only_change": issuer_only,
              "post_close_annulment": review["status"] == "annulment-after-close",
              "other_transport_authority": other_ok,
              "no_substitution": direct["evidence"] != sub["evidence"] and direct["portal_id"] != record["tender_id"]}
    withheld = []
    if airport["district"] is None:
        withheld.append("geography:%s:district" % airport["tender_id"])
    if not ihmcl_ok:
        withheld += ["channel:IHMCL", "channel:%s" % record["tender_id"]]
    if not checks["post_close_annulment"]:
        withheld.append("channel:%s:outcome" % annulled)
    return {"checks": checks, "offline_pass": all(checks.values()),
            "direct": {"portal_id": direct["portal_id"], "office": direct["office"],
                       "chain": tree.get(direct["office"]), "tender_id": joined["tender_id"]},
            "ihmcl": {"issuer": sub["issuer"], "amendment_host": roles["amendment"]["host"],
                      "submission_host": roles["submission"]["host"], "amendments": checks_["amendment_check"]["found"]},
            "change": {"tender_id": moved["tender_id"], "from": record["submission_end"], "to": moved["current"],
                       "stale_portal": len(moved["stale_portal"])},
            "annulment": {"tender_id": annulled, "close": review["close"], "outcome": review["outcome"]},
            "other": {"issuer": second["issuer"], "tender_id": airport["tender_id"], "district": airport["district"]},
            "rollback": {"withheld": sorted(withheld)}}
