"""R40 group 1 controls: in-product updates for saved queries (match, dedupe, deadline pairs, withdrawals, no external send)."""
import sqlite3

from identity.model import encode

from .core import Rejected


# R40.01 ------------------------------------------------------------------------------------------------------------
def lot_matches(query, tender, lot):
    """R40.01 The full saved predicate for one lot: state, districts, category."""
    if query.get("state") and tender["state"] != query["state"]:
        return False
    if query.get("districts") is not None and lot["district"] not in query["districts"]:
        return False
    return not query.get("category") or tender["category"] == query["category"]


def changed_lots(prior, revised):
    if prior["tender_id"] != revised["tender_id"]:
        raise Rejected("different_tender", prior=prior["tender_id"], revised=revised["tender_id"])
    return sorted(c for c in set(prior["lots"]) | set(revised["lots"]) if prior["lots"].get(c) != revised["lots"].get(c))


def candidates(queries, prior, revised, lots):
    """R40.01 Saved queries whose geography covers the former or the revised work district of any changed lot."""
    districts = {side["lots"][code]["district"] for code in lots for side in (prior, revised) if code in side["lots"]}
    return sorted(q["id"] for q in queries if q.get("districts") is None or districts & set(q["districts"]))


def reassess(queries, prior, revised):
    """R40.01 Re-run each candidate's whole predicate per changed lot; report entered, left or still matching."""
    lots = changed_lots(prior, revised)
    picked = candidates(queries, prior, revised, lots)
    by_id = {q["id"]: q for q in queries}
    rows = []
    for query_id in picked:
        for code in lots:
            before = code in prior["lots"] and lot_matches(by_id[query_id], prior, prior["lots"][code])
            after = code in revised["lots"] and lot_matches(by_id[query_id], revised, revised["lots"][code])
            if before or after:
                action = "still" if before and after else ("entered" if after else "left")
                rows.append({"query": query_id, "lot": code, "before": before, "after": after, "action": action})
    return {"revision": revised["revision_id"], "changed_lots": lots, "candidates": picked, "reassessed": rows}


# R40.02 ------------------------------------------------------------------------------------------------------------
class UpdateStore:
    """R40.02 In-product update table; the (saved query ID, revision ID) pair is unique and inserts are idempotent."""

    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS updates (seq INTEGER PRIMARY KEY AUTOINCREMENT,"
                        " query_id TEXT NOT NULL, revision_id TEXT NOT NULL, tender_id TEXT NOT NULL,"
                        " body TEXT NOT NULL, UNIQUE (query_id, revision_id))")
        self.db.commit()

    def insert(self, query_id, revision_id, tender_id, body):
        with self.db:
            cur = self.db.execute("INSERT OR IGNORE INTO updates (query_id, revision_id, tender_id, body)"
                                  " VALUES (?, ?, ?, ?)", (query_id, revision_id, tender_id, encode(body)))
        return cur.rowcount == 1

    def rows(self):
        return [list(r) for r in self.db.execute(
            "SELECT seq, query_id, revision_id, tender_id, body FROM updates ORDER BY seq")]

    def pairs(self):
        return [[q, r] for _, q, r, _, _ in self.rows()]

    def close(self):
        self.db.close()

    def __del__(self):
        try:
            self.db.close()
        except Exception:
            pass


def record_matches(store, revision, query_ids):
    """R40.02 Insert one in-product update per matching saved query for this revision; repeats are counted, not stored."""
    created, repeated = [], []
    for query_id in sorted(set(query_ids)):
        body = {"tender": revision["tender_id"], "revision": revision["revision_id"], "channel": "in_product"}
        (created if store.insert(query_id, revision["revision_id"], revision["tender_id"], body) else repeated).append(query_id)
    return {"created": created, "repeated": repeated}


# R40.03 ------------------------------------------------------------------------------------------------------------
def deadline_pairs(watch, prior, revised):
    """R40.03 One prior/effective submission pair per affected package of the watched tender; others listed as unaffected."""
    if watch["tender_id"] != revised["tender_id"]:
        raise Rejected("watch_tender_mismatch")
    changed = set(changed_lots(prior, revised))
    affected, unaffected = [], []
    for code in sorted(watch["lots"]):
        if code not in revised["lots"]:
            raise Rejected("unknown_lot", lot=code)
        if code in changed:
            old, new = prior["lots"].get(code, {}).get("deadline"), revised["lots"][code]["deadline"]
            affected.append({"lot": code, "package": revised["lots"][code]["title"], "prior_submission": old,
                             "effective_submission": new, "extended": bool(old and new and new > old)})
        else:
            unaffected.append({"lot": code, "submission": revised["lots"][code]["deadline"]})
    return {"tender": revised["tender_id"], "revision": revised["revision_id"], "affected": affected,
            "unaffected": unaffected}


# R40.04 ------------------------------------------------------------------------------------------------------------
class AlertBoard:
    """R40.04 Alerts keep their original revision; withdrawal or supersession only removes them from current alerts."""

    def __init__(self):
        self.alerts = {}
        self.events = {}

    def raise_alert(self, query_id, revision_id, change):
        key = (query_id, revision_id)
        if key in self.alerts:
            return False
        self.alerts[key] = {"query": query_id, "revision": revision_id, "change": change, "state": "current",
                            "removed_by": None, "replaced_by": None}
        return True

    def _remove(self, event_id, kind, revision_id, replacement=None):
        event = {"id": event_id, "kind": kind, "revision": revision_id, "replacement": replacement}
        if event_id in self.events:
            if self.events[event_id] != event:
                raise Rejected("event_conflict", event=event_id)
            return 0
        hit = [a for a in self.alerts.values() if a["revision"] == revision_id]
        if not hit:
            raise Rejected("unknown_revision", revision=revision_id)
        self.events[event_id] = event
        for alert in hit:
            alert.update(state=kind, removed_by=event_id, replaced_by=replacement)
        return len(hit)

    def withdraw(self, event_id, revision_id):
        return self._remove(event_id, "withdrawn", revision_id)

    def supersede(self, event_id, revision_id, replacement):
        return self._remove(event_id, "superseded", revision_id, replacement)

    def view(self, query_id):
        mine = sorted((a for a in self.alerts.values() if a["query"] == query_id), key=lambda a: a["revision"])
        return {"current": [{"revision": a["revision"], "change": a["change"]} for a in mine if a["state"] == "current"],
                "earlier": [{"revision": a["revision"], "change": a["change"], "state": a["state"],
                             "removed_by": a["removed_by"], "replaced_by": a["replaced_by"], "current": False}
                            for a in mine if a["state"] != "current"]}


# R40.05 ------------------------------------------------------------------------------------------------------------
class InProductWriter:
    """R40.05 Writes saved-query updates into the in-product store only; it has no external dispatch dependency."""

    CHANNEL = "in_product"

    def __init__(self, store):
        self.store = store
        self.paused = False
        self.held = []
        self.suppressed = []

    def write(self, query, revision, summary):
        asked = sorted(ch for ch, on in (query.get("preferences") or {}).items() if on and ch != self.CHANNEL)
        item = {"query": query["id"], "revision": revision["revision_id"], "tender": revision["tender_id"],
                "summary": summary}
        if self.paused:
            if item not in self.held:
                self.held.append(item)
            return {"created": False, "held": True, "channel": self.CHANNEL, "external": [], "suppressed": asked}
        created = self._insert(item)
        if created and asked:
            self.suppressed.append({"query": query["id"], "revision": revision["revision_id"], "channels": asked,
                                    "reason": "external_messaging_disabled"})
        return {"created": created, "held": False, "channel": self.CHANNEL, "external": [], "suppressed": asked}

    def _insert(self, item):
        body = {"tender": item["tender"], "revision": item["revision"], "channel": self.CHANNEL,
                "summary": item["summary"]}
        return self.store.insert(item["query"], item["revision"], item["tender"], body)

    def pause(self):
        """R40 rollback: hold affected updates (outbound delivery is never available)."""
        self.paused = True

    def resume(self):
        self.paused = False
        flushed = [self._insert(item) for item in self.held]
        self.held = []
        return flushed
