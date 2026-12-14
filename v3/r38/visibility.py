"""R38 group 5 controls: cached, saved and historical views are rechecked against the replayed lifecycle."""
import re
from urllib.parse import urlsplit

from v3.r38.core import Rejected, copy, digest
from v3.r38.events import Ledger, TERMINAL

ARCHIVE_HOST = "archive.invalid"
HEX = re.compile(r"^[0-9a-f]{64}$")


def serve_open(cache, ledger, now=None):
    """R38.21 Recheck every cached open ID against the effective status before serving it."""
    results, evicted = [], {}
    states = {}
    for ident in cache["ids"]:
        tender_key, lot = ident.rsplit("/", 1)
        if tender_key not in states:
            states[tender_key] = ledger.state(tender_key, now)["lots"]
        status = states[tender_key][lot]["status"]
        if status == "open":
            results.append(ident)
        else:
            evicted[ident] = status
    return {"results": results, "evicted": evicted, "cache_built_at": cache["built_at"]}


def resolve_historical(url, routes, ledger, allowed, relations=None):
    """R38.22 Resolve a permitted historical address by its own invitation ID and join its closing events."""
    parts = urlsplit(url)
    match = re.fullmatch(r"/tenders/([a-z0-9-]+)", parts.path)
    if parts.hostname != ARCHIVE_HOST or not match:
        raise Rejected("not_an_archive_address", url=url)
    tender_key = match.group(1)
    if tender_key not in allowed:
        raise Rejected("historical_url_not_permitted", tender=tender_key)
    warnings = []
    if routes.get(url, tender_key) != tender_key:
        warnings.append("route_retargeted")  # never follow a route that points at another invitation
    tender = ledger.tenders[tender_key]
    lots = ledger.state(tender_key)["lots"]
    closure = [{"lot": code, "status": row["status"], "event": row["by"], "order": row["order"]}
               for code, row in lots.items() if row["status"] in TERMINAL]
    return {"invitation": tender_key, "notice": tender["notice"], "title": tender["title"], "archived": True,
            "lots": {code: row["status"] for code, row in lots.items()}, "closure": closure,
            "replaced_by": (relations or {}).get(tender_key), "warnings": warnings}


class SavedSearch:
    """R38.23 Re-evaluate a saved predicate against current lot status; terminal matches leave the active set."""

    def __init__(self, sid, predicate, saved_at):
        self.sid, self.predicate, self.saved_at = sid, dict(predicate), saved_at
        self.baseline = None

    def _matches(self, tender, lot):
        p = self.predicate
        words = set(re.findall(r"[a-z0-9]+", (tender["title"] + " " + lot["title"]).lower()))
        return ((not p.get("district") or lot["district"] == p["district"])
                and all(w in words for w in re.findall(r"[a-z0-9]+", p.get("q", "").lower())))

    def evaluate(self, ledger, keys, now=None):
        matched = {}
        for tender_key in sorted(keys):
            tender = ledger.tenders[tender_key]
            lots = ledger.state(tender_key, now)["lots"]
            for code, lot in sorted(tender["lots"].items()):
                if self._matches(tender, lot):
                    matched[f"{tender_key}/{code}"] = lots[code]["status"]
        if self.baseline is None:
            self.baseline = sorted(matched)
        active = [k for k, s in matched.items() if s == "open"]
        closed = {k: s for k, s in matched.items() if s != "open" and k in self.baseline}
        return {"search": self.sid, "active": active, "closed_since_saved": closed, "baseline": list(self.baseline)}


def verify_live(case, orders):
    """R38.24 Simulated cases stay labelled; live verification needs a matched official order and scope citation."""
    event = case["event"]
    if case["origin"] == "simulated":
        return {"case": case["id"], "label": "simulated", "live_verified": False, "status": "pending_official_order"}
    order = orders.get(case.get("order"))
    if order is None:
        return {"case": case["id"], "label": case["origin"], "live_verified": False, "status": "pending_official_order"}
    same = all(order.get(f) == event.get(f) for f in ("issuer", "notice", "lots", "kind"))
    if not same or not order.get("scope_citation") or not HEX.match(order.get("sha256", "")):
        return {"case": case["id"], "label": case["origin"], "live_verified": False, "status": "scope_mismatch"}
    if order.get("origin") != "official":
        return {"case": case["id"], "label": case["origin"], "live_verified": False, "status": "replica_matched"}
    return {"case": case["id"], "label": case["origin"], "live_verified": True, "status": "verified"}


def replay_compare(tenders, arrivals, baseline=None):
    """R38.25 Replay events in any arrival order; compare final state and ordered event IDs with a baseline."""
    led = Ledger()
    for t in tenders:
        led.register(t)
    for e in arrivals:
        led.append(e)
    view = {}
    for t in tenders:
        s = led.state(t["key"])
        view[t["key"]] = {"final": {c: r["status"] for c, r in s["lots"].items()}, "order": s["applied"],
                          "held": s["held"]}
    out = {"view": view, "sha256": digest(view)}
    if baseline is not None:
        out["equal"] = out["sha256"] == baseline["sha256"]
    return copy(out)
