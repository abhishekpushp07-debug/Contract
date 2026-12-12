"""Validate the closed JSON vocabulary used by the offline operator."""

from datetime import datetime, timedelta, timezone
import re


INDIA = timezone(timedelta(hours=5, minutes=30))


def require(ok, message="Invalid triage input"):
    if not ok:
        raise ValueError(message)


def fields(row, required="", optional=""):
    keys = set(required.split())
    require(isinstance(row, dict) and keys <= row.keys() <= keys.union(optional.split()),
            "Check required and extra fields")


def array(value):
    require(isinstance(value, list), "Expected an array")
    return value


def key(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}", value),
            "Expected an opaque local identifier")
    return value


def flag(value):
    require(type(value) is bool, "Expected a boolean")
    return value


def clock(value):
    require(isinstance(value, str) and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-5][0-9]:[0-5][0-9](Z|[+-][0-9]{2}:[0-5][0-9])",
        value) and not value.endswith("-00:00"), "Expected a timestamp with offset")
    try:
        return datetime.fromisoformat(value).astimezone(INDIA)
    except OverflowError as error:
        raise ValueError("Time outside supported range") from error
