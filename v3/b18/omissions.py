"""B18 group 5 controls: coverage register, submission channels, Kannada extraction, empty results and refresh diffs."""
import re
from collections import OrderedDict

from values import normalize  # reuse the repository's stated-currency amount reader
from v3.b18.common import PageReader, Rejected, destination, digits, fold, ist_date, ref
from v3.b18.directory import role

REQUIRED = ("last_evidence", "owner")


def coverage_register(headings, imported, en_links, tracked, evidence, owner, checked):
    """B18.21 Left join from the 40 heading IDs: offices, distinct and checked routes, evidence date, owner, gaps."""
    offices, routes = {}, {}
    for link in en_links:
        kind, _ = role(link["label"], link["url"])
        dest = destination(link["url"])[1]
        if kind == "issuer":
            offices.setdefault(link["tab"], set()).add(dest)
        if kind in ("issuer", "service", "review"):
            routes.setdefault(link["tab"], OrderedDict())[dest] = None
    gaps = {}
    for key, row in tracked.items():
        lang, t, slot = key.split(":")
        if lang == "en" and row["state"] != "verified-replacement":
            gaps.setdefault(t, []).append("blank-link:%s" % slot)
    present = set(imported)
    rows = OrderedDict()
    for h in headings:
        t = h["tab"]
        mine = list(routes.get(t, ()))
        done = [d for d in mine if d in checked]
        row = {"en": h["en"], "kn": h["kn"], "offices": len(offices.get(t, ())), "routes": len(mine),
               "routes_checked": len(done), "last_evidence": evidence.get(t), "owner": owner,
               "gaps": list(gaps.get(t, [])), "flags": []}
        if not row["offices"]:
            row["gaps"].append("no-child-offices")
        row["gaps"] += ["unchecked-route:" + d for d in mine if d not in checked]
        if t not in present:
            row["flags"].append("missing-from-import")
        row["flags"] += ["missing-" + f for f in REQUIRED if row[f] is None]
        rows[t] = row
    extra = sorted(present - set(rows))
    return {"rows": dict(rows), "headings": len(rows), "missing_headings": [t for t, r in rows.items()
                                                                           if "missing-from-import" in r["flags"]],
            "unknown_imported": extra, "open_gaps": sum(len(r["gaps"]) for r in rows.values()),
            "unchecked_routes": sum(r["routes"] - r["routes_checked"] for r in rows.values())}


def submission_channels(notices, portal_index):
    """B18.22 Read each notice's submission clause; a portal detail ID comes only from the portal index, not a link."""
    index = {ref(k): v for k, v in portal_index.items()}
    out = OrderedDict()
    for n in notices:
        channel, page = "unknown", None
        for number, text in enumerate(n["pages"], 1):
            words = text.lower()
            if "submit" not in words:
                continue
            if re.search(r"e-?mail", words):
                channel = "email"
            elif re.search(r"online through|procurement portal|e-procurement", words):
                channel = "kppp-portal"
            elif re.search(r"sealed|in person|by post|by hand", words):
                channel = "physical"
            page = number
            break
        detail = index.get(ref(n["ref"]))
        mentions = [u for u in n["links"] if "kppp" in (destination(u)[1] or "")]
        out[n["ref"]] = {"issuer": n["issuer"], "channel": channel, "clause_page": page,
                         "portal_detail_id": detail, "listing": "listed" if detail else "not-listed",
                         "portal_mentions": mentions,
                         "note": ("portal-link-is-not-a-listing" if mentions and not detail else None)}
    return {"notices": dict(out), "unknown": [k for k, v in out.items() if v["channel"] == "unknown"],
            "portal_without_listing": [k for k, v in out.items() if v["channel"] == "kppp-portal" and not
                                       v["portal_detail_id"]]}


def _read(field, text):
    if field == "reference":
        return ref(text)
    if field == "amount":
        return normalize(digits(text), "emd", "en-IN")["amount"]
    return ist_date(text)


def check_extraction(extracted, crops):
    """B18.23 Compare Kannada extractions with reviewed page crops; hold on disagreement, escalate unreadable text."""
    out = OrderedDict()
    for nid, fields in extracted.items():
        rows = OrderedDict()
        for field, text in fields.items():
            crop = crops[nid][field]
            if "�" in (text or "") or crop.get("unreadable") or not crop.get("text"):
                rows[field] = {"state": "escalated", "page": crop["page"]}
                continue
            try:
                got, want = _read(field, text), _read(field, crop["text"])
            except Rejected:
                rows[field] = {"state": "escalated", "page": crop["page"]}
                continue
            rows[field] = ({"state": "accepted", "value": got, "page": crop["page"]} if got == want and got else
                           {"state": "held", "extracted": got, "crop": want, "page": crop["page"]})
        states = {r["state"] for r in rows.values()}
        gate = "escalated" if "escalated" in states else "held" if "held" in states else "release"
        out[nid] = {"fields": dict(rows), "alert": gate}
    return {"notices": dict(out), "release": [k for k, v in out.items() if v["alert"] == "release"]}


def classify_results(pages, control):
    """B18.24 Zero notices count only behind a rendered empty marker and a passing known-record positive control."""
    read = {}
    for name, page in pages.items():
        reader = PageReader(page["html"])
        table = next((t for t in reader.tables if t["headers"]), None)
        rows = [r for r in (table["rows"] if table else []) if len(r) == len(table["headers"])]
        read[name] = (page["status"], reader, table, rows)
    status, _, _, rows = read[control["page"]]
    passed = status == 200 and any(r and r[0] == control["ref"] for r in rows)
    out = OrderedDict()
    for name, (status, reader, table, rows) in read.items():
        marker = fold(reader.text("empty-result")) == "no records found"
        if status == 404 and name.endswith("archive"):
            state = "missing-archive"
        elif status != 200:
            state = "fetch-failure"
        elif rows:
            state = "listed"
        elif table and marker:
            state = "confirmed-empty" if passed else "held-parser-unproven"
        elif reader.scripts and not reader.root_text:
            state = "unverified-shell"
        else:
            state = "unverified"
        out[name] = {"status": status, "state": state, "rows": len(rows)}
    return {"control": "passed" if passed else "failed", "pages": dict(out),
            "zero_accepted": [k for k, v in out.items() if v["state"] == "confirmed-empty"]}


def snapshot(en_links, kn_links):
    """B18.25 Issuer identities by tab and destination with each language's label (services and blanks left out)."""
    out = OrderedDict()
    for link in en_links:
        kind, dest = destination(link["url"])
        if kind == "url" and role(link["label"], link["url"])[0] == "issuer":
            out.setdefault(dest, {"tab": link["tab"], "en": link["label"], "kn": None})
    services = {destination(l["url"])[1] for l in en_links if role(l["label"], l["url"])[0] == "service"}
    for link in kn_links:
        kind, dest = destination(link["url"])
        if kind != "url" or dest in services:
            continue
        row = out.setdefault(dest, {"tab": link["tab"], "en": None, "kn": None})
        row["kn"] = row["kn"] or link["label"]
    return dict(out)


def refresh_diff(baseline, current, exclusions):
    """B18.25 Added, removed, renamed and unresolved issuers; every removal needs a dated exclusion reason."""
    notes = {e["id"]: e for e in exclusions if e.get("date") and e.get("reason")}
    added = sorted(k for k in current if k not in baseline)
    removed, silent = [], []
    for k in sorted(baseline):
        if k in current:
            continue
        (removed.append(dict(notes[k])) if k in notes else silent.append(k))
    renamed = [{"id": k, "lang": lang, "old": baseline[k][lang], "new": current[k][lang]}
               for k in sorted(current) if k in baseline for lang in ("en", "kn")
               if baseline[k][lang] and current[k][lang] and baseline[k][lang] != current[k][lang]]
    unresolved = [{"id": k, "missing": [lang for lang in ("en", "kn") if not v[lang]]}
                  for k, v in sorted(current.items()) if not (v["en"] and v["kn"])]
    return {"added": added, "removed": removed, "removed_without_reason": silent, "renamed": renamed,
            "unresolved": unresolved, "state": "needs-review" if silent else "accepted",
            "counts": {"baseline": len(baseline), "current": len(current)}}


def roster_claim(coverage, diff, resolutions):
    """B18-5 The roster is complete only when no heading is missing and no Kannada-only unit lacks an English identity."""
    blocking = ["missing-heading:" + t for t in coverage["missing_headings"]]
    for row in diff["unresolved"]:
        if "en" in row["missing"] and row["id"] not in resolutions:
            blocking.append("kannada-only:" + row["id"])
    blocking += ["silent-removal:" + k for k in diff["removed_without_reason"]]
    notes = ["translation-gap:" + r["id"] for r in diff["unresolved"] if r["missing"] == ["kn"]]
    return {"complete": not blocking, "blocking": blocking, "notes": notes,
            "resolved": sorted(k for k in resolutions), "record": {"visibility": "private",
                                                                   "review": "pending-v3-reviewer"}}
