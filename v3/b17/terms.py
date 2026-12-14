"""B17 group 4 controls: notice versions, copy linking, numbered GMDC amendments, wind milestones and status changes."""
import re

from identity.model import key as scoped_key  # reuse the repository's boundary-safe scoped key

from v3.b17.common import Ledger, Rejected, at, dmy, ref, sha

ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


def roman(text):
    total, prev = 0, 0
    for ch in reversed(text.upper()):
        val = ROMAN[ch]
        total, prev = (total - val, prev) if val < prev else (total + val, val)
    return total


def version_notices(rows):
    """B17.16 Key versions by issuer, reference, attempt and work; attempts link through a separate requirement ID."""
    versions, review, duplicates = {}, [], 0
    for r in rows:
        k = scoped_key("b17v", r["issuer"], ref(r["ref"]), r["attempt"], r["work"])
        payload = {"issuer": r["issuer"], "ref": r["ref"], "attempt": r["attempt"], "work": r["work"],
                   "date": r["date"], "requirement": r["requirement"]}
        if k in versions:
            if versions[k] == payload:
                duplicates += 1
            else:
                review.append({"key": k, "reason": "conflicting-version"})
            continue
        versions[k] = payload
    by_req = {}
    for k, v in versions.items():
        by_req.setdefault(v["requirement"], {})[v["attempt"]] = k
    links = []
    for req, attempts in sorted(by_req.items()):
        for n in sorted(attempts):
            if n > 1:
                pred = attempts.get(n - 1)
                links.append({"requirement": req, "attempt": n, "key": attempts[n], "predecessor": pred})
                if pred is None:
                    review.append({"key": attempts[n], "reason": "predecessor-missing"})
    works = {}
    for k, v in sorted(versions.items(), key=lambda kv: (kv[1]["work"], kv[1]["attempt"])):
        works.setdefault("%s/work-%s" % (v["issuer"], v["work"]), []).append(k)
    return {"versions": versions, "works": works, "links": links, "review": review, "duplicates": duplicates}


def link_copies(rows):
    """B17.17 One opportunity per verified tender ID; a second source needs matching issuer, buyer, phase and notice."""
    opportunities, review = {}, []
    for c in rows:
        if not c["id_verified"]:
            review.append({"tender_id": c["tender_id"], "source": c["source"], "reason": "unverified-id"})
            continue
        opp = opportunities.get(c["tender_id"])
        facts = {k: c[k] for k in ("issuer", "buyer", "phase", "signed_sha")}
        if opp is None:
            opportunities[c["tender_id"]] = {"facts": facts, "sources": [c["source"]]}
            continue
        conflicts = sorted(k for k in facts if facts[k] != opp["facts"][k])
        if conflicts:
            review.append({"tender_id": c["tender_id"], "source": c["source"], "reason": "conflicting-copy",
                           "fields": conflicts})
        elif c["source"] not in opp["sources"]:
            opp["sources"].append(c["source"])
    return {"opportunities": dict(sorted(opportunities.items())), "review": review}


class Schedule:
    """B17.18 Apply numbered amendments in order; stale or repeated numbers change nothing and alert nobody."""

    def __init__(self, rfp, ledger_path):
        self.ref = rfp["ref"]
        self.fields = dict(rfp["fields"])
        self.history = []
        self.applied = 0
        self.held = {}
        self.alerts = Ledger(ledger_path)

    def deliver(self, amendment):
        n = roman(amendment["number"])
        if n <= self.applied:
            return {"number": amendment["number"], "status": "stale-ignored", "alerts": []}
        if n != self.applied + 1:
            self.held[n] = amendment
            return {"number": amendment["number"], "status": "held-gap", "alerts": []}
        sent = self._apply(n, amendment)
        while self.applied + 1 in self.held:
            nxt = self.held.pop(self.applied + 1)
            sent += self._apply(self.applied + 1, nxt)
        return {"number": amendment["number"], "status": "applied", "alerts": sent}

    def _apply(self, n, amendment):
        sent = []
        for field, value in sorted(amendment["changes"].items()):
            old = self.fields.get(field)
            if old == value:
                continue
            self.fields[field] = value
            self.history.append({"field": field, "old": old, "new": value, "by": amendment["number"]})
            key = "%s|corrigendum-%d|%s" % (self.ref, n, field)
            if self.alerts.put(key, {"field": field, "old": old, "new": value}) == "written":
                sent.append(key)
        self.applied = n
        return sent

    def view(self):
        return {"ref": self.ref, "fields": {k: at(v).isoformat() for k, v in sorted(self.fields.items())},
                "applied": self.applied, "history": list(self.history), "alerts": self.alerts.keys()}


MILESTONES = [("online_submission", re.compile(r"\bonline (?:bid )?submission\b|\bsubmission of e-?bids?\b", re.I)),
              ("paper_submission", re.compile(r"\bphysical submission\b|\bhard ?copy\b|\boffline submission\b", re.I)),
              ("opening", re.compile(r"\bopening\b", re.I))]
LISTING_END = re.compile(r"\b(?:listed|display(?:ed)?|expiry|expires)\b", re.I)


def wind_milestones(lines, meta, prior):
    """B17.19 Map each dated phrase to its named milestone; listing expiry stays page metadata and unnamed dates are excluded."""
    found, excluded, review = {}, [], []
    for i, text in enumerate(lines, 1):
        dates = dmy(text)
        if not dates:
            continue
        names = [name for name, rx in MILESTONES if rx.search(text)]
        if len(names) == 1 and len(dates) == 1:
            if names[0] in found:
                review.append({"line": i, "reason": "milestone-repeated", "milestone": names[0]})
                continue
            found[names[0]] = {"date": dates[0], "line": i}
        elif len(names) > 1 or len(dates) > 1:
            review.append({"line": i, "reason": "ambiguous-dated-phrase", "dates": dates, "milestones": names})
        else:
            excluded.append({"line": i, "dates": dates,
                             "reason": "listing-end" if LISTING_END.search(text) else "no-named-milestone"})
    superseded = {k: [prior[k]] for k in sorted(found) if k in prior and prior[k] != found[k]["date"]}
    return {"milestones": {k: v["date"] for k, v in sorted(found.items())}, "lines": {k: v["line"] for k, v in
                                                                                     sorted(found.items())},
            "superseded": superseded, "excluded": excluded, "review": review, "meta": dict(meta)}


CANCEL = re.compile(r"\bcancell?(?:ed|ation)\b", re.I)
WITHDRAW = re.compile(r"\bwithdrawn?\b", re.I)
AWARD = re.compile(r"\bawarded\b|\bletter of acceptance\b", re.I)
FRESH = re.compile(r"\bfresh invitation\b.*?\b(T-\d+)\b", re.I)


class StatusTracker:
    """B17.20 Compare file digests per fetch and change status only on explicit notice text; prior versions are kept."""

    def __init__(self):
        self.tenders = {}

    def observe(self, fetch):
        events = []
        for tid, item in sorted(fetch["listing"].items()):
            files = {name: sha(body) for name, body in sorted(item["files"].items())}
            rec = self.tenders.get(tid)
            if rec is None:
                fresh = FRESH.search(item["text"])
                rec = self.tenders[tid] = {"status": "live", "resolution": "observed", "reminders": True,
                                           "versions": [], "predecessor": fresh.group(1) if fresh else None}
                events.append({"tender": tid, "event": "fresh-invitation" if fresh else "first-seen"})
            elif rec["versions"]:
                last = rec["versions"][-1]["files"]
                for name in sorted(set(files) | set(last)):
                    if files.get(name) != last.get(name):
                        events.append({"tender": tid, "event": "compare-files", "file": name,
                                       "old": last.get(name), "new": files.get(name)})
            rec["versions"].append({"at": fetch["at"], "files": files, "text_sha": sha(item["text"].encode())})
            rec["resolution"] = "observed"
            for rx, status in ((CANCEL, "cancelled"), (WITHDRAW, "withdrawn"), (AWARD, "awarded")):
                if rx.search(item["text"]) and rec["status"] != status:
                    rec.update(status=status, reminders=False)
                    events.append({"tender": tid, "event": status, "at": fetch["at"]})
                    break
        for tid, rec in sorted(self.tenders.items()):
            if tid not in fetch["listing"] and rec["resolution"] != "unresolved":
                rec["resolution"] = "unresolved"
                events.append({"tender": tid, "event": "listing-disappeared", "at": fetch["at"]})
        return events

    def view(self):
        return {t: dict(r, versions=list(r["versions"])) for t, r in sorted(self.tenders.items())}


def reminder_plan(wind, gmdc_rows, notice="Wind XII"):
    """B17-4 One reminder per named milestone and per envelope row; listing ends never become reminders."""
    plan = [{"key": "%s|%s" % (notice, k), "on": v} for k, v in sorted(wind["milestones"].items())]
    plan += [{"key": "%s|%s" % (gmdc_rows["ref"], r["row"]), "on": r["closes"]} for r in gmdc_rows["rows"]]
    if len({p["key"] for p in plan}) != len(plan):
        raise Rejected("reminder-key-collision")
    return plan
