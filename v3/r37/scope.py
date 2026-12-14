"""R37 group 2 (correction scope): lot-resolved cutoffs, closing-soon index, open flags and GeM disputes."""
import bisect
import sqlite3

from v3.r37.core import Rejected, utc


class LotSchedule:
    """R37.06/R37.07 Tender-wide and lot cutoffs; applications are unique per (order, lot) in SQLite."""

    def __init__(self, tender):
        self.tender = tender
        self.lot_cutoff = {}
        self.history = {lot: [] for lot in tender["lots"]}
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE TABLE applied (order_id TEXT NOT NULL, lot TEXT NOT NULL, cutoff TEXT NOT NULL,"
                        " PRIMARY KEY (order_id, lot))")

    def __del__(self):
        self.db.close()

    def applicable(self):
        return [lot for lot, info in self.tender["lots"].items() if info["status"] == "active"]

    def resolve_scope(self, order):
        """R37.06 Expand an explicit whole-tender list (or a lot list) against the applicable lot IDs."""
        scope = order["scope"]
        listed = list(scope["packages"])
        unknown = sorted(set(listed) - set(self.tender["lots"]))
        if unknown:
            raise Rejected("unknown_package", packages=unknown)
        if scope["kind"] == "whole_tender":
            missing = sorted(set(self.applicable()) - set(listed))
            if missing:
                raise Rejected("scope_incomplete", missing=missing)
        elif scope["kind"] != "lots":
            raise Rejected("unknown_scope_kind", kind=scope["kind"])
        return [lot for lot in listed if lot in self.applicable()]

    def apply(self, order):
        """R37.06 Apply an order once per lot; a repeated package or replayed order adds nothing."""
        applied, repeated = [], []
        with self.db:
            for lot in self.resolve_scope(order):
                cur = self.db.execute("INSERT OR IGNORE INTO applied VALUES (?,?,?)", (order["id"], lot, order["cutoff"]))
                if cur.rowcount != 1:
                    repeated.append(lot)
                    continue
                self.history[lot].append({"order": order["id"], "from": self.effective_cutoff(lot),
                                          "to": order["cutoff"]})
                self.lot_cutoff[lot] = order["cutoff"]
                applied.append(lot)
        return {"applied": applied, "repeated": repeated}

    def effective_cutoff(self, lot):
        """R37.07 A lot's own cutoff first; otherwise only a tender-wide date that applies to that lot."""
        if lot in self.lot_cutoff:
            return self.lot_cutoff[lot]
        wide = self.tender.get("cutoff")
        if wide and lot in wide["lots"]:
            return wide["value"]
        return None

    def closure(self, lot, now):
        cutoff = self.effective_cutoff(lot)
        if self.tender["lots"][lot]["status"] != "active":
            return {"lot": lot, "state": self.tender["lots"][lot]["status"], "cutoff": cutoff}
        if cutoff is None:
            return {"lot": lot, "state": "unknown", "cutoff": None}
        return {"lot": lot, "state": "open" if utc(now) < utc(cutoff) else "closed", "cutoff": cutoff}

    def rows(self):
        return self.db.execute("SELECT order_id, lot, cutoff FROM applied ORDER BY order_id, lot").fetchall()


class DeadlineIndex:
    """R37.08 Sorted (cutoff, key) entries; a revision removes the prior entry before inserting the new one."""

    def __init__(self):
        self.by_key, self.entries = {}, []

    def put(self, lot_key, cutoff):
        old = self.by_key.get(lot_key)
        if old is not None:
            self.entries.remove((old, lot_key))
        bisect.insort(self.entries, (cutoff, lot_key))
        self.by_key[lot_key] = cutoff

    def closing_soon(self, now, window):
        start, end = utc(now), utc(now) + window
        return [k for c, k in self.entries if start < utc(c) <= end]


def is_open(cutoff, now):
    """R37.09 Strict current-time-before-cutoff for a verified precise cutoff."""
    if not cutoff.get("verified") or cutoff.get("precision") not in ("minute", "second"):
        return None
    return utc(now) < utc(cutoff["utc"])


class ActiveResults:
    """R37.09 Cached active results that expire at the earliest included cutoff."""

    def __init__(self, tenders):
        self.tenders, self.cache, self.builds = tenders, None, 0

    def get(self, now):
        if self.cache is None or utc(now) >= utc(self.cache["expires"]) or utc(now) < utc(self.cache["built"]):
            ids = [t for t, c in sorted(self.tenders.items()) if is_open(c, now)]
            limits = [self.tenders[t]["utc"] for t in ids]
            self.cache = {"ids": ids, "built": now, "expires": min(limits) if limits else "9999-12-31T23:59:59Z"}
            self.builds += 1
        return self.cache["ids"]


def gem_deadline(claims):
    """R37.10 Keep every cited GeM time; disagreement warns at the earliest and disables the countdown."""
    for c in claims:
        if not c.get("locator") or not c.get("source"):
            raise Rejected("claim_without_locator", claim=c.get("value"))
    citations = sorted(({"value": c["value"], "source": c["source"], "locator": c["locator"]} for c in claims),
                       key=lambda c: (c["value"], c["source"]))
    values = sorted({c["value"] for c in claims})
    if len(values) == 1:
        return {"state": "resolved", "cutoff": values[0], "warning_at": None, "countdown": True,
                "citations": citations}
    return {"state": "disputed", "cutoff": None, "warning_at": values[0], "countdown": False, "citations": citations}


def countdown(decision, now):
    if not decision["countdown"]:
        return None
    return int((utc(decision["cutoff"]) - utc(now)).total_seconds())
