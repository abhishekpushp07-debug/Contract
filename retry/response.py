"""Distinguish transfer, HTTP and representation failures before choosing a retry."""
from datetime import timedelta
from hashlib import sha256
import re

from budget.model import fields, number
from policy.model import require
from validators.metadata import _date, content_class, stamp, utc


TRANSIENT = ("connect_timeout", "read_timeout", "interrupted", "throttled", "maintenance",
             "service_unavailable", "server_error")
PERMANENT = {"unavailable": "unavailable", "denied": "blocked", "expired": "inspect_entry",
             "malformed": "sample_review", "unexpected_status": "review"}


def retry_after(value, now):
    require(isinstance(value, str) and 0 < len(value) <= 64, "Invalid Retry-After")
    if re.fullmatch(r"[0-9]{1,10}", value):
        return now + timedelta(seconds=int(value))
    return _date(value)


def classify(reply, job, now, windows):
    """Accept UTF-8 examples. Never propagate input body text to an event."""
    fields(reply, "", "error status body size retry_after expired removed scope")
    text = reply.get("body", "")
    require(isinstance(text, str), "Supply UTF-8 text")
    body = text.encode()
    size = number(reply.get("size", len(body)), 2**31, minimum=0)
    scope = reply.get("scope", "host")
    require(scope in ("host", "tenant"), "Unknown scope")
    result = dict(bytes_received=len(body), complete=False)
    if "error" in reply:
        fields(reply, "error", "body size scope")
        outcome = reply["error"]
        require(outcome in ("connect_timeout", "read_timeout", "interrupted")
                and (outcome != "connect_timeout" or not body), "Invalid transport failure")
    else:
        status = number(reply.get("status"), 599, minimum=100)
        result["status"] = status
        if "expired" in reply:
            require(status in (401, 403, 404, 410) and type(reply["expired"]) is bool,
                    "Invalid expiry evidence")
        if "removed" in reply:
            require(status == 404 and type(reply["removed"]) is bool, "Invalid removal flag")
        require(not (reply.get("expired") and reply.get("removed")), "Conflicting evidence")
        if reply.get("expired"):
            outcome = "expired" if job.get("entry_permitted") else "denied"
        elif status in (401, 403):
            outcome = "denied"
        elif (status == 404 and reply.get("removed")) or status == 410:
            outcome = "unavailable"
        elif status == 429:
            outcome = "throttled"
        elif status == 503:
            active = [w for w in windows if utc(w["start"]) <= now < utc(w["end"])]
            outcome = "maintenance" if active else "service_unavailable"
            if active:
                result["maintenance"] = active
        elif status in (500, 502, 504):
            outcome = "server_error"
        elif status == 200:
            require("size" in reply, "A full response needs a declared size")
            if size != len(body):
                outcome = "interrupted"
            else:
                result["complete"] = True
                outcome = "valid" if content_class(body) == job["mime"] else "malformed"
        else:
            outcome = "unexpected_status"
    if "retry_after" in reply:
        require(outcome in TRANSIENT and "status" in reply, "Inapplicable Retry-After")
        result["server_until"] = stamp(retry_after(reply["retry_after"], now))
    if outcome != "valid" and body:
        # Keep only safe structure. Even unknown field names and values disappear.
        result["sample"] = dict(length=len(body), body="[redacted]",
                                session_field=bool(re.search(rb"(?i)\bsession\s*[:=]", body)))
    if outcome == "valid":
        result["reference"] = sha256(body).hexdigest()
    if outcome in TRANSIENT:
        result["scope"] = scope
    return dict(result, outcome=outcome, transient=outcome in TRANSIENT)
