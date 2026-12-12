"""Validate and snapshot the operator's source-specific egress revision."""
from copy import deepcopy
from hashlib import sha256
import json
import re

from policy.model import fields, require, rows
from .boundary import public
from .policy import Blocked, parse


# Default, maximum. Each timeout is in milliseconds.
_LIMITS = dict(url_bytes=(2048, 8192), redirects=(3, 3), connect_ms=(5000, 30000),
               read_ms=(5000, 30000), total_ms=(30000, 120000),
               body_bytes=(4*1024*1024, 32*1024*1024))


def identifier(key):
    require(isinstance(key, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", key),
            "Invalid policy identifier")


def review(policy):
    policy = deepcopy(policy)
    fields(policy, "source revision agent grants", "limits")
    identifier(policy["source"])
    identifier(policy["revision"])
    agent = policy["agent"]
    require(isinstance(agent, str) and re.fullmatch(r"[ -~]{1,200}", agent)
            and re.search(r"[\w.+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]+", agent),
            "Expected identifying agent with contact email")
    limits = policy.setdefault("limits", {})
    fields(limits, "", " ".join(_LIMITS))
    for name, (default, maximum) in _LIMITS.items():
        limit = limits.setdefault(name, default)
        require(type(limit) is int and int(name != "redirects") <= limit <= maximum,
                "Invalid limit")
    ids, scopes = set(), set()
    for grant in rows(policy["grants"], "grants"):
        fields(grant, "id origin path addresses")
        identifier(grant["id"])
        origin, path = grant["origin"], grant["path"]
        require(isinstance(origin, str) and isinstance(path, str), "Invalid scope")
        try:
            target = parse(origin + path, 8192)
            pins = [str(public(value)) for value in rows(grant["addresses"], "addresses")]
        except Blocked:
            raise ValueError("Invalid destination grant") from None
        require(origin == target.origin and path == target.path and pins
                and grant["addresses"] == sorted(set(pins)), "Noncanonical grant or address set")
        require(grant["id"] not in ids and (origin, path) not in scopes, "Duplicate grant")
        ids.add(grant["id"])
        scopes.add((origin, path))
    return policy


def digest(policy):
    return sha256(json.dumps(policy, sort_keys=True, allow_nan=False).encode()).hexdigest()


def quarantine(previous, replacement, queued):
    """Identify jobs to hold during rule withdrawal. Missing dependencies also stop."""
    previous, replacement = review(previous), review(replacement)
    require(previous["source"] == replacement["source"]
            and previous["revision"] != replacement["revision"], "Expected a new source revision")
    unchanged = {g["id"] for g in previous["grants"] if g in replacement["grants"]}
    held, seen = [], set()
    for job in rows(queued, "jobs"):
        fields(job, "id grants")
        identifier(job["id"])
        require(job["id"] not in seen, "Duplicate job")
        seen.add(job["id"])
        for key in rows(job["grants"], "dependencies"):
            identifier(key)
        if not job["grants"] or not unchanged.issuperset(job["grants"]):
            held.append(job["id"])
    return dict(source=previous["source"], previous=previous["revision"],
                revision=replacement["revision"], quarantine=held)
