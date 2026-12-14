"""B10 group 4 controls: independent authorities (courts, regulators, societies, grant-funded buys, own-board checks)."""
import re
from urllib.parse import urlsplit

from rights import evaluate  # reuse the dated, per-action permission engine

from v3.b10.common import Rejected, comparison

HEADER = re.compile(r"^Invitation issued by:\s*(.+)$", re.M)


def court_invitations(invitations, registry, channels):
    """B10.16 The registry's invitation header names the issuing court; CPPP is recorded only as the channel."""
    out = {}
    for inv in sorted(invitations, key=lambda r: r["id"]):
        host = urlsplit(inv["url"]).hostname
        head = HEADER.search(inv["text"])
        if not head:
            out[inv["id"]] = {"issuer": None, "issuer_status": "unknown", "channel": channels.get(host, "own-site"),
                              "publisher_host": host}
            continue
        court = registry.get(comparison(head.group(1).strip()))
        if court is None:
            raise Rejected("unregistered-issuer", invitation=inv["id"], printed=head.group(1).strip())
        out[inv["id"]] = {"issuer": court, "issuer_status": "header", "channel": channels.get(host, "own-site"),
                          "publisher_host": host}
    return out


COMMENTS = re.compile(r"\b(comments?|suggestions?|views?|feedback)\b.*\b(invited|sought|requested)\b"
                      r"|\binvites?\b.*\b(comments?|suggestions?|views?)\b", re.I)
OFFERS = re.compile(r"\binvites?\b.*\b(bids?|tenders?|quotations?|offers?)\b", re.I)
AWARD = re.compile(r"\b(award(?:ed)?|work order|purchase order|lowest evaluated|L1)\b", re.I)
DUE = re.compile(r"\b(?:by|before|last date)\s+(\d{4}-\d{2}-\d{2}(?: \d{2}:\d{2})?)", re.I)


def classify_call(docs):
    """B10.17 Only an offer request with award terms is an invitation; a dated consultation stays a consultation."""
    out = {}
    for d in sorted(docs, key=lambda r: r["id"]):
        due = DUE.search(d["text"])
        offers, award, comments = OFFERS.search(d["text"]), AWARD.search(d["text"]), COMMENTS.search(d["text"])
        if offers and award:
            kind, response = "invitation", "offers"
        elif comments:
            kind, response = "consultation", "comments"
        else:
            kind, response = "unclassified", None
        out[d["id"]] = {"issuer": d["issuer"], "kind": kind, "response": response, "award_terms": bool(award),
                        "closing": due.group(1) if due else None, "tender": kind == "invitation"}
    return out


SIGN = re.compile(r"^For and on behalf of\s*(.+)$", re.M)
REF = re.compile(r"^Tender ID:\s*(\S+)$", re.M)


def society_tender(tender, reposts, societies):
    """B10.18 The society named in the signature block stays buyer; sponsor reposts attach by tender ID and signature."""
    sign = SIGN.search(tender["text"])
    if not sign or comparison(sign.group(1).strip()) != comparison(tender["legal_name"]):
        raise Rejected("signature-does-not-match-legal-name", tender=tender["id"])
    soc = societies.get(comparison(tender["legal_name"]))
    if soc is None:
        raise Rejected("unregistered-society", tender=tender["id"])
    tid = REF.search(tender["text"]).group(1)
    attached, separate = [], []
    for r in sorted(reposts, key=lambda x: x["id"]):
        rs, rr = SIGN.search(r["text"]), REF.search(r["text"])
        same = (rs and comparison(rs.group(1).strip()) == comparison(tender["legal_name"]) and rr
                and comparison(rr.group(1)) == comparison(tid))
        row = {"repost": r["id"], "host": urlsplit(r["url"]).hostname, "logo": r["logo"],
               "publisher": soc["sponsor"] if urlsplit(r["url"]).hostname == soc["sponsor_host"] else "other"}
        (attached if same else separate).append(row)
    return {"tender_id": tid, "buyer": soc["id"], "sponsor": soc["sponsor"], "reposts": attached,
            "separate_notices": separate}


SIGNER = re.compile(r"^Signed:\s*[^,]+,\s*(.+)$", re.M)
FUNDING = re.compile(r"^(Clause \S+) Funding:.*\bgrant from (.+?) \(sanction no\. (\S+)\)", re.M)


def grant_tender(invitation, institutions, funders):
    """B10.19 The signing institution is the buyer; the funding clause names the grant provider separately."""
    signer = SIGNER.search(invitation["text"])
    if not signer:
        raise Rejected("unsigned-invitation", invitation=invitation["id"])
    buyer = institutions.get(comparison(signer.group(1).strip()))
    if buyer is None:
        raise Rejected("unregistered-institution", invitation=invitation["id"])
    fund = FUNDING.search(invitation["text"])
    funder = funders.get(comparison(fund.group(2).strip())) if fund else None
    if fund and funder is None:
        raise Rejected("unregistered-funder", invitation=invitation["id"], printed=fund.group(2).strip())
    if funder == buyer:
        raise Rejected("funder-equals-buyer", invitation=invitation["id"])
    return {"invitation": invitation["id"], "buyer": buyer, "funder": funder,
            "funding_clause": fund.group(1) if fund else None, "sanction": fund.group(3) if fund else None,
            "funding": "cited" if fund else "not-stated"}


def compare_board(notice, board, terms, at):
    """B10.20 A permitted notice resolves only when its own board shows the same reference, date and unit."""
    res = [{"id": notice["id"], "url": notice["url"], "owner": notice["owner"], "class": "notice"}]
    d = evaluate(dict(terms, resources=res, requests=[{"id": notice["id"], "resource": notice["id"],
                                                       "action": "extract", "at": at}]))["decisions"][0]
    if d["status"] != "allow":
        raise Rejected("not-permitted", notice=notice["id"], rights=d["reason"])
    rows = [b for b in board if comparison(b["reference"]) == comparison(notice["reference"])]
    if not rows:
        return {"notice": notice["id"], "status": "not-on-board", "flags": [], "unit": None, "board_entry": None}
    row = rows[0]
    flags = [f for f in ("date", "unit") if row[f] != notice[f]]
    return {"notice": notice["id"], "reference": notice["reference"], "status": "conflict" if flags else "resolved",
            "flags": flags, "unit": notice["unit"] if not flags else None, "board_entry": row["id"],
            "conflicting_units": sorted({row["unit"], notice["unit"]}) if "unit" in flags else [],
            "permission": {"snapshot": d["snapshot"], "rules": d["rules"]}}


def own_identity(invitations, registry, channels, docs, society, grant, compare):
    """B10-4 A constitutional body on CPPP stays the issuer; channel, sponsor, funder and portal never replace it."""
    courts = court_invitations(invitations, registry, channels)
    calls = classify_call(docs)
    soc = society_tender(*society)
    gr = grant_tender(*grant)
    cmp_ = compare_board(*compare)
    return {"issuers": {k: [v["issuer"], v["channel"]] for k, v in courts.items()},
            "tenders": sorted(k for k, v in calls.items() if v["tender"]),
            "consultations": sorted(k for k, v in calls.items() if v["kind"] == "consultation"),
            "society_buyer": soc["buyer"], "grant_buyer": gr["buyer"], "grant_funder": gr["funder"],
            "own_board": [cmp_["status"], cmp_["unit"], cmp_["flags"]]}
