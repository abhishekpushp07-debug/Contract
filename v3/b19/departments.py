"""B19 group 1 (department keys): directory import, filter comparison, alternate labels, route register, authorities."""
import re
from collections import Counter

from v3.b19.common import fold, options

PLACEHOLDER_VALUES = ("", "0")
ROLES = {"publication": ("notice-link",), "submission": ("submission-page",)}
AFFILIATION_DOCS = ("notification", "office-order", "act", "annual-report", "allocation-of-business")
AUTHORITY_TYPES = ("board", "university", "directorate", "local_body", "utility")


def _pairs(html):
    return [{"id": o["value"], "label": o["label"]} for o in options(html) if o["value"] not in PLACEHOLDER_VALUES]


def _repeated(values):
    return sorted(v for v, n in Counter(values).items() if n > 1)


def import_directory(html, observed_on, source):
    """B19.01 Read option values and unmodified labels into a dated snapshot; check uniqueness before folding."""
    pairs = _pairs(html)
    flags = []
    for did in _repeated(p["id"] for p in pairs):
        flags.append({"flag": "repeated-id", "id": did, "labels": [p["label"] for p in pairs if p["id"] == did]})
    for label in _repeated(p["label"] for p in pairs):
        flags.append({"flag": "repeated-label", "label": label, "ids": [p["id"] for p in pairs if p["label"] == label]})
    folded = {}
    for p in pairs:
        folded.setdefault(fold(p["label"]), set()).add(p["label"])
    for key, labels in sorted(folded.items()):
        if len(labels) > 1:
            flags.append({"flag": "label-collision-after-folding", "labels": sorted(labels)})
    unique = sorted({(p["id"], p["label"]) for p in pairs})
    return {"source": source, "observed_on": observed_on, "rows": len(pairs), "unique_pairs": len(unique),
            "unique_ids": len({p["id"] for p in pairs}), "pairs": pairs, "flags": flags,
            "state": "promoted" if not flags else "held"}


def compare_filter(snapshot, filter_html):
    """B19.02 Count repeats on each side, then join by ID and report new, missing, renamed and repeated IDs."""
    left = snapshot["pairs"]
    right = _pairs(filter_html)
    rep = {"directory": _repeated(p["id"] for p in left), "filter": _repeated(p["id"] for p in right)}
    once_l = {p["id"]: p["label"] for p in left if p["id"] not in rep["directory"]}
    once_r = {p["id"]: p["label"] for p in right if p["id"] not in rep["filter"]}
    ids_l, ids_r = {p["id"] for p in left}, {p["id"] for p in right}
    matches = sorted(i for i in once_l if i in once_r and fold(once_l[i]) == fold(once_r[i]))
    renamed = [{"id": i, "directory": once_l[i], "filter": once_r[i]}
               for i in sorted(once_l) if i in once_r and fold(once_l[i]) != fold(once_r[i])]
    report = {"entries": {"directory": len(left), "filter": len(right)}, "matches": len(matches),
              "matched_ids": matches, "new": sorted(ids_r - ids_l), "missing": sorted(ids_l - ids_r),
              "renamed": renamed, "repeated": rep}
    report["complete"] = (report["matches"] == snapshot["unique_ids"] == len(right) and not report["new"]
                          and not report["missing"] and not renamed and not rep["directory"] and not rep["filter"])
    return report


_PREFIX = re.compile(r"^(?:department of|dept\.? of)\s+|\s+(?:department|dept\.?)$")


def _label_key(label):
    return _PREFIX.sub("", fold(label)).strip()


def map_alternate(departments, entries):
    """B19.03 Model each directory link as a node pointing at one or more department IDs; keep every own label."""
    index = {}
    for did, label in departments.items():
        index.setdefault(_label_key(label), []).append(did)
    out = {did: {"label": label, "directory_labels": [], "links": []} for did, label in departments.items()}
    links, unmatched, ambiguous = {}, [], []
    for e in entries:
        hits = index.get(_label_key(e["label"]), [])
        if len(hits) != 1:
            (ambiguous if hits else unmatched).append(e["label"])
            continue
        did = hits[0]
        out[did]["directory_labels"].append(e["label"])
        out[did]["links"].append(e["url"])
        node = links.setdefault(e["url"], {"titles": [], "departments": []})
        node["departments"].append(did)
        if e["title"] not in node["titles"]:
            node["titles"].append(e["title"])
    shared = {url: node for url, node in sorted(links.items()) if len(node["departments"]) > 1}
    return {"departments": out, "distinct_departments": len(out), "links": len(links), "shared": shared,
            "unmatched": unmatched, "ambiguous": ambiguous}


def route_register(departments, evidence, reviewer, recheck_on):
    """B19.04 Publication and submission evidence in separate columns; empty roles queue for a named reviewer."""
    rows, queue = {}, []
    for did in departments:
        row = {}
        for role, kinds in ROLES.items():
            mine = [e for e in evidence if e["department"] == did and e["role"] == role]
            proof = sorted(e["url"] for e in mine if e["kind"] in kinds and e.get("url"))
            if proof:
                row[role] = {"state": "verified", "evidence": proof}
                continue
            reason = "filter-only" if any(e["kind"] == "filter-entry" for e in mine) else "no-evidence"
            row[role] = {"state": "gap", "reason": reason, "owner": reviewer, "recheck": recheck_on}
            queue.append({"department": did, "role": role, "reason": reason, "owner": reviewer,
                          "recheck": recheck_on})
        rows[did] = row
    accounted = all(all(c["state"] == "verified" or (c.get("owner") and c.get("recheck")) for c in r.values())
                    for r in rows.values())
    verified = {role: sum(1 for r in rows.values() if r[role]["state"] == "verified") for role in ROLES}
    return {"rows": rows, "queue": queue, "verified": verified, "accounted": accounted}


def filter_entries(report):
    """B19.04 Turn filter matches into evidence rows of kind filter-entry (never sufficient on their own)."""
    return [{"department": did, "role": "publication", "kind": "filter-entry", "url": None}
            for did in report["matched_ids"]]


def classify_authorities(nodes):
    """B19.05 Record each node's type; a parent link needs a dated affiliation document, otherwise it stays empty."""
    out, review = {}, []
    for n in nodes:
        ev = n.get("evidence") or {}
        if ev.get("kind") in AFFILIATION_DOCS and ev.get("doc") and ev.get("dated"):
            out[n["id"]] = {"type": n["type"], "label": n["label"], "parent": n["parent"], "state": "affiliated",
                            "affiliation": {"doc": ev["doc"], "dated": ev["dated"], "kind": ev["kind"]}}
        else:
            reason = "unsupported-evidence:%s" % (ev.get("kind") or "none")
            out[n["id"]] = {"type": n["type"], "label": n["label"], "parent": None, "state": "unresolved",
                            "affiliation": None, "reason": reason}
            review.append({"node": n["id"], "claimed_parent": n.get("parent"), "reason": reason})
    by_type = {t: sorted(k for k, v in out.items() if v["type"] == t and v["state"] == "affiliated")
               for t in AUTHORITY_TYPES}
    return {"nodes": out, "evidenced_by_type": by_type, "types_without_evidence": sorted(t for t, v in by_type.items()
                                                                                          if not v),
            "review": review}


def department_keys(snapshot, report, alternate):
    """B19-1 Department keys come from the native directory; a combined directory link never removes a key."""
    keys = sorted(p["id"] for p in snapshot["pairs"])
    combined = [{"url": url, "departments": node["departments"],
                 "labels": [alternate["departments"][d]["directory_labels"][0] for d in node["departments"]]}
                for url, node in alternate["shared"].items()]
    distinct = len(set(keys)) == len(keys) == alternate["distinct_departments"]
    return {"keys": keys, "distinct": distinct, "count": len(set(keys)), "filter_matches": report["matches"],
            "diff": {"alternate_links": alternate["links"], "department_keys": len(set(keys)),
                     "combined_links": combined, "unmatched_entries": alternate["unmatched"]},
            "review": {"state": "pending-private-review", "record": "diff kept in receipts ledger"}}
