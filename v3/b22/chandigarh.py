"""B22 group 2 (Chandigarh): route coverage by parent, signed UT offices, the corporation sample, beneficiaries
and issuer-exact extensions."""
from v3.b22.common import Rejected, comparison, find, fold, government, in_window

UT = "gov:CH"
CORPORATION = "gov:MCC"


def ut_route_coverage(results, matches, register, registry, window):
    """B22.06 UT coverage counts only UT-parent offices with a dated in-window match; other parents add nothing."""
    by_parent, parent_of, excluded = {}, {}, []
    for r in sorted(results, key=lambda r: r["id"]):
        gov = government(registry, r["office"])["government"]
        parent_of[r["id"]] = gov
        by_parent.setdefault(gov, []).append(r["id"])
        if gov != UT:
            excluded.append({"result": r["id"], "government": gov, "reason": "parent-not-ut"})
    covered, unusable = set(), []
    for m in sorted(matches, key=lambda m: m["result"]):
        if parent_of.get(m["result"]) != UT:
            unusable.append({"result": m["result"], "reason": "parent-not-ut"})
        elif not m["observed_on"]:
            unusable.append({"result": m["result"], "reason": "undated-match"})
        elif not in_window(m["observed_on"], window):
            unusable.append({"result": m["result"], "reason": "outside-window"})
        elif m["office"] not in register:
            unusable.append({"result": m["result"], "reason": "office-not-in-ut-register"})
        else:
            covered.add(m["office"])
    return {"by_parent": by_parent, "covered": sorted(covered), "coverage": f"{len(covered)}/{len(register)}",
            "excluded": excluded, "unusable_matches": unusable}


def ut_contracting_office(invitation, offices, registry):
    """B22.07 Map the signed officer and department pair to the UT office register; the postal city is never read."""
    sig = invitation.get("signature", {})
    if not sig.get("department"):
        raise Rejected("no-signing-department", invitation=invitation["id"])
    if not sig.get("officer"):
        raise Rejected("no-contracting-officer", invitation=invitation["id"])
    hits = [o["office"] for o in offices
            if fold(o["officer"]) == fold(sig["officer"]) and fold(o["department"]) == fold(sig["department"])]
    if len(hits) != 1:
        raise Rejected("pair-not-in-ut-register", invitation=invitation["id"], officer=sig["officer"],
                       department=sig["department"])
    return {"office": hits[0], "government": government(registry, hits[0])["government"],
            "officer": sig["officer"], "department": sig["department"]}


def ut_contracting_offices(invitations, offices, registry):
    out = {}
    for inv in sorted(invitations, key=lambda i: i["id"]):
        try:
            out[inv["id"]] = dict(ut_contracting_office(inv, offices, registry), status="resolved")
        except Rejected as exc:
            out[inv["id"]] = {"status": "rejected", "reason": exc.reason}
        out[inv["id"]]["address"] = inv["address"]
    return out


def municipal_sample(items, registry):
    """B22.08 The corporation sample follows the issuer and links UT-portal copies by original reference."""
    municipal, ut_works, other = {}, [], []
    for item in sorted(items, key=lambda i: i["id"]):
        gov = government(registry, item["issuer"])["government"]
        if gov == CORPORATION:
            row = municipal.setdefault(comparison(item["original_ref"]),
                                       {"issuer": item["issuer"], "copies": [], "categories": {}})
            row["copies"].append(item["id"])
            row["categories"][item["id"]] = item["category"]
        elif gov == UT:
            ut_works.append(item["id"])
        else:
            other.append(item["id"])
    return {"municipal": municipal, "municipal_count": len(municipal), "ut_works": ut_works, "other": other}


def hospital_project(invitation, registry):
    """B22.09 The signing engineering unit is the purchaser; a facility named on a cited page is the beneficiary."""
    signer = find(invitation["signature"], registry)
    if len(signer) != 1:
        raise Rejected("signing-unit-not-unique", invitation=invitation["id"], found=signer)
    if registry[signer[0]]["kind"] == "facility":
        raise Rejected("facility-not-purchaser", invitation=invitation["id"])
    facilities = {}
    for page in invitation["pages"]:
        for eid in find(page["text"], registry, kinds={"facility"}):
            facilities.setdefault(eid, []).append(page["page"])
    headline_only = sorted(set(find(invitation["headline"], registry, kinds={"facility"})) - set(facilities))
    if headline_only:
        raise Rejected("beneficiary-without-page", invitation=invitation["id"], facilities=headline_only)
    if len(facilities) > 1:
        raise Rejected("beneficiary-not-unique", invitation=invitation["id"], facilities=sorted(facilities))
    beneficiary = next(iter(facilities), None)
    return {"purchaser": signer[0], "purchaser_government": government(registry, signer[0])["government"],
            "beneficiary": beneficiary, "beneficiary_pages": facilities.get(beneficiary, []),
            "headline": invitation["headline"]}


def hospital_projects(invitations, registry):
    return {i["id"]: hospital_project(i, registry) for i in sorted(invitations, key=lambda i: i["id"])}


def _issuer_key(row, registry):
    return (government(registry, row["office"])["government"], row["office"], row["year"], row["serial"])


def apply_extensions(tenders, extensions, registry):
    """B22.10 An extension moves a close only on an exact government, office, year and serial match."""
    out = {t["id"]: {"key": list(_issuer_key(t, registry)), "closing": t["closing"], "applied": []} for t in tenders}
    index = {tuple(v["key"]): tid for tid, v in out.items()}
    unmatched = []
    for ext in sorted(extensions, key=lambda e: e["id"]):
        key = _issuer_key(ext, registry)
        tid = index.get(key)
        if tid is None:
            unmatched.append({"extension": ext["id"], "reason": "no-exact-issuer-match", "key": list(key),
                              "same_serial_other_issuer": sorted(t for t, v in out.items()
                                                                 if v["key"][2:] == list(key[2:]))})
            continue
        out[tid]["closing"] = ext["closing"]
        out[tid]["applied"].append(ext["id"])
    return {"tenders": out, "unmatched": unmatched}


def group_check(parts, offices, register, registry, window):
    """B22-2 A Punjab office in Chandigarh adds nothing to UT coverage, is no UT signer and moves no UT tender."""
    coverage = ut_route_coverage(parts["results"], parts["matches"], register, registry, window)
    signed = ut_contracting_offices(parts["invitations"], offices, registry)
    ext = apply_extensions(parts["tenders"], parts["extensions"], registry)
    punjab_results = [e["result"] for e in coverage["excluded"] if e["government"] == "gov:PB"]
    return {"coverage": coverage, "signed": signed, "extensions": ext,
            "punjab_distinct": bool(punjab_results) and "pb:pwd-chd" not in coverage["covered"]
            and signed["PB-T1"]["status"] == "rejected" and not ext["tenders"]["CH-27"]["applied"]}
