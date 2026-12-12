"""Compare a manual register and a collector snapshot within each declared window."""

from bisect import bisect_right
from copy import deepcopy
from datetime import date, timedelta, timezone
from hashlib import sha256
from itertools import pairwise
from math import sqrt
import json
from operator import itemgetter
import re
from unicodedata import category, normalize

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


def _local_time(value):
    # Reject unknown offsets and values fromisoformat would normalize or truncate.
    require(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-]\d\d:[0-5]\d)",
                         text(value, "timestamp"), re.ASCII) and not value.endswith("-00:00"),
            "Use a timestamp with seconds and a known UTC offset")
    try:
        return instant(value).astimezone(IST)
    except OverflowError as exc:
        raise ValueError("Timestamp outside the supported calendar") from exc


def _partition(snapshot, bounds, *, manual):
    """Assign one side independently. Keep each timestamp even when IDs repeat."""
    if snapshot is None:
        return [(None, None)] * len(bounds)
    fields(snapshot, "origin citation invitations" if manual else "citation invitations",
           "zero_confirmed" if manual else "")
    parts = [(dict(snapshot, invitations=[]), []) for _ in bounds]
    for item in rows(snapshot["invitations"], "invitations"):
        fields(item, "id published_at", "lots" if manual else "")
        day = _local_time(item["published_at"]).date()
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


def _life_snapshot(snapshot, start, end, *, manual):
    """Separate a population of invitations from its status and event evidence."""
    if snapshot is None:
        return None, None, None
    fields(snapshot, "origin citation invitations events" if manual else "citation invitations events",
           "zero_confirmed" if manual else "")
    invitations, statuses, closures = [], {}, {}
    for item in rows(snapshot["invitations"], "invitations"):
        fields(item, "id status", "closed_at lots" if manual else "closed_at")
        key = _identifier(item["id"], "invitation ID")
        state = item["status"]
        require(state in ("open", "closed", "unknown"), "Expected an explicit status")
        if "closed_at" in item:
            require(state == "closed" and _local_time(item["closed_at"]).date() <= end,
                    "Closure must be evidenced by the end of the sample")
            closures[key] = item["closed_at"]
        status = state, item.get("closed_at")
        require(statuses.setdefault(key, status) == status, "Conflicting invitation status")
        invitations.append(dict(id=key, lots=item.get("lots", [])) if manual else key)

    population = dict(snapshot, invitations=invitations)
    del population["events"]
    if manual and not invitations and not population.get("zero_confirmed"):
        require(snapshot["events"] in (None, []), "Cannot attach events without invitations")
        return population, None, None

    side = {name: sorted(k for k, (state, _) in statuses.items() if state == name)
            for name in ("open", "closed", "unknown")}
    side.update(closed_at=closures, observations=None, updates=None, cancellations=None, outcomes=None)
    if snapshot["events"] is None:
        return population, side, None

    observations = rows(snapshot["events"], "events")
    events = _index_events(observations, statuses, start, end)
    side.update(observations=[dict(event) for event in observations], updates=[], cancellations=[], outcomes=[])
    for identity in sorted(events):
        event = events[identity]
        side[_EVENT_GROUPS[event["kind"]]].append(dict(event))
    return population, side, events


_EVENT_GROUPS = {"boq_revision": "updates", "cancellation": "cancellations", "award": "outcomes"}


def _index_events(observations, statuses, start, end, *, kinds=_EVENT_GROUPS):
    """Reject conflicting versions within a side. Require all details to match across sides."""
    events, versions = {}, {}
    for event in observations:
        fields(event, "invitation id kind published_at raw")
        key = _identifier(event["invitation"], "parent invitation ID")
        version = _identifier(event["id"], "event ID")
        kind = _identifier(event["kind"], "event kind")
        require(key in statuses and kind in kinds, "Unknown invitation or event kind")
        state, closed_at = statuses[key]
        stamp = _local_time(event["published_at"])
        require(start <= stamp.date() <= end, "Event outside the declared window")
        raw = event["raw"]
        require(isinstance(raw, str) and raw.strip() and raw.isprintable(), "Expected event evidence")
        if kind in ("cancellation", "award"):
            require(state == "closed", "Terminal event requires a closed invitation")
        if kind == "award":
            require(closed_at and stamp > _local_time(closed_at), "Award must follow closure")
        identity = key, version, kind, stamp, raw
        require(versions.setdefault((key, version), identity) == identity, "Conflicting event ID")
        events.setdefault(identity, dict(event))
    return events


def _lifecycle(row):
    fields(row, "source stratum label start end reference collector")
    start, end = _date(row["start"]), _date(row["end"])
    register, reference, official = _life_snapshot(row["reference"], start, end, manual=True)
    export, collector, observed = _life_snapshot(row["collector"], start, end, manual=False)
    window = _window(dict(row, reference=register, collector=export))
    open_ids = dict(matched=None, missing=None, collector_only=None, unresolved=None)
    if reference is not None and collector is not None:
        left, right = set(reference["open"]), set(collector["open"])
        unknown = set(reference["unknown"]) | set(collector["unknown"])
        open_ids = dict(matched=sorted(left & right), missing=sorted(left - right - unknown),
                        collector_only=sorted(right - left - unknown), unresolved=sorted((left | right) & unknown))
    events = _compare_records(official, observed)
    return dict(window, lifecycle=dict(reference=reference, collector=collector, open=open_ids, events=events))


def _compare_records(official, observed):
    if official is None or observed is None:
        return dict(matched=None, missing=None, collector_only=None)
    return dict(matched=[official[k] for k in sorted(official.keys() & observed.keys())],
                missing=[official[k] for k in sorted(official.keys() - observed.keys())],
                collector_only=[observed[k] for k in sorted(observed.keys() - official.keys())])


def _file_snapshot(snapshot):
    if snapshot is None:
        return None, None
    require(isinstance(snapshot, dict) and "files" in snapshot, "Supply file evidence or null")
    population = dict(snapshot)
    evidence = population.pop("files")
    return population, evidence


def _check_evidence_text(value):
    """Catch common link and credential markers even in citations and lot IDs."""
    if isinstance(value, str):
        require(not re.search(r"//|[?=\\@]|\b(?:data|blob):|\bbearer\s", value, re.I),
                "Use plain identifiers and citations without links or credentials")
    elif isinstance(value, (dict, list)):
        for item in value.values() if isinstance(value, dict) else value:
            _check_evidence_text(item)


def _index_files(evidence, parents, *, check_http=False, check_access=False):
    """Use local file IDs only. A collector lot is an independent observation."""
    if evidence is None:
        return None
    files, versions = {}, {}
    optional = "lot"
    if check_http:
        optional += " http_status"
    if check_access:
        optional += " accessible"
    for item in rows(evidence, "files"):
        fields(item, "invitation id kind status", optional)
        key = _identifier(item["invitation"], "parent invitation ID")
        require(key in parents, "Unknown parent invitation")
        lot = ""
        if "lot" in item:
            lot = _identifier(item["lot"], "lot ID")
            require(parents[key] is None or lot in parents[key], "Undeclared reference lot")
        name = _identifier(item["id"], "file ID")
        require((name[0].isalnum() or name[0] == "_") and
                all(c.isalnum() or category(c).startswith("M") or c in " _.-()" for c in name),
                "Use a local file ID without a link or path")
        kind = _identifier(item["kind"], "file kind")
        require(re.fullmatch("[a-z][a-z0-9_]*", kind), "Expected a file kind")
        status = item["status"]
        require(status in ("public", "bidder_only"), "Expected an explicit file status")
        code = item.get("http_status")
        if "http_status" in item:
            require(status == "public" and (code is None or type(code) is int and 100 <= code <= 599),
                    "Use an HTTP status or null for a public reference")
        access = item.get("accessible")
        if check_access:
            require(("accessible" in item) == (status == "public")
                    and (access is None or type(access) is bool),
                    "Supply accessible as a boolean or null for each public reference only")
        identity = key, lot, name
        version = kind, status, code, access
        require(versions.setdefault(identity, version) == version, "Conflicting file reference")
        files[identity + (kind, status)] = dict(item)
    return files


def _documents(row, *, check_http=False):
    fields(row, "source stratum label start end reference collector")
    register, reference = _file_snapshot(row["reference"])
    export, collector = _file_snapshot(row["collector"])
    window = _window(dict(row, reference=register, collector=export))
    lots = {item["id"]: set(item["lots"]) for item in window["invitations"] or []}
    official = _index_files(reference, lots, check_http=check_http)
    observed = _index_files(collector, dict.fromkeys(window["collector_ids"] or []))
    _check_evidence_text(row)
    if window["invitations"] is None:  # An unconfirmed empty register proves no file counts.
        official = None
    files = _compare_records(official, observed)
    files["reference"] = None if official is None else [dict(official[k]) for k in sorted(official)]
    files["collector"] = None if observed is None else [dict(observed[k]) for k in sorted(observed)]
    if check_http:
        # A link can be listed on both sides and still return 404.
        files["availability"] = None if official is None else [
            dict(item, http_status=item.get("http_status"),
                 classification="referenced_inaccessible_file" if item.get("http_status") == 404 else "unknown")
            for item in files["reference"] if item["status"] == "public"
        ]
        if files["missing"] is not None:
            files["missing"] = [item for item in files["missing"] if item.get("http_status") != 404]
    return dict(window, files=files)


def _snapshot(row):
    """Keep a page's claims on the manual side, separate from the ID comparison."""
    fields(row, "source stratum label start end reference collector")
    _check_evidence_text(row)
    reference = row["reference"]
    if reference is None:
        return dict(_window(row), reference_snapshot=None)

    fields(reference, "origin citation invitations issuer_stated_total observed_at bulletin", "zero_confirmed")
    register = dict(reference)
    total = register.pop("issuer_stated_total")
    observed = register.pop("observed_at")
    bulletin = register.pop("bulletin")
    window = _window(dict(row, reference=register))
    if total is not None:
        fields(total, "scope count")
        require(total["scope"] == "active_notices", "Expected an issuer total for active notices")
        require(type(total["count"]) is int and total["count"] >= 0, "Expected a nonnegative notice count")
        total = dict(total)
    if observed is not None:
        day = _local_time(observed).date()
        require(_date(row["start"]) <= day <= _date(row["end"]), "Observation outside the declared window")
    if bulletin is not None:
        fields(bulletin, "id page")
        _identifier(bulletin["id"], "official bulletin ID")
        require(type(bulletin["page"]) is int and bulletin["page"] > 0, "Expected a positive page number")
        bulletin = dict(bulletin)
    metadata = dict(issuer_stated_total=total, observed_at=observed, bulletin=bulletin)
    return dict(window, reference_snapshot=metadata)


def _identity(value):
    """Catch reused operator tags and citations without changing invitation IDs."""
    return " ".join(normalize("NFKC", value).casefold().split())


def _entry(item):
    fields(item, "page row readings decision")
    for name in ("page", "row"):
        require(type(item[name]) is int and item[name] > 0, f"Expected a positive {name} number")
    readings = rows(item["readings"], "readings")
    require(len(readings) == 2, "Supply exactly two readings per register row")
    for reading in readings:
        fields(reading, "transcriber id")
        _identifier(reading["transcriber"], "transcriber")
        _identifier(reading["id"], "transcribed ID")
    require(len({_identity(r["transcriber"]) for r in readings}) == 2, "Use independent transcribers")

    first, second = (r["id"] for r in readings)
    decision = item["decision"]
    if first == second:
        require(decision is None, "Only disagreements admit adjudication")
        status, confirmed = "agreed", first
    elif decision is None:
        status, confirmed = "needs_independent_adjudication", None
    else:
        fields(decision, "adjudicator id reason")
        _identifier(decision["adjudicator"], "adjudicator")
        _identifier(decision["reason"], "reason")
        require(decision["id"] in (first, second), "Choose one of the original readings")
        status, confirmed = "adjudicated", decision["id"]
        decision = dict(decision)
    return dict(page=item["page"], row=item["row"], readings=[dict(r) for r in readings],
                decision=decision, status=status, confirmed_id=confirmed)


def _transcription_window(row):
    fields(row, "source stratum label start end reference collector")
    _check_evidence_text(row)
    reference = row["reference"]
    if reference is None:
        return dict(_window(row), transcriptions=None)

    fields(reference, "origin citation rows", "zero_confirmed")
    register = dict(reference)
    entries = [_entry(item) for item in rows(register.pop("rows"), "register rows")]
    require(not entries or not register.get("zero_confirmed"), "Cannot confirm zero with register rows")
    # Only independently confirmed IDs can contribute matches or omissions.
    register["invitations"] = [dict(id=e["confirmed_id"]) for e in entries if e["confirmed_id"] is not None]
    window = _window(dict(row, reference=register))
    if len(register["invitations"]) < len(entries):
        window.update(reference_status="pending_adjudication", reference_count=None, collector_only=None)
    return dict(window, transcriptions=entries)


def _check_transcriptions(windows):
    """Bind each physical row once and keep the two roles separate across the panel."""
    locations, transcribers, adjudicators = set(), set(), set()
    exports = {_identity(w["collector_citation"]) for w in windows if w["collector_citation"]}
    for window in windows:
        if window["reference_citation"] is None:
            continue
        citation = _identity(window["reference_citation"])
        require(citation not in exports, "Use separate register and collector citations")
        for entry in window["transcriptions"]:
            location = citation, entry["page"], entry["row"]
            require(location not in locations, "Duplicate register row")
            locations.add(location)
            transcribers.update(_identity(r["transcriber"]) for r in entry["readings"])
            if entry["decision"]:
                adjudicators.add(_identity(entry["decision"]["adjudicator"]))
    require(transcribers.isdisjoint(adjudicators), "Use an independent adjudicator")


def _trace_causes(traces):
    """A failed parser cannot supply the invitation ID. Join by source row instead."""
    causes = {}
    for trace in rows(traces, "collector row traces"):
        fields(trace, "row_id fetched id_parse")
        key = _identifier(trace["row_id"], "source row ID")
        require(key not in causes, "Duplicate collector row")
        fetched, parse = trace["fetched"], trace["id_parse"]
        require(fetched is None or type(fetched) is bool, "Expected fetch evidence or null")
        require(parse is None or (fetched is True and parse in ("failed", "succeeded")),
                "Parsing requires a fetched row")
        cause = "unknown"
        if fetched is False:
            cause = "discovery"
        elif parse == "failed":
            cause = "parsing"
        causes[key] = cause
    return causes


def _diagnostics(row):
    fields(row, "source stratum label start end reference collector")
    register, export = row["reference"], row["collector"]
    locations = {}
    if register is not None:
        fields(register, "origin citation invitations files", "zero_confirmed")
        invitations = []
        for item in rows(register["invitations"], "register rows"):
            fields(item, "id row_id", "lots")
            key = _identifier(item["row_id"], "source row ID")
            require(key not in locations, "Duplicate register row")
            locations[key] = item["id"]
            invitations.append(dict(id=item["id"], lots=item.get("lots", [])))
        register = dict(register, invitations=invitations)

    traces = None
    if export is not None:
        fields(export, "citation invitations files row_traces")
        export = dict(export)
        traces = export.pop("row_traces")
    causes = {} if traces is None else _trace_causes(traces)
    # Check the evidence stripped before the standard document comparison.
    _check_evidence_text(list(locations))
    _check_evidence_text(traces)
    window = _documents(dict(row, reference=register, collector=export), check_http=True)
    misses = None
    if window["missing"] is not None:
        missing = set(window["missing"])
        misses = [dict(id=key, row_id=location, classification=causes.get(location, "unknown"))
                  for location, key in locations.items() if key in missing]
    return dict(window, misses=misses,
                register_rows=None if register is None else [dict(row_id=k, id=v) for k, v in locations.items()],
                row_traces=None if traces is None else [dict(t) for t in traces])


def _metric(comparison):
    """Wilson score interval conditional on independently sampled Bernoulli trials."""
    matches, misses = comparison["matched"], comparison["missing"]
    if matches is None:
        return dict(status="unmeasured", numerator=None, denominator=None, rate=None, uncertainty=None)
    k, n = len(matches), len(matches) + len(misses)
    if n == 0:
        return dict(status="empty", numerator=0, denominator=0, rate=None, uncertainty=None)
    z = 1.959963984540054
    p = k / n
    center = (k + z**2 / 2) / (n + z**2)
    radius = z * sqrt(k * (1 - p) + z**2 / 4) / (n + z**2)
    return dict(status="measured", numerator=k, denominator=n, rate=p,
                uncertainty=dict(method="Wilson", confidence=0.95, sample_size=n,
                                 lower=round(max(0.0, center - radius), 6), upper=round(min(1.0, center + radius), 6)))


def _amendments(items, parents, start, end):
    if items is None:
        return None
    statuses = dict.fromkeys(parents, ("unknown", None))
    return _index_events(rows(items, "amendments"), statuses, start, end, kinds=("amendment", "boq_revision"))


def _population(snapshot, file_key):
    if snapshot is None:
        return None, None, None
    require(isinstance(snapshot, dict) and "amendments" in snapshot and file_key in snapshot,
            "Supply amendments and files or null")
    population = dict(snapshot)
    amendments = population.pop("amendments")
    files = population.pop(file_key)
    return population, amendments, files


def _outcomes(comparison):
    if comparison["matched"] is None:
        return None
    return [dict(item if isinstance(item, dict) else {"id": item}, outcome=outcome)
            for outcome in ("matched", "missing", "collector_only") for item in comparison[outcome]]


def _measured(row, *, export=False):
    """Reconcile three populations separately, including children of missing invitations."""
    fields(row, "source stratum label start end reference collector", "gap_reason")
    _check_evidence_text(row)
    row = dict(row)
    gap = row["reference"] is None or row["collector"] is None
    require(gap == ("gap_reason" in row), "Document a gap only for a missing register or collector snapshot")
    if gap:
        reason = _identifier(row.pop("gap_reason"), "gap reason")
    register, issued, listed = _population(row["reference"], "files")
    snapshot, captured, found = _population(row["collector"], "found_files")
    window = _window(dict(row, reference=register, collector=snapshot))
    if gap:
        window["gap_reason"] = reason
    lots = {item["id"]: set(item["lots"]) for item in window["invitations"] or []}
    parents = dict.fromkeys(window["collector_ids"] or [])
    start, end = _date(row["start"]), _date(row["end"])
    updates = _amendments(issued, lots, start, end)
    recorded = _amendments(captured, parents, start, end)
    references = _index_files(listed, lots, check_access=True)
    copies = _index_files(found, parents)
    require(all(item["status"] == "public" for item in (copies or {}).values()),
            "Only report found public files")
    if window["invitations"] is None:
        updates = references = None
    amendments = _compare_records(updates, recorded)
    files = _compare_records(references, copies)
    if files["matched"] is not None:
        for outcome in ("matched", "missing"):
            files[outcome] = [item for item in files[outcome] if item.get("accessible") is True]
    for comparison, official, observed in ((amendments, updates, recorded), (files, references, copies)):
        comparison["reference"] = None if official is None else [dict(official[k]) for k in sorted(official)]
        comparison["collector"] = None if observed is None else [dict(observed[k]) for k in sorted(observed)]
    if export:
        window["reconciliation"] = dict(notices=_outcomes(window), amendments=_outcomes(amendments),
                                        files=_outcomes(files))
    return dict(window, amendments=amendments, files=files,
                metrics=dict(notice_recall=_metric(window), amendment_recall=_metric(amendments),
                             attachment_completeness=_metric(files)))


class UnlinkedRelease(ValueError):
    """A proposed correction cannot be linked to the previous approved baseline."""


def _release_history(panel):
    """Validate a supplied chain of reviewer decisions and replay the requested version."""
    fields(panel, "releases read")
    _check_evidence_text(panel)
    requested = _identifier(panel["read"], "requested release")
    history, ids, preparers, reviewers = {}, set(), set(), set()
    previous = previous_hash = last_review = frame = None
    for release in rows(panel["releases"], "releases"):
        fields(release, "id predecessor prepared_by review panel")
        key = _identifier(release["id"], "release ID")
        require(_identity(key) not in ids, "Duplicate release ID")
        ids.add(_identity(key))
        if release["predecessor"] != previous:
            raise UnlinkedRelease("Expected the immediately preceding release ID")
        preparers.add(_identity(_identifier(release["prepared_by"], "preparer")))
        review = release["review"]
        fields(review, "reviewer approved reviewed_at reason")
        reviewers.add(_identity(_identifier(review["reviewer"], "reviewer")))
        require(review["approved"] is True, "Require an explicit approval")
        _identifier(review["reason"], "review reason")
        stamp = _local_time(review["reviewed_at"])
        require(last_review is None or stamp > last_review, "Reviews must be in chronological order")

        sample = release["panel"]
        fields(sample, "measurements", "export")
        windows = baseline(sample)["windows"]
        require(all(_date(w["end"]) <= stamp.date() for w in windows), "Review predates its sample")
        require(all(w["reference_status"] != "unconfirmed" for w in windows)
                and any(w["matched"] is not None for w in windows), "Require a checked sample")
        # Correcting a register or its label cannot change which collector evidence was tested.
        current_frame = {(w["source"], w["stratum"], w["start"], w["end"]): w["collector"]
                         for w in sample["measurements"]}
        require(frame is None or frame == current_frame, "Keep source periods and collector snapshots fixed")
        frame = current_frame
        record = dict(id=key, predecessor=previous, predecessor_sha256=previous_hash,
                      prepared_by=release["prepared_by"], review=dict(review), windows=windows)
        encoded = json.dumps(record, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()
        previous_hash = sha256(encoded).hexdigest()
        history[key] = dict(record, sha256=previous_hash)
        previous, last_review = key, stamp

    require(preparers.isdisjoint(reviewers), "Use independent reviewers across revisions")
    require(requested in history, "Unknown baseline release")
    return dict(unit="invitation", coverage="unknown", identities_verified=False,
                current=previous, read=requested, windows=deepcopy(history[requested]["windows"]),
                history=[dict(r, status="current" if k == previous else "superseded") for k, r in history.items()])


def baseline(panel):
    """Keep every named window. Missing evidence leaves comparisons indeterminate."""
    if isinstance(panel, dict) and "releases" in panel:
        return _release_history(panel)
    modes = {"batches", "lifecycles", "documents", "snapshots", "transcriptions", "diagnostics", "measurements"}
    if isinstance(panel, dict) and panel.keys() & modes:
        if "diagnostics" in panel or "measurements" in panel:
            if "measurements" in panel:
                fields(panel, "measurements", "export")
                export = panel.get("export", False)
                require(type(export) is bool, "Export must be a boolean")
                windows = [_measured(w, export=export) for w in rows(panel["measurements"], "measurements")]
            else:
                fields(panel, "diagnostics")
                windows = [_diagnostics(w) for w in rows(panel["diagnostics"], "diagnostics")]
            exports = {_identity(w["collector_citation"]) for w in windows if w["collector_citation"]}
            require(all(not w["reference_citation"] or _identity(w["reference_citation"]) not in exports
                        for w in windows), "Use separate register and collector citations")
        elif "transcriptions" in panel:
            fields(panel, "transcriptions")
            windows = [_transcription_window(w) for w in rows(panel["transcriptions"], "transcriptions")]
            _check_transcriptions(windows)
        elif "snapshots" in panel:
            fields(panel, "snapshots")
            windows = [_snapshot(w) for w in rows(panel["snapshots"], "snapshots")]
        elif "documents" in panel:
            fields(panel, "documents")
            windows = [_documents(w) for w in rows(panel["documents"], "documents")]
        elif "lifecycles" in panel:
            fields(panel, "lifecycles")
            windows = [_lifecycle(w) for w in rows(panel["lifecycles"], "lifecycles")]
        else:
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
    for window in windows:
        metadata = window.get("reference_snapshot")
        if metadata and metadata["bulletin"]:
            citations.add(metadata["bulletin"]["id"])
    require(all(w["collector_citation"] not in citations for w in windows),
            "A collector snapshot cannot serve as the independent reference")
    return dict(unit="invitation", coverage="unknown", windows=windows)
