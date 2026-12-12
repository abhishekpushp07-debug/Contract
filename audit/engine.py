"""Compare a manual register and a collector snapshot within each declared window."""

from datetime import date

from policy.model import fields, require, rows, text


def _date(value):
    day = date.fromisoformat(text(value, "date"))
    require(day.isoformat() == value, "Use YYYY-MM-DD for window dates")
    return day


def _identifier(value, name):
    require(text(value, name).isprintable(), f"Expected a printable {name}")
    return value


def _ids(values):
    return {_identifier(item, "ID") for item in rows(values, "IDs")}


def _reference(record):
    if record is None:
        return None, "missing", None
    fields(record, "origin citation invitations", "zero_confirmed")
    require(record["origin"] == "manual", "Use an independent manual reference")
    citation = _identifier(record["citation"], "reference citation")
    zero = record.get("zero_confirmed", False)
    require(type(zero) is bool, "zero_confirmed must be a boolean")

    lots = {}
    for invitation in rows(record["invitations"], "reference invitations"):
        fields(invitation, "id", "lots")
        key = _identifier(invitation["id"], "invitation ID")
        lots.setdefault(key, set()).update(_ids(invitation.get("lots", [])))
    if not lots:
        if zero:
            return citation, "confirmed_zero", []
        return citation, "unconfirmed", None
    require(not zero, "Cannot confirm zero with observed invitations")
    invitations = [dict(id=key, lots=sorted(lots[key])) for key in sorted(lots)]
    return citation, "observed", invitations


def _collector(record):
    if record is None:
        return None, None
    fields(record, "citation invitations")
    return _identifier(record["citation"], "collector citation"), sorted(_ids(record["invitations"]))


def _window(row):
    fields(row, "source stratum label start end reference collector")
    source = _identifier(row["source"], "source")
    stratum = _identifier(row["stratum"], "stratum")
    label = row["label"]
    require(isinstance(label, str) and label.strip() and label.isprintable(), "Expected a window label")
    require(_date(row["start"]) <= _date(row["end"]), "Window ends before it starts")

    citation, status, invitations = _reference(row["reference"])
    snapshot, collected = _collector(row["collector"])
    matched = missing = collector_only = None
    if invitations is not None and collected is not None:
        observed = {item["id"] for item in invitations}
        found = set(collected)
        matched = sorted(observed & found)
        missing = sorted(observed - found)
        collector_only = sorted(found - observed)
    return dict(source=source, stratum=stratum, label=label, start=row["start"], end=row["end"],
                reference_citation=citation, reference_status=status, invitations=invitations,
                reference_count=len(invitations) if invitations is not None else None,
                collector_citation=snapshot, collector_ids=collected,
                matched=matched, missing=missing, collector_only=collector_only)


def baseline(panel):
    """Keep every named window. Missing evidence leaves comparisons indeterminate."""
    fields(panel, "windows")
    windows = [_window(row) for row in rows(panel["windows"], "windows")]
    require(windows, "Supply at least one window")
    keys = {(w["source"], w["start"], w["end"]) for w in windows}
    require(len(keys) == len(windows), "Duplicate window for this source and period")
    citations = {w["reference_citation"] for w in windows if w["reference_citation"]}
    require(all(w["collector_citation"] not in citations for w in windows),
            "A collector snapshot cannot serve as the independent reference")
    return dict(unit="invitation", coverage="unknown", windows=windows)
