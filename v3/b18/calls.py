"""B18 group 4 controls: schedule stages, repeated calls, bundled corrigenda, copy joins and round event logs."""
import hashlib
import re
from collections import OrderedDict
from datetime import datetime

from gem.reader import NUMBER  # reuse the repository's exact GeM number pattern
from values import normalize  # reuse the repository's stated-currency amount reader
from v3.b18.common import Rejected, fold, ist, ist_date, ref

STAGES = (("submission", r"submi"), ("download", r"download"), ("opening", r"open"))
ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}
FIELDS = (("submission", r"bid submission[^\d]*(\d{2}-\d{2}-\d{4} \d{2}:\d{2})"),
          ("opening", r"opening[^\d]*(\d{2}-\d{2}-\d{4} \d{2}:\d{2})"),
          ("prebid", r"pre-bid meeting[^\d]*(\d{2}-\d{2}-\d{4} \d{2}:\d{2})"),
          ("emd", r"EMD[^₹\d]*(₹\s?[\d,]+)"))


def read_schedule(rows):
    """B18.16 Map rows by label to download, submission and opening; each clock is Asia/Kolkata."""
    out = {}
    for label, value in rows:
        stage = next((s for s, pattern in STAGES if re.search(pattern, label, re.I)), None)
        if stage is None:
            raise Rejected("unknown-schedule-label", label=label)
        if stage in out:
            raise Rejected("duplicate-stage", stage=stage)
        out[stage] = ist(value)
    if set(out) != {"download", "submission", "opening"}:
        raise Rejected("missing-stage", have=sorted(out))
    at = {k: datetime.fromisoformat(v) for k, v in out.items()}
    if at["download"] > at["submission"]:
        raise Rejected("download-after-submission", download=out["download"], submission=out["submission"])
    if at["opening"] <= at["submission"]:
        raise Rejected("opening-not-after-submission", opening=out["opening"], submission=out["submission"])
    utc = (at["submission"] - at["submission"].utcoffset()).replace(tzinfo=None)
    return dict(out, deadline=out["submission"], deadline_utc=utc.isoformat(timespec="minutes") + "Z")


def _requirement(notice):
    return "REQ-" + hashlib.sha256(("%s|%s" % (notice["issuer"], fold(notice["subject"]))).encode()).hexdigest()[:8]


def link_calls(notices):
    """B18.17 Group calls by requirement; each printed call is its own round and cites only a located predecessor."""
    rounds, reqs = OrderedDict(), OrderedDict()
    by_ref = {}
    for n in notices:
        word = re.fullmatch(r"\s*(\w+)\s+call\s*", n["call"], re.I)
        if not word or word.group(1).lower() not in ORDINALS:
            raise Rejected("unreadable-call", ref=n["ref"])
        number = ORDINALS[word.group(1).lower()]
        req = _requirement(n)
        rid = "%s:%s:call-%d" % (n["issuer"], n["ref"], number)
        if rid in rounds:
            raise Rejected("duplicate-round", round=rid)
        rounds[rid] = {"requirement": req, "ref": n["ref"], "call": number, "cites": n["cites"], "dated": n["dated"]}
        by_ref[(req, ref(n["ref"]))] = rid
        reqs.setdefault(req, {"issuer": n["issuer"], "subject": n["subject"], "rounds": []})["rounds"].append(rid)
    for rid, r in rounds.items():
        cite = by_ref.get((r["requirement"], ref(r["cites"]))) if r["cites"] else None
        r["predecessor"] = cite
        r["link"] = ("linked" if cite else "cited-not-located" if r["cites"]
                     else "first-call" if r["call"] == 1 else "no-citation")
    for req, row in reqs.items():
        have = {rounds[rid]["call"] for rid in row["rounds"]}
        row["rounds"].sort(key=lambda rid: rounds[rid]["call"])
        row["unresolved_calls"] = [k for k in range(1, max(have)) if k not in have]
    return {"rounds": dict(rounds), "requirements": dict(reqs)}


def split_bundle(pages, doc="bundle"):
    """B18.18 Split a corrigenda file at amendment headings; each event keeps its page span and parsed changes."""
    starts = []
    for number, text in enumerate(pages, 1):
        for m in re.finditer(r"AMENDMENT\s+No\.?\s*(\d+)\s+Dated\s+(\d{2}-\d{2}-\d{4})", text):
            starts.append((number, int(m.group(1)), m.group(2)))
    if not starts:
        raise Rejected("no-amendment-heading", doc=doc)
    events = []
    for i, (page, no, dated) in enumerate(starts):
        end = starts[i + 1][0] - 1 if i + 1 < len(starts) else len(pages)
        text = "\n".join(pages[page - 1:max(end, page)])
        changes = {}
        for name, pattern in FIELDS:
            m = re.search(pattern, text, re.I)
            if m:
                changes[name] = (normalize(m.group(1), "emd", "en-IN")["amount"] if name == "emd" else ist(m.group(1)))
        events.append({"no": no, "dated": ist_date(dated), "pages": [page, max(end, page)], "changes": changes, "doc": doc})
    return events


def deadline_alerts(tender_ref, original, documents):
    """B18.18 Fold amendment events in order; alert only when the effective submission deadline changes."""
    events = OrderedDict()
    for d in documents:
        for e in split_bundle(d["pages"], d["doc"]):
            prior = events.get(e["no"])
            if prior and prior["changes"] != e["changes"]:
                raise Rejected("amendment-conflict", no=e["no"])
            if prior:
                prior["copies"].append(d["doc"])
            else:
                events[e["no"]] = dict(e, copies=[d["doc"]])
    effective = {k: ist(v) for k, v in original.items()}
    alerts, restated = [], []
    for no in sorted(events):
        e = events[no]
        new = e["changes"].get("submission")
        if new is None:
            continue
        if new == effective["submission"]:
            restated.append(no)
            continue
        alerts.append({"key": "%s|deadline|%s" % (ref(tender_ref), new), "at": new, "previous": effective["submission"],
                       "source": "amendment-%d" % no})
        effective["submission"] = new
    for no in sorted(events):
        if "opening" in events[no]["changes"]:
            effective["opening"] = events[no]["changes"]["opening"]
    return {"events": [events[k] for k in sorted(events)], "effective": effective, "alerts": alerts,
            "restated": restated}


def join_copies(copies, portal, verified_buyers):
    """B18.19 Records key on verified buyer, complete GeM ID and call; sources attach through a link table."""
    full = {p["gem_id"] for p in portal}
    records, links, unresolved = OrderedDict(), [], []
    for role, rows in (("portal", portal), ("issuer-copy", copies)):
        for row in rows:
            gid = row["gem_id"]
            if not NUMBER.fullmatch(gid):
                unresolved.append({"source": row["source"], "gem_id": gid, "reason": "not-a-gem-id"})
                continue
            if role == "issuer-copy" and gid not in full:
                reason = "incomplete-id" if any(f.startswith(gid) for f in full) else "no-portal-record"
                unresolved.append({"source": row["source"], "gem_id": gid, "reason": reason})
                continue
            if row["buyer_id"] not in verified_buyers:
                unresolved.append({"source": row["source"], "gem_id": gid, "reason": "unverified-buyer"})
                continue
            key = "%s|%s|call-%d" % (row["buyer_id"], gid, row["call"])
            rec = records.setdefault(key, {"buyer_id": row["buyer_id"], "gem_id": gid, "call": row["call"],
                                           "roles": []})
            rec["roles"].append(role)
            links.append({"record": key, "source": row["source"], "role": role})
    for rec in records.values():
        rec["state"] = "confirmed" if {"portal", "issuer-copy"} <= set(rec["roles"]) else "portal-only"
        rec["roles"] = sorted(set(rec["roles"]))
    return {"records": dict(records), "links": sorted(links, key=lambda l: (l["record"], l["source"])),
            "unresolved": unresolved}


def round_states(events, as_of):
    """B18.20 Per-round dated event log: cancellation closes, replacement opens a new round, replays stay stale."""
    rounds, awards = OrderedDict(), []
    now = datetime.fromisoformat(as_of)
    for e in sorted(events, key=lambda e: (e["received"], e["seq"])):
        if datetime.fromisoformat(e["received"]) > now:
            continue
        r = rounds.setdefault(e["round"], {"state": "unknown", "deadline": None, "docs": [], "log": [],
                                           "replaced_by": None, "predecessor": None, "cancelled_on": None})
        effect = e["kind"]
        if e["kind"] == "invitation":
            if e["doc"] in r["docs"] and r["state"] == "cancelled":
                effect = "stale-replay-ignored"
            elif e["doc"] in r["docs"]:
                effect = "duplicate-ignored"
            elif r["state"] == "cancelled":
                effect = "after-cancellation-held"
            else:
                r.update(state="invited", deadline=ist(e["deadline"]), predecessor=e.get("predecessor"))
                r["docs"].append(e["doc"])
        elif e["kind"] == "cancellation":
            r.update(state="cancelled", cancelled_on=e["dated"], replaced_by=e.get("replacement"))
            r["docs"].append(e["doc"])
        elif e["kind"] == "award":
            awards.append({"round": e["round"], "dated": e["dated"], "awardee": e["awardee"], "doc": e["doc"]})
            r.update(state="awarded")
            r["docs"].append(e["doc"])
        r["log"].append({"seq": e["seq"], "kind": e["kind"], "dated": e["dated"], "effect": effect})
    for r in rounds.values():
        if r["state"] == "invited":
            r["state"] = "open" if datetime.fromisoformat(r["deadline"]) > now else "closed-deadline-passed"
    return {"rounds": dict(rounds), "awards": awards, "open": sorted(k for k, v in rounds.items() if v["state"] == "open")}


def bundle_check(documents, original, tender_ref, ledger):
    """B18-4 Two corrigenda files, one repeated deadline: a single alert, and a replay writes nothing new."""
    folded = deadline_alerts(tender_ref, original, documents)
    writes = [ledger.put(a["key"], a) for a in folded["alerts"]]
    return {"documents": [d["doc"] for d in documents], "amendments": [e["no"] for e in folded["events"]],
            "copies": {e["no"]: e["copies"] for e in folded["events"]}, "alerts": folded["alerts"],
            "restated": folded["restated"], "writes": writes, "effective": folded["effective"],
            "record": {"visibility": "private", "review": "pending-v3-reviewer"}}
