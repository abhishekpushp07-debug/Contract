"""R28 group 5: query-time status, amendment recency, downloadable documents, resets and shared URLs."""
from urllib.parse import parse_qsl, urlencode
from zoneinfo import ZoneInfo

from v3.r28.core import Rejected
from v3.r28.dates import DAY, day_window, effective_closing, instant, local, utc
from v3.r28.money import paise

STATUSES = ("active", "closed", "cancelled")
SORTS = ("relevance", "value", "closing")
ALLOWED_ACCESS = ("downloadable",)  # the archive search's ACCESS value that permits a download action
# URL keys in canonical order; `districts` is the only repeated key (spelled `district` in the URL).
SINGLE = ("q", "scope", "department", "state", "class", "method", "category", "published_from", "published_to",
          "start_from", "start_to", "closing_from", "closing_to", "estimate_min", "estimate_max",
          "include_unknown_estimate", "emd_min", "emd_max", "status", "amended_since", "documents", "sort",
          "cursor")
AMOUNTS = ("estimate_min", "estimate_max", "emd_min", "emd_max")
KEEP_ON_RESET = ("q", "sort")
DEPENDENTS = {"state": ("districts",)}


def resolve_status(notice, now):
    """R28.21 Cancelled, closed or active from verified cancellations and effective deadlines at query time."""
    moment = utc(now)
    cancel = notice["cancellation"]
    if cancel and cancel["verified"] and instant(cancel["at"], notice["tz"]) <= moment:
        return "cancelled"
    today = moment.astimezone(ZoneInfo(notice["tz"])).date()
    states = []
    for lot in notice["lots"]:
        value = effective_closing(notice, lot)
        if value is None:
            states.append("unknown")
            continue
        precision, parsed = local(value)
        past = parsed < today if precision == "day" else instant(value, notice["tz"]) <= moment
        states.append("closed" if past else "active")
    if "active" in states:
        return "active"
    return "closed" if states and all(s == "closed" for s in states) else "unknown"


def amended_since(notice, since):
    """R28.22 Latest applicable verified amendment time on or after the since-day, regardless of publication."""
    times = [instant(a["at"], notice["tz"]) for a in notice["amendments"] if a["verified"]]
    return bool(times) and max(times) >= day_window(since, since, notice["tz"])["start"]


def downloadable_lots(notice):
    """R28.23 Lots reached by at least one available attachment whose access allows a download."""
    def ok(files):
        return any(a["available"] and a["access"] in ALLOWED_ACCESS for a in files)
    shared = ok(notice["attachments"])
    return [lot["id"] for lot in notice["lots"] if shared or ok(lot["attachments"])]


def _check(values):
    out = {}
    for key, value in values.items():
        if key == "districts":
            if not isinstance(value, (list, tuple)) or not value or len(set(value)) != len(value):
                raise Rejected("invalid_districts", value=value)
            out[key] = tuple(sorted(value))
            continue
        if key not in SINGLE or not isinstance(value, str) or not value:
            raise Rejected("unknown_parameter", key=key)
        if key in AMOUNTS:
            paise(value)
        elif key == "sort" and value not in SORTS:
            raise Rejected("invalid_sort", value=value)
        elif key == "status" and value not in STATUSES:
            raise Rejected("invalid_status", value=value)
        elif key.endswith(("_from", "_to", "_since")) and not DAY.fullmatch(value):
            raise Rejected("invalid_date", key=key)
        out[key] = value
    return out


class Filters:
    """R28.24 Immutable filter selection: field reset removes one key, its dependents and the cursor."""

    def __init__(self, values=None):
        self._values = _check(dict(values or {}))

    def __eq__(self, other):
        return isinstance(other, Filters) and self._values == other._values

    def __repr__(self):
        return f"Filters({self.as_dict()!r})"

    def as_dict(self):
        return {k: (list(v) if k == "districts" else v) for k, v in sorted(self._values.items())}

    def get(self, key, default=None):
        value = self._values.get(key, default)
        return list(value) if key == "districts" and value is not default else value

    def set(self, **changes):
        values = {k: v for k, v in self._values.items() if k != "cursor"}
        values.update({k: v for k, v in changes.items() if v is not None})
        return Filters(values)

    def clear(self, key):
        values = {k: v for k, v in self._values.items()
                  if k not in (key, "cursor", *DEPENDENTS.get(key, ()))}
        return Filters(values)

    def reset_all(self):
        return Filters({k: v for k, v in self._values.items() if k in KEEP_ON_RESET})


def to_query(filters):
    """R28.25 Canonical shared-URL query: fixed key order, sorted repeated districts, exact amount strings."""
    values = filters.as_dict()
    pairs = [(k, values[k]) for k in SINGLE[:4] if k in values]
    pairs += [("district", d) for d in values.get("districts", [])]
    pairs += [(k, values[k]) for k in SINGLE[4:] if k in values]
    return urlencode(pairs)


def parse_query(query):
    """R28.25 The single parser used on first load and on reopening a shared link."""
    values, districts = {}, []
    for key, value in parse_qsl(query, keep_blank_values=False, strict_parsing=bool(query)):
        if key == "district":
            districts.append(value)
        elif key in values:
            raise Rejected("repeated_parameter", key=key)
        else:
            values[key] = value
    if districts:
        values["districts"] = districts
    return Filters(values)


def ensure_window_ok(f):
    """R28 Validate date pairs before any search runs (never sends an empty range)."""
    for kind in ("published", "start", "closing"):
        lo, hi = f.get(kind + "_from"), f.get(kind + "_to")
        if lo and hi and lo > hi:
            raise Rejected("empty_date_range", field=kind)
    return f

