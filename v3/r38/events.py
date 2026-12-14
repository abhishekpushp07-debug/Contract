"""R38 lifecycle ledger: append-only issuer events per tender and lot, replayed by authoritative sequence."""
from v3.r38.core import Rejected, copy, digest, utc

KINDS = ("cancelled", "withdrawn", "suspended", "resumed", "reinstated", "awarded", "closed")
TERMINAL = ("cancelled", "withdrawn", "awarded", "closed")
SIGNED = ("cancelled", "withdrawn", "suspended", "resumed", "reinstated", "awarded")
TARGETS = {"reinstated": ("cancelled", "withdrawn"), "resumed": ("suspended",)}


def _need(cond, reason, **detail):
    if not cond:
        raise Rejected(reason, **detail)


class Ledger:
    """R38 Tenders plus append-only lifecycle events; current state is always derived by replay."""

    def __init__(self):
        self.tenders = {}
        self.events = []  # arrival order, never reordered or edited
        self._by_id = {}

    def register(self, tender):
        _need(isinstance(tender.get("lots"), dict) and tender["lots"], "tender_without_lots")
        for name in ("key", "issuer", "notice", "title"):
            _need(isinstance(tender.get(name), str) and tender[name].strip(), "tender_field_missing", field=name)
        old = self.tenders.get(tender["key"])
        if old is not None:
            _need(digest(old) == digest(tender), "tender_conflict", tender=tender["key"])
            return False
        self.tenders[tender["key"]] = copy(tender)
        return True

    def _check(self, e):
        for name in ("id", "kind", "tender", "lots", "seq", "order"):
            _need(name in e, "event_field_missing", field=name)
        _need(e["kind"] in KINDS, "unknown_kind", kind=e["kind"])
        tender = self.tenders.get(e["tender"])
        _need(tender is not None, "unknown_tender", tender=e["tender"])
        _need(isinstance(e["seq"], int) and not isinstance(e["seq"], bool) and e["seq"] > 0, "bad_sequence")
        order = e["order"]
        _need(isinstance(order, dict), "not_an_order")
        # Only an issuer order is evidence: a clock, template badge, listing or missing page never is.
        _need(order.get("source", "issuer_order") == "issuer_order", "not_an_order", source=order.get("source"))
        _need(order.get("issuer") == tender["issuer"] and order.get("notice") == tender["notice"],
              "order_not_bound", issuer=order.get("issuer"), notice=order.get("notice"))
        _need(bool(order.get("id")) and bool(str(order.get("citation") or "").strip()), "uncited_order")
        if e["kind"] in SIGNED:
            _need(order.get("signed") is True, "unsigned_order", kind=e["kind"])
        lots = e["lots"]
        _need(isinstance(lots, list) and lots and len(set(lots)) == len(lots), "bad_lot_list")
        unknown = sorted(set(lots) - set(tender["lots"]))
        _need(not unknown, "unknown_package", lots=unknown)
        if e["kind"] == "suspended":
            cond = e.get("conditions") or {}
            _need(bool(cond.get("review")) and bool(cond.get("resume_on")), "suspension_without_conditions")
        if e["kind"] in TARGETS:
            _need(isinstance(e.get("target"), str) and e["target"], "missing_target")
        if e["kind"] == "awarded":
            dec = e.get("decision") or {}
            _need(bool(dec.get("id")) and bool(dec.get("date")) and dec.get("issuer") == tender["issuer"]
                  and bool(e.get("winner")), "award_without_decision")

    def append(self, event):
        """R38 Validate and store one event; an exact repeat is a no-op, a changed repeat is refused."""
        e = copy(event)
        self._check(e)
        old = self._by_id.get(e["id"])
        if old is not None:
            _need(digest(old) == digest(e), "event_id_reused", id=e["id"])
            return False
        self.events.append(e)
        self._by_id[e["id"]] = e
        return True

    def event(self, event_id):
        return copy(self._by_id[event_id])

    def state(self, tender_key, now=None):
        """R38.25 Replay by issuer sequence; a reversal waits for the event it supersedes."""
        tender = self.tenders[tender_key]
        lots = {code: {"status": "open", "by": None, "order": None, "order_version": None, "conditions": None,
                       "winner": None, "decision": None, "history": []} for code in sorted(tender["lots"])}
        queue = sorted((e for e in self.events if e["tender"] == tender_key), key=lambda e: (e["seq"], e["id"]))
        applied, held = [], []
        progress = True
        while queue and progress:
            progress, rest = False, []
            for e in queue:
                if e["kind"] in TARGETS:
                    target = self._by_id.get(e["target"])
                    if target is None or target["id"] not in applied:
                        rest.append(e)
                        continue
                    _need(target["tender"] == tender_key and target["kind"] in TARGETS[e["kind"]]
                          and set(e["lots"]) <= set(target["lots"]), "bad_target", id=e["id"])
                self._apply(lots, e)
                applied.append(e["id"])
                progress = True
            queue = rest
        held = [e["id"] for e in queue]
        if now is not None and tender.get("cutoff"):
            for row in lots.values():
                # The clock can close submission; it never supplies a cancellation.
                if row["status"] == "open" and utc(now) >= utc(tender["cutoff"]):
                    row["status"] = "expired"
        return {"tender": tender_key, "lots": lots, "applied": applied, "held": held}

    @staticmethod
    def _apply(lots, e):
        order = e["order"]
        for code in e["lots"]:
            row = lots[code]
            row["history"].append(e["id"])
            status = "open" if e["kind"] in TARGETS else e["kind"]
            row.update(status=status, by=e["id"], order=order["id"], order_version=order.get("version", 1),
                       conditions=e.get("conditions") if e["kind"] == "suspended" else None)
            if e["kind"] == "awarded":
                row.update(winner=e["winner"], decision=e["decision"])
            elif e["kind"] != "closed":
                row.update(winner=None, decision=None)

    def open_lots(self, tender_key, now=None):
        lots = self.state(tender_key, now)["lots"]
        return sorted(code for code, row in lots.items() if row["status"] == "open")
