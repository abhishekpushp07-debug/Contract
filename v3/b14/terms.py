"""B14 group 4 controls: Birsinghpur correction, MPPHSCL update substance, tourism versions, Bhopal revisions, rounds."""
import re
from datetime import datetime

from v3.b14.common import Rejected, at, fold, ref, sha

_SEQ = re.compile(r"\b(?:extension|corrigendum)(?:\s*no\.?)?\s*[-–]?\s*(\d+|i{1,3}|iv|v)\b", re.I)
_SIGNED = re.compile(r"dated\s*(\d{2})\.(\d{2})\.(\d{4})", re.I)
_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5}
DOC_TYPES = (("comparative-statement", ("comparative statement",)),
             ("final-status", ("final status", "finalised", "finalized")),
             ("clarification", ("clarification",)),
             ("corrigendum", ("corrigendum", "amendment", "extended")))


def link_correction(eoi, correction):
    """B14.16 Tie page 1 of the correction to the dated EOI, then record deadline and clause revisions separately."""
    cited = correction["cites"]
    if ref(cited["ref"]) != ref(eoi["ref"]):
        raise Rejected("reference-mismatch", cited=cited["ref"], eoi=eoi["ref"])
    if datetime.strptime(cited["date"], "%d.%m.%Y").date().isoformat() != eoi["date"]:
        raise Rejected("date-mismatch", cited=cited["date"], eoi=eoi["date"])
    revisions, closing, clauses = [], eoi["closing"], dict(eoi["clauses"])
    for item in correction["items"]:
        if item["field"] == "closing":
            at(item["value"])
            revisions.append({"field": "closing", "from": closing, "to": item["value"], "page": correction["page"]})
            closing = item["value"]
        elif item["field"] == "clause":
            if item["clause"] not in clauses:
                raise Rejected("unknown-clause", clause=item["clause"])
            revisions.append({"field": "clause " + item["clause"], "from": clauses[item["clause"]],
                              "to": item["value"], "page": correction["page"]})
            clauses[item["clause"]] = item["value"]
        else:
            raise Rejected("unknown-field", field=item["field"])
    return {"ref": eoi["ref"], "eoi_date": eoi["date"], "correction": correction["id"],
            "visual_check": correction.get("visual_check", "pending"), "revisions": revisions,
            "current": {"closing": closing, "clauses": clauses},
            "original": {"closing": eoi["closing"], "clauses": dict(eoi["clauses"])}}


def doc_substance(attachments):
    """B14.17 Type each attachment from its own text against its T-number; the section heading is kept, not trusted."""
    out, counts = {}, {}
    for att in sorted(attachments, key=lambda a: (a["t"], a["file"])):
        text = fold(att["text"])
        kind = next((name for name, words in DOC_TYPES if any(w in text for w in words)), "unclassified")
        out.setdefault(att["t"], []).append({"file": att["file"], "type": kind, "section": att["section"]})
        counts[kind] = counts.get(kind, 0) + 1
    return {"tenders": out, "counts": dict(sorted(counts.items()))}


def _sequence(signed_text):
    seq, signed = _SEQ.search(signed_text or ""), _SIGNED.search(signed_text or "")
    number = None
    if seq:
        token = seq.group(1).lower()
        number = int(token) if token.isdigit() else _ROMAN[token]
    day = "%s-%s-%s" % (signed.group(3), signed.group(2), signed.group(1)) if signed else None
    return number, day


def version_extensions(items):
    """B14.18 Keep every distinct file under one title; mark a latest only when signed sequence and dates agree."""
    titles = {}
    for item in sorted(items, key=lambda i: i["id"]):
        group = titles.setdefault(fold(item["title"]), {"title": item["title"], "versions": {}, "uploads": []})
        group["uploads"].append(item["id"])
        digest_ = sha(item["bytes"])
        if digest_ in group["versions"]:
            continue
        number, signed = _sequence(item["signed_text"])
        group["versions"][digest_] = {"upload": item["id"], "issued": item["issued"], "sequence": number,
                                      "signed": signed}
    out = {}
    for key, group in sorted(titles.items()):
        versions = sorted(group["versions"].items(), key=lambda kv: (kv[1]["issued"], kv[1]["upload"]))
        seqs = [v["sequence"] for _, v in versions]
        dates = [v["signed"] for _, v in versions]
        verified = (None not in seqs and None not in dates and len(set(seqs)) == len(seqs)
                    and [v for _, v in sorted(versions, key=lambda kv: kv[1]["sequence"])] ==
                    [v for _, v in sorted(versions, key=lambda kv: (kv[1]["signed"], kv[1]["sequence"]))])
        latest = max(versions, key=lambda kv: kv[1]["sequence"])[0] if verified else None
        out[group["title"]] = {"versions": dict(versions), "uploads": group["uploads"], "retained": len(versions),
                               "state": "verified" if verified else "pending-verification", "latest": latest}
    return out


def match_revisions(originals, revisions):
    """B14.19 Match each revision by the reference printed inside it and its scheduled service, or stay provisional."""
    by_ref = {ref(o["ref"]): o for o in originals}
    out = {}
    for rev in sorted(revisions, key=lambda r: r["id"]):
        service = fold(rev["schedule_service"])
        printed = rev.get("printed_ref")
        candidates = sorted(o["id"] for o in originals if fold(o["service"]) in service)
        if printed and ref(printed) in by_ref:
            original = by_ref[ref(printed)]
            if fold(original["service"]) in service:
                out[rev["id"]] = {"state": "matched", "original": original["id"], "basis": "printed-ref+service"}
            else:
                out[rev["id"]] = {"state": "provisional", "original": None, "reason": "service-mismatch",
                                  "candidates": [original["id"]] + [c for c in candidates if c != original["id"]]}
        else:
            out[rev["id"]] = {"state": "provisional", "original": None,
                              "reason": "unknown-ref" if printed else "no-printed-ref", "candidates": candidates}
    return out


def _key(tender, call, lot=None):
    return "%s/%s" % (tender, call) + ("/lot-%s" % lot if lot is not None else "")


def round_history(events):
    """B14.20 Index by tender, call and lot; a cancellation closes the old unit and a reissue links to its predecessor."""
    calls, links = {}, {}
    for ev in sorted(events, key=lambda e: (e["date"], e["id"])):
        key = _key(ev["tender"], ev["call"])
        if ev["kind"] == "publish":
            if key in calls:
                raise Rejected("duplicate-call", call=key)
            cited = ev.get("cites")
            if cited:
                prior = calls.get(_key(cited["tender"], cited["call"]))
                lots = (prior or {}).get("lots", {})
                scope = [str(cited["lot"])] if cited.get("lot") is not None else list(lots)
                if prior is None or not scope or any(lots.get(l) != "cancelled" for l in scope):
                    raise Rejected("predecessor-open", call=key, cites=_key(cited["tender"], cited["call"],
                                                                            cited.get("lot")))
                links[key] = _key(cited["tender"], cited["call"], cited.get("lot"))
            calls[key] = {"tender": ev["tender"], "lots": {str(l): "open" for l in ev["lots"]}, "events": [ev["id"]]}
            continue
        call = calls.get(key)
        if call is None:
            raise Rejected("unknown-call", call=key, event=ev["id"])
        targets = [str(ev["lot"])] if ev.get("lot") is not None else list(call["lots"])
        for lot in targets:
            if call["lots"].get(lot) != "open":
                raise Rejected("call-closed", call=key, lot=lot, event=ev["id"])
            call["lots"][lot] = "cancelled" if ev["kind"] == "cancel" else ev["outcome"]
        call["events"].append(ev["id"])
    for call in calls.values():
        states = set(call["lots"].values())
        call["state"] = ("closed-cancelled" if states == {"cancelled"} else
                         "partly-cancelled" if "cancelled" in states else
                         "open" if states == {"open"} else "concluded" if "open" not in states else "in-progress")
    search = {}
    for key, call in calls.items():
        search.setdefault(call["tender"], []).append(key)
    return {"calls": dict(sorted(calls.items())), "links": dict(sorted(links.items())),
            "search": {k: sorted(v) for k, v in sorted(search.items())}}


def apply_event(register, eoi, correction, extracted_fields, probe):
    """B14-4 Apply the correction as one event only when every change page 1 announces was extracted; then probe."""
    missing = sorted(set(correction["announces"]) - set(extracted_fields))
    if missing:
        raise Rejected("partial-event", correction=correction["id"], missing=missing)
    linked = link_correction(eoi, dict(correction, items=[i for i in correction["items"]
                                                           if (i.get("clause") or i["field"]) in extracted_fields]))
    if any(e["correction"] == correction["id"] for e in register["events"]):
        return register
    current = linked["current"]
    terms = dict(register["terms"])
    terms[eoi["ref"]] = current
    return {"terms": terms,
            "events": register["events"] + [{"correction": correction["id"],
                                             "fields": [r["field"] for r in linked["revisions"]]}],
            "probe": {"at": probe, "open": at(probe) < at(current["closing"]),
                      "security": current["clauses"]["19(i)"]}}
