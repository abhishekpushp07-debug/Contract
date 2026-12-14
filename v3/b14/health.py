"""B14 group 3 controls: MPPHSCL T-number catalogue, MPPGCL attachment reading, utility disposal, tourism and Bhopal."""
import re
from datetime import datetime

from taxonomy.rules import path as category_path  # reuse the repository's works/goods/services category chain
from v3.b14.common import IST, Rejected, fold, ref, sha

_T = re.compile(r"\bT\s*[-–.]?\s*0*(\d{2,5})\b")
_QTY = re.compile(r"(?:quantity|मात्रा)\s*[:\-]\s*([\d,]+)\s*(nos\.?|numbers|copies|sets)?", re.I)
_CUTOFF = re.compile(r"last date (?:and time )?(?:of|for) (?:receipt|submission)[^:]*:\s*(\d{2})\.(\d{2})\.(\d{4})"
                     r"(?:\s*(?:up ?to|till)\s*(\d{1,2})[:.](\d{2})\s*(?:hrs|hours)?\s*(\(?ist\)?)?)?", re.I)
_REF = re.compile(r"([0-9०-९]+\s*/\s*[A-Z]+\s*/\s*[A-Z]+\s*/\s*[0-9०-९]{4})")
_PAID_TO_UTILITY = re.compile(r"paid by the (?:allottee|purchaser|lifter|party) to", re.I)
_DISPOSAL = re.compile(r"\b(?:allocation|disposal|sale|lifting) of (?:dry )?(?:fly )?ash\b", re.I)
_ENROL = re.compile(r"\b(?:registration|enrolment|empanelment) of transporters?\b", re.I)
_WORKS = re.compile(r"\b(?:civil works?|construction|raising)\b", re.I)
_SUPPLY = re.compile(r"\bsupply\b", re.I)
_JOB = ("recruitment", "contractual", "walk-in", "post of", "भर्ती", "संविदा", "पदों")
_CANCEL = ("cancellation", "cancelled", "निरस्त", "रद्द")
_TENDER = ("tender", "request for proposal", "expression of interest", "rfp", "eoi", "निविदा")
_INTERNAL = re.compile(r"^(?:order|आदेश)\b|committee is constituted|समिति (?:का )?गठ", re.I)
_INVITE = re.compile(r"\b(?:rates|quotations|bids|offers) (?:are )?invited\b|(?:दरें|निविदा) आमंत्रित", re.I)


def t_number(text):
    found = _T.search(text or "")
    return "T-%s" % found.group(1) if found else None


def catalogue(sections):
    """B14.11 Group listing rows by T-number across sections; union files and keep every source section once."""
    out, rows = {}, 0
    for section in sections:
        for row in section["rows"]:
            rows += 1
            key = t_number(row["ref"])
            if key is None:
                raise Rejected("no-t-number", section=section["heading"], ref=row["ref"])
            entry = out.setdefault(key, {"sections": [], "files": []})
            where = section.get("capture", "") + "#" + section["heading"] if section.get("capture") else section["heading"]
            if where not in entry["sections"]:
                entry["sections"].append(where)
            entry["files"] = sorted(set(entry["files"]) | set(row["files"]))
    return {"tenders": dict(sorted(out.items())), "count": len(out), "rows_seen": rows}


def read_attachment(file, permitted):
    """B14.12 Read quantity with its unit and the receipt cutoff with its local time, each cited to a page."""
    if file["route"] not in permitted:
        raise Rejected("file-not-permitted", file=file["name"], route=file["route"])
    quantity = cutoff = None
    for page_no, text in enumerate(file["pages"], start=1):
        if quantity is None and (q := _QTY.search(text)):
            if not q.group(2):
                raise Rejected("unit-missing", file=file["name"], page=page_no)
            quantity = {"value": int(q.group(1).replace(",", "")), "unit": q.group(2).rstrip(".").title(),
                        "page": page_no}
        if cutoff is None and (c := _CUTOFF.search(text)):
            if c.group(4) is None:
                raise Rejected("cutoff-time-missing", file=file["name"], page=page_no)
            day, month, year, hour, minute = (int(c.group(i)) for i in range(1, 6))
            cutoff = {"local": datetime(year, month, day, hour, minute, tzinfo=IST).isoformat(), "page": page_no,
                      "zone_printed": bool(c.group(6))}
    if quantity is None or cutoff is None:
        raise Rejected("field-missing", file=file["name"], quantity=quantity is not None, cutoff=cutoff is not None)
    return {"sha": sha("\f".join(file["pages"])), "quantity": quantity, "cutoff": cutoff}


def read_attachments(files, permitted):
    return {f["name"]: read_attachment(f, permitted) for f in sorted(files, key=lambda f: f["name"])}


def classify_utility(notices):
    """B14.13 Read payment direction and purpose first; ash disposal and transporter enrolment never count as buying."""
    out, counts = {}, {"goods": 0, "works": 0, "services": 0, "disposal": 0, "registration": 0}
    for notice in notices:
        text = notice["title"] + ". " + notice["text"]
        if _PAID_TO_UTILITY.search(text) or _DISPOSAL.search(text):
            kind, chain = "disposal", None
        elif _ENROL.search(text):
            kind, chain = "registration", None
        elif _WORKS.search(text):
            chain = category_path("civil", "T2")
            kind = chain[0]
        elif _SUPPLY.search(text):
            chain = category_path("equipment", "T2")
            kind = chain[0]
        else:
            raise Rejected("unclassified", notice=notice["id"])
        counts[kind] += 1
        out[notice["id"]] = {"class": kind, "category": chain}
    return {"notices": out, "counts": counts}


def _has(text, words):
    folded = fold(text)
    return any(fold(w) in folded for w in words)


def tourism_feed(items, tenders):
    """B14.14 Classify bilingual headings (jobs first), link cancellations by folded reference, exclude job posts."""
    known = {ref(t): t for t in tenders}
    cancellations, listed, jobs, other = {}, [], [], []
    for item in sorted(items, key=lambda i: i["id"]):
        heading = item["heading"]
        if _has(heading, _JOB):
            jobs.append(item["id"])
        elif _has(heading, _CANCEL):
            found = _REF.search(heading)
            key = ref(found.group(1)).replace(" ", "") if found else None
            if key not in known:
                raise Rejected("cancellation-unlinked", item=item["id"], ref=key)
            cancellations.setdefault(known[key], []).append({"item": item["id"], "lang": item["lang"]})
        elif _has(heading, _TENDER):
            listed.append(item["id"])
        else:
            other.append(item["id"])
    return {"cancellations": cancellations, "tenders": listed, "excluded_jobs": jobs, "other": other}


def pair_archive(active, archive):
    """B14.15 An empty active view never hides archive supplier requests; internal orders are indexed apart."""
    if active["status"] != 200:
        state = "unavailable"
    elif active["rows"]:
        state = "listed"
    elif fold(active.get("message", "")) in ("no records found", "कोई रिकॉर्ड नहीं"):
        state = "verified-empty"
    else:
        state = "unverified-empty"
    historic, internal, unclassified = {}, [], []
    for doc in sorted(archive, key=lambda d: (d["date"], d["id"])):
        if _INTERNAL.search(doc["title"]) or _INTERNAL.search(doc["text"]):
            internal.append(doc["id"])
        elif _INVITE.search(doc["text"]):
            historic[doc["id"]] = {"date": doc["date"], "year": doc["date"][:4], "title": doc["title"]}
        else:
            unclassified.append(doc["id"])
    return {"active": {"state": state, "count": len(active["rows"])}, "historic": historic, "internal": internal,
            "unclassified": unclassified}


def group_counts(mp05_captures, utility, tourism_items, tourism_tenders, active, archive):
    """B14-3 Count distinct procurement records per source; repeated MPPHSCL captures add provenance, not tenders."""
    sections = [dict(s, capture=c["id"]) for c in mp05_captures for s in c["sections"]]
    health = catalogue(sections)
    power = classify_utility(utility)["counts"]
    tourism = tourism_feed(tourism_items, tourism_tenders)
    district = pair_archive(active, archive)
    counts = {"health": health["count"], "power_goods": power["goods"], "power_works": power["works"],
              "tourism_tenders": len(tourism["tenders"]), "district_historic": len(district["historic"])}
    return {"counts": counts, "total": sum(counts.values()), "health_ids": sorted(health["tenders"]),
            "health_rows_seen": health["rows_seen"],
            "provenance": {k: v["sections"] for k, v in health["tenders"].items()}}
