"""Fictional records for the municipal transport board on reserved example domains."""
from hashlib import sha256
import json

from amendment import extract_digest
from identity.fixtures import delivery
from lots import scope

from .evidence import claim_digest


ORIGINAL = "2026-06-22T14:00"
EXTENDED = "2026-06-30T15:30"
SUNDAY = "2026-06-14"
MONDAY = "2026-06-15"
URL = "https://transit.example/north/"


def clock(hour):
    return f"2026-06-15T{hour:02}:00:00Z"


def receipt(url, sample, observed):
    return dict(url=url, access="official_link_only", observed_at=observed,
                sha256=sha256(sample.encode()).hexdigest())


def invitation():
    record = delivery("tram", source="transit", buyer="transport", tenant="north",
                      title="Tram platform repairs", reference="TP-29")
    lots = [dict(label="Group " + local, citation="Schedule A, group " + local,
                 deadline=ORIGINAL, specification="Galvanized rail", emd=8200,
                 eligibility="Two years", extra=dict(platform="Stop " + local)) for local in ("1", "2")]
    founding = dict(id="notice", scope=scope(record), predecessor=None, issued_on="2026-06-01",
                    evidence=receipt(URL + "notice.txt", json.dumps(lots, sort_keys=True),
                                     "2026-06-02T09:00:00Z"), expected=["1", "2"], add=lots)
    return dict(invitation=dict(delivery=record, events=[founding]), orders=[], sources=[], claims=[],
                as_of="2026-06-15T21:00", known_at=clock(16), policy="v2",
                timezone=dict(name="Asia/Kolkata", evidence=dict(kind="official",
                              observed_at="2026-06-01T12:30:00Z", source="Board hours, part A")))


def revise(panel, *, clause=None, eid="extension", prior="notice", local="2", issued="2026-06-10",
           effective="2026-06-11", observed=None, processed=None):
    scope_key = panel["invitation"]["events"][0]["scope"]
    line = clause or f"p3 | 5 | deadline | {ORIGINAL} | {EXTENDED}"
    text = (f"Corrigendum {eid}\nBuyer: transport\nReference: TP-29\nIssued: {issued}\n"
            f"Effective: {effective}\nScope: only Group {local}\nPredecessor: {prior}\n{line}")
    source = receipt(URL + eid + ".txt", text, observed or "2026-06-12T10:00:00Z")
    document = dict(binding=dict(source_key=scope_key["source_key"], tenant="north", selector="north"),
                    receipt=source, tender_id=scope_key["tender_id"], text=text)
    document["extract_sha256"] = extract_digest(document)
    stamp = dict(signer="director", citation="Signature block, page 4", sha256=source["sha256"],
                 verified_at=observed or "2026-06-12T10:30:00Z")
    panel["orders"].append(dict(id=eid, document=document, signature=stamp,
                                processed_at=processed or "2026-06-12T11:00:00Z"))


def observe(panel, eid, role, name, value, *, issued="2026-06-01", observed=None,
            processed=None, published=None, local="2", citation="Row 29"):
    src = dict(id="publisher-" + eid, role=role, buyer="transport", tenant="north",
               selector="trams", url=f"https://{eid}.example/north/tram",
               reviewed_at="2026-06-01T10:00:00Z", citation="Transport gazette, page 2",
               mandate=[name], lots=[local])
    if role in ("syndicated", "executing_agency"):
        src.update(buyer="works", mandate=[], citation="Transit directory, related organizations")
    entry = dict(id=eid, source=src["id"], scope=panel["invitation"]["events"][0]["scope"],
                 lot=local, field=name, value=value, citation=citation, issued_on=issued,
                 effective_on=issued, processed_at=processed or clock(11),
                 receipt=receipt(src["url"], f"{eid} {name} {value}", observed or clock(10)),
                 extra=dict(board_row="TP-29 / " + local))
    if published:
        entry["published_on"] = published
    entry["extract_sha256"] = claim_digest(entry, src)
    panel["sources"].append(src)
    panel["claims"].append(entry)


def fixture(n):
    panel = invitation()
    lot = panel["invitation"]["events"][0]["add"][1]
    binding = panel["invitation"]["events"][0]["scope"]
    if n in (1, 7, 14, 16, 17):
        revise(panel)
        observe(panel, "archive", "official_mirror" if n == 7 else "portal_listing",
                "deadline", ORIGINAL)
    elif n == 2:
        observe(panel, "agency", "executing_agency", "specification", "Use  coated RAILS")
    elif n in (3, 12):
        revise(panel, clause="p2 | 5 | specification | Galvanized rail | Stainless rail", eid="rails")
    elif n == 4:
        revise(panel)
    elif n == 5:
        revise(panel, effective=MONDAY)
        panel["as_of"] = SUNDAY + "T20:00"
    elif n == 6:
        observe(panel, "vendor", "syndicated", "emd", "INR 7400")
    elif n == 8:
        del lot["deadline"]
        observe(panel, "nit", "issuer_notice", "deadline", "2026-06-22")
        observe(panel, "detail", "issuer_detail", "deadline", "2026-06-22T11:45")
    elif n == 9:
        observe(panel, "office", "issuer_notice", "emd", "USD 8200")
    elif n == 10:
        del panel["timezone"]
    elif n == 11:
        observe(panel, "gazette", "issuer_notice", "deadline", ORIGINAL, published="2026-06-04")
    elif n == 13:
        for book in ("blue", "green"):
            observe(panel, book, "issuer_notice", "boq", URL + book + ".xlsx", citation="Current BOQ")
    elif n in (15, 18, 20, 21, 22, 25):
        observe(panel, "clarification", "issuer_notice", "deadline", "2026-06-23T14:00",
                issued="2026-06-09", citation="Clarification, clause 5")
        if n in (21, 22):
            note = dict(id="review", scope=binding, lot="2", field="deadline", author="operator7",
                        text="Check later date with the board", claim="clarification",
                        sha256=panel["claims"][0]["receipt"]["sha256"], recorded_at=clock(12))
            if n == 22:
                note["expires_at"] = clock(16)
            panel["notes"] = [note]
        if n == 25:
            revise(panel, observed=clock(12), processed=clock(13))
            panel["disputes"] = [dict(id="queue7", scope=binding, author="operator7", lot="2", field="deadline",
                                      contested=["notice", "clarification"], winner="extension",
                                      opened_at=clock(11), resolved_at=clock(14), processed_at=clock(16))]
    elif n == 19:
        lot["deadline"] = "2026-06-15T22:15"
        observe(panel, "dispatch", "issuer_notice", "deadline", "2026-06-15T22:45")
    elif n == 23:
        revise(panel, prior="first", eid="second", issued="2026-06-13", effective=SUNDAY,
               observed=clock(8), processed=clock(9),
               clause=f"p3 | 5 | deadline | {EXTENDED} | 2026-06-27T15:30")
        revise(panel, eid="first", observed=clock(10), processed=clock(11))
    elif n == 24:
        observe(panel, "treasury", "issuer_notice", "emd", "INR 8450")
    elif n == 26:
        revise(panel, eid="deposit", clause="p2 | 4.1 | emd | INR 8200 | INR 9375")
        observe(panel, "listing", "portal_listing", "emd", "INR 8200")
    else:
        raise ValueError("Unknown example")
    base = panel["invitation"]["events"][0]
    base["evidence"]["sha256"] = sha256(json.dumps(base["add"], sort_keys=True).encode()).hexdigest()
    return panel
