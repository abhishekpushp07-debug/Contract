"""B19 group 2 (procurement instances): access checks, office enumeration, buyer chains, notice traces, channels."""
import re

from gem.reader import NUMBER as GEM_NUMBER  # reuse the repository's GeM bid-number grammar
from nic.reader import _prompt  # reuse the repository's session-expiry and access-prompt wording rules
from rights import evaluate  # reuse the dated, per-action permission engine for collection methods
from v3.b19.common import FULL_ID, Ledger, Rejected, comparison, digest, host, sha, tables, visible_text, anchors

SUCCESS = ("tender-list", "empty-result")
_EMPTY = re.compile(r"\bno (?:records?|tenders?|results?) found\b", re.I)


def classify_response(resp):
    """B19.06 Session and access prompts are read first; only real tender IDs or a rendered empty table succeed."""
    text = visible_text(resp["body"])
    if resp["status"] != 200:
        state, refs = "http-error", []
    else:
        prompt = _prompt([text])
        refs = sorted({m.group(0) for m in FULL_ID.finditer(text)})
        if prompt == "stale_session":
            state = "session-error"
        elif prompt == "access_limited":
            state = "access-limited"
        elif refs:
            state = "tender-list"
        elif _EMPTY.search(text) and tables(resp["body"]):
            state = "empty-result"
        elif not text.strip():
            state = "js-shell"
        else:
            state = "unrecognised"
    return {"probe": resp["probe"], "host": host(resp["url"]), "status": resp["status"], "state": state,
            "success": state in SUCCESS, "refs": refs if state == "tender-list" else [],
            "body_sha256": sha(resp["body"].encode("utf-8"))}


def collection_methods(terms, resources, requests, at):
    """B19.06 Record which collection methods the dated terms permit (listing, detail, file retrieval)."""
    reqs = []
    for action, resource in requests:
        q = {"id": "m-" + action, "resource": resource, "action": action, "at": at}
        if action == "listing":
            q["interval_minutes"] = 60
        reqs.append(q)
    report = evaluate(dict(terms, resources=resources, requests=reqs))
    return {d["action"]: {"status": d["status"], "reason": d["reason"], "snapshot": d["snapshot"]}
            for d in report["decisions"]}


def access_check(responses, terms, resources, requests, at):
    """B19.06 Classify every probe and attach the permitted methods."""
    probes = [classify_response(r) for r in responses]
    return {"probes": {p["probe"]: p for p in probes},
            "methods": collection_methods(terms, resources, requests, at)}


_RANGE = re.compile(r"Showing (\d+) to (\d+) of (\d+)")
_CONTROL = re.compile(r"Page (\d+) of (\d+)")


def enumerate_offices(exports, priors):
    """B19.07 Reconcile page ranges and totals with the visible controls; promote only a complete snapshot."""
    out = {}
    for exp in exports:
        org, problems, covered, rows = exp["org"], [], [], []
        declared, totals = set(), set()
        for p in sorted(exp["pages"], key=lambda p: p["page"]):
            c, r = _CONTROL.search(p["control"]), _RANGE.search(p["range"])
            if not c or not r or int(c[1]) != p["page"]:
                problems.append({"page": p["page"], "problem": "unreadable-control"})
                continue
            declared.add(int(c[2]))
            totals.add(int(r[3]))
            a, b = int(r[1]), int(r[2])
            if b - a + 1 != len(p["rows"]):
                problems.append({"page": p["page"], "problem": "row-count-mismatch"})
            covered.append((a, b))
            rows.extend(p["rows"])
        if len(declared) != 1 or len(totals) != 1:
            problems.append({"page": None, "problem": "inconsistent-controls"})
        total = max(totals) if totals else 0
        pages = max(declared) if declared else 0
        seen = {p["page"] for p in exp["pages"]}
        missing_pages = [n for n in range(1, pages + 1) if n not in seen]
        missing, nxt = [], 1
        for a, b in sorted(covered):
            if a > nxt:
                missing.append([nxt, a - 1])
            nxt = max(nxt, b + 1)
        if nxt <= total:
            missing.append([nxt, total])
        repeated = sorted({r for r in rows if rows.count(r) > 1})
        complete = not problems and not missing and not missing_pages and not repeated and len(rows) == total
        prior = priors.get(org)
        current = ({"dated": exp["dated"], "offices": rows, "count": len(rows), "state": "verified"}
                   if complete else dict(prior, count=len(prior["offices"]), state="prior-retained") if prior else None)
        diff = None
        if complete and prior:
            diff = {"added": [o for o in rows if o not in prior["offices"]],
                    "removed": [o for o in prior["offices"] if o not in rows]}
        out[org] = {"state": "verified" if complete else "unverified", "promoted": complete, "total": total,
                    "captured": len(rows), "pages_declared": pages, "missing_pages": missing_pages,
                    "missing_ranges": missing, "repeated": repeated, "problems": problems, "current": current,
                    "diff": diff, "candidate_digest": digest(rows)}
    return out


def _cited(citation):
    return isinstance(citation, dict) and bool(citation.get("doc")) and bool(citation.get("dated"))


def map_chains(chains, records, search_aliases):
    """B19.08 Map a full buyer path through a cited office record; short codes stay search aliases only."""
    out, units, unmatched = {}, {}, []
    for c in chains:
        rec = records.get(c["chain"])
        alias = {"code": c["code"], "search_hint": search_aliases.get(c["code"])}
        if rec and _cited(rec.get("citation")):
            out[c["chain"]] = {"state": "mapped", "authority": rec["authority"], "unit": rec["unit"],
                               "citation": rec["citation"], "alias": alias}
            units.setdefault(rec["authority"], []).append(rec["unit"])
            continue
        reason = "short-code-only" if rec and isinstance(rec.get("citation"), str) else "no-cited-office-record"
        out[c["chain"]] = {"state": "unmatched", "authority": None, "unit": c["chain"].split("||")[-1],
                           "reason": reason, "alias": alias}
        unmatched.append({"chain": c["chain"], "reason": reason})
    return {"chains": out, "units": {k: sorted(v) for k, v in sorted(units.items())}, "unmatched": unmatched}


_MEMO = re.compile(r"\bMemo No\.?\s*:?\s*(\S+)", re.I)
_NIT = re.compile(r"\bNIT No\.?\s*:?\s*(\S+)", re.I)
_DEST = re.compile(r"\b(GePNIC)\b system at ([a-z0-9.-]+)", re.I)


def _is_pdf(body):
    return body.startswith(b"%PDF-") and body.rstrip().endswith(b"%%EOF")


def trace_notice(pdf_url, pdf, text, chain, destination):
    """B19.09 Read memo and NIT by their own labels and resolve the full ID by the NIT at the named destination."""
    if not _is_pdf(pdf):
        raise Rejected("not-a-pdf", url=pdf_url)
    memo, nit, dest = _MEMO.search(text), _NIT.search(text), _DEST.search(text)
    if not (memo and nit and dest):
        raise Rejected("missing-field", url=pdf_url)
    memo, nit = memo[1].rstrip(".,"), nit[1].rstrip(".,")
    rows = [r for r in destination if r["chain"] == chain]
    hits = [r for r in rows if comparison(r["reference"]) == comparison(nit)]
    if len(hits) != 1:
        swapped = [r for r in rows if comparison(r["reference"]) == comparison(memo)]
        reason = "memo-nit-exchanged" if swapped else ("ambiguous-at-destination" if hits else "nit-not-at-destination")
        raise Rejected(reason, url=pdf_url, memo=memo, nit=nit)
    return {"pdf": {"url": pdf_url, "sha256": sha(pdf)}, "chain": chain, "memo": memo, "nit": nit,
            "destination": {"system": dest[1], "host": dest[2].rstrip(".")}, "tender_id": hits[0]["tender_id"]}


class TraceRegister:
    """B19.09 Keep one trace per PDF URL; a rejected capture never overwrites the stored trace."""

    def __init__(self, path):
        self.ledger = Ledger(path)

    def record(self, pdf_url, pdf, text, chain, destination):
        try:
            trace = trace_notice(pdf_url, pdf, text, chain, destination)
        except Rejected as exc:
            return {"outcome": "held", "reason": exc.reason, "detail": exc.detail}
        return {"outcome": self.ledger.put(pdf_url, trace), "trace": trace}

    def get(self, pdf_url):
        rows = [r["record"] for r in self.ledger.rows() if r["key"] == pdf_url]
        return rows[0] if rows else None


_CLAUSES = [
    ("gem", "submission", re.compile(r"\bsubmitted on GeM\b", re.I)),
    ("gem", "award", re.compile(r"\bawarded on GeM\b", re.I)),
    ("state-eproc", "submission", re.compile(r"\bsubmitted online through the GePNIC\b", re.I)),
    ("central", "submission", re.compile(r"\bsubmitted online through the Central Public Procurement Portal\b", re.I)),
    ("own-site", "submission", re.compile(r"\bbids received on this website\b", re.I)),
    ("manual", "submission", re.compile(r"\b(?:quotations?|bids?|tenders?)\b[^.]*\bdropped in the tender box\b", re.I)),
]
_LINK_CHANNEL = {"gem.invalid": "gem", "eprocure.invalid": "central", "wbtenders.invalid": "state-eproc"}


def classify_channels(docs_by_buyer):
    """B19.10 Confirm a channel only from a clause (GeM also needs its bid number); a bare link proves nothing."""
    out = {}
    for buyer, docs in sorted(docs_by_buyer.items()):
        channels, links_only = {}, []
        for doc in docs:
            text = visible_text(doc["html"])
            sentences = [s.strip() for s in re.split(r"(?<=\.)\s+", text) if s.strip()]
            confirmed = set()
            for channel, role, pattern in _CLAUSES:
                for s in sentences:
                    if pattern.search(s) and (channel != "gem" or GEM_NUMBER.search(text)):
                        channels.setdefault(channel, []).append({"role": role, "doc": doc["id"], "clause": s})
                        confirmed.add(channel)
                        break
            for a in anchors(doc["html"]):
                ch = _LINK_CHANNEL.get(host(a["href"]))
                if ch and ch not in confirmed:
                    links_only.append({"doc": doc["id"], "channel": ch, "href": a["href"]})
        out[buyer] = {"channels": {k: v for k, v in sorted(channels.items())}, "links_only": links_only}
    return out


def instance_report(responses, sightings, notices):
    """B19-2 Test each host on its own; a buyer seen on a second host moves only under a dated notice naming it."""
    hosts = {}
    for r in responses:
        p = classify_response(r)
        h = hosts.setdefault(p["host"], {"probes": {}, "state": "unverified"})
        h["probes"][p["probe"]] = p["state"]
        if p["success"]:
            h["state"] = "verified"
    seen = {}
    for s in sightings:
        seen.setdefault(s["authority"], []).append(s)
    moves, unverified = [], []
    for authority, rows in sorted(seen.items()):
        if len({r["host"] for r in rows}) < 2:
            continue
        old = [r for r in rows if "last_seen" in r]
        new = [r for r in rows if "first_seen" in r]
        notice = [n for n in notices if n["authority"] == authority and old and new
                  and n["from"] == old[0]["host"] and n["to"] == new[0]["host"]
                  and n["effective"] <= new[0]["first_seen"]]
        if notice:
            moves.append({"authority": authority, "from": notice[0]["from"], "to": notice[0]["to"],
                          "notice": notice[0]["id"], "effective": notice[0]["effective"]})
        else:
            unverified.append({"authority": authority, "hosts": sorted({r["host"] for r in rows}),
                               "reason": "co-listed-without-dated-notice"})
    return {"hosts": hosts, "moves": moves, "unverified_moves": unverified}
