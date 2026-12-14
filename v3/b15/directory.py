"""B15 group 1 controls: directory capture, body types, shared hosts, budget demands and buyer jurisdiction."""
import re

from v3.b15.common import Rejected, digest, fold, host, norm_host

TYPES = ("department", "directorate", "statutory-body", "hospital", "training-institute", "other-office")


def capture_directory(fetch, start, reference):
    """B15.01 Follow pagination to the stated last page; keep raw rows per page and flag gaps or count changes."""
    pages, flags, url, seen, declared = [], [], start, set(), None
    while url:
        if url in seen:
            flags.append({"flag": "pagination-loop", "url": url})
            break
        seen.add(url)
        page = fetch(url)
        expected = len(pages) + 1
        if page is None:
            flags.append({"flag": "page-unavailable", "page": expected, "url": url})
            break
        if page["page"] != expected:
            flags.append({"flag": "page-out-of-order", "expected": expected, "got": page["page"]})
        declared = page["of"]
        rows = [{"label": r["label"], "href": r["href"]} for r in page["rows"]]
        pages.append({"page": page["page"], "url": url, "labels": [r["label"] for r in rows],
                      "links": [r["href"] for r in rows], "categories": [r.get("category") for r in page["rows"]],
                      "digest": digest(rows)})
        url = page["next"]
    if declared is not None and len(pages) < declared:
        flags.append({"flag": "missing-final-page", "pages": list(range(len(pages) + 1, declared + 1))})
    labels = [label for p in pages for label in p["labels"]]
    links = [link for p in pages for link in p["links"]]
    counts = {"pages": len(pages), "labels": len(labels), "hosts": len({norm_host(u) for u in links}),
              "raw_hosts": len({host(u) for u in links})}
    for name in ("pages", "labels", "hosts"):
        if counts[name] != reference[name]:
            flags.append({"flag": "count-change", "field": name, "reference": reference[name], "observed": counts[name]})
    return {"state": "complete" if not flags else "incomplete", "declared_pages": declared, "counts": counts,
            "pages": pages, "flags": flags}


def classify_bodies(rows, charters, category_types):
    """B15.02 Body type and parent come only from charter or signed-notice evidence; directory headings are review hints."""
    bodies, review, unclassified = {}, [], []
    for row in rows:
        oid, ev = row["office"], charters.get(row["office"])
        if ev is None or ev["evidence"]["kind"] not in ("charter", "signed-notice") or ev["type"] not in TYPES:
            unclassified.append(oid)
            bodies[oid] = {"label": row["label"], "type": None, "parent": None, "basis": None,
                           "directory_category": row["category"]}
            continue
        bodies[oid] = {"label": row["label"], "type": ev["type"], "parent": ev["parent"],
                       "basis": {"kind": ev["evidence"]["kind"], "ref": ev["evidence"]["ref"],
                                 "source": ev["evidence"]["source"]},
                       "directory_category": row["category"]}
        hinted = category_types.get(row["category"])
        if hinted != ev["type"]:
            review.append({"office": oid, "reason": "directory-category-disagrees", "category": row["category"],
                           "evidence_type": ev["type"]})
    by_type = {t: sorted(k for k, b in bodies.items() if b["type"] == t) for t in TYPES}
    return {"bodies": bodies, "counts": {t: len(v) for t, v in by_type.items()}, "by_type": by_type,
            "unclassified": sorted(unclassified), "review": review}


def review_aliases(rows, identity, name_pairs):
    """B15.03 Group rows by normalised host, keep every raw label, and link a pair only on cited legal identity."""
    groups = {}
    for row in rows:
        groups.setdefault(norm_host(row["href"]), []).append(row)
    pairs = {}
    for name, members in sorted(groups.items()):
        if len(members) > 1:
            key = tuple(sorted(m["office"] for m in members))
            pairs.setdefault(key, set()).add("shared-host")
    for pair in name_pairs:
        pairs.setdefault(tuple(sorted(pair)), set()).add("multilingual-name")
    proofs = {tuple(sorted(p["ids"])): p for p in identity}
    labels = {r["office"]: r["label"] for r in rows}
    out = []
    for key in sorted(pairs):
        proof = proofs.get(key)
        decision = "review" if proof is None else "linked" if proof["same_legal_identity"] else "distinct"
        out.append({"ids": list(key), "labels": [labels[k] for k in key], "basis": sorted(pairs[key]),
                    "decision": decision, "evidence": proof["ref"] if proof else None})
    shared = {name: [m["label"] for m in members] for name, members in sorted(groups.items()) if len(members) > 1}
    return {"labels_kept": len(rows), "hosts": len(groups), "shared_hosts": shared, "pairs": out,
            "merged": sum(1 for p in out if p["decision"] == "linked")}


_CODE = re.compile(r"^D-(\d+)$")


def reconcile_budget(pages, rows, education_issuers, expected=36):
    """B15.04 Expand demands by code, join units to the directory and education issuers; keep education-only units."""
    demands = {}
    for page in pages:
        for demand in page["demands"]:
            if not _CODE.match(demand["code"]):
                raise Rejected("bad-demand-code", code=demand["code"])
            if demand["code"] in demands:
                raise Rejected("duplicate-demand", code=demand["code"])
            demands[demand["code"]] = demand
    directory = {fold(r["label"]): r["office"] for r in rows}
    issuers = {fold(i): i for i in education_issuers}
    units, counts = {}, {"directory": 0, "education-only": 0, "budget-only": 0}
    for code in sorted(demands, key=lambda c: int(c[2:])):
        out = []
        for unit in demands[code]["units"]:
            office = directory.get(fold(unit))
            status = "directory" if office else "education-only" if fold(unit) in issuers else "budget-only"
            counts[status] += 1
            out.append({"unit": unit, "status": status, "office": office, "education": fold(unit) in issuers})
        units[code] = out
    wanted = ["D-%d" % n for n in range(1, expected + 1)]
    missing = [c for c in wanted if c not in demands]
    extra = sorted(set(demands) - set(wanted), key=lambda c: int(c[2:]))
    edu_only = sorted(i for k, i in issuers.items() if k not in directory)
    return {"codes": sorted(demands, key=lambda c: int(c[2:])), "missing": missing, "unexpected": extra,
            "accounted": not missing and not extra, "units": units, "counts": counts,
            "education_only_issuers": edu_only}


def _group(evidence):
    if not evidence:
        return "unresolved", None
    kind = evidence["kind"]
    if kind == "statutory-description":
        enacted = fold(evidence.get("enacted_by"))
        if "legislative assembly" in enacted and "delhi" in enacted:
            return "gnctd", kind
        if "parliament" in enacted:
            return "union", kind
    elif kind == "civic-record" and fold(evidence.get("body")) in ("municipal corporation", "municipal council"):
        return "municipal", kind
    elif kind == "union-demand" and fold(evidence.get("ministry")).startswith("ministry of"):
        return "union", kind
    elif kind == "gnctd-allocation":
        return "gnctd", kind
    return "unresolved", None


def jurisdiction(buyers):
    """B15.05 Assign GNCTD, municipal, Union or unresolved from the authority's own record; worksites stay apart."""
    groups = {"gnctd": [], "municipal": [], "union": [], "unresolved": []}
    out = {}
    for bid in sorted(buyers):
        group, basis = _group(buyers[bid]["evidence"])
        groups[group].append(bid)
        out[bid] = {"group": group, "basis": basis,
                    "source": (buyers[bid]["evidence"] or {}).get("source") if basis else None}
    return {"groups": groups, "buyers": out, "worksites": {b: buyers[b]["worksite"] for b in sorted(buyers)}}


def shared_host_labels(capture, classes, aliases):
    """B15-1 Every label on a shared host survives capture, classification and alias review as its own row."""
    shared = {}
    for name, labels in aliases["shared_hosts"].items():
        rows = []
        for label in labels:
            office = next(k for k, b in classes["bodies"].items() if b["label"] == label)
            pair = next(p for p in aliases["pairs"] if office in p["ids"])
            rows.append({"label": label, "office": office, "type": classes["bodies"][office]["type"],
                         "pair_decision": pair["decision"]})
        shared[name] = rows
    return {"capture": capture["state"], "labels": capture["counts"]["labels"], "hosts": capture["counts"]["hosts"],
            "shared": shared, "distinct_labels": sum(len(v) for v in shared.values()),
            "labels_kept": aliases["labels_kept"]}
