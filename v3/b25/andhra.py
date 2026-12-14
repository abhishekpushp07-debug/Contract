"""B25 group 2 (Andhra Pradesh): host control, namespaced legacy numbers, supply orders, district copies, amendments."""
from v3.b25.common import Rejected, party, ref_key, scoped_key

PACKAGE_SCOPE = ("state", "division", "year")
COPY_TERMS = ("emd", "estimate", "closes", "period_months")


def ap_host(control, sample, amendment, listing=None):
    """B25.06 The control fixes the AP host; an unseen sample pairs with its amendment; listing access stays separate."""
    if control.get("role") != "control":
        raise Rejected("not-a-control", id=control["id"])
    host = control["amendment"]["controlling_host"]
    if sample["id"] == control["id"] or sample.get("role") == "control" or sample["id"] in control.get("training", ()):
        raise Rejected("control-as-sample", id=sample["id"])
    if sample["host"] != host:
        raise Rejected("sample-off-host", id=sample["id"], host=sample["host"])
    if amendment["parent"] != sample["id"] or amendment["host"] != host:
        raise Rejected("amendment-not-paired", amendment=amendment["id"], sample=sample["id"])
    access, basis = "unverified", None
    if (listing and listing.get("host") == host and listing.get("independent") is True
            and listing.get("observed_on") and listing.get("source") != control["id"]):
        access, basis = "observed", listing["observed_on"]
    return {"host": host, "host_basis": control["id"], "sample": sample["id"], "issuer": sample["issuer"],
            "amendment": amendment["id"], "listing_access": access, "listing_basis": basis}


def package_key(pkg):
    """B25.07 Scoped key: jurisdiction, procuring division, issue year and the literal legacy code."""
    for name in PACKAGE_SCOPE:
        if not pkg.get(name):
            raise Rejected("unscoped-legacy-number", package=pkg["id"], missing=name)
    return scoped_key("b25-legacy", pkg["state"], pkg["division"], pkg["year"], ref_key(pkg["legacy_code"]))


def namespace_packages(packages):
    """B25.07 Legacy irrigation numbers match only inside the same jurisdiction, division and year."""
    groups = {}
    for pkg in packages:
        slot = groups.setdefault(package_key(pkg), {"state": pkg["state"], "division": pkg["division"],
                                                   "year": pkg["year"], "legacy_code": pkg["legacy_code"], "ids": []})
        slot["ids"].append(pkg["id"])
    rows = sorted(({"key": k, **v, "ids": sorted(v["ids"])} for k, v in groups.items()),
                  key=lambda r: (r["state"], r["division"], r["year"], r["legacy_code"]))
    codes = {}
    for row in rows:
        codes.setdefault(ref_key(row["legacy_code"]), set()).add(row["state"])
    return {"packages": rows, "count": len(rows),
            "shared_codes": {c: sorted(s) for c, s in sorted(codes.items()) if len(s) > 1}}


def supply_order(order, register):
    """B25.08 The order signature names the contracting body; annex schools are recipients linked by order ID."""
    buyer = party(order.get("signature"), register, "signature")
    recipients = []
    for row in order["annex"]:
        if not row.get("school_code"):
            raise Rejected("recipient-without-code", order=order["order_id"], school=row.get("school"))
        recipients.append({"order": order["order_id"], "school_code": row["school_code"], "school": row["school"],
                           "qty": row["qty"], "role": "recipient"})
    return {"order": order["order_id"], "buyer": buyer["id"], "buyer_kind": buyer["kind"],
            "recipients": recipients, "recipient_count": len(recipients)}


def district_copy(municipal, copies):
    """B25.09 Terms come from the municipal invitation; each district copy is compared under its original local ID."""
    rows = []
    for c in copies:
        if ref_key(c["local_id"]) != ref_key(municipal["local_id"]) or c["issuer"] != municipal["issuer"]:
            raise Rejected("copy-local-id-mismatch", board=c["board"], local_id=c["local_id"])
        diffs = [f for f in COPY_TERMS if c["terms"].get(f) != municipal["terms"].get(f)]
        rows.append({"board": c["board"], "local_id": municipal["local_id"], "diffs": diffs,
                     "status": "consistent" if not diffs else "differs-held"})
    return {"local_id": municipal["local_id"], "issuer": municipal["issuer"], "terms": dict(municipal["terms"]),
            "copies": rows}


def amendment_chain(original, revisions):
    """B25.10 Order by issuer sequence; each revision must cite the last verified one, else the break stays visible."""
    seqs = [r["seq"] for r in revisions]
    if len(seqs) != len(set(seqs)):
        raise Rejected("duplicate-issuer-sequence", tender=original["id"])
    last, expected, verified, chain, breaks = original["id"], 1, original["id"], [], []
    for rev in sorted(revisions, key=lambda r: r["seq"]):
        linked = rev["predecessor"] == last and rev["seq"] == expected
        if not linked:
            breaks.append({"rev": rev["id"], "seq": rev["seq"], "cites": rev["predecessor"], "last_verified": verified,
                           "missing_seq": list(range(expected, rev["seq"]))})
        if linked and not breaks:
            verified = rev["id"]
        chain.append({"rev": rev["id"], "seq": rev["seq"], "status": "linked" if linked and not breaks
                      else ("break" if not linked else "after-break")})
        last, expected = rev["id"], rev["seq"] + 1
    return {"tender": original["id"], "chain": chain, "latest": chain[-1]["rev"] if chain else original["id"],
            "verified_through": verified, "breaks": breaks, "complete": not breaks}
