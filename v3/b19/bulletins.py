"""B19 group 3 (bulletins and issuers): state bulletin, sealed quotations, district links, archives, utility rows."""
import re

from v3.b19.common import (Ledger, Rejected, anchors, comparison, dmy, dmy_time, fold, host, later, tables,
                           visible_text)

_CONTROL = re.compile(r"Page (\d+) of (\d+)")
_BULLETIN_COLUMNS = {"sl no": "serial", "memo no": "memo", "department": "department", "issue date": "issued",
                     "last date of receipt": "receipt", "file": "file"}


def _columns(header, names):
    return [names.get(fold(c["text"])) for c in header]


def walk_bulletin(pages):
    """B19.11 Pair each row with its own file and date cells, page by page; template and footer dates are ignored."""
    records, ignored, declared = [], [], set()
    for page in sorted(pages, key=lambda p: p["page"]):
        control = _CONTROL.search(visible_text(page["html"]))
        if control:
            declared.add(int(control[2]))
        for table in tables(page["html"], base=page["url"]):
            cols = _columns(table[0], _BULLETIN_COLUMNS)
            for row in table[1:]:
                cells = dict(zip(cols, row)) if len(row) == len(cols) else {}
                issued = dmy(cells["issued"]["text"]) if cells else []
                receipt = dmy(cells["receipt"]["text"]) if cells else []
                if not (cells and cells["serial"]["text"].isdigit() and cells["file"]["links"]
                        and len(issued) == 1 and len(receipt) == 1):
                    ignored.append({"page": page["page"], "text": " ".join(c["text"] for c in row)})
                    continue
                records.append({"page": page["page"], "serial": int(cells["serial"]["text"]),
                                "memo": cells["memo"]["text"], "department": cells["department"]["text"],
                                "issued": issued[0], "receipt": receipt[0], "file": cells["file"]["links"][0]["href"]})
    seen = {p["page"] for p in pages}
    total = max(declared) if declared else len(seen)
    kept = {d for r in records for d in (r["issued"], r["receipt"])}
    template = sorted({d for p in pages for d in dmy(visible_text(p["html"]))} - kept)
    per_page = {}
    for r in records:
        per_page[r["page"]] = per_page.get(r["page"], 0) + 1
    return {"records": records, "per_page": per_page, "ignored": ignored, "template_dates": template,
            "pages_declared": total,
            "missing_pages": [n for n in range(1, total + 1) if n not in seen]}


_ISSUE = re.compile(r"\bDated:\s*([0-9./-]+)")
_MEMO = re.compile(r"\bMemo No\.?\s*:?\s*(\S+)")
_ADDRESSEE = re.compile(r"\baddressed to:\s*(.+?)\.?$", re.M)
_RECEIPT = re.compile(r"^.*\bwill be received up to\b.*$", re.M)


def sealed_quotation(text, issuers):
    """B19.12 Capture addressee and receipt clause; resolve the issuing body to its parent department ID."""
    lines = text.splitlines()
    hits = [iid for iid, rec in sorted(issuers.items()) if any(fold(rec["label"]) in fold(line) for line in lines[:3])]
    if len(hits) != 1:
        raise Rejected("issuer-unresolved", candidates=hits)
    issued, clause = _ISSUE.search(text), _RECEIPT.search(text)
    addressee, memo = _ADDRESSEE.search(text), _MEMO.search(text)
    if not (issued and clause and addressee and memo):
        raise Rejected("missing-field", issuer=hits[0])
    issued_on, receipt = dmy(issued[1])[0], dmy_time(clause[0])
    if receipt is None or not later(receipt[:10], issued_on):
        raise Rejected("receipt-not-after-issue", memo=memo[1], issued=issued_on, receipt=receipt)
    return {"memo": memo[1], "issuer": hits[0], "department": issuers[hits[0]]["parent"], "issued": issued_on,
            "receipt": receipt, "addressee": addressee[1].strip(), "receipt_clause": clause[0].strip()}


class NoticeRegister:
    """B19.12 Keep one accepted record per memo; a rejected re-read is held and never overwrites it."""

    def __init__(self, path):
        self.ledger = Ledger(path)

    def record(self, text, issuers):
        try:
            rec = sealed_quotation(text, issuers)
        except Rejected as exc:
            return {"outcome": "held", "reason": exc.reason, "detail": exc.detail}
        return {"outcome": self.ledger.put(rec["memo"], rec), "record": rec}

    def get(self, memo):
        rows = [r["record"] for r in self.ledger.rows() if r["key"] == memo]
        return rows[0] if rows else None


_TITLE = re.compile(r"<title>(.*?)</title>", re.S | re.I)
_TENDER_NAV = re.compile(r"\btenders?\b|দরপত্র", re.I)
_DISTRICT = re.compile(r"\bdistrict\b|জেলা", re.I)


def _site(url):
    h = host(url)
    return h[4:] if h.startswith("www.") else h


def inspect_districts(links):
    """B19.13 Record requested and final URLs per district and language; classify the destination authority."""
    out = []
    for link in links:
        title = _TITLE.search(link["html"])
        title = " ".join(title[1].split()) if title else ""
        nav = [a for a in anchors(link["html"], base=link["final"]) if _TENDER_NAV.search(a["text"])]
        authority = "district" if _DISTRICT.search(title) else (
            "municipal" if re.search(r"\bmunicipal", title, re.I) else "unknown")
        flags = []
        if link["final"] != link["requested"]:
            flags.append("redirect" if _site(link["final"]) == _site(link["requested"]) else "redirect-other-site")
        if authority != "district":
            flags.append("other-authority:%s" % authority)
        if not nav:
            flags.append("missing-tender-route")
        kind = ("district-tender-route" if authority == "district" and nav else
                "district-no-tender-route" if authority == "district" else "other-authority")
        out.append({"district": link["district"], "lang": link["lang"], "requested": link["requested"],
                    "final": link["final"], "chain": link["chain"], "title": title, "authority": authority,
                    "tender_route": nav[0]["href"] if nav else None, "class": kind, "flags": flags})
    return {"destinations": out, "districts": len({d["district"] for d in out}), "variants": len(out),
            "flagged": sorted({(d["district"], d["lang"]) for d in out if d["flags"]})}


_CALL = re.compile(r"(\d+)\s*(?:st|nd|rd|th)?\s*call", re.I)


def index_archive(rows):
    """B19.14 Index archive rows by issuer, full memo and call number; the notice type comes from its own column."""
    events = {}
    for r in rows:
        call = _CALL.search(r["call"] or "")
        key = (fold(r["issuer"]), comparison(r["memo"]), int(call[1]) if call else None)
        ev = events.setdefault(key, {"issuer": r["issuer"], "memo": r["memo"], "call": key[2],
                                     "type": fold(r["type"]), "subject": r["subject"], "date": dmy(r["date"])[0],
                                     "pages": []})
        ev["pages"].append(r["page"])
    ordered = [events[k] for k in sorted(events, key=lambda k: (k[0], k[1], k[2] or 0))]
    return {"events": ordered, "count": len(ordered)}


_UTILITY_COLUMNS = {"nit no": "nit", "name of work": "work", "sale of tender paper manual": "manual_sale",
                    "download": "download", "last date of submission": "submission", "date of opening": "opening"}
_KINDS = [("cancellation", re.compile(r"\bhereby cancelled\b", re.I)),
          ("extension", re.compile(r"\bextension of date\b|\bis extended\b", re.I)),
          ("nit", re.compile(r"\bnotice inviting tender\b", re.I))]
_CITES = re.compile(r"\bNIT No\.?\s*(\S+?)[.,]?(?:\s|$)")
_FILE_MEMO = re.compile(r"\bMemo No\.?\s*(\S+?)[.,]?(?:\s|$)")


def classify_file(url, text):
    """B19.15 Classify a linked file by its own text and read the NIT it cites."""
    kind = next((k for k, p in _KINDS if p.search(text)), "other")
    cites, memo = _CITES.search(text), _FILE_MEMO.search(text)
    return {"url": url, "kind": kind, "cites": cites[1] if cites else None, "memo": memo[1] if memo else None}


def _span(text):
    days = dmy(text)
    return {"from": days[0], "to": days[-1]} if days else None


def utility_rows(html, files, base):
    """B19.15 Read schedules by column heading and expand every nested anchor in every cell of a utility row."""
    table = tables(html, base=base)[0]
    cols = _columns(table[0], _UTILITY_COLUMNS)
    out = {}
    for row in table[1:]:
        cells = dict(zip(cols, row))
        nit = cells["nit"]["text"]
        docs = [dict(classify_file(a["href"], files.get(a["href"], "")), cell=fold(head["text"]))
                for head, c in zip(table[0], row) for a in c["links"]]
        out[nit] = {"work": cells["work"]["text"],
                    "schedule": {"manual_sale": _span(cells["manual_sale"]["text"]),
                                 "download": _span(cells["download"]["text"]),
                                 "submission": dmy_time(cells["submission"]["text"]),
                                 "opening": dmy_time(cells["opening"]["text"])},
                    "files": sorted(docs, key=lambda d: d["url"]),
                    "foreign": [d["url"] for d in docs if d["cites"] and comparison(d["cites"]) != comparison(nit)]}
    return out


def district_pagination(pages, state_records):
    """B19-3 Walk every archive page against its visible control and keep events beyond the state register."""
    declared = {int(_CONTROL.search(p["control"])[2]) for p in pages if _CONTROL.search(p["control"])}
    total = max(declared) if declared else 0
    seen = sorted(p["page"] for p in pages)
    events = index_archive([r for p in pages for r in p["rows"]])
    state = {comparison(r["memo"]) for r in state_records}
    beyond = [(e["issuer"], e["memo"], e["call"]) for e in events["events"] if comparison(e["memo"]) not in state]
    missing = [n for n in range(1, total + 1) if n not in seen]
    return {"pages_declared": total, "pages_seen": seen, "missing_pages": missing, "events": events["count"],
            "beyond_state_register": beyond, "state": "complete" if not missing and len(declared) == 1 else "unverified"}
