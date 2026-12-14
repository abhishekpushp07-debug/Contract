"""R38 synthetic fixtures: BSPTCL notice numbers are labelled synthetic replicas; URLs use .invalid hosts."""
from v3.r38.events import Ledger

SYNTHETIC = True
ISSUER = "BSPTCL"
HOST = "https://bsptcl.invalid"
MIRROR = "https://mirror.invalid"
NOTICE = "35/2026-27"  # synthetic replica of the notice number named in the phase spec; never observed here
LOTS = {"A": {"title": "Package A 33 kV bay works (synthetic)", "district": "Gaya", "item": "breaker", "qty": 30,
              "unit": "nos"},
        "B": {"title": "Package B 132 kV line works (synthetic)", "district": "Nalanda", "item": "tower", "qty": 12,
              "unit": "nos"},
        "C": {"title": "Package C control room works (synthetic)", "district": "Patna", "item": "panel", "qty": 8,
              "unit": "nos"}}


def tender(key="bsptcl-35", notice=NOTICE, lots=None, cutoff="2026-12-20T09:30:00Z", title=None, issuer=ISSUER,
           round_no=1):
    """R38 One synthetic multi-package invitation keyed by issuer notice number."""
    return {"key": key, "issuer": issuer, "notice": notice, "round": round_no, "cutoff": cutoff,
            "title": title or "Grid substation strengthening (synthetic)", "lots": lots or LOTS, "synthetic": True}


def sibling():
    """R38 Unrelated synthetic notice 34 used as the unaffected sibling."""
    return tender("bsptcl-34", "34/2026-27", {"1": {"title": "Lot 1 cable works (synthetic)", "district": "Gaya",
                                                    "item": "cable", "qty": 5, "unit": "km"}},
                  title="Cable laying (synthetic)", cutoff="2027-01-10T09:30:00Z")


def order(oid, citation="Order p1 para 2", notice=NOTICE, issuer=ISSUER, signed=True, version=1, **extra):
    return {"id": oid, "issuer": issuer, "notice": notice, "signed": signed, "citation": citation,
            "version": version, "source": "issuer_order", **extra}


def event(eid, kind, lots, seq, the_order, tender_key="bsptcl-35", **extra):
    return {"id": eid, "kind": kind, "tender": tender_key, "lots": list(lots), "seq": seq, "order": the_order, **extra}


def cancellation(lots=("A", "B", "C"), seq=2, oid="ORD-35-C1", eid="EV-35-C1"):
    """R38 Signed tender-wide cancellation order of synthetic notice 35."""
    return event(eid, "cancelled", lots, seq, order(oid, "Cancellation order p1 para 2"))


def ledger(*events, extra=()):
    led = Ledger()
    led.register(tender())
    led.register(sibling())
    for t in extra:
        led.register(t)
    for e in events:
        led.append(e)
    return led


def retender(key="bsptcl-52", notice="52/2026-27", text="Re-invitation of NIT No. 35/2026-27 (synthetic)",
             locator="NIT 52 p1 header", round_no=2, lots=None, title="Grid substation strengthening (synthetic)"):
    """R38 Synthetic replacement invitation; `wording` is the issuer passage the reader cites."""
    t = tender(key, notice, lots or {"1": dict(LOTS["A"]), "2": dict(LOTS["B"]), "3": dict(LOTS["C"])},
               cutoff="2027-01-20T09:30:00Z", title=title, round_no=round_no)
    t["wording"] = {"text": text, "locator": locator}
    return t


def registry():
    """R38 Official detail addresses (synthetic, .invalid) for each verified invitation and its round."""
    return {"bsptcl-35": {"url": HOST + "/tenders/35-2026-27", "host": "bsptcl.invalid", "round": 1},
            "bsptcl-52": {"url": HOST + "/tenders/52-2026-27", "host": "bsptcl.invalid", "round": 2}}
