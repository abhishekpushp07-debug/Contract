"""Validate queue configuration and map each reviewed tenant to one exact entry."""
from datetime import timedelta

from budget.model import code, digest, encode, fields, number
from cadence.core import source_key
from policy.model import require, rows
from sources.graph import _host
from validators.metadata import utc, stamp


MAX_BYTES = 4 * 1024 * 1024
LANES = {"amendment": "metadata", "discovery": "metadata",
         "download": "files", "archive": "files",
         "ocr": "cpu", "raster": "cpu", "preview": "cpu"}
ATTEMPTS = dict(amendment=4, discovery=3, download=3, archive=2, ocr=2, raster=2, preview=2)
DEFAULTS = dict(io=8, cpu=4, ocr_per_tenant=3, preview_per_tenant=1, files=4,
                archive_per_minute=20, admission=1000, lease_seconds=15,
                wall_seconds=30, heartbeat_seconds=5, lag_seconds=300)


def plus(when, seconds):
    try:
        return stamp(utc(when) + timedelta(seconds=seconds))
    except OverflowError:
        raise ValueError("Clock outside supported range") from None


def age(now, start):
    return int((utc(now) - utc(start)).total_seconds())


def token(seed, source_key, job, worker, attempt, at):
    """A reproducible fencing value in this journal, never a credential."""
    return digest([seed, source_key, job, worker, attempt, at])


def configure(panel):
    fields(panel, "seed hosts sources steps", "limits attempts")
    code(panel["seed"])
    require(0 < len(rows(panel["steps"], "steps")) <= 2048, "Invalid event count")
    require(len(encode(panel).encode()) <= MAX_BYTES, "Panel too large")
    overrides = panel.get("limits", {})
    fields(overrides, "", " ".join(DEFAULTS))
    limits = {**DEFAULTS, **overrides}
    for value in limits.values():
        number(value, 86400)
    attempts = panel.get("attempts", {})
    fields(attempts, "", " ".join(ATTEMPTS))
    for value in attempts.values():
        number(value, 10)
    hosts, sources = panel["hosts"], panel["sources"]
    for table in (hosts, sources):
        require(isinstance(table, dict) and 0 < len(table) <= 128, "Invalid directory")
    for host, config in hosts.items():
        require(isinstance(host, str) and _host(f"https://{host}/") == host, "Invalid host")
        fields(config, "concurrent per_minute")
        number(config["concurrent"])
        number(config["per_minute"])
    profiles, keys = {}, set()
    for alias, source in sources.items():
        code(alias)
        fields(source, "identity entry", "review")
        key = source_key(source["identity"])
        require(key not in keys, "Repeated source identity")
        keys.add(key)
        entry = source["entry"]
        require(isinstance(entry, str) and len(entry) <= 2048 and "%" not in entry
                and "//" not in entry[8:], "Use a static entry")
        host = _host(entry)
        require(host in hosts, "Missing host budget")
        if "review" in source:
            review = source["review"]
            fields(review, "reference actions operator valid_from renew_at withdrawal concurrent per_minute")
            for k in ("reference", "operator", "withdrawal"):
                code(review[k])
            for k in ("concurrent", "per_minute"):
                number(review[k])
            require(utc(review["valid_from"]) < utc(review["renew_at"]), "Invalid review interval")
            kinds = rows(review["actions"], "actions")
            require(kinds and all(code(k) in LANES for k in kinds)
                    and len(set(kinds)) == len(kinds), "Invalid reviewed actions")
        profiles[alias] = dict(source, host=host, source_key=key, withdrawn=False, cursor=0)
    return profiles, limits, {**ATTEMPTS, **attempts}


def check_job(item, profiles):
    fields(item, "id source kind ready before", "target revision page")
    code(item["id"])
    require(code(item["source"]) in profiles and code(item["kind"]) in LANES, "Unbound job")
    require(utc(item["ready"]) < utc(item["before"]), "Empty start window")
    if "target" in item or "revision" in item:
        code(item.get("target"))
        number(item.get("revision"), 2**31 - 1)
    if "page" in item:
        require(item["kind"] == "discovery", "Unexpected page number")
        number(item["page"], 2**31 - 1)


def permitted(profile, kind, now):
    review = profile.get("review")
    return bool(review and not profile["withdrawn"] and kind in review["actions"]
                and review["valid_from"] <= now < review["renew_at"])
