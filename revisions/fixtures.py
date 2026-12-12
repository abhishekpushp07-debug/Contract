"""Fictional bridge work on a reserved example host."""
from copy import deepcopy
from hashlib import sha256

from amendment import extract_digest
from identity.fixtures import delivery
from identity.model import encode
from lots import scope as invitation_scope
from .model import scope


ROOT = "https://board.example/east/"
DUE = "2026-05-10T14:00"
NEW_DUE = "2026-05-17T14:00"
SEEN = "2026-03-14T08:00:00Z"
KNOWN = "2026-03-15T09:00:00Z"


def receipt(name, body, at):
    return dict(url=ROOT + name + ".txt", sha256=sha256(body.encode()).hexdigest(),
                observed_at=at, access="official_link_only")


def notice(ref="Bridge-80", *, mode="backfill", lot="7"):
    record = delivery(reference=ref, title="Canal bridge guard rails")
    record["profile"]["evidence"]["observed_at"] = "2026-03-01T09:00:00Z"
    for k in ("observed_at", "processed_at", "fetched_at"):
        record["observation"][k] = "2026-03-02T11:00:00Z"
    lots = [dict(label="Group " + n, title="Span " + n, citation="Annex A, row " + n,
                 deadline=DUE, opening="2026-05-25T11:00", specification="Galvanized steel",
                 estimate=820000, emd=9200, extra=dict(current_boq="v1", river="North"))
            for n in ("7", "8")]
    del lots[1]["extra"]
    source = receipt(ref, encode(lots), "2026-03-03T11:00:00Z")
    boq = dict(id="v1", url=ROOT + "v1.xlsx", role="boq", lot="7",
               access="official_link_only", citation="Annex A, rates")
    base = dict(id="notice", issued_on="2026-03-02", scope=invitation_scope(record),
                predecessor=None, expected=["7", "8"], evidence=source, add=lots, documents=[boq])
    zone = dict(name="Asia/Kolkata", evidence=dict(kind="official", source="Board hours",
                                                 observed_at="2026-03-02T11:00:00Z"))
    panel = dict(invitation=dict(delivery=record, events=[base]), timezone=zone, policy="v2",
                 as_of="2026-03-05T14:00", known_at="2026-03-05T09:00:00Z",
                 orders=[], sources=[], claims=[])
    target = scope(panel, lot)
    watch = dict(scope=target, watcher="ann", channel="inbox")
    return dict(panel=panel, id="original", kind="notice", prior=0, mode=mode,
                scope=target, watches=[watch])


def amend(request, *lines, eid="extension", local=None):
    result = deepcopy(request)
    panel = result["panel"]
    result.update(kind="amendment", mode="current", id=eid, prior=request["prior"] + 1)
    base, = panel["invitation"]["events"]
    prior = panel["orders"][-1]["id"] if panel["orders"] else base["id"]
    binding = {k: result["scope"][k] for k in ("source_key", "tenant", "selector")}
    label = local or result["scope"]["lot"]
    clauses = list(lines) or [f"p2 | 4 | deadline | {DUE} | {NEW_DUE}"]
    text = "\n".join([f"Corrigendum {eid}", "Buyer: canal", "Reference: " + base["scope"]["reference"],
                      "Issued: 2026-03-11", "Effective: 2026-03-12", "Scope: only Group " + label,
                      "Predecessor: " + prior, *clauses])
    source = receipt(eid, text, SEEN)
    doc = dict(receipt=source, binding=binding, tender_id=base["scope"]["tender_id"], text=text)
    doc["extract_sha256"] = extract_digest(doc)
    signed = dict(signer="board", citation="Signature page 3", sha256=source["sha256"],
                  verified_at="2026-03-14T08:15:00Z")
    panel["orders"].append(dict(id=eid, document=doc, signature=signed,
                                processed_at="2026-03-14T09:00:00Z"))
    panel.update(known_at=KNOWN, as_of="2026-03-15T14:30")
    return result


def correction(request, *, parser=False, **facts):
    result = deepcopy(request)
    panel = result["panel"]
    result.update(kind="platform_correction" if parser else "official_correction", mode="current",
                  prior=1, corrects=request["id"], id="fixed")
    base, = panel["invitation"]["events"]
    base["add"][0].update(facts)
    if parser:
        result["parser"] = "extract-2"
    else:
        base.update(id="replacement", issued_on="2026-03-12",
                    evidence=receipt("replacement", encode(base["add"]), SEEN))
    panel.update(known_at=KNOWN, as_of="2026-03-15T14:30")
    return result


def fixture(n):
    if n == 20:
        return dict(requests=[notice(f"Archived-{i}") for i in range(100)], action="import")
    base = notice(mode="current" if n in (9, 10, 21) else "backfill")
    requests = [base]
    event = amend(base)
    deadline = f"p2 | 4 | deadline | {DUE} | {NEW_DUE}"
    if n in (1, 2):
        old = "Galvanized steel"
        for i in range(3):
            new = "Galvanized" + " " * (i + 2) + "steel"
            requests.append(amend(requests[-1], f"p2 | 8 | specification | {old} | {new}", eid=f"edit{i}"))
            old = new
        event = amend(requests[-1])
    elif n == 3:
        event = amend(base, deadline, "p2 | 8 | specification | Galvanized steel | Galvanized steel.")
    elif n in (4, 11):
        event = amend(base, deadline, f"p2 | 5 | boq | v1 | v2 | {ROOT}v2.xlsx")
    elif n == 8:
        event = amend(base, "p2 | 8 | specification | Galvanized steel | Galvanized  steel")
    elif n == 9:
        event = correction(base, parser=True, estimate=920000)
    elif n == 10:
        event = correction(base, estimate=745000)
    elif n == 12:
        event["watches"].append(dict(watcher="ben", channel="inbox", scope=dict(base["scope"], lot="8")))
    elif n == 16:
        event["watches"].append(deepcopy(event["watches"][0]))
    elif n == 21:
        event = correction(base, deadline=NEW_DUE)
    elif n == 26:
        event["watches"].extend(dict(watcher=w, channel="inbox", scope=base["scope"])
                                for w in ("ben", "cyd"))
    requests.append(event)
    action = {12: "lot", 13: "repeat", 14: "rollback", 15: "compete", 17: "uncertain",
              18: "remove", 19: "repeat", 21: "correct_alert", 22: "historical", 23: "rebuild", 24: "crash",
              25: "hash", 26: "audit"}.get(n, "read")
    data = dict(requests=requests, action=action)
    if action == "historical":
        data.update(effective_on="2026-03-10", known_at=KNOWN)
    if action in ("compete", "uncertain", "remove", "audit"):
        data.update(at="2026-03-15T10:00:00Z", workers=["west", "east"])
    if action == "correct_alert":
        data.update(at="2026-03-06T09:00:00Z", receipt="confirmed")
    if action == "audit":
        data["confirmed"] = ["ann", "ben"]
    if action == "uncertain":
        data["receipt"] = "ambiguous"
    return data
