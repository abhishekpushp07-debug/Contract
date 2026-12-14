"""B02 group 4 controls: notice event type and scope, disposals, EOI rounds, corrigendum parents, submission mode."""
import re

# Event type comes from the document's own heading, checked in this order; attachments never decide it.
HEADINGS = [
    ("award", r"\b(award of (contract|work)|letter of acceptance|work order|purchase order|notification of award|"
              r"result)\b|कार्यादेश"),
    ("corrigendum", r"\b(corrigendum|addendum|amendment)\b|शुद्धि ?पत्र"),
    ("shortlist", r"\b(short-?list(ed)?|list of (pre-?)?qualified)\b"),
    ("eoi", r"\b(expression of interest|eoi)\b"),
    ("prequalification", r"\bpre-?qualification\b"),
    ("disposal", r"\b(auction|sale of|disposal)\b|नीलामी"),
    ("invitation", r"\b(notice inviting (e-?)?tenders?|nit|invitation for bids|e-?tender notice|request for proposal|"
                   r"tender notice)\b|निविदा आमंत्रण|निविदा सूचना"),
]
SCOPES = [("works", r"\b(construction|repair|renovation|civil|road|bridge|building)\b"),
          ("services", r"\b(hiring|manpower|consultancy|outsourcing|cleaning|security services)\b"),
          ("goods", r"\b(supply|purchase|procurement) of\b|\bequipment\b")]


def _first(patterns, text):
    text = text.casefold()
    return next((name for name, pattern in patterns if re.search(pattern, text)), None)


def classify_event(doc):
    """B02.16 Event type from the heading first; scope only for invitations, from the notice's own text."""
    event = _first(HEADINGS, doc["heading"]) or "unknown"
    scope = _first(SCOPES, doc["heading"] + " " + doc.get("body", "")) if event == "invitation" else None
    return {"id": doc["id"], "event": event, "scope": scope}


def fresh_invitations(docs):
    """B02.16 / B02-4 Count new invitations by scope; awards and other events contribute none."""
    counts, others = {"works": 0, "goods": 0, "services": 0}, {}
    ids = []
    for doc in docs:
        result = classify_event(doc)
        if result["event"] == "invitation" and result["scope"]:
            counts[result["scope"]] += 1
            ids.append(doc["id"])
        else:
            others.setdefault(result["event"] if result["event"] != "invitation" else "review", []).append(doc["id"])
    return {"invitations": counts, "ids": ids, "others": others}


SELLER = r"\b(highest bidder|reserve price|auction|sale of|disposal|condemned|scrap)\b"
BUYER = r"\b(supply of|purchase of|procurement of|lowest (bid|bidder|rate)|l1)\b"


def trade_terms(doc):
    """B02.17 Read the asset owner and payment direction from the terms, not from the office or item."""
    text = (doc["heading"] + " " + doc.get("body", "")).casefold()
    seller, buyer = re.search(SELLER, text), re.search(BUYER, text)
    if seller and not buyer:
        return {"id": doc["id"], "owner": "office", "payment": "bidder-pays-office", "register": "disposals"}
    if buyer and not seller:
        return {"id": doc["id"], "owner": "supplier", "payment": "office-pays-supplier", "register": "purchases"}
    return {"id": doc["id"], "owner": None, "payment": None, "register": "review"}


def registers(docs):
    out = {"purchases": [], "disposals": [], "review": []}
    for doc in docs:
        out[trade_terms(doc)["register"]].append(doc["id"])
    return out


def qualification_rounds(docs, as_of):
    """B02.18 Rounds open only through their own response window; shortlists attach to the earlier round."""
    rounds, financial, review = {}, [], []
    for doc in docs:
        event = classify_event(doc)["event"]
        window = doc.get("response_window")
        if event in ("eoi", "prequalification"):
            if not window:
                review.append({"id": doc["id"], "reason": "no-response-window"})
                continue
            rounds[doc["reference"]] = {"stage": event, "window": window, "open": window["to"] >= as_of,
                                        "outcomes": []}
        elif event == "invitation" and doc.get("requests") == "financial-bid" and window:
            financial.append({"id": doc["id"], "open": window["to"] >= as_of})
    for doc in docs:
        items = [(doc["id"], doc)] if classify_event(doc)["event"] == "shortlist" else []
        items += [(a["name"], a) for a in doc.get("attachments", [])
                  if classify_event({"id": a["name"], "heading": a["name"]})["event"] == "shortlist"]
        for source, item in items:
            parent = item.get("refers_to") or doc.get("reference")
            if parent in rounds:
                rounds[parent]["outcomes"].append({"kind": "shortlist", "source": source, "count": item.get("count")})
            else:
                review.append({"id": source, "reason": "shortlist-without-round"})
    return {"rounds": rounds, "open": sorted(ref for ref, r in rounds.items() if r["open"]),
            "financial": financial, "review": review}


LOT = re.compile(r"^(?P<stem>.+?)/(?P<lot>L\d+[A-Z]?)$")


def route_correction(correction, notices):
    """B02.19 Apply a correction only when issuer, year, reference and lot leave exactly one parent."""
    match = LOT.match(correction["reference"])
    stem, lot = (match["stem"], match["lot"]) if match else (correction["reference"], None)
    candidates = [n["id"] for n in notices
                  if n["issuer"] == correction["issuer"] and n["year"] == correction["year"]
                  and n["reference"] == stem and (lot is None or n["lot"] == lot)]
    deadlines = {n["id"]: n["deadline"] for n in notices}
    if len(candidates) == 1:
        deadlines[candidates[0]] = correction["change"]["deadline"]
        return {"status": "applied", "parent": candidates[0], "candidates": candidates, "deadlines": deadlines}
    reason = "ambiguous-parent" if candidates else "no-parent"
    return {"status": "pending", "reason": reason, "parent": None, "candidates": candidates, "deadlines": deadlines}


DELIVERY_LABEL = r"submission|delivery of (bids|tenders)"
DELIVERY_TEXT = r"(bids|tenders|offers) (shall|must|should) be (submitted|delivered)|must reach"
SEALED = r"sealed (envelope|cover)|tender box|by (registered |speed )?post|by hand"
ONLINE = r"submitted online|online submission|through the e-?procurement portal|uploaded on the portal"
ADDRESS = re.compile(r"addressed to ([^.;]+)", re.I)
URL = re.compile(r"https://[^\s]+?(?=[.,;]?(?:\s|$))")


def submission_mode(doc):
    """B02.20 Submission mode comes from delivery clauses only; conflicting directions go to review."""
    excerpts, address, payments = {"sealed": [], "online": []}, None, []
    for clause in doc["clauses"]:
        label, text = clause["label"].casefold(), clause["text"]
        if not (re.search(DELIVERY_LABEL, label) or re.search(DELIVERY_TEXT, text.casefold())):
            payments += URL.findall(text)
            continue
        if re.search(SEALED, text.casefold()):
            excerpts["sealed"].append({"clause": clause["no"], "text": text})
            found = ADDRESS.search(text)
            address = address or (found.group(1).strip() if found else None)
        if re.search(ONLINE, text.casefold()):
            excerpts["online"].append({"clause": clause["no"], "text": text})
    modes = [m for m in ("sealed", "online") if excerpts[m]]
    review = None
    if len(modes) != 1:
        review = {"reason": "conflicting-submission" if modes else "no-delivery-clause",
                  "excerpts": excerpts["sealed"] + excerpts["online"]}
    return {"id": doc["id"], "mode": modes[0] if len(modes) == 1 else None, "address": address,
            "payment_links": payments, "review": review}
