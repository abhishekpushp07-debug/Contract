"""Validate one shared plan and bind requests to reviewed tenant identities."""
from hashlib import sha256
import json
import re
from urllib.parse import urlsplit

from policy.model import require
from sources.graph import _host
from sources.onboarding import _source_key

SECOND = 1_000_000
MINUTE = 60 * SECOND
DAY = 1440 * MINUTE
KINDS = ("listing", "detail", "file", "archive", "amendment")


def encode(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False)


def digest(data):
    return sha256(encode(data).encode()).hexdigest()


def fields(data, required, optional=""):
    keys = set(required.split())
    require(isinstance(data, dict) and keys <= data.keys() <= keys.union(optional.split()),
            "Unexpected fields")


def code(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}", value),
            "Expected opaque identifier")
    return value


def number(value, maximum=100_000, *, minimum=1):
    require(type(value) is int and minimum <= value <= maximum, "Invalid quantity")
    return value


def _mapping(data):
    require(isinstance(data, dict) and 1 <= len(data) <= 256, "Missing or oversized plan section")
    return data.items()


def validate(plan):
    fields(plan, "hosts sources")
    require(len(encode(plan).encode()) <= 500_000, "Plan too large")
    for host, limits in _mapping(plan["hosts"]):
        require(isinstance(host, str) and _host(f"https://{host}/") == host, "Use lowercase DNS names")
        fields(limits, "per_minute concurrent",
               "bytes_per_day maintenance classes amendment_reserve burst paths per_day")
        number(limits["per_minute"])
        number(limits["concurrent"])
        if "per_day" in limits:
            number(limits["per_day"], 10_000_000)
        if "bytes_per_day" in limits:
            number(limits["bytes_per_day"], 10**12)
        if "maintenance" in limits:
            block = limits["maintenance"]
            fields(block, "utc_minute duration_minutes evidence")
            number(block["utc_minute"], 1439, minimum=0)
            number(block["duration_minutes"], 1440)
            code(block["evidence"])
        if "classes" in limits:
            for kind, cap in _mapping(limits["classes"]):
                require(kind in KINDS, "Unknown quota class")
                number(cap, limits["per_minute"])
            require(sum(limits["classes"].values()) <= limits["per_minute"], "Class quotas overbooked")
        if "amendment_reserve" in limits:
            reserve = number(limits["amendment_reserve"], limits["per_minute"])
            require(limits.get("classes", {"amendment": reserve}).get("amendment", 0) >= reserve,
                    "Reserve exceeds amendment allocation")
        if "paths" in limits:
            for path, limit in _mapping(limits["paths"]):
                require(isinstance(path, str) and path.startswith("/") and len(path) <= 512
                        and path == path.lower().rstrip("/") and "%" not in path and "//" not in path,
                        "Use canonical path prefixes")
                _host(f"https://{host}{path}")
                number(limit)
        if "burst" in limits:
            number(limits["burst"], limits["per_minute"])
    for source, config in _mapping(plan["sources"]):
        code(source)
        fields(config, "per_minute tenants")
        number(config["per_minute"])
        for tenant, scope in _mapping(config["tenants"]):
            code(tenant)
            fields(scope, "buyer per_minute evidence hosts")
            code(scope["buyer"])
            code(scope["evidence"])
            number(scope["per_minute"])
            hosts = scope["hosts"]
            require(isinstance(hosts, list) and 1 <= len(hosts) <= len(plan["hosts"])
                    and all(isinstance(h, str) and h in plan["hosts"] for h in hosts)
                    and len(set(hosts)) == len(hosts), "Invalid tenant hosts")


def bind(plan, job):
    fields(job, "id buyer source_id tenant kind url", "max_bytes via previous navigation urgent due_us")
    require(type(job.get("urgent", False)) is bool, "Invalid urgency")
    if "due_us" in job:
        number(job["due_us"], 2**63 - 1, minimum=0)
    via = job.get("via", "direct")
    require(via in ("direct", "browser", "redirect", "retry"), "Invalid request route")
    require(("previous" in job) == (via in ("redirect", "retry"))
            and ("navigation" in job) == (via == "browser"), "Invalid request parent")
    for field in ("previous", "navigation"):
        if field in job:
            code(job[field])
    if "max_bytes" in job:
        number(job["max_bytes"], 10**12)
    for key in ("id", "buyer", "source_id", "tenant"):
        code(job[key])
    require(job["kind"] in KINDS, "Invalid traffic class")
    url = job["url"]
    require(isinstance(url, str) and len(url) <= 2048 and "%" not in url, "Expected static URL")
    host = _host(url)
    path = urlsplit(url).path or "/"
    require("//" not in path, "Ambiguous path")
    source = plan["sources"].get(job["source_id"])
    tenant = source and source["tenants"].get(job["tenant"])
    require(tenant and tenant["buyer"] == job["buyer"] and host in tenant["hosts"],
            "No matching reviewed scope")
    limits = plan["hosts"][host]
    require("bytes_per_day" not in limits or "max_bytes" in job, "Byte ceiling is required")
    require("classes" not in limits or job["kind"] in limits["classes"], "No class allocation")
    key = _source_key([job["buyer"], job["source_id"], job["tenant"]])
    return dict(source_key=key, evidence=tenant["evidence"], host=host, path=path)
