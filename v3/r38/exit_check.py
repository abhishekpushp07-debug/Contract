"""R38 exit (offline stand-in): one cancellation, one partial withdrawal and one replacement tender, end to end."""
from v3.r38 import fixtures as F
from v3.r38 import partial as P
from v3.r38 import retender as R
from v3.r38 import terminal as T
from v3.r38 import visibility as V
from v3.r38.core import digest

K, NEW = "bsptcl-35", "bsptcl-52"
WITHDRAW_B = {"operative": "Package B of NIT 35/2026-27 is hereby withdrawn.", "lots": ["B"],
              "order": F.order("ORD-35-WB", "Withdrawal order p1 para 3")}
QTY = F.order("ORD-35-Q1", "Partial withdrawal order p1 item 4")
CANCEL_C = {"packages": ["Package C"], "order": F.order("ORD-35-CC", "Cancellation order p1 para 2")}
ORDERS = {"ORD-35-WB": {"1": {"citation": "Withdrawal order p1 para 3", "url": F.HOST + "/orders/ORD-35-WB/v1"}},
          "ORD-35-CC": {"1": {"citation": "Cancellation order p1 para 2", "url": F.HOST + "/orders/ORD-35-CC/v1"}}}
CACHE = {"built_at": "2026-12-10T06:00:00Z", "ids": ["bsptcl-35/A", "bsptcl-35/B", "bsptcl-35/C"]}


def rollback(ledger, tender_key, published):
    """R38 exit rollback: suppress any published open status the replayed issuer history does not support."""
    verified = ledger.state(tender_key)
    suppressed = sorted(c for c, s in published.items() if s == "open" and verified["lots"][c]["status"] != "open")
    return {"suppressed": suppressed, "restored": {c: r["status"] for c, r in verified["lots"].items()},
            "history": verified["applied"]}


def lifecycle():
    """R38 exit Replay the synthetic BSPTCL 35 lifecycle and return every surface the phase checks."""
    replacement = F.retender(NEW, lots={"1": dict(F.LOTS["C"])},
                             text="Re-invitation of NIT No. 35/2026-27 for Package C (synthetic)")
    led, qty, idx = F.ledger(extra=[replacement]), P.Quantities(F.tender()), P.SearchIndex()
    led.append(T.lifecycle_event(WITHDRAW_B, "EV-35-WB", 2, K))
    qty.withdraw(QTY, "A", "breaker", 10, "nos")
    P.bind_packages(led, K, CANCEL_C, "EV-35-CC", 3)
    edge = R.confirm_edge(replacement, F.tender())
    ids = R.Identities()
    ids.assign(F.tender())
    identity = ids.assign(replacement, edge=edge, prior=F.tender())
    lots = R.lot_edges(F.tender(), replacement, [{"prior": "C", "new": "1", "locator": "NIT 52 p1 table row 1"}])
    link = R.replacement_link(edge, {"url": F.HOST + "/tenders/52-2026-27", "round": 2}, F.registry())
    idx.rebuild(led, [K, NEW])
    unsafe = rollback(led, K, {"A": "open", "B": "open", "C": "open"})  # e.g. a stale cache or an old mirror
    return {"lots": {c: r["status"] for c, r in led.state(K)["lots"].items()},
            "parent": P.parent_state(led, K), "remaining": qty.visible()["A/breaker"],
            "detail": P.render_detail(led.tenders[K], P.order_lot_join(led, K), ORDERS)["page"],
            "edge": [edge["status"], edge["evidence"]["prior_notice"]], "identity": identity, "lot_edges": lots,
            "link": link, "search": {d: idx.filter(d) for d in ("Gaya", "Nalanda", "Patna")},
            "open_cache": V.serve_open(CACHE, led),
            "history": V.resolve_historical("https://archive.invalid/tenders/bsptcl-35", {}, led, {K, NEW}, {K: NEW}),
            "rollback": unsafe, "replacement": {c: r["status"] for c, r in led.state(NEW)["lots"].items()},
            "events": [e["id"] for e in led.events]}


def run():
    first = lifecycle()
    again = lifecycle()
    return first, digest(first) == digest(again)
