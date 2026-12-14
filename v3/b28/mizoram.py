"""B28 group 2 (Mizoram): invitation filter, supply lines, utility suppliers, council copies, bilingual amendment labels."""
import re

from values import normalize  # reuse the stated-currency amount reader

from v3.b28.common import Rejected, fold, ref_key

INVITE = re.compile(r"\b(?:invites?|inviting)\b[^.]{0,80}\b(?:tenders?|bids?|offers?|quotations?)\b"
                    r"|\b(?:tenders?|bids?|offers?|quotations?|expressions? of interest)\s+(?:are|is)\s+invited\b", re.I)
FILING = re.compile(r"\b(?:last date (?:of|for) (?:submission|receipt)|bid submission end date|closing date)\b"
                    r"[^.]*?\d{1,2}[./-]\d{1,2}[./-]\d{4}", re.I)
REF = re.compile(r"\bSYN-[A-Z]+(?:/[A-Z0-9-]+)+")


# ---------------------------------------------------------------- B28.06
def admit_to_sample(notices):
    """B28.06 Admit a notice only with an invitation to submit offers and dated filing terms; others stay outside."""
    sample, excluded = [], []
    for n in sorted(notices, key=lambda n: n["id"]):
        invites, filing = bool(INVITE.search(n["text"])), bool(FILING.search(n["text"]))
        refs = REF.findall(n["text"])
        if invites and filing:
            sample.append({"id": n["id"], "ref": refs[0] if refs else None, "url": n["url"]})
        else:
            excluded.append({"id": n["id"], "reason": "no-invitation-to-bid" if not invites else "no-filing-terms",
                             "mentions": refs})
    return {"sample": sample, "count": len(sample), "excluded": excluded}


# ---------------------------------------------------------------- B28.07
ESTIMATE = re.compile(r"Estimated cost:\s*([^()]+?)\s*(?:\(|$)")


def read_supply(invitation):
    """B28.07 Quantity and unit per line as printed; the estimate is read once from the summary in its currency."""
    ref = ref_key(invitation["ref"])
    lines = []
    for line in invitation["lines"]:
        if not line.get("unit", "").strip():
            raise Rejected("unit-missing", ref=ref, line=line["sl"])
        if not line["qty"].isdigit():
            raise Rejected("quantity-unreadable", ref=ref, line=line["sl"])
        lines.append({"sl": line["sl"], "item": line["item"], "qty": int(line["qty"]), "unit": line["unit"]})
    found = ESTIMATE.findall(invitation["summary"])
    if len(found) != 1:
        raise Rejected("estimate-not-single", ref=ref, found=len(found))
    reading = normalize(found[0], "estimate", "en-IN")
    if reading["state"] != "number" or reading.get("currency_origin") != "stated":
        raise Rejected("estimate-currency-unstated", ref=ref, raw=found[0])
    return {"ref": ref, "lines": lines, "units": sorted({l["unit"] for l in lines}),
            "estimate": {"raw": found[0], "amount": reading["amount"], "currency": reading["currency"]}}


# ---------------------------------------------------------------- B28.08
def read_orders(orders, directory, utilities):
    """B28.08 Buyer from the purchasing office in the directory; a utility named as supplier stays a supplier."""
    rows, buyers, suppliers = [], {}, {}
    for o in sorted(orders, key=lambda o: o["id"]):
        office = directory.get(o["office_code"])
        if office is None:
            raise Rejected("purchasing-office-unknown", order=o["id"], office=o["office_code"])
        sup = o["supplier"]
        if sup["role_on_order"] != "supplier":
            raise Rejected("supplier-role-missing", order=o["id"])
        agency = utilities.get(sup["name"])
        if agency == office["agency"]:
            raise Rejected("buyer-is-supplier", order=o["id"])
        kind = "energy-utility" if agency and sup["supplies"] == "electricity" else "vendor"
        rows.append({"order": o["id"], "buyer": {"office": o["office_code"], "agency": office["agency"]},
                     "supplier": {"name": sup["name"], "class": kind, "agency": agency}})
        buyers.setdefault(o["office_code"], []).append(o["id"])
        suppliers.setdefault(sup["name"], []).append(o["id"])
    return {"rows": rows, "buyers": buyers, "suppliers": suppliers,
            "buyer_agencies": sorted({r["buyer"]["agency"] for r in rows})}


# ---------------------------------------------------------------- B28.09
def merge_council_copies(originals, copies, aliases, councils):
    """B28.09 A copy joins its council original on signing office, issue date and reference; both locations kept."""
    def office(name):
        return aliases.get(name, name) if aliases.get(name, name) in councils else None

    held = {}
    for o in sorted(originals, key=lambda o: o["id"]):
        signer = office(o["signing_office"])
        if signer is None:
            raise Rejected("council-unknown", original=o["id"])
        key = (signer, o["issued_on"], ref_key(o["ref"]))
        held[key] = {"purchasing_office": councils[signer], "ref": ref_key(o["ref"]), "issued_on": o["issued_on"],
                     "sources": [{"url": o["url"], "role": "council-original", "printed_as": o["signing_office"]}]}
    review = []
    for c in sorted(copies, key=lambda c: c["id"]):
        signer = office(c["signing_office"])
        target = held.get((signer, c["issued_on"], ref_key(c["ref"]))) if signer else None
        if target is None:
            review.append({"id": c["id"], "reason": "signing-office-unknown" if signer is None else "no-council-original"})
            continue
        target["sources"].append({"url": c["url"], "role": "district-copy", "printed_as": c["signing_office"]})
    opportunities = [held[k] for k in sorted(held)]
    per_office = {}
    for opp in opportunities:
        per_office[opp["purchasing_office"]] = per_office.get(opp["purchasing_office"], 0) + 1
    return {"opportunities": opportunities, "count": len(opportunities), "per_office": per_office, "review": review}


# ---------------------------------------------------------------- B28.10
REVISION = re.compile(r"(?:No\.?\s*|-\s*)(\d+)\s*$")


def amendment_changes(labels):
    """B28.10 One change per issuer, invitation and revision number; Mizo and English labels are its renderings."""
    changes = {}
    for lab in sorted(labels, key=lambda l: l["id"]):
        match = REVISION.search(lab["label"])
        if not match:
            raise Rejected("revision-number-missing", label=lab["id"])
        key = "%s|%s|%s" % (lab["issuer"], ref_key(lab["invitation"]), int(match.group(1)))
        change = changes.setdefault(key, {"renderings": {}, "sources": []})
        seen = change["renderings"].get(lab["lang"])
        if seen is not None and fold(seen) != fold(lab["label"]):
            raise Rejected("rendering-conflict", key=key, lang=lab["lang"])
        change["renderings"][lab["lang"]] = lab["label"]
        change["sources"].append({"label": lab["id"], "url": lab["url"]})
    return {"changes": {k: changes[k] for k in sorted(changes)}, "count": len(changes)}


# ---------------------------------------------------------------- B28-2
def group_check(fx):
    """B28-2 Only admitted invitations become opportunities; a circular, and any label citing it, stays outside."""
    admitted = admit_to_sample(fx["notices"])
    invitations = {ref_key(s["ref"]): s["id"] for s in admitted["sample"] if s["ref"]}
    changes = amendment_changes(fx["labels"])
    attached, orphaned = {}, []
    for key, change in changes["changes"].items():
        invitation = key.split("|")[1]
        if invitation in invitations:
            attached.setdefault(invitations[invitation], []).append(key)
        else:
            orphaned.append(key)
    supply = read_supply(fx["supply"])
    return {"opportunities": sorted(invitations.values()), "excluded": admitted["excluded"],
            "changes": attached, "orphaned_changes": orphaned,
            "supply_estimate": supply["estimate"]["amount"]}
