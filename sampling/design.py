"""Stratified sampling without replacement from an independent publisher directory."""
from collections import defaultdict
from copy import deepcopy
from datetime import datetime, time, timedelta, timezone
from hashlib import sha256

from policy.model import fields, require
from registry.model import MAX_BYTES, day, distinct, encode, instant, items, key, label
from rights.schema import canonical_origin

IST = timezone(timedelta(hours=5, minutes=30))
METHOD = "sha256-rank-v1"


def digest(value):
    return sha256(encode(value)).hexdigest()


def bounded(value):
    """Enforce the same finite JSON vocabulary for library and file callers."""
    todo = [(value, 0)]
    budget = MAX_BYTES
    while todo:
        v, depth = todo.pop()
        budget -= 1
        require(depth < 18 and budget >= 0, "Large or recursive input")
        if type(v) is dict:
            require(len(v) <= 512 and all(type(k) is str and len(k) <= 100 for k in v), "Invalid object")
            budget -= sum(len(k) for k in v)
            todo.extend((x, depth + 1) for x in v.values())
        elif type(v) is list:
            todo.extend((x, depth + 1) for x in items(v, 8192))
        elif type(v) is str:
            budget -= len(v)
        elif type(v) is int:
            require(v.bit_length() <= 64, "Large number")
        else:
            require(v is None or type(v) is bool, "Invalid JSON value")
    require(len(encode(value)) <= MAX_BYTES, "Oversized input")


def number(value, low, high):
    require(type(value) is int and low <= value <= high, "Integer outside range")
    return value


def _target(request):
    if request is None:
        return None
    fields(request, "confidence prevalence_bp margin_bp effect_percent")
    confidence = number(request["confidence"], 90, 99)
    z = {90: 1645, 95: 1960, 99: 2576}.get(confidence)
    require(z, "Unsupported confidence level")
    p = number(request["prevalence_bp"], 1, 9999)
    margin = number(request["margin_bp"], 1, 9999)
    effect = number(request["effect_percent"], 100, 10000)
    # ceil(z^2 * p(1-p) * design_effect / margin^2), using integer scaling.
    numerator = z**2 * p * (10000 - p) * effect
    denominator = 1000**2 * 100 * margin**2
    return dict(**request, z=z / 1000, source_days=(numerator + denominator - 1) // denominator,
                estimand="binary source-day proportion", method="normal approximation, large population",
                guaranteed=False)


def _dates(design):
    window = design["window"]
    fields(window, "start end holidays")
    start, end = (instant(window[k]).astimezone(IST) for k in ("start", "end"))
    require(start.time() == end.time() == time.min and 0 < (end - start).days <= 366,
            "Supply complete IST days")
    require(instant(design["frozen_at"]) <= instant(design["drawn_at"]) < start,
            "Freeze before drawing and draw before the first day")
    dates = [(start.date() + timedelta(days=i)).isoformat() for i in range((end - start).days)]
    holidays = set(distinct(window["holidays"], 366, day))
    require(holidays.issubset(dates), "Holiday outside window")
    return dates, holidays


def _directory(design, dates):
    directory = design["directory"]
    fields(directory, "kind tenant edition origin reference sources")
    require(directory["origin"] == "official_directory" and directory["kind"] in ("synthetic", "supplied"),
            "Independent directory required")
    for name in ("tenant", "edition", "reference"):
        key(directory[name])
    sources, excluded, routes = {}, [], set()
    rows = items(directory["sources"], 512)
    require(0 < len(rows) * len(dates) <= 8192, "Invalid frame size")
    for row in rows:
        fields(row, "id family level state district buyers route reference language format monthly "
                    "prior_availability archive permission reviewed_on since until")
        sid = key(row["id"])
        origin = canonical_origin(row["route"])
        route = row["route"] + ("/" if row["route"] == origin else "")
        require(sid not in sources and route not in routes, "Repeated source or route")
        routes.add(route)
        sources[sid] = row
        key(row["reference"])
        label(row["family"])
        label(row["state"])
        require(row["level"] in ("central", "state", "district", "municipal", "rural", "department"),
                "Unknown jurisdiction")
        if row["district"] is not None:
            label(row["district"])
        require(row["level"] != "district" or row["district"], "Missing district")
        require(distinct(row["buyers"], 64, label), "Missing named buyer")
        key(row["language"])
        require(row["format"] in ("html", "pdf", "scan", "mixed", "unknown")
                and row["prior_availability"] in ("available", "unavailable", "unknown")
                and type(row["archive"]) is bool, "Invalid source metadata")
        if row["monthly"] is not None:
            number(row["monthly"], 0, 10**9)
        reviewed = day(row["reviewed_on"])
        require(reviewed <= design["frozen_at"][:10], "Review after freeze")
        if row["permission"] == "reviewed":
            require(reviewed <= day(row["since"]) <= dates[0]
                    and (row["until"] is None or dates[-1] <= day(row["until"])), "Window outside review")
        else:
            require(row["permission"] in ("denied", "unknown", "out_of_scope")
                    and row["since"] is None and row["until"] is None, "Invalid exclusion")
            excluded.append(dict(source=sid, reason=row["permission"], reference=row["reference"]))
    return sources, excluded


def _groups(design, dates, sources, excluded):
    eligible = set(sources) - {r["source"] for r in excluded}
    for allocation in items(design["allocation"], 512):
        fields(allocation, "source ordinary heavy heavy_days")
        sid = key(allocation["source"])
        require(sid in eligible, "Duplicate or ineligible allocation")
        eligible.remove(sid)
        heavy = set(distinct(allocation["heavy_days"], 366, day))
        require(heavy.issubset(dates), "Amendment date outside window")
        for category in ("ordinary", "heavy"):
            quota = allocation[category]
            fields(quota, "sample reserve")
            days = [d for d in dates if (d in heavy) == (category == "heavy")]
            n = number(quota["sample"], 0, len(days))
            reserve = number(quota["reserve"], 0, n)
            if days:
                yield sid, category, days, n, reserve
    require(not eligible, "Missing allocation, use explicit zero for unsampled sources")


def _prepare(design, seed):
    bounded(dict(design=design, seed=seed))
    number(seed, 0, 2**64-1)
    fields(design, "directory window allocation frozen_at drawn_at precision")
    dates, holidays = _dates(design)
    sources, excluded = _directory(design, dates)
    groups = sorted(_groups(design, dates, sources, excluded))
    return sources, excluded, holidays, groups, _target(design["precision"])


def _pins(design, seed):
    return dict(directory_sha256=digest(design["directory"]),
                frame_sha256=digest(dict(design=design, seed=seed, method=METHOD)))


def freeze(design, seed):
    """Validate the design and commit to all inputs without selecting any units."""
    _prepare(design, seed)
    frame = dict(design=deepcopy(design), **_pins(design, seed))
    bounded(dict(frame=frame, seed=seed))
    return frame


def _selection(frame, seed):
    bounded(dict(frame=frame, seed=seed))
    fields(frame, "design directory_sha256 frame_sha256")
    design = frame["design"]
    sources, excluded, holidays, groups, target = _prepare(design, seed)
    pins = _pins(design, seed)
    require(pins["directory_sha256"] == frame["directory_sha256"], "Directory changed")
    require(pins["frame_sha256"] == frame["frame_sha256"], "Frame or seed changed")
    tenant = design["directory"]["tenant"]
    units, strata, held = [], [], []
    states = defaultdict(lambda: dict(eligible=0, sampled=0))
    for sid, category, days, n, reserved in groups:
        row = sources[sid]
        if row["level"] == "state":
            counts = states[row["state"]]
            counts["eligible"] += len(days)
            counts["sampled"] += n
        monthly = row["monthly"]
        volume = "unknown" if monthly is None else (
            "quiet" if monthly == 0 else "low" if monthly == 1 else "regular")
        weights = dict(probability=n / len(days), weight=len(days) / n if n else None,
                       development_probability=(n - reserved) / len(days),
                       development_weight=len(days) / (n - reserved) if n > reserved else None,
                       reserve_probability=reserved / len(days))
        strata.append(dict(source=sid, category=category, family=row["family"], level=row["level"],
                           state=row["state"], district=row["district"], language=row["language"],
                           format=row["format"], volume=volume, archive=row["archive"],
                           prior_availability=row["prior_availability"], eligible=len(days), sampled=n,
                           reserved=reserved, status="sampled" if n else "unsampled", **weights))
        ranked = sorted(days, key=lambda d: (digest([METHOD, seed, tenant, sid, d]), d))
        held.extend(sid + "@" + d for d in ranked[:reserved])
        for d in ranked[reserved:n]:
            units.append(dict(id=sid + "@" + d, source=sid, day=d, category=category,
                              weekend=datetime.fromisoformat(d).weekday() >= 5,
                              holiday=d in holidays, archive=row["archive"], **weights))
    held.sort()
    units.sort(key=lambda u: u["id"])
    sampled = sorted(s for s, counts in states.items() if counts["sampled"])
    unsampled = sorted(set(states) - set(sampled))
    result = dict(
        schema=1, tenant=tenant, method=METHOD, seed=seed, drawn_at=design["drawn_at"],
        frozen_at=design["frozen_at"], **pins, exclusions=excluded, timezone="IST +05:30",
        frame=deepcopy(design), unit="publisher-day", strata=strata, units=units,
        eligible=sum(s["eligible"] for s in strata), sampled=len(units) + len(held),
        selected_ids=[u["id"] for u in units],
        holdout=dict(count=len(held), sha256=digest([pins["frame_sha256"], held]), tuning_allowed=False),
        states=dict(counts=dict(states), sampled=sampled, unsampled=unsampled,
                    sampled_count=len(sampled), unsampled_count=len(unsampled), verified_count=None),
        planning=target, independent_rows=False, cluster="publisher-day", replacement=False,
        source="official_directory", national_rate=None, publication_allowed=False, live=False,
        warnings=["Rows within a publisher-day are dependent. Account for repeated publishers too.",
                  "Selection cannot verify coverage. Zero-probability strata preclude population estimates.",
                  "Check directory provenance, permission and reviewer independence separately."])
    return result, held


def draw(frame, seed):
    """Return the custodian's private manifest. Only non-reserved IDs are listed."""
    return _selection(frame, seed)[0]


def open_holdout(frame, seed, commitment):
    """Reconstruct the reserve for validation against a separately retained commitment."""
    manifest, held = _selection(frame, seed)
    require(manifest["holdout"]["sha256"] == commitment, "Holdout commitment mismatch")
    return held
