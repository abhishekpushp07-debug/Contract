"""Checked input types for minute-resolution simulations."""
from datetime import UTC, datetime, timedelta
import re

from policy.model import fields, require
from sources.onboarding import _source_key


MINUTE = timedelta(minutes=1)
_TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:00"
                        r"(?:Z|[+-](?:(?:0[0-9]|1[0-3]):[0-5][0-9]|14:00))")


def clock(value):
    require(isinstance(value, str) and _TIMESTAMP.fullmatch(value) and not value.endswith("-00:00"),
            "Use an exact minute and known offset")
    try:
        dt = datetime.fromisoformat(value)
        dt.astimezone(UTC)  # Reject a value outside the representable UTC range.
        return dt
    except (ValueError, OverflowError):
        raise ValueError("Invalid instant") from None


def stamp(dt):
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def count(value, minimum=0):
    require(type(value) is int and minimum <= value <= 2**31 - 1, "Invalid count or interval")
    return value


def code(value):
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", value),
            "Use an opaque ID")
    return value


def source_key(source):
    fields(source, "buyer source_id tenant")
    return _source_key([code(source[k]) for k in ("buyer", "source_id", "tenant")])
