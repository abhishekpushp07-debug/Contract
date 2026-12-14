"""B15 group 4 controls: DJB reference join, schedule rows, Abacus EOI history, undated cancellations and NDMC by date."""
import re

import buyers  # reuse the edition-scoped legal buyer and office resolver (dated deactivation and successors)
from v3.b15.common import Rejected, at, fold, ref, sha

REF_FIELDS = ("nit", "rfp", "portal_id")


def join_references(nit, listings):
    """B15.16 The signed NIT links NIT number, RFP number and portal ID; any listing citing one joins that opportunity."""
    if not nit.get("signed"):
        raise Rejected("unsigned-source", source=nit.get("source"))
    opp = "OPP:" + nit["portal_id"]
    cross = {ref(nit[f]): opp for f in REF_FIELDS}
    record = {"references": {f: nit[f] for f in REF_FIELDS}, "issuer": nit["issuer"], "source": nit["source"],
              "listings": [], "cited": {}}
    unlinked = []
    for listing in listings:
        hits = {cross[ref(r)] for r in listing["refs"] if ref(r) in cross}
        if len(hits) > 1:
            raise Rejected("listing-spans-opportunities", listing=listing["id"])
        if not hits:
            unlinked.append({"id": listing["id"], "refs": list(listing["refs"])})
            continue
        record["listings"].append(listing["id"])
        record["cited"][listing["id"]] = [r for r in listing["refs"]]
    return {"opportunities": {opp: record}, "unlinked": unlinked}


_ROLES = {"submission": re.compile(r"\b(?:receipt|submission)\b"),
          "technical_opening": re.compile(r"\bopening\b.*\btechnical\b|\btechnical\b.*\bopening\b")}


def parse_schedule(rows):
    """B15.17 Read the schedule by row label; receipt and technical opening become separate IST instants."""
    found, other = {}, []
    for label, value in rows:
        key = fold(label)
        roles = [r for r, rx in _ROLES.items() if rx.search(key) and not (r == "submission" and "opening" in key)]
        if not roles:
            other.append({"label": label, "value": value})
            continue
        if roles[0] in found:
            raise Rejected("duplicate-schedule-row", role=roles[0])
        found[roles[0]] = {"label": label, "at": at(value).isoformat()}
    for role in _ROLES:
        if role not in found:
            raise Rejected("missing-schedule-row", role=role)
    return {"submission": found["submission"]["at"], "technical_opening": found["technical_opening"]["at"],
            "labels": {r: found[r]["label"] for r in _ROLES}, "other": other}


def check_deadline(schedule, candidate):
    """B15.17 A derived deadline must equal the receipt row; the technical opening time is never a deadline."""
    value = at(candidate).isoformat()
    if value == schedule["submission"]:
        return value
    if value == schedule["technical_opening"]:
        raise Rejected("deadline-from-opening-row", candidate=value)
    raise Rejected("deadline-mismatch", candidate=value, submission=schedule["submission"])


_RANK = {"eoi": 0, "extension": 1, "cancellation": 2}


def _rebuild(events):
    status, deadline, extension, cancellation, ignored = None, None, None, None, []
    for e in sorted(events, key=lambda e: (e["effective"], _RANK[e["kind"]], e["file"])):
        if e["kind"] == "eoi":
            status, deadline = "open", e["deadline"]
        elif e["kind"] == "extension":
            if status == "open":
                deadline, extension = e["deadline"], {"file": e["file"], "deadline": e["deadline"],
                                                      "effective": e["effective"]}
            else:
                ignored.append({"file": e["file"], "reason": "after-%s" % status})
        else:
            status, cancellation = "cancelled", {"file": e["file"], "ref": e["ref"], "effective": e["effective"]}
    return {"status": status, "deadline": deadline, "extension": extension, "cancellation": cancellation,
            "ignored": ignored}


def eoi_history(seen, eoi_ref):
    """B15.18 Rebuild status from dated events after each new file; a replayed or late extension cannot reopen."""
    events, digests, log, unlinked = [], set(), [], []
    for f in seen:
        body = sha(f["body"])
        if body in digests:
            log.append({"file": f["file"], "result": "duplicate"})
            continue
        digests.add(body)
        if ref(f["ref"]) != ref(eoi_ref):
            unlinked.append(f["file"])
            log.append({"file": f["file"], "result": "unlinked"})
            continue
        events.append({k: f[k] for k in ("file", "kind", "ref", "effective") if k in f} |
                      ({"deadline": f["deadline"]} if "deadline" in f else {}))
        state = _rebuild(events)
        log.append({"file": f["file"], "result": "new", "status": state["status"], "deadline": state["deadline"]})
    return dict(_rebuild(events), ref=eoi_ref, events=len(events), log=log, unlinked=unlinked)


def scan_it(entries, register, since):
    """B15.19 Date filters keep undated entries; a cancellation closes only the RFP whose number it cites."""
    rfps = {k: dict(v) for k, v in register.items()}
    included, undated, skipped, held = [], [], [], []
    for e in entries:
        if e["date"] is None:
            undated.append(e["id"])
        elif e["date"] < since:
            skipped.append(e["id"])
            continue
        included.append(e["id"])
        if e["kind"] == "rfp":
            rfps.setdefault(ref(e["ref"]), {"id": e["id"], "title": e["title"], "date": e["date"], "state": "open"})
        elif e["kind"] == "cancellation":
            cited = ref(e.get("cites") or "")
            if cited and cited in rfps:
                rfps[cited] = dict(rfps[cited], state="cancelled", by=e["id"])
            else:
                stem = fold(re.sub(r"^\s*cancell?ation\s*:\s*", "", e["title"], flags=re.I))
                similar = sorted(v["id"] for v in rfps.values() if stem and stem in fold(v["title"]))
                held.append({"id": e["id"], "reason": "no-cited-reference" if not cited else "cited-rfp-unknown",
                             "similar_titles": similar})
    return {"included": included, "undated": undated, "skipped": skipped, "rfps": rfps, "held": held}


def resolve_ndmc(notices, edition, legal_names, acronyms):
    """B15.20 Resolve NDMC from the full legal name and notice date; North Delhi history follows the dated MCD transition."""
    obs, pending = [], {}
    for n in notices:
        office = legal_names.get(fold(n.get("legal_name")))
        if office is None:
            pending[n["id"]] = "acronym-only" if n.get("legal_name") is None else "unknown-legal-name"
            continue
        obs.append({"id": n["id"], "printed_name": n["printed"], "source": "notice", "office_id": office,
                    "notice_date": n["date"]})
    decided = {d["observation"]["id"]: d for d in buyers.evaluate(dict(edition, observations=obs))["results"]}
    successors = {s["buyer_id"]: s for s in edition["successors"]}
    offices = {o["id"]: o for o in edition["offices"]}
    out = {}
    for n in notices:
        if n["id"] in pending:
            out[n["id"]] = {"buyer": None, "state": "unresolved", "reason": pending[n["id"]],
                            "candidates": sorted(acronyms.get(fold(n["printed"]), []))}
            continue
        d = decided[n["id"]]
        if d["status"] == "resolved":
            nxt = successors.get(d["buyer_id"])
            out[n["id"]] = {"buyer": d["buyer_id"], "state": "resolved", "reason": None, "date": n["date"],
                            "history": {"successor": nxt["successor_id"], "effective_on": nxt["effective_on"]}
                            if nxt else None}
        elif d.get("reason") == "inactive_office":
            legacy = offices[legal_names[fold(n["legal_name"])]]["buyer_id"]
            nxt = successors.get(legacy)
            if nxt and n["date"] >= nxt["effective_on"]:
                out[n["id"]] = {"buyer": nxt["successor_id"], "state": "transition", "reason": "printed-legacy-name",
                                "date": n["date"], "legacy": legacy, "effective_on": nxt["effective_on"]}
            else:
                out[n["id"]] = {"buyer": None, "state": "unresolved", "reason": "inactive-without-successor"}
        else:
            out[n["id"]] = {"buyer": None, "state": "unresolved", "reason": d.get("reason")}
    return out


def ndmc_meanings(resolved):
    """B15-4 Group printed 'NDMC' notices by the buyer their date and legal name select; unresolved stay listed."""
    groups = {}
    for nid, r in sorted(resolved.items()):
        groups.setdefault(r["buyer"] or "unresolved", []).append(nid)
    return groups
