"""B19 group 4 (event attribution): dated milestones, corrigenda by full ID, cancellations and repeated references."""
import re
from copy import deepcopy

from v3.b19.bulletins import classify_file
from v3.b19.common import FULL_ID, Rejected, comparison, digest, dmy, dmy_time, later, tables, visible_text

_ISSUED = re.compile(r"\bDated:\s*([0-9./-]+)")
_SUBMISSION = re.compile(r"^.*\bbid submission\b.*$", re.I | re.M)
_OPENING = re.compile(r"^.*\btechnical bid opening\b.*$", re.I | re.M)


def event_dates(nit_text, listing):
    """B19.16 Issue and deadline come from the signed NIT; the bulletin posting is a separate field."""
    ids = {m.group(0) for m in FULL_ID.finditer(nit_text)}
    issued, sub, opening = _ISSUED.search(nit_text), _SUBMISSION.search(nit_text), _OPENING.search(nit_text)
    if len(ids) != 1 or not (issued and sub and opening):
        raise Rejected("nit-unreadable", ids=sorted(ids))
    tid = ids.pop()
    if listing["tender_id"] != tid:
        raise Rejected("listing-for-other-tender", nit=tid, listing=listing["tender_id"])
    out = {"tender_id": tid, "issued": dmy(issued[1])[0], "posted": dmy_time(listing["posted"]),
           "submission": dmy_time(sub[0]), "technical_opening": dmy_time(opening[0]), "listing": listing["url"]}
    out["flags"] = [f for f, bad in (("posted-before-issue", later(out["issued"], out["posted"])),
                                     ("posted-after-deadline", later(out["posted"], out["submission"]))) if bad]
    return out


_MILESTONES = [("submission", re.compile(r"\b(?:closing|submission)\b", re.I)),
               ("technical_opening", re.compile(r"\bopening\b", re.I))]
_CORR = re.compile(r"\bCorrigendum No\.?\s*(\w+) dated ([0-9./-]+)", re.I)


class TenderStore:
    """B19.17 Tenders by full ID with original values kept; corrigenda append old and new values per milestone."""

    def __init__(self):
        self.records = {}

    def add(self, dates):
        fields = {"submission": dates["submission"], "technical_opening": dates["technical_opening"]}
        self.records[dates["tender_id"]] = {"original": dict(fields), "current": dict(fields), "history": []}

    def view(self, tid):
        return deepcopy(self.records[tid])

    def apply(self, html):
        """B19.18 Attach only on one exact full ID; an absent, ambiguous or unknown target goes to review."""
        text = visible_text(html)
        ids = sorted({m.group(0) for m in FULL_ID.finditer(text)})
        if not ids:
            raise Rejected("absent-target")
        if len(ids) > 1:
            raise Rejected("ambiguous-target", ids=ids)
        tid = ids[0]
        if tid not in self.records:
            raise Rejected("unknown-target", tender_id=tid)
        corr = _CORR.search(text)
        if not corr:
            raise Rejected("unreadable-corrigendum", tender_id=tid)
        cid, dated = "%s/C%s" % (tid, corr[1]), dmy(corr[2])[0]
        rec = self.records[tid]
        if any(h["corrigendum"] == cid for h in rec["history"]):
            return {"outcome": "duplicate", "tender_id": tid, "corrigendum": cid}
        changes = {}
        for row in tables(html)[0][1:]:
            label, old, new = (c["text"] for c in row[:3])
            field = next((f for f, p in _MILESTONES if p.search(label)), None)
            if field is None or field in changes:
                raise Rejected("unknown-or-repeated-milestone", tender_id=tid, label=label)
            if rec["current"][field] != dmy_time(old):
                raise Rejected("existing-value-mismatch", tender_id=tid, field=field)
            changes[field] = (dmy_time(old), dmy_time(new))
        after = dict(rec["current"], **{f: v[1] for f, v in changes.items()})
        if not later(after["technical_opening"], after["submission"]):
            raise Rejected("opening-before-closing", tender_id=tid)
        for field in sorted(changes):
            rec["history"].append({"corrigendum": cid, "dated": dated, "field": field, "old": changes[field][0],
                                   "new": changes[field][1]})
        rec["current"] = after
        return {"outcome": "applied", "tender_id": tid, "corrigendum": cid, "fields": sorted(changes)}


class Rounds:
    """B19.19 Resolve each file's cited NIT before ordering; a cancellation closes that round for good."""

    def __init__(self):
        self.rounds, self.unresolved = {}, []

    def apply(self, event):
        doc = classify_file(event["url"], event["text"])
        key = comparison(doc["cites"] or "")
        if doc["kind"] == "nit":
            self.rounds.setdefault(key, {"nit": doc["cites"], "state": "open", "extensions": [], "cancelled_by": None,
                                         "ignored_after_cancellation": []})
            return "registered"
        rnd = self.rounds.get(key)
        if rnd is None:
            self.unresolved.append({"url": event["url"], "kind": doc["kind"], "cites": doc["cites"]})
            return "unresolved"
        if rnd["state"] == "cancelled":
            if doc["memo"] != rnd["cancelled_by"] and doc["memo"] not in rnd["ignored_after_cancellation"]:
                rnd["ignored_after_cancellation"].append(doc["memo"])
            return "ignored-after-cancellation"
        if doc["kind"] == "cancellation":
            rnd["state"], rnd["cancelled_by"] = "cancelled", doc["memo"]
            return "cancelled"
        if doc["kind"] == "extension" and doc["memo"] not in rnd["extensions"]:
            rnd["extensions"].append(doc["memo"])
        return "extended"

    def run(self, events):
        nits = [e for e in events if classify_file(e["url"], e["text"])["kind"] == "nit"]
        return [self.apply(e) for e in nits + [e for e in events if e not in nits]]

    def view(self):
        cancels = {r["cancelled_by"]: r["nit"] for r in self.rounds.values() if r["cancelled_by"]}
        return {"rounds": deepcopy(self.rounds), "cancellations": dict(sorted(cancels.items())),
                "unresolved": deepcopy(self.unresolved)}


_COMPLETE_REF = re.compile(r"^[A-Za-z0-9-]+(?:/[A-Za-z0-9-]+)+$")


def resolve_references(pubs, tenders):
    """B19.20 Candidates by buyer and complete reference (full ID first); ties and fragments wait for review."""
    matches, pending = {}, []
    for p in pubs:
        ref = p["reference"].strip()
        if FULL_ID.fullmatch(ref):
            cands, basis = [t for t in tenders if t["tender_id"] == ref], "full-id"
        elif _COMPLETE_REF.match(ref):
            cands = [t for t in tenders if t["buyer"] == p["buyer"] and comparison(t["reference"]) == comparison(ref)]
            basis = "buyer+reference"
        else:
            hints = [t["tender_id"] for t in tenders if t["buyer"] == p["buyer"] and t["reference"].endswith(ref)]
            pending.append({"pub": p["pub"], "url": p["url"], "reason": "incomplete-reference", "candidates": hints})
            continue
        if len(cands) == 1:
            matches.setdefault(cands[0]["tender_id"], []).append({"pub": p["pub"], "url": p["url"], "basis": basis})
        else:
            pending.append({"pub": p["pub"], "url": p["url"], "reason": "tie" if cands else "no-candidate",
                            "candidates": [t["tender_id"] for t in cands]})
    return {"matches": dict(sorted(matches.items())), "pending": pending}


def common_schedule(nits, listings, corrigenda):
    """B19-4 Two tenders with one schedule and same-day corrigenda stay two records with their own histories."""
    store = TenderStore()
    for nit, listing in zip(nits, listings):
        store.add(event_dates(nit, listing))
    outcomes = [store.apply(c) for c in corrigenda]
    ids = sorted(store.records)
    same = [[a, b] for i, a in enumerate(ids) for b in ids[i + 1:]
            if store.records[a]["current"] == store.records[b]["current"]
            and store.records[a]["original"] == store.records[b]["original"]]
    return {"records": {t: store.view(t) for t in ids}, "outcomes": outcomes, "same_schedule_pairs": same,
            "merged": [], "kept_apart_because": "different full tender IDs" if same else None,
            "digests": {t: digest(store.view(t)) for t in ids}}
