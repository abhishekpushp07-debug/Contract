"""Measure invitations and their children using identifiers in the supplied scope."""

from collections import Counter
from datetime import date
from fractions import Fraction
import json


def fields(row, required, optional=()):
    if not isinstance(row, dict) or not set(required) <= row.keys() <= set(required) | set(optional):
        raise ValueError("Missing or unsupported fields")


def key(value):
    if not isinstance(value, str) or not value or not value.isprintable() or value.strip() != value:
        raise ValueError("Expected a nonempty, trimmed, printable string")
    return value


def day(value):
    parsed = date.fromisoformat(key(value))
    if parsed.isoformat() != value:
        raise ValueError("Expected YYYY-MM-DD")
    return parsed


def flag(value):
    if type(value) is not bool:
        raise ValueError("Expected a boolean")
    return value


def units(value):
    if type(value) is not int or value < 1:
        raise ValueError("Expected a positive integer")
    return value


def rows(value):
    if not isinstance(value, list):
        raise ValueError("Expected a list")
    return value


def keys(value):
    return {key(item) for item in rows(value)}


def freeze(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def fraction(hits, size):
    return f"{hits}/{size}" if size else None


def decimal(value):
    return round(float(value), 6)


def _add(index, identity, value):
    if index.setdefault(identity, value) != value:
        raise ValueError("Conflicting observations for one identifier")


def packages(notices):
    """Package codes are local to one invitation."""
    return {(key(item["id"]), lot) for item in notices for lot in keys(item.get("lots", []))}


def measure(notices):
    invitations, amendments, documents = {}, {}, {}
    languages = set()
    for item in rows(notices):
        fields(item, ["id"], ["lots", "amendments", "documents", "buyer", "district",
                              "sector", "languages", "boq"])
        identity = key(item["id"])
        attrs = invitations.setdefault(identity, {})
        for name in ("buyer", "district", "sector", "boq"):
            if name in item:
                _add(attrs, name, flag(item[name]) if name == "boq" else key(item[name]))
        languages.update(keys(item.get("languages", [])))
        for event in rows(item.get("amendments", [])):
            fields(event, ["id", "kind"])
            _add(amendments, (identity, key(event["id"])), key(event["kind"]))
        for doc in rows(item.get("documents", [])):
            fields(doc, ["id", "accessible"], ["lot"])
            lot = key(doc["lot"]) if "lot" in doc else None
            _add(documents, (identity, lot, key(doc["id"])), flag(doc["accessible"]))

    lots = packages(notices)
    if any(lot is not None and (identity, lot) not in lots for identity, lot, _ in documents):
        raise ValueError("Document names an unobserved lot")
    count = len(invitations)
    sectors = Counter(item["sector"] for item in invitations.values() if "sector" in item)
    buyers = {item["buyer"] for item in invitations.values() if "buyer" in item}
    precise = sum("district" in item for item in invitations.values())
    complete = sum(item.get("boq", False) for item in invitations.values())
    metrics = dict(
        sample_size=count, uncertainty="empty" if not count else "small" if count < 10 else "standard",
        lot_count=len(lots), lots_per_invitation=decimal(Fraction(len(lots), count)) if count else None,
        document_access=fraction(sum(documents.values()), len(documents)),
        district_yield=fraction(precise, count), boq_count=complete, boq_complete=fraction(complete, count),
        buyers=sorted(buyers), buyer_reach=len(buyers), languages=sorted(languages),
        sector_percent={name: decimal(Fraction(n * 100, count)) for name, n in sorted(sectors.items())})
    return set(invitations), amendments, metrics


def gain(invitations, amendments, known, prior_events):
    new_events = []
    for pair, kind in sorted(amendments.items()):
        if pair not in prior_events:
            new_events.append(dict(invitation=pair[0], id=pair[1], kind=kind))
        elif kind != prior_events[pair]:
            raise ValueError("Conflicting amendment kind")
    return dict(new_ids=sorted(invitations - known), new_count=len(invitations - known),
                overlap_ids=sorted(invitations & known), new_amendments=new_events,
                amendment_count=len(new_events))
