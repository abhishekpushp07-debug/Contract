"""B19 group 5 (West Bengal omissions): coverage audit, diagnostics, sample audit, office aliases, exceptions."""
from v3.b19.common import digest, fold, host, plus_days, sha

ROSTER_SIZE = 54


def coverage_audit(departments, buyers, district_links, checks):
    """B19.21 Join the roster to checks by department ID and count departments, buyers, links and routes apart."""
    by_dept, buyers_by = {}, {}
    for c in checks:
        by_dept.setdefault(c["department"], []).append(c)
    for b in buyers:
        buyers_by.setdefault(b["department"], set()).add(b["buyer"])
    rows = {}
    for did in departments:
        mine = by_dept.get(did, [])
        state = ("untested" if not mine else "verified" if any(c["result"] == "verified" for c in mine) else "failed")
        rows[did] = {"state": state, "checks": [c["check"] for c in mine], "buyers": len(buyers_by.get(did, ()))}
    verified = sorted({c["route"] for c in checks if c["result"] == "verified"})
    counts = {"departments": len(rows), "tested_departments": sum(1 for r in rows.values() if r["state"] != "untested"),
              "portal_buyers": len({b["buyer"] for b in buyers}), "district_links": len({d["url"] for d in district_links}),
              "route_ids": len({c["route"] for c in checks}), "verified_routes": len(verified)}
    flags = [{"department": did, "flag": r["state"], "buyers": r["buyers"]}
             for did, r in rows.items() if r["state"] != "verified"]
    return {"rows": rows, "counts": counts, "flags": flags, "untested": sorted(d for d, r in rows.items()
                                                                            if r["state"] == "untested")}


def _is_pdf(body):
    return body.startswith(b"%PDF-") and body.rstrip().endswith(b"%%EOF")


def diagnose(capture, history):
    """B19.22 Compare footers with row dates, sniff each PDF and fingerprint pages; history is only ever appended."""
    diags, prints = [], {}
    for page in capture["pages"]:
        newest = max(page["row_dates"])
        if page["footer"] < newest:
            diags.append({"diagnostic": "footer-older-than-rows", "page": page["page"], "footer": page["footer"],
                          "newest_row": newest})
        prints.setdefault(digest(page["rows"]), []).append(page["page"])
    repeated = [pages for pages in prints.values() if len(pages) > 1]
    for pages in repeated:
        diags.append({"diagnostic": "repeated-page", "pages": pages})
    files = {}
    for att in capture["attachments"]:
        ok = not att["name"].lower().endswith(".pdf") or _is_pdf(att["body"])
        files[att["name"]] = {"sha256": sha(att["body"]), "valid": ok}
        if not ok:
            sniff = "html" if att["body"].lstrip()[:1] == b"<" else "unknown"
            diags.append({"diagnostic": "broken-pdf", "file": att["name"], "looks_like": sniff})
    skip = {p for pages in repeated for p in pages[1:]}
    known = {h["notice"] for h in history}
    added = [{"notice": n, "first_seen": capture["run"]} for p in capture["pages"] if p["page"] not in skip
             for n in p["rows"] if n not in known]
    return {"diagnostics": diags, "files": files, "history": list(history) + added, "added": added,
            "deleted": [], "page_fingerprints": {k[:12]: v for k, v in sorted(prints.items())}}


def sample_audit(sample, records):
    """B19.23 Against a frozen sample, count zero and multiple matches in separate columns per publication type."""
    out = {}
    for kind, items in sorted(sample.items()):
        misses, dups, once = [], [], 0
        for sid, ver in items:
            hits = [r["url"] for r in records if r["type"] == kind and r["source_id"] == sid and r["version"] == ver]
            if not hits:
                misses.append([sid, ver])
            elif len(hits) > 1:
                dups.append({"item": [sid, ver], "urls": sorted(hits)})
            else:
                once += 1
        out[kind] = {"sampled": len(items), "matched_once": once, "misses": misses, "duplicates": dups,
                     "amended_in_sample": sum(1 for _, v in items if v != "v1")}
    return {"frozen": digest(sample), "by_type": out}


def office_register(offices, links):
    """B19.24 Authority IDs never come from domains; dated labels (old ones too) attach links to one office."""
    index = {}
    for o in offices:
        for lab in o["labels"]:
            index.setdefault(fold(lab["label"]), []).append((o["id"], lab))
    out = {o["id"]: {"department": o["department"], "labels": o["labels"], "urls": [], "labels_seen": []}
           for o in offices}
    unresolved, domains = [], {}
    for link in links:
        hits = index.get(fold(link["label"]), [])
        if len({h[0] for h in hits}) != 1:
            unresolved.append({"url": link["url"], "label": link["label"],
                               "reason": "ambiguous-label" if hits else "unknown-label"})
            continue
        oid, lab = hits[0]
        if link["url"] not in out[oid]["urls"]:
            out[oid]["urls"].append(link["url"])
        if lab not in out[oid]["labels_seen"]:
            out[oid]["labels_seen"].append(lab)
        domains.setdefault(host(link["url"]), set()).add(oid)
    return {"authorities": out, "count": len(out), "unresolved": unresolved,
            "shared_domains": {h: sorted(ids) for h, ids in sorted(domains.items()) if len(ids) > 1}}


def coverage_exceptions(routes, attempts):
    """B19.25 Last success stays apart from the latest attempt; only fresh success of the failed operation closes."""
    out = {}
    for r in routes:
        mine = sorted((a for a in attempts if a["route"] == r["route"]), key=lambda a: a["at"])
        same = [a for a in mine if a["operation"] == r["operation"]]
        fresh = [a for a in same if a["ok"] and a["at"] > r["opened"]]
        other = [a for a in mine if a["operation"] != r["operation"] and a["ok"] and a["at"] > r["opened"]]
        latest = mine[-1] if mine else None
        state = "closed" if fresh else "open"
        out[r["route"]] = {
            "state": state, "operation": r["operation"], "scope": r["scope"], "owner": r["owner"],
            "opened": r["opened"],
            "last_success": max((a["at"] for a in same if a["ok"]), default=None),
            "latest_attempt": {k: latest[k] for k in ("operation", "at", "ok")} if latest else None,
            "closing_evidence": {k: fresh[-1][k] for k in ("operation", "at")} if fresh else None,
            "not_closing_evidence": [{"operation": a["operation"], "at": a["at"], "reason": "different-operation"}
                                     for a in other],
            "next_verification": plus_days(max(latest["at"] if latest else r["opened"], r["opened"]), 7)
            if state == "open" else None,
            "tender_count": None,
            "tender_count_reason": "access-failure-is-not-zero" if state == "open" else "counted-from-listing-only"}
    return out


def hold_missing(roster, sources):
    """B19-5 Hold every roster key that any reconciliation source lacks; the all-departments claim waits."""
    missing = {}
    for name, keys in sorted(sources.items()):
        for did in roster:
            if did not in keys:
                missing.setdefault(did, []).append(name)
    held = sorted(missing)
    complete = len(set(roster)) == ROSTER_SIZE and not held
    return {"roster": len(set(roster)), "held": held, "missing_from": missing,
            "claim": "all-54-department-keys-reconciled" if complete else None,
            "withheld": ["key-held:%s" % d for d in held] + ([] if len(set(roster)) == ROSTER_SIZE
                                                              else ["roster-size:%d" % len(set(roster))])}
