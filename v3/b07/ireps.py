"""B07 group 2 controls: CRIS terms matrix, stratified IREPS samples, unit-scoped numbers, delivery modes, handoffs."""
import re

from rights import evaluate  # reuse the dated, scoped permission engine for the CRIS matrix

from v3.b07.common import Rejected, comparison, host, local, scoped_key

# Asset -> rights action: citing facts is metadata, redistributing documents is a mirror, a proposed feed a derivative.
ASSET_ACTIONS = {"facts": "metadata", "links": "link", "documents": "mirror", "feed": "derivative"}
STRATA = ("works", "stores", "services")


def cris_matrix(terms, assets, at):
    """B07.06 One rights decision per asset and action, with its clause, effective date and expiry kept per use."""
    resources, asks = [], []
    for name, item in sorted(assets.items()):
        if name not in ASSET_ACTIONS:
            raise Rejected("unmapped-asset", asset=name)
        resources.append({"id": name, "url": item["url"], "owner": item["owner"], "class": item["class"]})
        asks.append({"id": name, "resource": name, "action": ASSET_ACTIONS[name], "at": at})
    report = evaluate(dict(terms, resources=resources, requests=asks))
    rules = {r["id"]: r for s in terms["snapshots"] for r in s["rules"]}
    out = {}
    for d in report["decisions"]:
        cited = [rules[r] for r in d["rules"]]
        last = cited[-1] if cited else None
        out[d["id"]] = {"action": d["action"], "status": d["status"], "reason": d["reason"],
                        "clause": last.get("contract") if last else None,
                        "effective": last["start"] if last else None, "expiry": last["end"] if last else None}
    return out


def stratified_sample(register, samples):
    """B07.07 Works, stores and services are sampled per unit from the dated register; one stratum never covers another."""
    units = {}
    for unit, strata in sorted(register["units"].items()):
        units[unit] = {s: {"samples": [], "status": "gap"} for s in strata}
    for s in samples:
        if s.get("stratum") not in STRATA:
            raise Rejected("unstratified-sample", sample=s["id"])
        if s["unit"] not in units:
            raise Rejected("unit-not-on-register", sample=s["id"], unit=s["unit"])
        if s["stratum"] not in units[s["unit"]]:
            raise Rejected("stratum-not-on-register", sample=s["id"], stratum=s["stratum"])
        if s["observed"] < register["date"]:
            raise Rejected("sample-before-register", sample=s["id"])
        cell = units[s["unit"]][s["stratum"]]
        cell["samples"].append(s["id"])
        cell["status"] = "covered"
    gaps = sorted("%s/%s" % (u, s) for u, cells in units.items() for s, c in cells.items() if c["status"] == "gap")
    return {"register": register["register"], "date": register["date"], "units": units, "gaps": gaps}


def scoped_tenders(records):
    """B07.08 A printed rail tender number is scoped by issuing unit and documented year before any deduplication."""
    out = {}
    for r in records:
        if not r.get("unit"):
            raise Rejected("unscoped-number", copy=r["copy"])
        if not r.get("year"):
            raise Rejected("undocumented-year", copy=r["copy"])
        number = comparison(r["number"])
        label = "%s:%s:%s" % (r["unit"], r["year"], number)
        entry = out.setdefault(label, {"id": scoped_key("rail-tender", r["unit"], r["year"], number), "unit": r["unit"],
                                       "year": r["year"], "number": number, "printed": [], "copies": [], "routes": []})
        if r["number"] not in entry["printed"]:
            entry["printed"].append(r["number"])
        if r["route"] not in entry["routes"]:
            entry["routes"].append(r["route"])
        entry["copies"].append(r["copy"])
    return {"tenders": dict(sorted(out.items())), "count": len(out)}


_DOCS = re.compile(r"\b(original|documents?|guarantee|instrument|affidavit)\b", re.I)
_BID = re.compile(r"\b(bids?|offers?)\b", re.I)
_ELECTRONIC = re.compile(r"\b(online|electronic(ally)?|IREPS|e-tender)\b", re.I)
_PHYSICAL = re.compile(r"\b(post|by hand|courier|in person|tender box)\b", re.I)
_WHEN = re.compile(r"(\d{2}:\d{2}) hrs on (\d{2}\.\d{2}\.\d{4})")
_TO = re.compile(r" to (.+?) to reach\b")


def submission_modes(clauses):
    """B07.09 Bid delivery and supporting-document delivery are read separately, each with mode, address and deadline."""
    bid, documents = None, []
    for c in clauses:
        text = c["text"]
        subject = "documents" if _DOCS.search(text) else ("bid" if _BID.search(text) else None)
        if subject is None:
            continue
        electronic, physical = bool(_ELECTRONIC.search(text)), bool(_PHYSICAL.search(text))
        if electronic == physical:
            raise Rejected("ambiguous-mode", clause=c["id"])
        when = _WHEN.search(text)
        address = _TO.search(text) if physical else None
        row = {"clause": c["id"], "mode": "electronic" if electronic else "physical",
               "address": address.group(1) if address else None,
               "deadline": local(when.group(2), when.group(1)).isoformat() if when else None}
        if subject == "bid":
            if bid is not None and bid["mode"] != row["mode"]:
                raise Rejected("conflicting-bid-mode", clauses=[bid["clause"], c["id"]])
            bid = bid or row
        else:
            documents.append(row)
    if bid is None:
        raise Rejected("no-bid-clause")
    return {"bid": bid, "documents": documents}


def handoff(leads, resolutions, represented, official_hosts):
    """B07.10 The referring unit, notice and handoff URL are saved before the target is checked; gaps keep the lead."""
    out = {}
    for lead in leads:
        if not lead.get("unit"):
            raise Rejected("no-referring-unit", lead=lead["lead"])
        if host(lead["handoff_url"]) not in official_hosts:
            raise Rejected("unofficial-handoff", lead=lead["lead"], host=host(lead["handoff_url"]))
        row = {"unit": lead["unit"], "notice": lead["notice"], "handoff_url": lead["handoff_url"],
               "new_unit": lead["unit"] not in represented}
        target = resolutions.get(lead["handoff_url"])
        if target and target["kind"] == "document" and target["state"] == "ok":
            row.update(status="document-linked", document=target["digest"], gap=None)
        else:
            reason = "unchecked" if target is None else "%s-%s" % (target["state"], target["kind"])
            row.update(status="outstanding-lead", document=None, gap=reason)
        out[lead["lead"]] = row
    return out


def route_states(terms, assets, at, routes, works, records, leads, resolutions, represented, official_hosts,
                 register, samples):
    """B07-2 A route without a current grant stays restricted whether or not it, or another route, actually works."""
    matrix = cris_matrix(terms, assets, at)
    tenders = scoped_tenders(records)["tenders"]
    handed = handoff(leads, resolutions, represented, official_hosts)
    coverage = stratified_sample(register, samples)
    states = {}
    for r in routes:
        rights = matrix[r["asset"]]["status"]
        state = "restricted" if rights != "allow" else ("open" if works[r["route"]] else "down")
        states[r["route"]] = {"asset": r["asset"], "rights": rights, "works": works[r["route"]], "state": state}
    delivery = {}
    for label, t in tenders.items():
        via = sorted(t["routes"])
        delivery[label] = {"open": [v for v in via if states[v]["state"] == "open"],
                           "restricted": [v for v in via if states[v]["state"] == "restricted"]}
    linked = {v["notice"]: v["status"] for v in handed.values()}
    return {"routes": states, "delivery": delivery, "handoffs": linked, "gaps": coverage["gaps"]}
