"""R28 Combined read-model query: notice predicates, a one-lot EXISTS over lot predicates, sort and pages."""
from v3.r28 import authority, dates, decision, money, place
from v3.r28.core import Rejected, digest, fold

PAGE = 2


def _text(notice, registry):
    return fold(" ".join([notice["title"], notice["category"], registry[notice["authority"]]["name"]]))


def _notice_ok(n, f, registry, family, now):
    if not n["verified"]:
        return False
    if f.get("scope") == "national" and not authority.national(n, registry):
        return False
    if family is not None and n["authority"] not in family:
        return False
    if not place.notice_place_ok(n, f):
        return False
    if f.get("published_from") and dates.published_in(n, f["published_from"], f["published_to"]) is not True:
        return False
    if f.get("amended_since") and not decision.amended_since(n, f["amended_since"]):
        return False
    if f.get("status") and decision.resolve_status(n, now) != f["status"]:
        return False
    words = fold(f.get("q") or "").split()
    text = _text(n, registry).split()
    return all(w in text for w in words)


def _lot_ok(n, lot, f, documents):
    if not place.lot_place_ok(n, lot, f):
        return False
    if not money.financial_lots({"lots": [lot]}, f):
        return False
    if f.get("start_from") and dates.start_in(n, lot, f["start_from"], f["start_to"]) is not True:
        return False
    if f.get("closing_from") and dates.closing_in(n, lot, f["closing_from"], f["closing_to"]) is not True:
        return False
    return documents is None or lot["id"] in documents


def _criteria(filters):
    f = filters.as_dict()
    f.pop("cursor", None)
    if f.get("include_unknown_estimate") not in (None, "1"):
        raise Rejected("invalid_flag", key="include_unknown_estimate")
    f["include_unknown_estimate"] = f.get("include_unknown_estimate") == "1"
    for kind in ("published", "start", "closing"):
        if bool(f.get(kind + "_from")) != bool(f.get(kind + "_to")):
            raise Rejected("half_open_date_range", field=kind)
    return decision.ensure_window_ok(f)


def search(notices, filters, registry, now):
    """R28 Every lot predicate is evaluated on the same current lot; status is resolved at query time."""
    f = _criteria(filters)
    family = (authority.department_family(authority.resolve_department(f["department"], registry), registry)
              if f.get("department") else None)
    hits = {}
    for n in notices:
        if not _notice_ok(n, f, registry, family, now):
            continue
        documents = decision.downloadable_lots(n) if f.get("documents") == "downloadable" else None
        lots = [lot["id"] for lot in money.current_lots(n) if _lot_ok(n, lot, f, documents)]
        if lots:
            hits[n["id"]] = lots
    order = sorted(hits)
    if f.get("sort") == "closing":
        def soonest(nid):
            n = next(x for x in notices if x["id"] == nid)
            values = [dates.effective_closing(n, lot) for lot in money.current_lots(n) if lot["id"] in hits[nid]]
            values = [v for v in values if v]
            return (not values, min(values) if values else "", nid)
        order.sort(key=soonest)
    elif f.get("sort") == "value":
        def largest(nid):
            n = next(x for x in notices if x["id"] == nid)
            values = [lot["estimate"] for lot in money.current_lots(n)
                      if lot["id"] in hits[nid] and lot["estimate"] is not None]
            return (not values, -max(values) if values else 0, nid)
        order.sort(key=largest)
    return {"ids": order, "lots": {k: hits[k] for k in order}, "count": len(order), "criteria": digest(f)}


def page(result, filters, size=PAGE):
    """R28.24 A cursor is bound to the exact criteria; clearing any filter must also drop it."""
    cursor = filters.get("cursor")
    offset = 0
    if cursor:
        head, _, bound = cursor.partition(".")
        if not head.isdigit() or bound != result["criteria"][:12]:
            raise Rejected("stale_cursor", cursor=cursor)
        offset = int(head)
    items = result["ids"][offset:offset + size]
    end = offset + size
    return {"items": items, "total": result["count"],
            "next": f"{end}.{result['criteria'][:12]}" if end < result["count"] else None}
