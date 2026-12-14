"""B08 group 3 controls: cross-state projects (work states, package deadlines, money roles, archive outcome, corrigendum)."""
import re
from datetime import date, timedelta
from hashlib import sha256

from lots import inspect as inspect_lots  # reuse the per-unit revision tree; each order touches only its targets
from provenance import parse_time  # reuse the issuer clock reader for the UTC instant of a cutoff
from values import normalize  # reuse the amount grammar, lakh and crore included

from v3.b08.common import Rejected, comparison


def work_states(project):
    """B08.11 Work states come from the route schedule or cited endpoints; the office address never adds one."""
    stretches, uncited = {}, []
    for s in project["stretches"]:
        states, basis = set(), []
        if s.get("schedule_states") and s.get("citation"):
            states |= set(s["schedule_states"])
            basis.append(s["citation"])
        for e in s.get("endpoints", []):
            if e.get("citation"):
                states.add(e["state"])
                basis.append(e["citation"])
            else:
                uncited.append("%s:%s" % (s["id"], e["name"]))
        stretches[s["id"]] = {"states": sorted(states), "basis": basis, "verified": bool(states)}
    work = sorted(set().union(*(set(v["states"]) for v in stretches.values())))
    office = project["office"]
    return {"project": project["id"], "stretches": stretches, "work_states": work, "uncited_endpoints": uncited,
            "office": {"address": office["address"], "state": office["state"],
                       "in_work_states": office["state"] in work}}


NAMED = re.compile(r"\b([A-Z]{2,4}-[0-9]{2})\b")
DUE = re.compile(r"(\d{2})\.(\d{2})\.(\d{4}) (\d{2}):(\d{2})")


def _receipt(origin, name, text):
    return {"access": "official_link_only", "url": "%s/%s.txt" % (origin, name), "observed_at": "2026-11-20T10:00:00Z",
            "sha256": sha256(text.encode("utf-8")).hexdigest()}


def package_deadlines(invitation, corrections, delivery, binding):
    """B08.12 A correction revises only the package codes it names; every other package keeps its own deadline."""
    origin, codes = invitation["origin"], [p["code"] for p in invitation["packages"]]
    current = {p["code"]: p["deadline"] for p in invitation["packages"]}
    last = {code: "original" for code in codes}
    events = [{"id": "original", "predecessor": None, "scope": binding, "issued_on": invitation["issued_on"],
               "evidence": _receipt(origin, "original", invitation["reference"]), "expected": codes,
               "add": [{"label": "Package " + p["code"], "citation": p["citation"], "deadline": p["deadline"]}
                       for p in invitation["packages"]]}]
    for c in corrections:
        named = sorted(set(NAMED.findall(c["text"])))
        due = DUE.search(c["text"])
        if not named:
            raise Rejected("unscoped-correction", correction=c["id"])
        unknown = [n for n in named if n not in current]
        if unknown:
            raise Rejected("unknown-package", correction=c["id"], packages=unknown)
        if not due:
            raise Rejected("no-new-deadline", correction=c["id"])
        after = "%s-%s-%sT%s:%s" % (due.group(3), due.group(2), due.group(1), due.group(4), due.group(5))
        events.append({"id": c["id"], "predecessor": events[-1]["id"], "scope": binding, "issued_on": c["issued_on"],
                       "evidence": _receipt(origin, c["id"], c["text"]), "targets": named,
                       "revise": [{"lot": n, "predecessor": last[n], "citation": c["id"],
                                   "before": {"deadline": current[n]}, "after": {"deadline": after}} for n in named]})
        for n in named:
            current[n], last[n] = after, c["id"]
    report = inspect_lots({"delivery": delivery, "events": events})
    out = {}
    for lot in report["lots"]:
        out[lot["id"]] = {"deadline": lot["deadline"],
                          "history": [[h["event"], h["before"].get("deadline"), h["after"].get("deadline")]
                                      for h in lot["history"]]}
    return out


LABELS = {"estimated project cost": ("estimate", "project_value"), "total project cost": ("estimate", "project_value"),
          "cost of rfp document": ("fee", "fee"), "tender fee": ("fee", "fee"),
          "bid security": ("emd", "bid_security"), "earnest money deposit": ("emd", "bid_security")}


def project_value(notice):
    """B08.13 Only whitelisted estimate labels set project value; fee and bid security keep their own roles."""
    roles, unclassified = {}, []
    for label, raw in notice["rows"]:
        known = LABELS.get(comparison(label).lower())
        if not known:
            unclassified.append(label)
            continue
        read = normalize(raw, known[0], "en-IN")
        roles[known[1]] = read["amount"] if read["state"] == "number" else None
    value = roles.pop("project_value", None)
    return {"notice": notice["id"], "project_value": value, "value_state": "stated" if value else "unknown",
            "monetary_roles": roles, "unclassified": unclassified}


OUTCOMES = ("annulment", "cancellation", "award")


def archive_review(tender_id, archive, window_end, min_days=30):
    """B08.14 Keep reading the issuer archive past the close; an outcome outside the window stays unknown, not final."""
    mine = sorted((e for e in archive if e["tender_id"] == tender_id), key=lambda e: (e["date"], e["kind"]))
    if not mine:
        raise Rejected("no-archive-record", tender_id=tender_id)
    close = next((e["date"] for e in mine if e["kind"] == "close"), None)
    seen = [e for e in mine if e["date"] <= window_end]
    outcome = next((e for e in seen if e["kind"] in OUTCOMES and close and e["date"] > close), None)
    short = close is not None and date.fromisoformat(window_end) < date.fromisoformat(close) + timedelta(min_days)
    if outcome:
        status = "%s-after-close" % outcome["kind"]
    elif close and close <= window_end:
        status = "closed-outcome-unknown"
    else:
        status = "open"
    return {"tender_id": tender_id, "close": close, "window_end": window_end,
            "timeline": [[e["date"], e["kind"], e["citation"]] for e in seen],
            "outcome": None if not outcome else {"kind": outcome["kind"], "date": outcome["date"],
                                                 "days_after_close": (date.fromisoformat(outcome["date"]) -
                                                                      date.fromisoformat(close)).days},
            "status": status, "window_short": short,
            "gap": None if outcome or not close else {"after": window_end, "action": "continue-issuer-archive"}}


def _utc(value):
    parsed = parse_time(value)
    if parsed["utc"] is None:
        raise Rejected("unreadable-time", value=value, reason=parsed["reason"])
    return parsed["utc"]


def join_corrigendum(record, corrigendum, observations):
    """B08.15 Join the issuer corrigendum by ID and package; a later unchanged portal copy cannot restore the old cutoff."""
    if corrigendum["tender_id"] != record["tender_id"]:
        raise Rejected("id-mismatch", record=record["tender_id"], corrigendum=corrigendum["tender_id"])
    if comparison(corrigendum["package"]) != comparison(record["package"]):
        raise Rejected("package-mismatch", record=record["package"], corrigendum=corrigendum["package"])
    if _utc(corrigendum["before"]) != _utc(record["submission_end"]):
        raise Rejected("before-value-mismatch", record=record["submission_end"], corrigendum=corrigendum["before"])
    history = [{"value": record["submission_end"], "utc": _utc(record["submission_end"]), "source": record["source"],
                "seen": record["observed_at"]},
               {"value": corrigendum["after"], "utc": _utc(corrigendum["after"]), "source": corrigendum["title"],
                "seen": corrigendum["issued_on"]}]
    stale = []
    for o in observations:
        if o["observed_at"] > corrigendum["issued_on"] and _utc(o["submission_end"]) != history[-1]["utc"]:
            stale.append({"seen": o["observed_at"], "value": o["submission_end"], "status": "stale-portal-copy"})
    return {"tender_id": record["tender_id"], "package": record["package"], "issuer": corrigendum["issuer"],
            "history": history, "current": history[-1]["value"], "current_utc": history[-1]["utc"],
            "changed_by": corrigendum["title"], "stale_portal": stale}


def agency_vs_portal(record, corrigendum, portal_copies, invitation, corrections, delivery, binding, archive,
                     annulled_id, window_end):
    """B08-3 Agency-only corrections and outcomes survive portal pages that never changed."""
    joined = join_corrigendum(record, corrigendum, portal_copies)
    packages = package_deadlines(invitation, corrections, delivery, binding)
    review = archive_review(annulled_id, archive, window_end)
    portal_values = sorted({c["submission_end"] for c in portal_copies})
    return {"cutoff": {"current": joined["current"], "portal_values": portal_values,
                       "stale_portal": len(joined["stale_portal"])},
            "packages": {k: v["deadline"] for k, v in packages.items()},
            "archive": {"status": review["status"], "outcome": review["outcome"]}}
