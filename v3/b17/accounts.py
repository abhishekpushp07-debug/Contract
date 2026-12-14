"""B17 group 1 controls: appropriation grants, dated reconciliation, subsidiaries, office codes and local issuers."""
from collections import Counter

from v3.b17.common import Rejected, digest, fold

ARITY = {"rename": lambda f, t: f == 1 and t == 1, "split": lambda f, t: f == 1 and t >= 2,
         "merger": lambda f, t: f >= 2 and t == 1, "addition": lambda f, t: f == 0 and t == 1}


def seed_register(rows, last=108, expected_kinds=None):
    """B17.01 Store grants by page, position and heading and prove 1..last appear exactly once in any printed order."""
    expected_kinds = expected_kinds or {"department": 26, "legislature": 1}
    seen, placed, headings, printed = Counter(), {}, {}, []
    for row in rows:
        n = row["grant"]
        if type(n) is not int:
            raise Rejected("grant-not-integer", grant=n, page=row["page"], position=row["position"])
        seen[n] += 1
        printed.append(n)
        placed.setdefault(str(n), []).append({"page": row["page"], "position": row["position"],
                                              "heading_id": row["heading_id"]})
        head = headings.setdefault(row["heading_id"], {"name": row["heading"], "kind": row["kind"], "grants": []})
        head["grants"].append(n)
    missing = [n for n in range(1, last + 1) if not seen[n]]
    repeated = sorted(n for n, c in seen.items() if c > 1)
    outside = sorted(n for n in seen if not 1 <= n <= last)
    kinds = dict(sorted(Counter(h["kind"] for h in headings.values()).items()))
    flags = ([{"flag": "missing-grant", "grants": missing}] if missing else []) + \
            ([{"flag": "repeated-grant", "grants": repeated}] if repeated else []) + \
            ([{"flag": "outside-range", "grants": outside}] if outside else []) + \
            ([{"flag": "heading-count", "expected": expected_kinds, "observed": kinds}] if kinds != expected_kinds
             else [])
    for head in headings.values():
        head["grants"] = sorted(head["grants"])
    return {"rows": len(rows), "grants": placed, "headings": headings, "kinds": kinds, "flags": flags,
            "printed_inversions": [[a, b] for a, b in zip(printed, printed[1:]) if b < a],
            "accounted": not flags}


def reconcile(baseline, orders, directory, reviewed=()):
    """B17.02 Apply dated allocation orders as links old->new with order and paragraph; keep the rest visible."""
    current = {h["id"]: {"name": h["name"], "since": None, "basis": "baseline"} for h in baseline}
    links, log, review = [], [], []
    for order in sorted(orders, key=lambda o: (o.get("effective") or "9999", o["order"])):
        problem = None
        if not order.get("effective"):
            problem = "missing-effective-date"
        elif not order.get("para"):
            problem = "missing-paragraph"
        elif not ARITY[order["kind"]](len(order["from"]), len(order["to"])):
            problem = "wrong-arity"
        elif any(f not in current for f in order["from"]):
            problem = "unknown-predecessor"
        if problem:
            review.append({"order": order["order"], "para": order.get("para"), "kind": order["kind"],
                           "from": list(order["from"]), "successors": [t["id"] for t in order["to"]],
                           "reason": problem})
            continue
        for old in order["from"]:
            current.pop(old)
        for new in order["to"]:
            current[new["id"]] = {"name": new["name"], "since": order["effective"], "basis": order["order"]}
            for old in order["from"] or [None]:
                links.append({"old": old, "new": new["id"], "kind": order["kind"], "effective": order["effective"],
                              "order": order["order"], "para": order["para"]})
        log.append({"order": order["order"], "para": order["para"], "kind": order["kind"],
                    "effective": order["effective"], "from": list(order["from"]),
                    "to": [t["id"] for t in order["to"]]})
    names = {fold(v["name"]): k for k, v in current.items()}
    listed = {fold(n): n for n in directory["names"]}
    unmatched_directory = sorted(listed[n] for n in listed if n not in names)
    unmatched_headings = sorted(k for n, k in names.items() if n not in listed)
    pending = sorted([{"item": l["new"], "why": "addition"} for l in links if l["kind"] == "addition"] +
                     [{"item": f, "why": r["reason"]} for r in review for f in r["from"]] +
                     [{"item": n, "why": "unmatched-directory-name"} for n in unmatched_directory] +
                     [{"item": k, "why": "heading-not-in-directory"} for k in unmatched_headings],
                     key=lambda p: (p["item"], p["why"]))
    return {"current": dict(sorted(current.items())), "links": links, "log": log, "review": review,
            "unmatched_directory": unmatched_directory, "unmatched_headings": unmatched_headings,
            "pending": [p for p in pending if p["item"] not in reviewed],
            "reviewed": [p for p in pending if p["item"] in reviewed], "directory_as_of": directory["as_of"]}


def map_subsidiaries(departments, rows, charts, group_sizes):
    """B17.03 Link each subsidiary ID to its parent; colliding IDs are quarantined and every parent gets a chart or gap."""
    entities, review = {}, []
    for row in rows:
        clash = entities.get(row["id"])
        if row["id"] in departments or (clash and clash["name"] != row["name"]):
            review.append({"id": row["id"], "name": row["name"], "reason": "id-collision",
                           "with": departments.get(row["id"]) or clash["name"]})
            continue
        if row["parent"] == row["id"]:
            review.append({"id": row["id"], "name": row["name"], "reason": "self-parent", "with": row["name"]})
            continue
        entities[row["id"]] = {"name": row["name"], "type": row["type"], "parent": row["parent"]}
    for sid, ent in entities.items():
        if ent["parent"] not in departments and ent["parent"] not in entities:
            review.append({"id": sid, "name": ent["name"], "reason": "unknown-parent", "with": ent["parent"]})
    parents = sorted(set(departments) | {e["parent"] for e in entities.values() if e["parent"] in entities})
    evidence = {}
    for pid in parents:  # left join: every parent is kept, with its dated chart or an explicit gap
        chart = charts.get(pid)
        evidence[pid] = dict(chart, state="dated-chart") if chart and chart.get("date") else \
            {"state": "gap", "reason": "no-dated-chart"}
    groups = {}
    for pid, expected in group_sizes.items():
        children = sorted(k for k, e in entities.items() if e["parent"] == pid)
        groups[pid] = {"children": children, "expected": expected, "distinct": len(children) == expected and
                       pid in entities and pid not in children}
    for sid, ent in entities.items():
        ent["path"] = _path(sid, entities, departments)
    return {"entities": dict(sorted(entities.items())), "parents": evidence, "groups": groups, "review": review,
            "counts": {"dated-chart": sum(1 for v in evidence.values() if v["state"] == "dated-chart"),
                       "gap": sum(1 for v in evidence.values() if v["state"] == "gap")}}


def _path(sid, entities, departments):
    chain, node = [sid], entities[sid]["parent"]
    while node in entities and node not in chain:
        chain.append(node)
        node = entities[node]["parent"]
    return list(reversed(chain + ([node] if node in departments else [])))


def register_offices(rows, baseline):
    """B17.04 Key offices by code system and literal code; jurisdiction and postal city stay separate fields."""
    offices, review = {}, []
    for row in rows:
        code = row["code"]
        if type(code) is not str or code != row["source_text"]:
            review.append({"system": row["system"], "source_text": row["source_text"], "imported": code,
                           "reason": "code-not-literal"})
            continue
        key = "%s:%s" % (row["system"], code)
        if key in offices:
            review.append({"system": row["system"], "source_text": code, "imported": code, "reason": "duplicate-key"})
            continue
        offices[key] = {k: row[k] for k in ("office", "division", "jurisdiction", "postal_city", "district")}
    counts = dict(sorted(Counter(k.split(":", 1)[0] for k in offices).items()))
    by_city = {}
    for key, office in sorted(offices.items()):
        by_city.setdefault(office["postal_city"], []).append(key)
    mismatch = [{"system": s, "baseline": n, "observed": counts.get(s, 0)} for s, n in sorted(baseline.items())
                if counts.get(s, 0) != n]
    return {"offices": offices, "counts": counts, "baseline_mismatch": mismatch, "review": review,
            "by_city": by_city, "state": "baseline-matched" if not mismatch and not review else "review"}


def office_for(register, system, code_text):
    """B17-1 Resolve a printed office code to exactly one keyed office; the postal city is never used to match."""
    key = "%s:%s" % (system, code_text)
    if key not in register["offices"]:
        raise Rejected("unknown-office-code", key=key)
    return key


def district_register(districts, bodies, notices, offices):
    """B17.05 Traverse district -> local body -> institution with own issuer IDs; notices stay with their printed issuer."""
    nodes = {d["id"]: {"kind": "district", "name": d["name"], "parent": None, "current_url": d["notice_page"],
                       "archive_url": d["archive"]} for d in districts}
    alias = {}
    for b in bodies:
        nodes[b["id"]] = {"kind": b["kind"], "name": b["name"], "parent": b["parent"], "current_url": b["current_url"],
                          "archive_url": b["archive_url"]}
        for label in [b["name"]] + b["aliases"]:
            alias[fold(label)] = b["id"]
    paired = {}
    for d in districts:
        mapped = sorted(k for k, o in offices["offices"].items() if o["district"] == d["code"])
        gaps = [g for g, missing in (("no-notice-page", not d["notice_page"]), ("no-archive", not d["archive"]),
                                     ("no-offices", not mapped)) if missing]
        paired[d["id"]] = {"notice_page": d["notice_page"], "archive": d["archive"], "offices": len(mapped),
                           "bodies": sorted(b["id"] for b in bodies if b["district"] == d["code"]), "gaps": gaps}
    by_issuer, review = {}, []
    for n in notices:
        printed = alias.get(fold(n["issuer_label"]))
        if printed is None:
            review.append({"notice": n["id"], "reason": "unknown-issuer-label", "label": n["issuer_label"]})
            continue
        if n["issuer_id"] != printed:
            review.append({"notice": n["id"], "reason": "issuer-reassigned", "assigned": n["issuer_id"],
                           "printed": printed})
        by_issuer.setdefault(printed, []).append(n["id"])
    return {"nodes": dict(sorted(nodes.items())), "districts": paired, "notices_by_issuer": dict(sorted(by_issuer.items())),
            "review": review, "chains": {k: _chain(k, nodes) for k in sorted(nodes) if nodes[k]["kind"] == "institution"}}


def _chain(node, nodes):
    out = [node]
    while nodes[out[-1]]["parent"]:
        out.append(nodes[out[-1]]["parent"])
    return list(reversed(out))


def works_check(register, notices, districts):
    """B17-1 City and district works notices resolve to distinct VLC offices even when they share a postal city."""
    resolved = {n["id"]: office_for(register, n["system"], n["office_code"]) for n in notices}
    by_city = {}
    for nid, key in resolved.items():
        by_city.setdefault(register["offices"][key]["postal_city"], set()).add(key)
    return {"resolved": resolved, "distinct_per_city": {c: sorted(k) for c, k in sorted(by_city.items())},
            "jurisdictions": {k: register["offices"][k]["jurisdiction"] for k in sorted(set(resolved.values()))},
            "district_offices": {d: v["offices"] for d, v in districts["districts"].items()},
            "digest": digest(sorted(resolved.items()))}
