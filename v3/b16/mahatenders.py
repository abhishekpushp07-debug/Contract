"""B16 group 2 controls: MahaTenders organisation list, office chains, ICT trace, frozen samples and resumable scans."""
from nic.reader import _prompt  # reuse the repository's session-expiry and access-prompt wording rules
from v3.b16.common import Rejected, digest, fold, ref

PERMITTED = ("navigation", "authorised-export")
HEADERS = ["S.No", "Organisation Name", "Tender Count"]


def read_org_list(pages, headers=HEADERS):
    """B16.06 Import only a complete table: no expiry text, expected headers, capture time and matching page totals."""
    if not pages:
        return {"state": "unavailable", "reason": "no-pages", "roster": None, "captured_at": None}
    route = pages[0]["route"]
    if route not in PERMITTED:
        raise Rejected("route-not-permitted", route=route)
    rows, stated, captured = [], set(), set()
    for page in sorted(pages, key=lambda p: p["page"]):
        prompt = _prompt([page.get("text", "")])
        if prompt or page["status"] != 200:
            return {"state": "unavailable", "reason": prompt or "http-%d" % page["status"], "status": page["status"],
                    "page": page["page"], "roster": None, "captured_at": page.get("captured_at")}
        if page["headers"] != list(headers) or not page["rows"]:
            return {"state": "unavailable", "reason": "no-organisation-table", "status": 200, "page": page["page"],
                    "roster": None, "captured_at": page.get("captured_at")}
        if not page.get("captured_at"):
            return {"state": "unavailable", "reason": "no-capture-time", "status": 200, "page": page["page"],
                    "roster": None, "captured_at": None}
        rows.extend(page["rows"])
        stated.add(page["stated_total"])
        captured.add(page["captured_at"])
    if len({p["page"] for p in pages}) != pages[0]["of"]:
        return {"state": "unavailable", "reason": "missing-page", "status": 200, "page": None, "roster": None,
                "captured_at": min(captured)}
    if stated != {len(rows)}:
        return {"state": "unavailable", "reason": "page-total-mismatch", "status": 200, "page": None, "roster": None,
                "captured_at": min(captured), "stated": sorted(stated), "rows": len(rows)}
    roster = {}
    for _serial, name, count in rows:
        if name in roster:
            raise Rejected("duplicate-organisation", name=name)
        roster[name] = int(count)
    return {"state": "listed", "reason": None, "status": 200, "page": None, "roster": roster,
            "captured_at": min(captured), "pages": len(pages), "total": len(rows)}


def refresh_register(register, result, seen_at):
    """B16-2 Only a listed result re-verifies the roster; an unavailable list keeps the old roster and logs a gap."""
    if result["state"] == "listed":
        return {"roster": dict(result["roster"]), "verified_at": result["captured_at"], "gaps": list(register["gaps"])}
    gap = {"at": seen_at, "reason": result["reason"], "page": result.get("page")}
    return {"roster": dict(register["roster"]), "verified_at": register["verified_at"],
            "gaps": list(register["gaps"]) + [gap]}


def _dept_name(label):
    text = fold(label)
    return text[:-len(" department")] if text.endswith(" department") else text


def map_chains(orgs, departments, units):
    """B16.07 Keep portal IDs and raw paths; match to dated departments and units; queue gaps on both sides."""
    depts = {fold(en): code for code, _mr, en in departments}
    unit_index = {(u["dept"], fold(u["name"])): u["unit_id"] for u in units}
    mapped, unmatched_portal = {}, []
    used_depts, used_units = set(), set()
    for org in sorted(orgs, key=lambda o: o["org_id"]):
        code = depts.get(_dept_name(org["path"][0]))
        if code is None:
            unmatched_portal.append({"org_id": org["org_id"], "raw_path": list(org["path"]),
                                     "reason": "no-dated-department"})
            continue
        levels, missing = [], []
        for name in org["path"][1:]:
            unit = unit_index.get((code, fold(name)))
            levels.append(unit)
            if unit is None:
                missing.append(name)
            else:
                used_units.add(unit)
        used_depts.add(code)
        mapped[org["org_id"]] = {"raw_path": list(org["path"]), "department": code, "units": levels,
                                 "unmatched_levels": missing}
    return {"mapped": mapped, "unmatched_portal": unmatched_portal,
            "departments_without_portal": sorted(c for c, _mr, _en in departments if c not in used_depts),
            "units_without_portal": sorted(u["unit_id"] for u in units if u["unit_id"] not in used_units)}


def trace_reference(reference, route):
    """B16.08 Log list, detail, files and corrections separately; the issuer copy cannot stand in for the portal."""
    want = ref(reference)
    listed = [r for r in route["list"] if ref(r["reference"]) == want]
    if len(listed) > 1:
        raise Rejected("ambiguous-reference", reference=reference, tenders=sorted(r["tender_id"] for r in listed))
    tender = listed[0]["tender_id"] if listed else None
    detail = route["detail"].get(tender) if tender else None
    detail_ok = bool(detail) and ref(detail["reference"]) == want
    copy = route.get("issuer_copy")
    log = {"list": {"tender_id": tender, "org": listed[0]["org"] if listed else None},
           "detail": {"url": detail["url"] if detail_ok else None, "state": "matched" if detail_ok else "missing"},
           "files": [f["name"] for f in route["files"].get(tender, [])] if detail_ok else [],
           "corrections": [c["no"] for c in route["corrigenda"].get(tender, [])] if detail_ok else [],
           "issuer_copy": {"url": copy["url"], "sha": copy["sha"], "matches_reference": ref(copy["reference"]) == want}
           if copy else None}
    state = "verified" if (tender and detail_ok) else "unverified"
    reason = None if state == "verified" else ("not-listed" if not tender else "portal-detail-missing")
    return {"reference": want, "destination": state, "reason": reason, "log": log}


def freeze_sample(items, frozen_at):
    """B16.09 Freeze a manual sample per route and stage; unreachable routes are recorded, not sampled."""
    if not frozen_at:
        raise Rejected("sample-not-timestamped")
    rows = sorted(({k: v for k, v in i.items()} for i in items), key=lambda i: (i["route"], i["stage"]))
    return {"frozen_at": frozen_at, "items": rows, "digest": digest({"at": frozen_at, "items": rows})}


def compare_sample(sample, observed):
    """B16.09 Compare source IDs, dates and document links against the frozen sample, route by route."""
    if observed["captured_at"] <= sample["frozen_at"]:
        raise Rejected("capture-before-sample", sample=sample["frozen_at"], captured=observed["captured_at"])
    seen = {o["source_id"]: o for o in observed["items"]}
    out = {}
    for item in sample["items"]:
        key = "%s|%s" % (item["route"], item["stage"])
        if item.get("reachable") is False:
            out[key] = {"source_id": None, "state": "unreachable", "mismatch": []}
            continue
        got = seen.get(item["source_id"])
        if got is None:
            out[key] = {"source_id": item["source_id"], "state": "missing", "mismatch": ["source_id"]}
            continue
        diff = [f for f in ("dates", "files") if got[f] != item[f]]
        out[key] = {"source_id": item["source_id"], "state": "match" if not diff else "mismatch", "mismatch": diff}
    return {"frozen_at": sample["frozen_at"], "captured_at": observed["captured_at"], "routes": out,
            "matched": sum(v["state"] == "match" for v in out.values())}


def new_scan():
    return {"ids": [], "last": None, "edges": {}, "interruptions": [], "resumes": [], "duplicates": 0,
            "complete": False}


def scan(state, responses):
    """B16.10 Read pages in order; stop at an expiry page without calling it empty; dedupe repeated IDs on resume."""
    state = {**state, "ids": list(state["ids"]), "edges": dict(state["edges"]),
             "interruptions": list(state["interruptions"]), "resumes": list(state["resumes"])}
    seen = set(state["ids"])
    expected = state["last"]["page"] + 1 if state["last"] else 1
    if state["interruptions"] and responses:
        state["resumes"].append({"from": state["last"], "first_page": responses[0]["page"]})
    for page in responses:
        if page["page"] > expected:  # a skipped page would silently lose its records
            state["interruptions"].append({"page": page["page"], "reason": "page-gap", "resume_after": state["last"]})
            return {**state, "result": "interrupted"}
        expected = max(expected, page["page"] + 1)
        prompt = _prompt([page.get("text", "")])
        if prompt or page["status"] != 200:
            state["interruptions"].append({"page": page["page"], "reason": prompt or "http-%d" % page["status"],
                                           "resume_after": state["last"]})
            return {**state, "result": "interrupted"}
        for tender_id in page["rows"]:
            if tender_id in seen:
                state["duplicates"] += 1
                continue
            seen.add(tender_id)
            state["ids"].append(tender_id)
            state["last"] = {"id": tender_id, "page": page["page"]}
        if page["rows"]:
            state["edges"][str(page["page"])] = [page["rows"][0], page["rows"][-1]]
        if page["last"]:
            state["complete"] = True
    result = "listed" if state["ids"] else ("verified-empty" if state["complete"] else "incomplete")
    return {**state, "result": result}


def rescan_final(state, page):
    """B16-2 Re-read the saved final page; new or dropped IDs and moved edges are reported, never re-added."""
    prompt = _prompt([page.get("text", "")])
    if prompt:
        return {"state": {**state}, "changed": None, "reason": prompt, "new_ids": [], "dropped": []}
    saved = state["edges"].get(str(page["page"]))
    known = set(state["ids"])
    old_rows = [i for i in state["ids"] if saved and saved[0] <= i <= saved[1]]
    new_ids = [i for i in page["rows"] if i not in known]
    dropped = [i for i in old_rows if i not in page["rows"]]
    edges = [page["rows"][0], page["rows"][-1]] if page["rows"] else None
    updated = {**state, "ids": list(state["ids"]) + new_ids, "edges": {**state["edges"], str(page["page"]): edges}}
    if new_ids:
        updated["last"] = {"id": new_ids[-1], "page": page["page"]}
    return {"state": updated, "changed": edges != saved, "reason": None, "new_ids": new_ids, "dropped": dropped}
