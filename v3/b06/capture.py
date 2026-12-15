"""B06 group 3 (bid capture): PDF-only GeM numbers, invitation parsing, close-time history, forms and documents."""
import re

from v3.b06.common import NUMBER, Rejected, gem_kind, sha

# ---------------------------------------------------------------- B06.11
_FIND = re.compile(NUMBER.pattern)
_CUT = re.compile(r"GEM/[0-9]{0,4}(?:/(?:B|R|RA)?(?:/[0-9]*)?)?$")
_HEAD = re.compile(r"^[0-9BRA/]+")
_REF = re.compile(r"(?:Ref(?:erence)?\.?\s*No|Tender\s*No)\.?\s*:\s*(\S+)")


def _nearby_reference(lines, at):
    for gap in range(0, 3):
        for i in (at - gap, at + gap):
            if 0 <= i < len(lines):
                m = _REF.search(lines[i])
                if m:
                    return {"reference": m.group(1), "line": i + 1}
    return None


_WHOLE_SERIAL = 7  # a line-end serial this long is already a full GeM number, not a cut fragment


def _joined(line, nxt):
    """B06.11 A GeM number cut at a line end and continued on the next line, or None."""
    cut, head = _CUT.search(line), _HEAD.match(nxt)
    if not (cut and head):
        return None
    if _FIND.fullmatch(cut.group(0)) and len(cut.group(0).rsplit("/", 1)[1]) >= _WHOLE_SERIAL:
        return None
    whole = _FIND.match(cut.group(0) + head.group(0))
    if not whole or len(whole.group(0)) <= len(cut.group(0)):
        return None
    return cut.start(), whole.group(0), cut.group(0) + "\n" + head.group(0)


def scan_pdf(doc):
    """B06.11 Scan each page of an allowed buyer PDF and record every GeM token with its page, line and reference."""
    if not doc.get("permitted"):
        raise Rejected("document-not-permitted", doc=doc["doc_id"])
    found = []
    for page, lines in enumerate(doc["pages"], 1):
        for i, line in enumerate(lines):
            join = _joined(line, lines[i + 1] if i + 1 < len(lines) else "")
            for m in _FIND.finditer(line):
                if join and m.start() == join[0]:
                    continue
                found.append({"doc": doc["doc_id"], "page": page, "lines": [i + 1], "token": m.group(0),
                              "raw": m.group(0), "joined": False, "status": "exact",
                              "near": _nearby_reference(lines, i)})
            if join:
                found.append({"doc": doc["doc_id"], "page": page, "lines": [i + 1, i + 2], "token": join[1],
                              "raw": join[2], "joined": True, "status": "needs-review",
                              "near": _nearby_reference(lines, i)})
    return found


# ---------------------------------------------------------------- B06.12
_LABELS = {"buyer": "Buyer", "category": "Category", "item": "Item", "audience": "Eligible sellers"}
_INVITE = re.compile(r"\binvites?\s+(?:online\s+)?bids\b|\binvitation\s+(?:to|for)\s+bids?\b|\bbids?\s+are\s+invited\b",
                     re.I)
_SELLER = re.compile(r"\b(?:register|registration|onboard(?:ing)?|vendor\s+assessment)\b", re.I)


def classify_notice(doc):
    """B06.12 Split out item, category, buyer and audience; a notice becomes an event only if it invites bids."""
    out = {"id": doc["id"]}
    for key, label in _LABELS.items():
        out[key] = next((l.split(":", 1)[1].strip() for l in doc["lines"] if l.startswith(label + ":")), None)
    body = " ".join(l for l in doc["lines"] if not any(l.startswith(v + ":") for v in _LABELS.values()))
    bids = sorted({m.group(0) for m in _FIND.finditer(body)})
    if _INVITE.search(body) and bids:
        out.update(kind="invitation", event=True, bids=bids, reason=None)
    else:
        out.update(kind="seller-registration" if _SELLER.search(body) else "other", event=False, bids=bids,
                   reason="no-invitation-to-bid")
    return out


# ---------------------------------------------------------------- B06.13
def open_bid(bid, published_at, closes_at):
    gem_kind(bid)
    return {"bid": bid, "published_at": published_at,
            "closes": [{"rev_id": "ORIGINAL", "value": closes_at, "effective_at": published_at}],
            "current_close": closes_at}


def revise(state, rev):
    """B06.13 Append a close-time revision by ID and effective time; publication time can never be revised."""
    if rev["field"] != "closes_at":
        raise Rejected("publication-immutable" if rev["field"] == "published_at" else "unsupported-field",
                       bid=state["bid"], rev=rev["rev_id"])
    for row in state["closes"]:
        if row["rev_id"] == rev["rev_id"]:
            if (row["value"], row["effective_at"]) == (rev["value"], rev["effective_at"]):
                return state, "duplicate"
            raise Rejected("revision-id-conflict", bid=state["bid"], rev=rev["rev_id"])
    closes = state["closes"] + [{"rev_id": rev["rev_id"], "value": rev["value"], "effective_at": rev["effective_at"]}]
    latest = max(closes, key=lambda r: r["effective_at"])
    return dict(state, closes=closes, current_close=latest["value"]), "appended"


# ---------------------------------------------------------------- B06.14
_FORMATS = {"Bid for Services": "standard-services", "Custom Bid for Services": "custom-services",
            "Bid for Goods": "standard-goods", "Custom Bid for Goods": "custom-goods"}


def solicitation(doc):
    """B06.14 Subject comes from the service scope and format from the form heading, read independently."""
    prefix = doc["heading"].split(" - ", 1)[0].strip()
    if prefix not in _FORMATS:
        raise Rejected("unknown-solicitation-format", bid=doc["bid"], heading=doc["heading"])
    subject = next((l.split(":", 1)[1].strip() for l in doc["scope"] if l.startswith("Scope of work:")), None)
    if not subject:
        raise Rejected("missing-scope", bid=doc["bid"])
    return {"bid": doc["bid"], "subject": subject, "format": _FORMATS[prefix], "heading": doc["heading"]}


# ---------------------------------------------------------------- B06.15
def cite(registry, doc):
    """B06.15 Versioned bid-document citation by bid, issue date and permitted digest; replacements link back."""
    gem_kind(doc["bid"])
    digest_ = sha(doc["bytes"]) if doc["digest_permitted"] else None
    chain = list(registry.get(doc["bid"], []))
    for v in chain:
        same = v["digest"] == digest_ if digest_ else (v["digest"] is None and v["issued_on"] == doc["issued_on"])
        if same:
            return registry, "duplicate", v["version"]
    version = "v%d" % (len(chain) + 1)
    chain.append({"version": version, "issued_on": doc["issued_on"], "filename": doc["filename"],
                  "digest": digest_, "predecessor": chain[-1]["version"] if chain else None})
    out = dict(registry)
    out[doc["bid"]] = chain
    return out, "added", version


# ---------------------------------------------------------------- B06-3
def build_index(notices, pdfs):
    """B06-3 Index invitations and PDF-cited GeM numbers; seller pages and other notices stay out with a reason."""
    index, excluded = {}, []
    for n in notices:
        c = classify_notice(n)
        if not c["event"]:
            excluded.append({"id": c["id"], "kind": c["kind"], "reason": c["reason"]})
            continue
        for bid in c["bids"]:
            index.setdefault(bid, {"sources": []})["sources"].append({"notice": c["id"], "category": c["category"]})
    for doc in pdfs:
        for t in scan_pdf(doc):
            index.setdefault(t["token"], {"sources": []})["sources"].append(
                {"doc": t["doc"], "page": t["page"], "status": t["status"]})
    return {"index": index, "excluded": excluded}
