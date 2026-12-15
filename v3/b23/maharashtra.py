"""B23 group 3 (Maharashtra): city coverage, local and portal numbers, authorities, lighting buyers, Marathi refs."""
import re
from datetime import datetime

from v3.b23 import parties
from v3.b23.common import Rejected, fold_digits, ref_key, scoped_key


def city_coverage(frozen, results):
    """B23.11 Coverage per city = distinct sampled IDs found on MahaTenders / that city's frozen sample size."""
    if datetime.fromisoformat(frozen["frozen_at"]) >= datetime.fromisoformat(results["queried_at"]):
        raise Rejected("sample-not-frozen-first", frozen_at=frozen["frozen_at"])
    found = {ref_key(i) for i in results["ids"]}
    sampled = {ref_key(i) for ids in frozen["cities"].values() for i in ids}
    out = {}
    for city, ids in sorted(frozen["cities"].items()):
        keys = sorted({ref_key(i) for i in ids})
        hit = [k for k in keys if k in found]
        out[city] = {"sample": len(keys), "matched": len(hit), "coverage": "%d/%d" % (len(hit), len(keys)),
                     "missing": [k for k in keys if k not in found]}
    return {"cities": out, "outside_sample": len(found - sampled)}


def bid_identifiers(observations):
    """B23.12 Key each bid on the issuer's signed number; MahaTenders IDs are a separate, linked identifier."""
    bids, portal_owner = {}, {}
    for obs in observations:
        if not obs.get("local_no"):
            raise Rejected("no-local-number", portal_id=obs.get("portal_id"))
        bid = scoped_key("b23-bid", obs["issuer"], ref_key(obs["local_no"]))
        if portal_owner.setdefault(obs["portal_id"], bid) != bid:
            raise Rejected("portal-id-conflict", portal_id=obs["portal_id"])
        row = bids.setdefault(bid, {"issuer": obs["issuer"], "local_no": obs["local_no"], "portal_ids": []})
        if obs["portal_id"] not in row["portal_ids"]:
            row["portal_ids"].append(obs["portal_id"])
        row["portal_current"] = row["portal_ids"][-1]
    return {"bids": bids, "count": len(bids)}


def authority_contracts(tenders, registry):
    """B23.13 Legal name and signature decide the authority before titles; equal titles never merge signers."""
    contracts, titles = {}, {}
    for tender in tenders:
        named = parties.find(tender["legal_name"], registry)
        if named != [tender["signature"]]:
            raise Rejected("signature-name-mismatch", tender=tender["id"], named=named, signed=tender["signature"])
        key = (tender["signature"], ref_key(tender["id"]))
        contracts.setdefault(key, {"authority": tender["signature"], "tender": tender["id"], "title": tender["title"]})
        titles.setdefault(" ".join(tender["title"].casefold().split()), set()).add(key)
    similar = sorted(sorted(contracts[k]["tender"] for k in keys) for keys in titles.values()
                     if len({k[0] for k in keys}) > 1)
    return {"contracts": [contracts[k] for k in sorted(contracts)], "similar_titles_other_signer": similar}


def lighting_purchaser(contract, registry):
    """B23.14 Purchaser from the award authority; the power company is a supplier and logos only mention."""
    found = parties.resolve(contract, registry, "award_authority")
    return {"contract": contract["id"], "purchaser": found["buyer"],
            "suppliers": found["roles"].get("power-supply", []), "logo_mentions": found["mentions"].get("logos", [])}


_CITED = re.compile(r"क्र\.?\s*(\d+)\s*/\s*(\d{4}(?:-\d{2})?)")


def marathi_reference(corrigendum, references):
    """B23.15 Convert Devanagari numerals in the whole citation, then look up serial plus year in that office only."""
    folded = fold_digits(corrigendum["cited"])
    found = _CITED.search(folded)
    if not found:
        raise Rejected("no-cited-reference", corrigendum=corrigendum["id"])
    serial, year = found.groups()
    hits = [r["id"] for r in references if r["office"] == corrigendum["office"]
            and r["serial"] == serial and r["year"] == year]
    return {"corrigendum": corrigendum["id"], "raw": corrigendum["cited"], "folded": folded, "serial": serial,
            "year": year, "target": hits[0] if len(hits) == 1 else None,
            "status": "resolved" if len(hits) == 1 else "unresolved",
            "reason": None if len(hits) == 1 else ("ambiguous" if hits else "no-reference-for-serial-and-year")}
