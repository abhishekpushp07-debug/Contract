"""R37 group 1 (calendar changes): typed calendar entries keyed by tender, lot and event type."""
from datetime import date, timedelta
import re

from v3.r37.core import Rejected, key, reading, stamp, utc

EVENT_TYPES = ("submission", "pre_bid", "technical_opening", "financial_opening", "emd_intimation", "document_sale")
_LABELS = (("pre_bid", r"\bpre[- ]?bid\b"),
           ("technical_opening", r"\btechnical\b.*\bopening\b|\bopening of technical\b"),
           ("financial_opening", r"\b(financial|price)\b.*\bopening\b|\bopening of (financial|price)\b"),
           ("submission", r"\b(last|closing|end) date\b.*\bsubmission\b|\bbid submission end\b|\bbid end date\b"),
           ("document_sale", r"\bdocument\b.*\b(sale|download)\b"),
           ("listing", r"\blist(ed|ing)\b|\bpublish(ed|ing)? (on|date)\b"))


def classify_label(label):
    """R37.01 Map one issuer schedule label to exactly one event type (EMD wording wins over 'submission')."""
    text = " ".join(label.casefold().split())
    if re.search(r"\bemd\b|\bearnest money\b", text):
        return "emd_intimation"
    hits = [name for name, pattern in _LABELS if re.search(pattern, text)]
    if len(hits) != 1:
        raise Rejected("ambiguous_label" if hits else "unknown_label", label=label, hits=hits)
    return hits[0]


class Calendar:
    """R37.01/R37.02 One pointer and an append-only history per (tender, lot, event type)."""

    def __init__(self):
        self.entries = {}

    def _slot(self, tender, lot, event_type):
        if event_type not in EVENT_TYPES:
            raise Rejected("not_a_calendar_event", event_type=event_type)
        return (tender, lot, event_type)

    def found(self, tender, lot, event_type, raw, order, citation):
        slot = self._slot(tender, lot, event_type)
        if slot in self.entries:
            raise Rejected("already_founded", slot=slot)
        rev = {"id": key("cal", tender, lot, event_type, order), "order": order, "value": reading(raw),
               "citation": citation, "predecessor": None}
        self.entries[slot] = {"current": rev["id"], "history": [rev]}
        return rev

    def current(self, tender, lot, event_type):
        entry = self.entries[self._slot(tender, lot, event_type)]
        return next(r for r in entry["history"] if r["id"] == entry["current"])

    def patch(self, tender, lot, label, raw, order, citation):
        """R37.01 Patch only the event named by the label; other events of the lot stay untouched."""
        slot = self._slot(tender, lot, classify_label(label))
        if slot not in self.entries:
            raise Rejected("no_such_event", slot=slot)
        entry = self.entries[slot]
        rev = {"id": key("cal", *slot, order), "order": order, "value": reading(raw), "citation": citation,
               "predecessor": entry["current"]}
        if any(r["id"] == rev["id"] for r in entry["history"]):
            return None  # the same order applied twice has one effect
        self.entries[slot] = {"current": rev["id"], "history": entry["history"] + [rev]}
        return rev

    def view(self):
        return {"/".join(slot): {"value": self.current(*slot)["value"], "versions": len(e["history"])}
                for slot, e in sorted(self.entries.items())}


def apply_extension(calendar, ext):
    """R37.02 Append a verified extension linked to its predecessor and advance the pointer in one step."""
    cite = ext.get("citation") or {}
    if not (ext.get("verified") and cite.get("issuer") and cite.get("order") and cite.get("locator")):
        raise Rejected("extension_unverified", id=ext.get("id"))
    slot = calendar._slot(ext["tender"], ext["lot"], "submission")
    entry = calendar.entries.get(slot)
    if entry is None:
        raise Rejected("no_such_event", slot=slot)
    if ext["predecessor"] != entry["current"]:
        raise Rejected("predecessor_mismatch", expected=entry["current"], got=ext["predecessor"])
    value = reading(ext["value"])
    prior = calendar.current(*slot)["value"]
    if value["type"] != "instant" or prior["type"] != "instant" or utc(value["utc"]) <= utc(prior["utc"]):
        raise Rejected("not_an_extension", before=prior["raw"], after=ext["value"])
    rev = {"id": key("cal", *slot, ext["id"]), "order": ext["id"], "value": value, "citation": cite,
           "predecessor": entry["current"]}
    calendar.entries[slot] = {"current": rev["id"], "history": entry["history"] + [rev]}  # one assignment
    return rev


def governing_cutoff(revisions, listings=()):
    """R37.03 The signed issuer revision with the highest governing order decides; listings never govern."""
    signed = [r for r in revisions if r.get("signed") and r.get("source") == "issuer_order"]
    if not signed:
        raise Rejected("no_signed_revision")
    orders = [r["seq"] for r in signed]
    if len(set(orders)) != len(orders):
        raise Rejected("duplicate_governing_order", orders=orders)
    winner = max(signed, key=lambda r: r["seq"])
    value = reading(winner["value"])["utc"]
    superseded = sorted({reading(r["value"])["utc"] for r in signed if r is not winner} - {value})
    seen = (reading(x["value"]) for x in listings)
    stale = sorted({r["utc"] or r["date"] for r in seen} - {value})
    return {"cutoff": value, "revision": winner["id"], "superseded": superseded, "listing_disagrees": stale}


class DerivedResults:
    """R37.03 Search results derived from a cutoff remember the revision they came from."""

    def __init__(self):
        self.rows = {}

    def refresh(self, tender, decision):
        prior = self.rows.get(tender)
        if prior and prior["revision"] == decision["revision"]:
            return "kept"
        self.rows[tender] = {"cutoff": decision["cutoff"], "revision": decision["revision"],
                             "warnings": ["listing_disagrees"] if decision["listing_disagrees"] else []}
        return "replaced" if prior else "added"

    def cutoffs(self):
        return {t: r["cutoff"] for t, r in sorted(self.rows.items())}


def calendar_value(raw=None, *, anchor=None, offset_days=None, text=None):
    """R37.04 Three separate kinds of calendar value: a precise moment, a bare day, or a gap after another event."""
    if anchor is not None:
        if anchor not in EVENT_TYPES or type(offset_days) is not int:
            raise Rejected("bad_relative", anchor=anchor)
        return {"type": "relative", "anchor": anchor, "offset_days": offset_days, "text": text}
    return reading(raw)


def resolve(value, events):
    """R37.04 Resolve a relative instruction against its anchor without losing the anchor or precision."""
    if value["type"] != "relative":
        return dict(value)
    base = events.get(value["anchor"])
    out = {"type": "relative", "anchor": value["anchor"], "offset_days": value["offset_days"]}
    if base is None:
        return dict(out, resolved=None, precision=None)
    if base["type"] == "instant":
        return dict(out, resolved=stamp(utc(base["utc"]) + timedelta(days=value["offset_days"])), precision="instant")
    return dict(out, resolved=(date.fromisoformat(base["date"]) + timedelta(days=value["offset_days"])).isoformat(),
                precision="day")


ORDER_EVENTS = ("submission", "emd_intimation", "technical_opening")


def map_order(rows, listing):
    """R37.05 Map a signed order's schedule rows to separate fields; listing time is metadata only."""
    fields, unresolved = {}, {}
    for row in rows:
        kind = classify_label(row["label"])
        if kind == "listing":
            continue
        if kind in fields:
            raise Rejected("duplicate_event_row", event_type=kind)
        if row.get("source") != "order" or row["locator"] == listing["url"]:
            unresolved[kind] = "listing_time_not_event"
            continue
        fields[kind] = dict(reading(row["value"]), locator=row["locator"], label=row["label"])
    for kind in ORDER_EVENTS:
        if kind not in fields and kind not in unresolved:
            unresolved[kind] = "missing_in_order"
    for kind, value in fields.items():
        if value["utc"] == listing["listed_at"]:
            unresolved[kind] = "listing_time_not_event"
    fields = {k: v for k, v in fields.items() if k not in unresolved}
    return {"fields": fields, "unresolved": unresolved,
            "metadata": {"listed_at": listing["listed_at"], "listing_url": listing["url"]}}
