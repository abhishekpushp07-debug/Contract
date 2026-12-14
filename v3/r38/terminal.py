"""R38 group 1 controls: terminal events come from bound issuer orders, never from badges, clocks or dead pages."""
import re

from v3.r38.core import Rejected, copy, utc
from v3.r38.events import TERMINAL

WITHDRAW = re.compile(r"\bwithdrawn\b|\bwithdrawal\b", re.I)
SUSPEND = re.compile(r"\bsuspend(?:ed|sion)\b|\bkept in abeyance\b|\bon hold\b", re.I)
BADGES = {"active": "active", "open": "active", "cancelled": "cancelled", "withdrawn": "withdrawn"}


def govern(ledger, tender_key, template):
    """R38.01 Project lot status from bound issuer orders; a template badge is metadata that may disagree."""
    tender = ledger.tenders[tender_key]
    lots = ledger.state(tender_key)["lots"]
    badge = BADGES.get(str(template.get("badge", "")).strip().lower())
    if badge is None:
        raise Rejected("unknown_badge", badge=template.get("badge"))
    terminal = sorted(code for code, row in lots.items() if row["status"] in TERMINAL)
    disagree = terminal if badge == "active" else []
    return {"tender": tender_key, "issuer": tender["issuer"], "notice": tender["notice"],
            "lots": {code: row["status"] for code, row in lots.items()},
            "governed_by": sorted({row["order"] for row in lots.values() if row["order"]}),
            "template": {"badge": template["badge"], "observed_at": template.get("observed_at")},
            "template_disagrees": disagree,
            "warnings": ["template_active_after_order"] if disagree else []}


def lifecycle_event(doc, eid, seq, tender_key):
    """R38.02 Read the operative phrase: withdrawal is terminal; suspension carries review and resumption terms."""
    text = doc["operative"]
    withdraw, suspend = bool(WITHDRAW.search(text)), bool(SUSPEND.search(text))
    if withdraw == suspend:
        raise Rejected("ambiguous_action", text=text)
    event = {"id": eid, "kind": "withdrawn" if withdraw else "suspended", "tender": tender_key,
             "lots": list(doc["lots"]), "seq": seq, "order": copy(doc["order"])}
    if suspend:
        event["conditions"] = {"review": doc.get("review"), "resume_on": doc.get("resume_on")}
    return event


def describe(ledger, tender_key, lot):
    """R38.02 What a reader sees for one lot: status, whether it is final, and any suspension terms."""
    row = ledger.state(tender_key)["lots"][lot]
    return {"status": row["status"], "terminal": row["status"] in TERMINAL, "conditions": row["conditions"],
            "order": row["order"]}


def classify(ledger, tender_key, now):
    """R38.03 Expiry is derived from the clock; only a cited issuer event can make a lot cancelled."""
    tender = ledger.tenders[tender_key]
    lots = ledger.state(tender_key, now)["lots"]
    closed = bool(tender.get("cutoff")) and utc(now) >= utc(tender["cutoff"])
    return {code: {"status": row["status"], "submission_closed": closed or row["status"] != "open",
                   "cancelled": row["status"] == "cancelled",
                   "evidence": row["order"] if row["status"] == "cancelled" else None}
            for code, row in lots.items()}


def outcome(ledger, tender_key):
    """R38.04 Awards name their decision; ordinary closure never implies a winner."""
    lots = ledger.state(tender_key)["lots"]
    result = {}
    for code, row in lots.items():
        if row["status"] == "awarded":
            result[code] = {"status": "awarded", "winner": row["winner"], "decision": row["decision"]["id"],
                            "decision_date": row["decision"]["date"]}
        else:
            result[code] = {"status": row["status"], "winner": None, "decision": None, "decision_date": None}
    return result


class Observations:
    """R38.05 Listing health is kept apart from the last verified status and its timestamp."""

    def __init__(self):
        self.rows = {}

    def observe(self, tender_key, obs):
        row = self.rows.setdefault(tender_key, {"last_verified": None, "health": None, "seen": []})
        ident = (obs["at"], obs.get("http"), obs.get("status"), obs.get("url"))
        if list(ident) in row["seen"]:
            return False
        utc(obs["at"])
        if row["health"] and obs["at"] < row["health"]["at"]:
            raise Rejected("observation_out_of_order", at=obs["at"])
        row["seen"].append(list(ident))
        if obs.get("http") == 200 and obs.get("status") in BADGES.values():
            row["last_verified"] = {"status": obs["status"], "at": obs["at"], "url": obs.get("url")}
            row["health"] = {"state": "ok", "at": obs["at"], "http": 200}
        else:
            state = "vanished" if obs.get("http") in (404, 410) else "access_failed"
            row["health"] = {"state": state, "at": obs["at"], "http": obs.get("http")}
        return True

    def view(self, tender_key):
        row = self.rows.get(tender_key) or {"last_verified": None, "health": None}
        healthy = bool(row["health"]) and row["health"]["state"] == "ok"
        current = row["last_verified"]["status"] if healthy and row["last_verified"] else "unresolved"
        return {"current": current, "last_verified": copy(row["last_verified"]), "health": copy(row["health"])}
