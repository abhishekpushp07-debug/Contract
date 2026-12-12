"""Compare a manual register and a collector snapshot within each declared window."""

from bisect import bisect_right
from datetime import date, timedelta, timezone
from itertools import pairwise
from operator import itemgetter
import re

from policy.model import fields, instant, require, rows, text


IST = timezone(timedelta(hours=5, minutes=30))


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


def _publication_day(value):
    # Reject unknown offsets and values fromisoformat would normalize or truncate.
    require(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-]\d\d:[0-5]\d)",
                         text(value, "published_at"), re.ASCII) and not value.endswith("-00:00"),
            "Use a publication timestamp with seconds and a known UTC offset")
    try:
        return instant(value).astimezone(IST).date()
    except OverflowError as exc:
        raise ValueError("Publication date outside the supported calendar") from exc


def _partition(snapshot, bounds, *, manual):
    """Assign one side independently. Keep each timestamp even when IDs repeat."""
    if snapshot is None:
        return [(None, None)] * len(bounds)
    fields(snapshot, "origin citation invitations" if manual else "citation invitations",
           "zero_confirmed" if manual else "")
    parts = [(dict(snapshot, invitations=[]), []) for _ in bounds]
    for item in rows(snapshot["invitations"], "invitations"):
        fields(item, "id published_at", "lots" if manual else "")
        day = _publication_day(item["published_at"])
        pos = bisect_right(bounds, day, key=itemgetter(0)) - 1
        require(pos >= 0 and day <= bounds[pos][1], "Publication outside the declared windows")
        _, _, index = bounds[pos]
        record, publications = parts[index]
        key = item["id"]
        record["invitations"].append(dict(id=key, lots=item.get("lots", [])) if manual else key)
        publications.append(dict(id=key, published_at=item["published_at"]))
    return parts


def _batch(batch):
    fields(batch, "source stratum windows reference collector")
    periods = rows(batch["windows"], "windows")
    require(periods, "Supply at least one window per batch")
    bounds = []
    for index, period in enumerate(periods):
        fields(period, "label start end")
        bounds.append((_date(period["start"]), _date(period["end"]), index))
    bounds.sort()  # Search by local start date, emit in declaration order.
    references = _partition(batch["reference"], bounds, manual=True)
    collectors = _partition(batch["collector"], bounds, manual=False)
    for period, (reference, official), (collector, captured) in zip(periods, references, collectors, strict=True):
        result = _window(dict(period, source=batch["source"], stratum=batch["stratum"],
                              reference=reference, collector=collector))
        yield dict(result, reference_publications=official, collector_publications=captured)


def baseline(panel):
    """Keep every named window. Missing evidence leaves comparisons indeterminate."""
    if isinstance(panel, dict) and "batches" in panel:
        fields(panel, "batches")
        windows = [w for batch in rows(panel["batches"], "batches") for w in _batch(batch)]
        periods = sorted((w["source"], w["start"], w["end"]) for w in windows)
        for (source, _, end), (other, start, _) in pairwise(periods):
            require(source != other or end < start, "Overlapping windows for one source")
    else:
        fields(panel, "windows")
        windows = [_window(row) for row in rows(panel["windows"], "windows")]
        keys = {(w["source"], w["start"], w["end"]) for w in windows}
        require(len(keys) == len(windows), "Duplicate window for this source and period")
    require(windows, "Supply at least one window")
    citations = {w["reference_citation"] for w in windows if w["reference_citation"]}
    require(all(w["collector_citation"] not in citations for w in windows),
            "A collector snapshot cannot serve as the independent reference")
    return dict(unit="invitation", coverage="unknown", windows=windows)
