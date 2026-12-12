"""Review supplied, independently checked source samples. No fetches or activation."""

from copy import deepcopy
from datetime import date, datetime, timedelta
import re
from unicodedata import normalize
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from policy.model import fields, instant, require, rows
from . import navigation
from .graph import _evidence, _host, _ids, _label


_ATTESTATION = "source_key sample_set adapter_version operator reviewer approved evidence"
_OBSERVATIONS = ("selector listing_url notices closing display_total default_status "
                 "separate_statuses login_required cadence budget pages contact capture")


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def sanitize(panel, *, extra=None):
    """Discard the designated synthetic capture slot before replay or serialization."""
    require(isinstance(panel, dict), "Expected a sample panel")
    clean = deepcopy(panel)
    secrets = set()
    for sample in rows(clean.get("samples"), "samples"):
        require(isinstance(sample, dict), "Expected a sample set")
        capture = sample.get("capture")
        require(isinstance(capture, dict), "Expected a structured capture")
        if capture.keys() == {"session_token"}:
            token = capture["session_token"]
            require(isinstance(token, str) and token.strip(), "Malformed capture")
            secrets.add(token)
            sample["capture"] = dict(session_token_removed=True)
        elif not capture:
            sample["capture"] = dict(session_token_removed=False)
        else:
            require(capture.keys() == {"session_token_removed"}
                    and type(capture["session_token_removed"]) is bool, "Unsupported capture")
    if secrets:
        # A later rehearsal can supply its remaining inputs for the same leak check.
        require(not any(token in value for value in _strings([clean, extra]) for token in secrets),
                "Capture value repeated outside its designated field")
    fields(clean, "identity navigation samples")
    return clean


def _official(evidence):
    citation = _evidence(evidence)
    require(citation["kind"] == "official", "Expected official publisher evidence")
    return citation


def _closing(value):
    _label(value, "closing")
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        date.fromisoformat(value)
        return dict(value=value, precision="day")
    match = re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(:[0-9]{2})?", value)
    require(match, "Expected a calendar date or local closing time")
    datetime.fromisoformat(value)
    return dict(value=value, precision="second" if match[1] else "minute")


def _timezone(zone):
    if zone is None:
        return None
    fields(zone, "name evidence")
    name = _label(zone["name"], "timezone")
    require("/" in name or name == "UTC", "Expected an IANA time zone")
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError("Unknown display time zone") from None
    return dict(name=name, evidence=_official(zone["evidence"]))


def _total(value):
    match = re.fullmatch(r"(about )?([0-9]+)", _label(value, "display_total"), re.I)
    require(match, "Expected a count or 'about' followed by a count")
    # Even an exact display count cannot prove that a crawl visited every record.
    return dict(value=int(match[2]), precision="approximate" if match[1] else "exact",
                exact_coverage=False)


def _request_time(value):
    # fromisoformat alone normalizes invalid offsets and truncates sub-microsecond data.
    require(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
                         r"(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-5][0-9])",
                         _label(value, "request time")), "Expected request time with seconds and offset")
    return instant(value)


def _budget(plan):
    fields(plan, "per_minute evidence requests")
    limit = plan["per_minute"]
    require(type(limit) is int and limit > 0, "Expected a positive requests-per-minute limit")
    times = []
    for request in rows(plan["requests"], "requests"):
        fields(request, "publisher_at processed_at")
        times.append(_request_time(request["publisher_at"]))
        _request_time(request["processed_at"])  # Audit only. Never used to schedule.
    require(times, "Expected proposed request times")
    times.sort()
    left = peak = 0
    for right, current in enumerate(times):
        while current - times[left] >= timedelta(minutes=1):
            left += 1
        peak = max(peak, right - left + 1)
    return dict(per_minute=limit, evidence=_official(plan["evidence"]), clock="publisher_at",
                peak_per_minute=peak, accepted=peak <= limit)


def _pages(pages):
    seen, observations = set(), []
    for page in rows(pages, "pages"):
        fields(page, "id success count")
        key = _label(page["id"], "page id")
        require(key not in seen, "Repeated reference page")
        seen.add(key)
        count = page["count"]
        if page["success"] is True:
            require(type(count) is int and count >= 0, "Successful pages need an observed count")
            outcome = "zero" if count == 0 else "results"
        else:
            require(page["success"] is False and count is None, "Failed pages have no count")
            outcome = "failure"
        observations.append(dict(id=key, count=count, outcome=outcome))
    require(observations, "Expected reference pages")
    return observations


def _review(sample, profile):
    nav = profile["navigation"]
    require(sample["selector"] == profile["selector"] and sample["listing_url"] == nav["public_path"][1],
            "Samples must match the verified tenant selector and listing")
    for key in ("adapter_version", "operator", "reviewer"):
        _label(sample[key], key)
    require(normalize("NFKC", sample["operator"]).casefold() !=
            normalize("NFKC", sample["reviewer"]).casefold(), "Independent sample reviewer required")
    require(type(sample["approved"]) is bool, "Expected an explicit review decision")
    review = {key: sample[key] for key in _ATTESTATION.split()}
    review["evidence"] = _official(sample["evidence"])

    notices = rows(sample["notices"], "notices")
    references, languages = set(), set()
    for notice in notices:
        fields(notice, "reference language")
        ref = _label(notice["reference"], "reference")
        require(ref not in references, "Duplicate sample notice reference")
        references.add(ref)
        languages.add(_label(notice["language"], "language"))
    require(notices, "Expected representative notices")
    default = _label(sample["default_status"], "default_status")
    separate = _ids(sample["separate_statuses"], "separate_statuses")
    require(default not in separate, "Default status listed as a separate partition")
    for route in nav["routes"]:
        if route["role"] == "filter" and route["parameter"] == "status":
            require(route["default"] == default, "Conflicting default status")
    emd = sample.get("emd")
    require(emd is None or (type(emd) is int and emd >= 0), "Expected a nonnegative EMD or null")
    boundaries = [dict(resource=name, reason="login_required", public_flow="stop")
                  for name in _ids(sample["login_required"], "login_required")]

    cadence, contact = sample["cadence"], sample["contact"]
    fields(cadence, "minutes evidence")
    minutes = cadence["minutes"]
    require(type(minutes) is int and minutes > 0, "Expected a positive update interval")
    fields(contact, "url evidence")
    _host(contact["url"])
    budget = _budget(sample["budget"])
    review.update(
        ready=sample["approved"] and budget["accepted"],
        notices=notices, languages=sorted(languages), closing=_closing(sample["closing"]),
        timezone=_timezone(sample.get("timezone")), total=_total(sample["display_total"]),
        default_status=default, status_partitions=[default, *separate],
        emd=dict(value=emd, reason="unavailable" if emd is None else None), boundaries=boundaries,
        cadence=dict(minutes=minutes, evidence=_official(cadence["evidence"])),
        budget=budget, pages=_pages(sample["pages"]),
        contact=dict(url=contact["url"], evidence=_official(contact["evidence"]), verified=True),
        capture=sample["capture"])
    return review


def evaluate(panel, *, extra=None):
    """Attach at most one attested sample set per verified profile, always in shadow."""
    clean = sanitize(panel, extra=extra)
    result = navigation.evaluate(dict(identity=clean["identity"], navigation=clean["navigation"]))
    profiles = {profile["source_key"]: profile for profile in result["profiles"]}
    for profile in profiles.values():
        profile["sample_review"] = None
    used = set()
    for sample in clean["samples"]:
        fields(sample, f"{_ATTESTATION} {_OBSERVATIONS}", "timezone emd")
        profile = profiles.get(_label(sample["source_key"], "source_key"))
        require(profile is not None, "Sample source key must identify a verified tenant")
        sample_set = _label(sample["sample_set"], "sample_set")
        require(profile["sample_review"] is None and sample_set not in used,
                "Duplicate tenant review or reused sample set")
        used.add(sample_set)
        profile["sample_review"] = _review(sample, profile)
    return result
