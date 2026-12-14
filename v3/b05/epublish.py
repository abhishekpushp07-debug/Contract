"""B05 group 3 controls: ePublishing joins, published tenders, submission channels, dates and canonical links."""
import re

from v3.b05.common import Rejected, comparison

INVITE = re.compile(r"\binvites\b[^.]*\b(?:bids|tenders|offers|quotations)\b[^.]*\bfrom\b", re.I)
RESPONSE = re.compile(r"\b(?:bids|tenders|offers|quotations) shall be (?:submitted|delivered|uploaded)\b", re.I)
CIRCULAR = re.compile(r"\b(?:Office Memorandum|Circular) No\.?\s*([A-Z0-9][A-Z0-9/.-]*[A-Z0-9])"
                      r"(?: dated (\d{2}\.\d{2}\.\d{4}))?", re.I)
THRESHOLD = re.compile(r"\bthresholds?\b|\babove Rs\b", re.I)


def outer_join(epub, transactions, window):
    """B05.11 Full outer join on issuer and scoped reference inside one frozen window; nothing one-sided is dropped."""
    def inside(r):
        return window["start"] <= r["published"] <= window["end"]
    excluded = [dict(source=s, issuer=r["issuer"], ref=r["ref"], reason="outside-window")
                for s, rows in (("epub", epub), ("transaction", transactions)) for r in rows if not inside(r)]
    left = {(r["issuer"], comparison(r["ref"])) for r in epub if inside(r)}
    right = {(r["issuer"], comparison(r["ref"])) for r in transactions if inside(r)}
    rows = [{"issuer": k[0], "ref": k[1], "class": "both" if k in left and k in right else
             ("epub-only" if k in left else "transaction-only")} for k in sorted(left | right)]
    counts = {c: sum(r["class"] == c for r in rows) for c in ("both", "epub-only", "transaction-only")}
    return {"window": window, "rows": rows, "counts": counts, "excluded": excluded}


def classify_document(doc, issuer_name):
    """B05.12 A document is a tender only with an invitation clause, a requested response and its issuer named."""
    text = doc["text"]
    missing = [k for k, ok in (("invitation", INVITE.search(text)), ("response", RESPONSE.search(text)),
                               ("issuer", issuer_name and issuer_name in text)) if not ok]
    circular = CIRCULAR.search(text)
    if not missing:
        return {"name": doc["name"], "class": "tender"}
    out = {"name": doc["name"], "class": "circular" if circular else "other", "missing": missing}
    if circular:
        out.update(circular_no=circular.group(1), policy_date=circular.group(2),
                   topics=["threshold"] if THRESHOLD.search(text) else [])
    return out


def read_published(row):
    """B05.12 Count a register row only when exactly one attached document is the issuer's invitation."""
    docs = [classify_document(d, row["issuer_name"]) for d in row["documents"]]
    tenders = [d["name"] for d in docs if d["class"] == "tender"]
    if len(tenders) > 1:
        raise Rejected("multiple-invitations", row=row["row_id"], documents=tenders)
    return {"row_id": row["row_id"], "issuer": row["issuer"], "tender": tenders[0] if tenders else None,
            "others": [d for d in docs if d["class"] != "tender"], "counted": len(tenders)}


DELIVERY = re.compile(r"(?P<sealed>Sealed )?(?:bids|tenders|offers) shall be (?P<verb>delivered|submitted)"
                      r"(?P<how>[^.]*?) (?:to|at) (?P<target>.+?) by (?P<due>\d{2}:\d{2} on \d{2}\.\d{2}\.\d{4})\.",
                      re.I)
URL = re.compile(r"https://\S+?(?=[\s,]|\.\s|\.$|$)")


def submission_channel(notice):
    """B05.13 Take mode, recipient and address from the bid delivery clause only; publication URLs stay separate."""
    clause = DELIVERY.search(notice["text"])
    if clause is None:
        raise Rejected("no-delivery-clause", ref=notice["ref"])
    target = clause.group("target")
    link = URL.search(target)
    online = bool(link) or "online" in clause.group("how").lower()
    parts = target.split(", ")
    cut = next((i for i, part in enumerate(parts) if any(ch.isdigit() for ch in part)), len(parts))
    rest = notice["text"][:clause.start()] + notice["text"][clause.end():]
    return {"ref": notice["ref"], "mode": "online" if online else "physical", "sealed": bool(clause.group("sealed")),
            "recipient": None if online else ", ".join(parts[:cut]),
            "address": link.group(0) if link else ", ".join(parts[cut:]) or None,
            "due": clause.group("due"), "publication_url": notice["publication_url"],
            "document_urls": URL.findall(rest)}


CPPP_DATE_LABELS = {"Published Date": "posted", "Document Download / Sale Start Date": "documents_from",
                    "Document Download / Sale End Date": "documents_until",
                    "Bid Submission Start Date": "submission_from", "Bid Submission End Date": "bid_close",
                    "Bid Opening Date": "opening"}
EMPTY = {"", "-", "na", "n/a", "nil"}


def map_dates(pairs):
    """B05.14 Map exact CPPP date labels to separate fields; an absent bid deadline stays null, never borrowed."""
    out = {field: None for field in CPPP_DATE_LABELS.values()}
    unmapped = []
    for label, value in pairs:
        field = CPPP_DATE_LABELS.get(" ".join(label.split()))
        if field is None:
            unmapped.append(label)
        elif value.strip().lower() not in EMPTY:
            out[field] = value.strip()
    return {"dates": out, "deadline": "present" if out["bid_close"] else "missing", "unmapped": unmapped}


def canonical_link(nit, pages):
    """B05.15 Give the external bidding page as canonical only when its office and full reference both match."""
    page = pages.get(nit.get("external"))
    if page is None:
        return {"reference": nit["reference"], "canonical": None, "status": "no-external-page"}
    wrong = [f for f, a, b in (("office", page["office"], nit["issuer"]),
                               ("reference", comparison(page["reference"]), comparison(nit["reference"]))) if a != b]
    if wrong:
        raise Rejected("external-page-mismatch", reference=nit["reference"], fields=wrong, url=nit["external"])
    return {"reference": nit["reference"], "canonical": nit["external"], "tender_id": page["tender_id"],
            "status": "linked"}


def submission_view(notice, join, pages):
    """B05-3 A notice published for information keeps its issuer's channel; only an online clause means online."""
    channel = submission_channel(notice)
    row = next(r for r in join["rows"] if r["ref"] == comparison(notice["ref"]) and r["issuer"] == notice["issuer"])
    link = canonical_link({"issuer": notice["issuer"], "reference": notice["ref"],
                           "external": notice.get("external")}, pages)
    return {"ref": notice["ref"], "join": row["class"], "mode": channel["mode"], "recipient": channel["recipient"],
            "address": channel["address"], "publication_url": channel["publication_url"],
            "bidding_page": link["canonical"], "online_submission": channel["mode"] == "online"}
