"""B06 group 1 (channel decision): visibility records, copy comparison, route status, data-use terms and buyer pairing."""
from rights import evaluate  # reuse the dated, per-action permission engine

from v3.b06.common import Rejected, digest, gem_kind


# ---------------------------------------------------------------- B06.01
def visibility_check(search):
    """B06.01 Record one public search observation; it names only the bids it showed on that route."""
    route = search["route"]
    bids = sorted(r["bid"] for r in search["rows"])
    for bid in bids:
        gem_kind(bid)
    record = {"route": route["id"], "url": route["url"], "params": dict(search["params"]),
              "observed_at": search["observed_at"], "result_ids": sorted(r["result_id"] for r in search["rows"]),
              "bids": bids, "outcome": "rows" if bids else "empty-page-unverified"}
    record["id"] = "VIS-" + digest(record)[:12]
    return record


def visibility(records, bid, route_id):
    """B06.01 A bid counts as visible only where a record on that exact route listed it."""
    seen = [r for r in records if r["route"] == route_id and bid in r["bids"]]
    if not seen:
        return {"bid": bid, "route": route_id, "status": "unobserved", "records": []}
    return {"bid": bid, "route": route_id, "status": "observed", "records": sorted(r["id"] for r in seen),
            "last_seen": max(r["observed_at"] for r in seen)}


def category_absence(records, category):
    """B06.01 A single empty page never proves a category is empty: no full traversal or empty marker."""
    pages = [r for r in records if r["params"].get("category") == category]
    if not pages:
        return {"category": category, "status": "unobserved"}
    if any(r["bids"] for r in pages):
        return {"category": category, "status": "has-results"}
    return {"category": category, "status": "not-established", "pages": sorted(r["params"]["page"] for r in pages)}


# ---------------------------------------------------------------- B06.02
def compare_copies(rows):
    """B06.02 Compare feed, buyer and CPPP copies per bid and field; copies of one upstream count once."""
    for row in rows:
        gem_kind(row["bid"])
        if row["channel"] == "gem-feed" and not row.get("grant"):
            raise Rejected("feed-row-not-permitted", bid=row["bid"])
    out = {}
    for bid in sorted({r["bid"] for r in rows}):
        mine = [r for r in rows if r["bid"] == bid]
        fields = {}
        for name in sorted({f for r in mine for f in r["fields"]}):
            values = {}
            for r in mine:
                if name in r["fields"]:
                    values.setdefault(r["fields"][name], []).append(r)
            entries = []
            for value in sorted(values):
                group = values[value]
                ups = sorted({r["upstream"] for r in group})
                inherited = sorted(r["channel"] for r in group
                                   if any(o is not r and o["upstream"] == r["upstream"] for o in group)
                                   and r["channel"] != "gem-feed")
                entries.append({"value": value, "copies": len(group), "independent": len(ups), "upstreams": ups,
                                "channels": sorted(r["channel"] for r in group), "inherited": inherited})
            state = "agree" if len(entries) == 1 else "disputed"
            fields[name] = {"state": state, "values": entries}
        out[bid] = {"fields": fields,
                    "disputed": sorted(n for n, f in fields.items() if f["state"] == "disputed"),
                    "inherited_discrepancies": sorted({c for n, f in fields.items() if f["state"] == "disputed"
                                                       for e in f["values"] for c in e["inherited"]})}
    return out


# ---------------------------------------------------------------- B06.03
def new_board(routes):
    return {r["id"]: {"kind": r["kind"], "state": "untested", "last_check": None, "last_success": None,
                      "reason": None} for r in routes}


def _classify(response):
    if response["status"] != 200:
        return "inaccessible", "http-%d" % response["status"]
    body = response.get("body", "").lower()
    if "session has expired" in body or "login" in body:
        return "inaccessible", "session-expired"
    if "rows" not in response:
        return "inaccessible", "no-result-marker"
    return "ok", None


def check_route(board, response):
    """B06.03 Apply one saved response to its own route only; the other route's status is untouched."""
    rid = response["route"]
    if rid not in board:
        raise Rejected("unknown-route", route=rid)
    state, reason = _classify(response)
    out = {k: dict(v) for k, v in board.items()}
    row = out[rid]
    row.update(state=state, last_check=response["at"], reason=reason)
    if state == "ok":
        row["last_success"] = response["at"]
    return out


# ---------------------------------------------------------------- B06.04
def data_use(terms, assets, wanted, at, actions):
    """B06.04 Check view, extraction, retention and reuse per asset against dated terms before each action."""
    asks = [{"id": "%s-%s" % (a["id"], use), "resource": a["id"], "action": actions[use], "at": at}
            for a in assets for use in wanted[a["id"]]]
    report = evaluate(dict(terms, resources=assets, requests=asks))
    out = {}
    for d in report["decisions"]:
        asset, use = d["id"].rsplit("-", 1)
        out.setdefault(asset, {})[use] = {"action": d["action"], "status": d["status"], "reason": d["reason"],
                                          "terms": d["active"]}
    return out


def gate(decisions, asset, use):
    """B06.04 Refuse an action unless its own dated term allows it; a public link is not such a term."""
    d = decisions[asset][use]
    if d["status"] != "allow":
        raise Rejected("action-not-authorised", asset=asset, use=use, why=d["reason"])
    return d


# ---------------------------------------------------------------- B06.05
def _key(e):
    return "|".join((e["buyer"], e["unit"], e["reference"]))


def pair_references(entries, details=None):
    """B06.05 Pair buyer references to GeM numbers by (buyer, unit, reference); marketplace proof stays separate."""
    details = details or {}
    printed = [e for e in entries if e.get("printed_bid")]
    units = {}
    for e in printed:
        gem_kind(e["printed_bid"])
        units.setdefault(e["printed_bid"], set()).add(e["unit"])
    pairs, held = {}, []
    for e in sorted(entries, key=_key):
        key, bid = _key(e), e.get("printed_bid")
        if not bid:
            same_ref = sorted({p["printed_bid"] for p in printed if p["reference"] == e["reference"]
                               and p["buyer"] == e["buyer"] and p["unit"] != e["unit"]})
            held.append({"key": key, "reason": "reference-under-other-unit" if same_ref else "no-printed-bid",
                         "not_assigned": same_ref})
            continue
        if len(units[bid]) > 1:
            held.append({"key": key, "reason": "unit-conflict", "not_assigned": [bid]})
            continue
        detail = details.get(bid)
        if detail is None:
            market = {"state": "unverified", "reason": "marketplace-detail-unavailable"}
        elif detail["unit"] == e["unit"]:
            market = {"state": "verified", "observed_at": detail["observed_at"]}
        else:
            market = {"state": "mismatch", "detail_unit": detail["unit"]}
        pairs[key] = {"bid": bid, "unit": e["unit"], "citation": e["citation"], "marketplace": market}
    return {"pairs": pairs, "held": held}


def lookup(result, buyer, unit, reference):
    """B06.05 Look a buyer reference up under its own unit only."""
    hit = result["pairs"].get("|".join((buyer, unit, reference)))
    return hit["bid"] if hit else None


# ---------------------------------------------------------------- B06-1
def bulk_request(terms, route, at, interval_minutes=5):
    """B06-1 Ask the dated terms whether bulk listing or mirroring of a visible public route is allowed."""
    res = [{"id": "route", "url": route["url"], "owner": "GeM", "class": "listing", "public": route["public"]}]
    asks = [{"id": "bulk-listing", "resource": "route", "action": "listing", "at": at,
             "interval_minutes": interval_minutes},
            {"id": "bulk-mirror", "resource": "route", "action": "mirror", "at": at}]
    report = evaluate(dict(terms, resources=res, requests=asks))
    return {d["id"]: "%s:%s" % (d["status"], d["reason"]) for d in report["decisions"]}
