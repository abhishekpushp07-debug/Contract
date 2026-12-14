"""R38 group 4 controls: issuer authority outranks fresher copies; reversals append and never erase."""
from v3.r38.core import Rejected, copy, digest, utc
from v3.r38.events import TARGETS

AUTHORITY = {"issuer_order": 0, "issuer_page": 1, "mirror": 2}


def effective_status(observations):
    """R38.16 Rank by governing authority and order sequence before capture time or mirror freshness."""
    if not observations:
        raise Rejected("no_observations")
    for o in observations:
        if o["source"] not in AUTHORITY:
            raise Rejected("unknown_source", source=o["source"])
        if o["source"] == "issuer_order" and not (o.get("order") and o.get("verified")):
            raise Rejected("unverified_order", order=o.get("order"))

    def rank(o):
        return (AUTHORITY[o["source"]], -(o.get("seq") or 0), -utc(o["captured_at"]).timestamp(), o["status"])

    ranked = sorted(observations, key=rank)
    top = ranked[0]
    return {"status": top["status"], "source": top["source"], "governed_by": top.get("order"),
            "overridden": [{"source": o["source"], "status": o["status"], "captured_at": o["captured_at"]}
                           for o in ranked[1:] if o["status"] != top["status"]]}


class ConflictBook:
    """R38.17 Disputed portal statuses stay together, with sources and times, until an order explains them."""

    def __init__(self):
        self.claims, self.explained = {}, {}

    def record(self, tender, lot, source, status, at):
        utc(at)
        rows = self.claims.setdefault(f"{tender}/{lot}", [])
        claim = {"source": source, "status": status, "at": at}
        if claim in rows:
            return False
        rows.append(claim)
        rows.sort(key=lambda c: (c["at"], c["source"], c["status"]))
        return True

    def explain(self, tender, lot, order, citation):
        if not (order and citation):
            raise Rejected("unexplained", key=f"{tender}/{lot}")
        self.explained[f"{tender}/{lot}"] = {"order": order, "citation": citation}

    def conflicts(self):
        out = {}
        for k, rows in sorted(self.claims.items()):
            latest = {}
            for c in rows:
                latest[c["source"]] = c["status"]
            if len(set(latest.values())) > 1:
                out[k] = {"state": "explained" if k in self.explained else "unresolved", "claims": copy(rows),
                          "explanation": copy(self.explained.get(k))}
        return out


def reinstate(ledger, doc, eid, seq):
    """R38.18 Append a signed reinstatement that references the cancellation; replay derives the current state."""
    try:
        target = ledger.event(doc["target"])
    except KeyError:
        raise Rejected("reinstatement_target_unknown", target=doc.get("target")) from None
    if target["kind"] not in TARGETS["reinstated"]:
        raise Rejected("not_a_cancellation", target=target["id"])
    event = {"id": eid, "kind": "reinstated", "tender": target["tender"], "lots": list(doc.get("lots") or target["lots"]),
             "seq": seq, "target": target["id"], "order": copy(doc["order"])}
    ledger.append(event)
    return event


class ReviewQueue:
    """R38.19 Contested cancellations go to the issuer's assigned reviewer and stay out of open results."""

    def __init__(self, roster):
        self.roster = dict(roster)
        self.items = {}

    def route(self, ledger, objection):
        target = ledger.event(objection["against"])
        if target["kind"] not in ("cancelled", "withdrawn"):
            raise Rejected("not_a_lifecycle_claim", against=target["id"])
        issuer = ledger.tenders[target["tender"]]["issuer"]
        reviewer = self.roster.get(issuer)
        if not reviewer:
            raise Rejected("no_responsible_reviewer", issuer=issuer)
        k = f"{target['tender']}#{objection['id']}"
        item = {"tender": target["tender"], "lots": sorted(objection["lots"]), "against": target["id"],
                "claim": objection["claim"], "filed_at": objection["filed_at"], "reviewer": reviewer,
                "state": "resolved" if objection.get("resolved") else "unresolved"}
        if k in self.items:
            if self.items[k] != item:
                raise Rejected("objection_changed", id=objection["id"])
            return False
        self.items[k] = item
        return True

    def status(self, ledger, tender_key, now=None):
        lots = ledger.state(tender_key, now)["lots"]
        out = {}
        for code, row in lots.items():
            disputes = [i for i in self.items.values()
                        if i["tender"] == tender_key and code in i["lots"] and i["state"] == "unresolved"]
            out[code] = {"status": "disputed" if disputes else row["status"],
                         "reviewer": disputes[0]["reviewer"] if disputes else None, "underlying": row["status"]}
        return out

    def open_results(self, ledger, keys, now=None):
        return [f"{k}/{code}" for k in sorted(keys) for code, row in self.status(ledger, k, now).items()
                if row["status"] == "open"]


class DecisionLog:
    """R38.20 Write-once decisions; a reversal references the earlier decision and leaves it intact."""

    def __init__(self):
        self.items = {}

    def record(self, decision):
        for name in ("id", "date", "rationale", "order"):
            if not decision.get(name):
                raise Rejected("decision_field_missing", field=name)
        if decision.get("reverses"):
            prior = self.items.get(decision["reverses"])
            if prior is None:
                raise Rejected("reversal_target_unknown", target=decision["reverses"])
        old = self.items.get(decision["id"])
        if old is not None:
            if digest(old) != digest(decision):
                raise Rejected("prior_decision_altered", id=decision["id"])
            return False
        self.items[decision["id"]] = copy(decision)
        return True

    def view(self, did):
        d = copy(self.items[did])
        d["reversed_by"] = sorted(x["id"] for x in self.items.values() if x.get("reverses") == did)
        return d
