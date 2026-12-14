"""R28 group 2: work-state and district joins, procurement class, invitation method and facet counts."""
from collections import Counter

from v3.r28.core import Rejected

CLASSES = ("works", "goods", "services")
METHODS = ("open", "limited", "single", "eoi")


def confirmed(lot):
    return [s for s in lot["sites"] if s["confirmed"]]


def work_state_lots(notice, state):
    """R28.06 Join the state filter to confirmed lot work sites by lot ID; the issuer office is never read."""
    return [lot["id"] for lot in notice["lots"] if any(s["state"] == state for s in confirmed(lot))]


def district_pairs(notices, districts, state=None):
    """R28.07 EXISTS over a lot's confirmed districts: each (notice, lot) pair is returned at most once."""
    wanted = set(districts)
    if not wanted:
        raise Rejected("no_district_selected")
    return sorted({(n["id"], lot["id"]) for n in notices for lot in n["lots"]
                   if any(s["district"] in wanted and (state is None or s["state"] == state)
                          for s in confirmed(lot))})


def class_lots(notice, cls):
    """R28.08 Use the procurement class on the matched lot/item, never the department's usual class."""
    if cls not in CLASSES:
        raise Rejected("unknown_procurement_class", cls=cls)
    return [lot["id"] for lot in notice["lots"] if lot["class"] == cls]


def method_ok(notice, method):
    """R28.09 Compare the coded invitation method only; title words and category play no part."""
    if method not in METHODS:
        raise Rejected("unknown_method", method=method)
    return notice["method"] == method


def lot_place_ok(notice, lot, f):
    """R28.06-10 Place and class predicates for one lot (all must hold on the same lot)."""
    sites = confirmed(lot)
    if f.get("state") and not any(s["state"] == f["state"] for s in sites):
        return False
    if f.get("districts") and not any(s["district"] in f["districts"] for s in sites):
        return False
    return not f.get("class") or bool(class_lots({"lots": [lot]}, f["class"]))


def notice_place_ok(notice, f):
    if f.get("method") and not method_ok(notice, f["method"]):
        return False
    return not f.get("category") or notice["category"] == f["category"]


def place_search(notices, f):
    """R28.06-10 Notice IDs with at least one lot meeting every place/class filter, plus their lots."""
    hits = {}
    for n in notices:
        if not notice_place_ok(n, f):
            continue
        lots = [lot["id"] for lot in n["lots"] if lot_place_ok(n, lot, f)]
        if lots:
            hits[n["id"]] = sorted(set(lots))
    return dict(sorted(hits.items()))


def facets(notices, f):
    """R28.10 Each facet applies every other filter and counts distinct notice IDs per value."""
    without_category = {k: v for k, v in f.items() if k != "category"}
    categories = Counter(n["category"] for n in notices if n["id"] in place_search(notices, without_category))
    without_district = {k: v for k, v in f.items() if k != "districts"}
    district_hits = place_search(notices, without_district)
    districts = Counter()
    for n in notices:
        if n["id"] not in district_hits:
            continue
        seen = {s["district"] for lot in n["lots"] if lot["id"] in district_hits[n["id"]]
                for s in confirmed(lot) if s["district"] and (not f.get("state") or s["state"] == f["state"])}
        districts.update(sorted(seen))
    return {"category": dict(sorted(categories.items())), "district": dict(sorted(districts.items()))}
