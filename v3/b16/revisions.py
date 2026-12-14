"""B16 group 4 controls: reviewed scan fields, dated corrigenda, multi-reference extensions, calls and buyer identity."""
import re
from copy import deepcopy

from values import normalize  # reuse the repository's stated-currency amount reader
from v3.b16.common import Rejected, dmy, fold, ref

_READERS = {"emd": lambda text: normalize(text, "emd", "en-IN")["amount"], "download_close": dmy,
            "submission_close": dmy, "opening": dmy}


def review_fields(ocr, review):
    """B16.16 Accept an OCR field only when a reviewer read the same value on the same scan page."""
    reviewed = {r["field"]: r for r in review}
    out = {}
    for item in sorted(ocr, key=lambda i: i["field"]):
        read = _READERS[item["field"]]
        got = read(item["text"])
        check = reviewed.get(item["field"])
        if check is None:
            out[item["field"]] = {"state": "held", "reason": "not-reviewed", "ocr": got, "page": item["page"]}
            continue
        want = read(check["value"])
        if got == want and check["page"] == item["page"]:
            out[item["field"]] = {"state": "accepted", "value": got, "page": item["page"],
                                  "reviewed_at": check["reviewed_at"]}
        else:
            out[item["field"]] = {"state": "held", "reason": "ocr-differs-from-review", "ocr": got,
                                  "reviewed": want, "page": item["page"], "review_page": check["page"]}
    return out


def apply_corrigendum(tender, corrigendum):
    """B16.17 Join on the printed reference; change each named field separately and append its old and new value."""
    if ref(tender["reference"]) != ref(corrigendum["reference"]):
        raise Rejected("reference-mismatch", tender=tender["reference"], corrigendum=corrigendum["reference"])
    fields = dict(tender["fields"])
    history = deepcopy(tender.get("history", []))
    changed = []
    for row in corrigendum["rows"]:
        if row["field"] not in fields:
            raise Rejected("unknown-field", field=row["field"])
        new = dmy(row["new"])
        if new == fields[row["field"]]:
            continue
        history.append({"field": row["field"], "old": fields[row["field"]], "new": new,
                        "source": "corrigendum-%d" % corrigendum["no"], "dated": corrigendum["dated"],
                        "sha": corrigendum["sha"]})
        fields[row["field"]] = new
        changed.append(row["field"])
    if fields["opening"] <= fields["submission_close"]:
        raise Rejected("opening-before-close", opening=fields["opening"], submission=fields["submission_close"])
    if fields["download_close"] > fields["submission_close"]:
        raise Rejected("download-after-submission", download=fields["download_close"])
    return {"reference": ref(tender["reference"]), "fields": fields, "history": history, "changed": changed}


def window(applied, at):
    """B16-4 Submission and opening are read from their own fields at a probe time."""
    f = applied["fields"]
    return {"download": "open" if at < f["download_close"] else "closed",
            "submission": "open" if at < f["submission_close"] else "closed",
            "opening": "pending" if at < f["opening"] else "due"}


def _tkey(office, fy, number):
    return "%s|%s|%s" % (office, fy, number)


def link_extension(store, notice, tenders):
    """B16.18 Store one extension document once and link it to each cited tender by office, year and number."""
    store = deepcopy(store)
    known = {_tkey(t["office"], t["fy"], t["number"]) for t in tenders}
    store["documents"].setdefault(notice["doc_sha"], {"office": notice["office"], "fy": notice["fy"],
                                                      "title": notice["title"]})
    unresolved = []
    for number in notice["cites"]:
        key = _tkey(notice["office"], notice["fy"], number)
        if key not in known:
            unresolved.append(key)
            continue
        docs = store["links"].setdefault(key, [])
        if notice["doc_sha"] not in docs:
            docs.append(notice["doc_sha"])
    store["unresolved"] = sorted(set(store.get("unresolved", [])) | set(unresolved))
    return store


def index_calls(rows, primary="mahatransco"):
    """B16.19 Index by RFx and call; other sites become mirror sources; only a cited earlier call links a predecessor."""
    calls = {}
    for row in sorted(rows, key=lambda r: (r["site"] != primary, r["site"], r["rfx"], r["call"])):
        key = "%s#%d" % (row["rfx"], row["call"])
        entry = calls.get(key)
        if entry is None:
            calls[key] = {"rfx": row["rfx"], "call": row["call"], "sources": [row["site"]], "cites": row["cites"],
                          "title": row["title"]}
        elif row["site"] not in entry["sources"]:
            entry["sources"].append(row["site"])
    for key, entry in calls.items():
        cite = entry.pop("cites")
        if cite:
            prior = "%s#%d" % (cite["rfx"], cite["call"])
            entry["predecessor"] = prior if prior in calls else None
            entry["link_state"] = "linked" if prior in calls else "cited-prior-missing"
        else:
            entry["predecessor"] = None
            entry["link_state"] = "first-call" if entry["call"] == 1 else "no-cited-prior"
    return {"calls": dict(sorted(calls.items())), "count": len(calls)}


def assign_buyer(notice, offices, acronyms):
    """B16.20 The buyer comes from site, issuing office, zone and RFx series; title acronyms are only search hints."""
    matches = [o for o in offices if o["site"] == notice["site"] and o["zone"] == notice["location"]
               and notice["rfx"].startswith(o["series"]) and fold(o["zone"]) in fold(notice["office"])]
    buyer = {"utility": matches[0]["utility"], "zone": matches[0]["zone"]} if len(matches) == 1 else None
    tokens = re.findall(r"\b[A-Z]{2,}\b", notice["title"])
    hints = [{"acronym": t, "candidate": acronyms[t], "use": "search-hint"} for t in tokens if t in acronyms]
    return {"rfx": notice["rfx"], "buyer": buyer, "state": "assigned" if buyer else "unresolved", "hints": hints}
