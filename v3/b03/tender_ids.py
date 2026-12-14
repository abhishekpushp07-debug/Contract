"""B03 group 3 (tender identity): scoped references, folded lookups, lot keys, rail events and VSSC links."""
import re
import unicodedata
from datetime import date

from identity.model import comparison
from identity.model import key as scoped_key
from v3.b03.common import Rejected, sha

_YEAR = re.compile(r"(20\d\d)(?:\s*-\s*(\d\d))?")


def fiscal_period(day, start_month):
    """Documented fiscal year label such as 2025-26 for an April start."""
    d = date.fromisoformat(day)
    first = d.year if d.month >= start_month else d.year - 1
    return f"{first}-{(first + 1) % 100:02d}" if start_month != 1 else str(first)


def scoped_reference(notice, calendars):
    """B03.11 Reference key = legal issuer + documented fiscal period + printed token; source year kept."""
    calendar = calendars.get(notice["issuer"])
    if calendar is None:
        raise Rejected("fiscal-calendar-undocumented", issuer=notice["issuer"], notice=notice["id"])
    period = fiscal_period(notice["published"], calendar["start_month"])
    token = comparison(notice["ref"])
    year = _YEAR.search(notice["ref"])
    return {"key": scoped_key("ref", notice["issuer"], period, token), "issuer": notice["issuer"],
            "fiscal_period": period, "token": token, "printed": notice["ref"],
            "source_year": year.group(0) if year else None, "basis": calendar["citation"]}


def group_invitations(notices, calendars):
    """B03.11 Group notices into invitations only when issuer, fiscal period and token all agree."""
    groups = {}
    for n in notices:
        ref = scoped_reference(n, calendars)
        entry = groups.setdefault(ref["key"], {k: ref[k] for k in ("issuer", "fiscal_period", "token", "source_year")})
        entry.setdefault("members", []).append(n["id"])
    ordered = sorted(groups.items(), key=lambda kv: kv[1]["members"][0])
    return {"invitations": len(groups), "groups": [dict(v, key=k) for k, v in ordered]}


def fold(printed):
    """B03.12 Punctuation- and case-folded lookup key; never a replacement for the printed reference."""
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", printed).casefold())


def index_references(records):
    """B03.12 Keep each printed string immutable beside its folded key and list fold collisions."""
    entries, by_fold = [], {}
    for r in records:
        folded = fold(r["printed"])
        entries.append({"id": r["id"], "printed": r["printed"], "folded": folded})
        by_fold.setdefault(folded, []).append(r)
    collisions = [{"folded": f, "printed": sorted({r["printed"] for r in rs}), "ids": sorted(r["id"] for r in rs)}
                  for f, rs in sorted(by_fold.items()) if len({r["printed"] for r in rs}) > 1]
    return {"entries": entries, "collisions": collisions}


def lookup(index, query):
    """B03.12 Exact printed matches are separate from folded candidates that need source comparison."""
    exact = sorted(e["id"] for e in index["entries"] if e["printed"] == query)
    candidates = sorted(e["id"] for e in index["entries"] if e["folded"] == fold(query) and e["printed"] != query)
    return {"query": query, "exact": exact, "candidates": candidates}


def lot_keys(invitation_id, lots):
    """B03.13 Lot identity = invitation ID + issuer lot code; deadlines attach by that key, not position."""
    keyed, ambiguous = {}, []
    for position, lot in enumerate(lots, 1):
        code = (lot.get("code") or "").strip()
        if not code:
            ambiguous.append({"position": position, "title": lot["title"], "reason": "unnumbered-lot"})
            continue
        k = f"{invitation_id}#lot:{code}"
        if k in keyed:
            raise Rejected("duplicate-lot-code", invitation=invitation_id, code=code)
        keyed[k] = {"code": code, "title": lot["title"], "deadline": lot["deadline"], "position": position}
    return {"invitation": invitation_id, "lots": keyed, "ambiguous": ambiguous}


_RAIL_REF = re.compile(r"Tender No\.?\s*(\d{8})")
_RAIL_EVENT = re.compile(r"(Pre-bid meeting on|Corrigendum dated)\s+(\d{2})\.(\d{2})\.(\d{4})")


def rail_event(doc):
    """B03.14 Read unit, reference, event kind and event date from a document's text, not its bytes."""
    ref, event = _RAIL_REF.search(doc["text"]), _RAIL_EVENT.search(doc["text"])
    if not ref or not event:
        raise Rejected("rail-event-unreadable", source=doc["source"])
    kind = "pre-bid-meeting" if event.group(1).startswith("Pre-bid") else "corrigendum"
    return {"unit": doc["unit"], "reference": ref.group(1), "event": kind,
            "event_date": f"{event.group(4)}-{event.group(3)}-{event.group(2)}"}


def link_rail_documents(docs):
    """B03.14 Group documents into events by unit, reference and date; content hashes are attachments only."""
    events = {}
    for doc in docs:
        e = rail_event(doc)
        k = scoped_key("rail-event", e["unit"], e["reference"], e["event"], e["event_date"])
        entry = events.setdefault(k, dict(e, documents={}))
        digest = sha(doc["bytes"])
        entry["documents"].setdefault(digest, {"sha256": digest, "sources": []})
        if doc["source"] not in entry["documents"][digest]["sources"]:
            entry["documents"][digest]["sources"].append(doc["source"])
    out = []
    for k, e in sorted(events.items(), key=lambda kv: (kv[1]["event_date"], kv[1]["event"])):
        out.append(dict(e, key=k, documents=sorted(e["documents"].values(), key=lambda d: d["sha256"])))
    invitations = sorted({(e["unit"], e["reference"]) for e in out})
    return {"events": out, "event_count": len(out), "document_count": sum(len(e["documents"]) for e in out),
            "invitations": [list(i) for i in invitations]}


_VSSC_REF = re.compile(r"\b(E\d{2}/\d{2,3})\b")


def link_extension(attachment, parents, listed_under=None):
    """B03.15 Write one link per confirmed parent named inside a shared file; order and bytes never merge."""
    refs = sorted(set(_VSSC_REF.findall(attachment["text"])))
    digest = sha(attachment["bytes"])
    links = [{"parent": parents[r], "ref": r, "sha256": digest} for r in refs if r in parents]
    return {"sha256": digest, "refs": refs, "links": links, "listed_under": listed_under,
            "unconfirmed": [r for r in refs if r not in parents]}


def merge_links(results):
    """B03.15 Union links across observations keyed by (parent, file digest); identical files keep all parents."""
    keyed = {}
    for res in results:
        for link in res["links"]:
            keyed.setdefault((link["parent"], link["sha256"]), link)
    links = [keyed[k] for k in sorted(keyed)]
    return {"links": links, "parents": sorted({link["parent"] for link in links}),
            "files": sorted({link["sha256"] for link in links})}
