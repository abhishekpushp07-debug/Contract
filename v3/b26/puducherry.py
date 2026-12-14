"""B26 group 3 (Puducherry): UT sample, issuing department, separated districts, board histories, division amendments."""
from v3.b26.common import Rejected, ref_key, scoped_key


# ---------------------------------------------------------------- B26.11
def classify_sample(purchases, ut_directory, state_directory):
    """B26.11 Jurisdiction comes from the office's directory match; delivery sites are compared only as a separate field."""
    groups = {"ut": [], "neighbouring-state": [], "unverified": []}
    sites = {}
    for p in sorted(purchases, key=lambda r: r["id"]):
        if p["office_code"] in ut_directory:
            entry = ut_directory[p["office_code"]]
            group, where = "ut", entry["ut"] + "/" + entry["district"]
        elif p["office_code"] in state_directory:
            group, where = "neighbouring-state", state_directory[p["office_code"]]["state"]
        else:
            group, where = "unverified", None
        groups[group].append({"id": p["id"], "office_code": p["office_code"], "jurisdiction": where,
                              "ref": ref_key(p["ref"])})
        sites.setdefault(p["delivered_to"], []).append(p["id"])
    shared = {site: ids for site, ids in sorted(sites.items()) if len(ids) > 1}
    return {"groups": groups, "ut_count": len(groups["ut"]), "shared_delivery_sites": shared}


# ---------------------------------------------------------------- B26.12
def read_invitation(doc, ut_directory):
    """B26.12 Issuing department from the header code; the filing address stays in the bid instructions record."""
    entry = ut_directory.get(doc.get("header_code"))
    if entry is None or entry["department"] not in doc["header"]:
        raise Rejected("header-department-unconfirmed", ref=doc["ref"], code=doc.get("header_code"))
    return {"ref": ref_key(doc["ref"]),
            "issuer": {"department": entry["department"], "office": entry["office"], "ut": entry["ut"],
                       "district": entry["district"]},
            "instructions": {"filing_address": doc["instructions"]["physical_submission_at"],
                             "filing_region": doc["instructions"]["filing_region"],
                             "filing_outside_ut": doc["instructions"]["filing_region"] != entry["ut"]},
            "worksite": doc["worksite"]}


# ---------------------------------------------------------------- B26.13
def affiliate_offices(rows, ut_directory):
    """B26.13 Affiliation only from the directory code; state names in the postal text never move an office."""
    out, unresolved = [], []
    for row in rows:
        entry = ut_directory.get(row.get("code"))
        if entry is None:
            unresolved.append({"code": row.get("code"), "postal": row["postal"], "affiliation": None,
                               "reason": "directory-code-unknown"})
            continue
        out.append({"code": row["code"], "office": entry["office"], "ut": entry["ut"], "district": entry["district"],
                    "postal": row["postal"]})
    return {"offices": sorted(out, key=lambda r: r["code"]), "unresolved": unresolved}


# ---------------------------------------------------------------- B26.14
ORDER = {"issue": 0, "repost": 1, "withdrawal": 2}


def publication_logs(events, issuer="SYN-OMC"):
    """B26.14 One municipal bid key; a separate, time-ordered publication log per board."""
    invitations = {}
    for e in sorted(events, key=lambda e: (e["board"], e["at"], ORDER[e["kind"]])):
        key = scoped_key("B26-PYBID", issuer, ref_key(e["ref"]))
        inv = invitations.setdefault(key, {"ref": ref_key(e["ref"]), "boards": {}})
        log = inv["boards"].setdefault(e["board"], [])
        if log and e["kind"] == "issue":
            raise Rejected("second-issue-on-board", board=e["board"], ref=ref_key(e["ref"]))
        log.append({"kind": e["kind"], "at": e["at"], "printed_ref": e["ref"]})
    return {"invitation_count": len(invitations),
            "invitations": [dict(v, key=k) for k, v in sorted(invitations.items())]}


# ---------------------------------------------------------------- B26.15
def apply_division_amendment(procurements, amendment):
    """B26.15 Look the amendment up by division and number; ambiguous or unscoped references are refused."""
    if not amendment.get("division"):
        raise Rejected("division-code-missing", amendment=amendment["id"])
    hits = [i for i, p in enumerate(procurements)
            if p["division"] == amendment["division"] and ref_key(p["number"]) == ref_key(amendment["number"])]
    if not hits:
        raise Rejected("no-match-in-division", amendment=amendment["id"], division=amendment["division"])
    if len(hits) > 1:
        raise Rejected("ambiguous-reference", amendment=amendment["id"], division=amendment["division"],
                       matches=len(hits))
    out = []
    for i, p in enumerate(procurements):
        row = {"division": p["division"], "number": p["number"], "terms": dict(p["terms"]), "amendments": []}
        if i == hits[0]:
            row["previous_terms"] = dict(p["terms"])
            row["terms"].update(amendment["changes"])
            row["amendments"] = [amendment["id"]]
        out.append(row)
    return sorted(out, key=lambda r: (r["division"], r["number"]))


# ---------------------------------------------------------------- B26-3
def group_check(offices, purchases, invitation, ut_directory, state_directory):
    """B26-3 Mahe work stays with the UT unless the directory code itself changes."""
    aff = affiliate_offices(offices, ut_directory)
    sample = classify_sample(purchases, ut_directory, state_directory)
    inv = read_invitation(invitation, ut_directory)
    mahe = [o for o in aff["offices"] if o["district"] == "Mahe"]
    return {"mahe_offices": [(o["code"], o["ut"], o["postal"]) for o in mahe],
            "unresolved": [u["postal"] for u in aff["unresolved"]],
            "sample_ut": [r["id"] for r in sample["groups"]["ut"]],
            "sample_other": [(r["id"], r["jurisdiction"]) for r in sample["groups"]["neighbouring-state"]],
            "sample_unverified": [r["id"] for r in sample["groups"]["unverified"]],
            "invitation": {"ut": inv["issuer"]["ut"], "district": inv["issuer"]["district"],
                           "filing_outside_ut": inv["instructions"]["filing_outside_ut"]}}
