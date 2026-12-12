"""Define the permanent part of a job and its identity across restarts."""
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from hashlib import sha256
import json
import re

from policy.model import require
from sources.graph import _host
from sources.onboarding import _source_key


class JobClass(StrEnum):
    LISTING = "listing"
    DETAIL = "detail"
    ATTACHMENT = "attachment"
    BINARY = "binary"


# Acquisition of a file and processing of an existing local file use separate workers.
REQUESTS = {
    JobClass.LISTING: ("listing",),
    JobClass.DETAIL: ("notice", "amendment"),
    JobClass.ATTACHMENT: ("attachment", "amendment", "drawing"),
    JobClass.BINARY: ("attachment", "drawing"),
}
PRIORITY = {"archive": 0, "routine": 3, "closing_revision": 8}
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
MICROSECOND = timedelta(microseconds=1)
_TIMESTAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?"
    r"(?:Z|[+-](?:(?:0[0-9]|1[0-3]):[0-5][0-9]|14:00))"
)


def micros(value):
    require(isinstance(value, datetime) and value.utcoffset() is not None,
            "An aware worker clock is required")
    return (value.astimezone(UTC) - EPOCH) // MICROSECOND


def parse_time(value):
    require(isinstance(value, str) and _TIMESTAMP.fullmatch(value) and not value.endswith("-00:00"),
            "Expected full timestamp with known offset")
    try:
        return micros(datetime.fromisoformat(value))
    except (ValueError, OverflowError):
        raise ValueError("Invalid scheduling time") from None


def stamp(us):
    return (EPOCH + us * MICROSECOND).isoformat().replace("+00:00", "Z")


def identifier(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}", value),
            "Expected an opaque identifier")
    return value


def shape(obj, required, optional=""):
    names = set(required.split())
    require(isinstance(obj, dict) and names <= obj.keys() <= names.union(optional.split()),
            "Incorrect request fields")


def prepare(job):
    """Use an immutable target ID within the onboarded tenant and a UTC window start."""
    shape(job, "buyer source_id tenant kind target entry window expires request",
          "earliest transient_url urgency")
    scope = [identifier(job[k]) for k in ("buyer", "source_id", "tenant")]
    source_key = _source_key(scope)
    kind = JobClass(identifier(job["kind"]))
    target = identifier(job["target"])
    require(job["request"] in REQUESTS[kind], "Incompatible evidence type")
    urgency = identifier(job.get("urgency", "routine"))
    require(urgency in PRIORITY and (urgency != "closing_revision" or job["request"] == "amendment"),
            "Invalid scheduling priority")
    require(isinstance(job["entry"], str) and len(job["entry"]) <= 2048, "Invalid source page")
    _host(job["entry"])
    # The upstream adapter can supply a temporary link. Never use it to identify,
    # locate, store or report work. A stable static entry remains mandatory.
    if "transient_url" in job:
        require(isinstance(job["transient_url"], str), "Invalid transient link")
    window = parse_time(job["window"])
    earliest = parse_time(job.get("earliest", job["window"]))
    expires = parse_time(job["expires"])
    require(window <= earliest < expires, "Invalid execution interval")
    identity = json.dumps([source_key, kind, target, stamp(window)], separators=(",", ":"))
    key = sha256(identity.encode("ascii")).hexdigest()
    return dict(key=key, source_key=source_key, buyer=scope[0], source_id=scope[1],
                tenant=scope[2], target=target, entry=job["entry"], kind=kind.value,
                window=stamp(window), earliest=stamp(earliest), expires=stamp(expires),
                request=job["request"], urgency=urgency)


def validate_result(job, evidence):
    shape(evidence, "kind entry reference")
    require(evidence["entry"] == job["entry"] and evidence["kind"] == job["request"],
            "Evidence must match the request and source page")
    return dict(kind=evidence["kind"], entry=evidence["entry"],
                reference=identifier(evidence["reference"]))
