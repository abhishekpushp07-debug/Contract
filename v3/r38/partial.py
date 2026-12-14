"""R38 group 2 controls: scoped orders touch only the named packages; siblings stay open, visible and searchable."""
import re

from v3.r38.core import Rejected, copy, digest
from v3.r38.events import TERMINAL

PACKAGE = re.compile(r"^(?:package|pkg|lot)?[\s\-:#]*([A-Za-z0-9]+)$", re.I)
ENTIRE = re.compile(r"^(?:entire|whole)\s+(?:tender|nit|invitation)$", re.I)


def bind_packages(ledger, tender_key, doc, eid, seq):
    """R38.06 Join the order's explicit package references to lot IDs; write one event for the matches only."""
    tender = ledger.tenders[tender_key]
    refs = doc["packages"]
    if isinstance(refs, str):
        if not ENTIRE.match(refs.strip()):
            raise Rejected("unreadable_scope", scope=refs)
        lots = sorted(tender["lots"])
    else:
        lots = []
        for ref in refs:
            match = PACKAGE.match(ref.strip())
            code = match.group(1) if match else None
            if code not in tender["lots"]:
                raise Rejected("unknown_package", reference=ref)
            lots.append(code)
        if not lots or len(set(lots)) != len(lots):
            raise Rejected("bad_lot_list")
    event = {"id": eid, "kind": doc.get("kind", "cancelled"), "tender": tender_key, "lots": sorted(lots),
             "seq": seq, "order": copy(doc["order"])}
    ledger.append(event)
    return event


class Quantities:
    """R38.07 Visible remaining scope: each verified withdrawal counts once per order and item, in matching units."""

    def __init__(self, tender):
        self.base = {(code, lot["item"]): {"qty": lot["qty"], "unit": lot["unit"]} for code, lot in tender["lots"].items()}
        self.applied = {}

    def withdraw(self, order, lot, item, qty, unit):
        if not (order.get("signed") is True and order.get("citation")):
            raise Rejected("unverified_withdrawal", order=order.get("id"))
        if (lot, item) not in self.base:
            raise Rejected("unknown_item", lot=lot, item=item)
        if not isinstance(qty, int) or isinstance(qty, bool) or qty <= 0:
            raise Rejected("bad_quantity", qty=qty)
        if unit != self.base[(lot, item)]["unit"]:
            raise Rejected("unit_mismatch", unit=unit, expected=self.base[(lot, item)]["unit"])
        slot = (order["id"], lot, item)
        if slot in self.applied:
            if self.applied[slot] != qty:
                raise Rejected("withdrawal_changed", order=order["id"])
            return False
        left = self.base[(lot, item)]["qty"] - self._withdrawn(lot, item) - qty
        if left < 0:
            raise Rejected("negative_remaining", remaining=left)
        self.applied[slot] = qty
        return True

    def _withdrawn(self, lot, item):
        return sum(q for (_, l, i), q in self.applied.items() if (l, i) == (lot, item))

    def visible(self):
        out = {}
        for (lot, item), base in sorted(self.base.items()):
            gone = self._withdrawn(lot, item)
            out[f"{lot}/{item}"] = {"original": base["qty"], "withdrawn": gone, "remaining": base["qty"] - gone,
                                    "unit": base["unit"],
                                    "orders": sorted(o for (o, l, i) in self.applied if (l, i) == (lot, item))}
        return out


def parent_state(ledger, tender_key, now=None):
    """R38.08 Any open lot keeps the parent opportunity discoverable."""
    lots = ledger.state(tender_key, now)["lots"]
    open_lots = sorted(code for code, row in lots.items() if row["status"] == "open")
    return {"tender": tender_key, "status": "open" if open_lots else "closed", "discoverable": bool(open_lots),
            "open_lots": open_lots,
            "closed_lots": {code: row["status"] for code, row in lots.items() if row["status"] != "open"}}


def order_lot_join(ledger, tender_key):
    """R38.09 The order-to-lot join the detail page renders from (status, governing order and its version)."""
    lots = ledger.state(tender_key)["lots"]
    return {code: {"status": row["status"], "order": row["order"], "version": row["order_version"]}
            for code, row in lots.items()}


def render_detail(tender, join, orders):
    """R38.09 Each withdrawn or cancelled lot is shown with the citation of its governing order version."""
    rows = []
    for code in sorted(tender["lots"]):
        state = join[code]
        row = {"lot": code, "title": tender["lots"][code]["title"], "status": state["status"]}
        if state["status"] in TERMINAL:
            if not state.get("order"):
                raise Rejected("withdrawn_lot_without_order", lot=code)
            version = (orders.get(state["order"]) or {}).get(str(state["version"]))
            if version is None:
                raise Rejected("order_version_unknown", lot=code, order=state["order"], version=state["version"])
            row.update(order=state["order"], version=state["version"], citation=version["citation"],
                       url=version["url"])
        rows.append(row)
    lines = [f"{tender['issuer']} {tender['notice']}: {tender['title']}"]
    for r in rows:
        tail = f" by {r['order']} v{r['version']} ({r['citation']}) {r['url']}" if "order" in r else ""
        lines.append(f"{r['lot']} | {r['status']}{tail}")
    page = "\n".join(lines) + "\n"
    return {"rows": rows, "page": page, "sha256": digest(page)}


class SearchIndex:
    """R38.10 Locations are indexed from open lots only; parent facets come from the surviving lots."""

    def __init__(self):
        self.postings, self.facets = {}, {}

    def rebuild(self, ledger, keys, now=None):
        postings, facets = {}, {}
        for tender_key in sorted(keys):
            tender = ledger.tenders[tender_key]
            lots = ledger.state(tender_key, now)["lots"]
            live = [code for code, row in lots.items() if row["status"] == "open"]
            for code in live:
                postings.setdefault(tender["lots"][code]["district"], []).append([tender_key, code])
            if live:
                facets[tender_key] = sorted({tender["lots"][code]["district"] for code in live})
        self.postings, self.facets = postings, facets
        return digest([postings, facets])

    def filter(self, district):
        return [list(hit) for hit in self.postings.get(district, [])]
