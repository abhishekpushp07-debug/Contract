"""Compare a local shadow job with reviewed notices and cited tenant routes."""

from copy import deepcopy
from pathlib import PurePosixPath
from urllib.parse import unquote, urlsplit

from policy.model import fields, instant, require, rows
from . import samples
from .graph import _evidence, _host, _ids, _label


_BINDING = "source_key adapter_version sample_set reviewer"
_FILE = "reference lot source_path"
_CHANGE = "reference amendment_reference"


def _index(records, keys):
    """Preserve the full key and the original row for both sides of the comparison."""
    indexed = {}
    for row in rows(records, keys):
        fields(row, keys)
        if "source_path" in row:
            _host(row["source_path"])
        key = tuple(row[k] if k == "source_path" else _label(row[k], k) for k in keys.split())
        require(key not in indexed, "Duplicate rehearsal observation")
        indexed[key] = row
    return indexed


def _compare(kind, expected, observed):
    return [dict(row, reason=f"{reason}_{kind}")
            for reason, left, right in (("missing", expected, observed),
                                        ("unexpected", observed, expected))
            for key, row in left.items() if key not in right]


def _ordered(sample, routes, job):
    reference = _label(job["new_reference"], "new_reference")
    listed = samples._request_time(job["listed_at"])
    end = instant(job["evidence"]["observed_at"])
    matching = [r for r in routes if r.get("reference") == reference]
    return (instant(sample["evidence"]["observed_at"]) < listed
            and any(r["role"] == "detail" and instant(r["evidence"]["observed_at"]) == listed
                    for r in matching)
            and any(r["role"] == "amendment" and listed < instant(r["evidence"]["observed_at"]) <= end
                    for r in matching))


def _review(profile, rehearsal):
    sample = profile["sample_review"]
    require(sample is not None, "Rehearsal needs a reviewed sample set for this tenant")
    job = rehearsal["job"]
    fields(job, _BINDING + " empty_page new_reference listed_at notices attachments amendments evidence")
    citation = _evidence(job["evidence"])
    require(citation["kind"] == "official", "Expected official job evidence")

    binding = {key: sample[key] for key in _BINDING.split()}
    issues = [dict(reason="identity_mismatch", field=k, expected=v, observed=job[k])
              for k, v in binding.items() if _label(job[k], k) != v]
    if not sample["ready"]:
        issues.append(dict(reason="sample_not_ready"))
    empty = _label(job["empty_page"], "empty_page")
    if not any(p["id"] == empty and p["outcome"] == "zero" for p in sample["pages"]):
        issues.append(dict(reason="unverified_empty_page", page=empty))
    routes = profile["navigation"]["routes"]
    if not _ordered(sample, routes, job):
        issues.append(dict(reason="unverified_sequence", reference=job["new_reference"]))

    notices = {n["reference"]: dict(reference=n["reference"]) for n in sample["notices"]}
    found = {ref: dict(reference=ref) for ref in _ids(job["notices"], "notices")}
    issues.extend(_compare("notice", notices, found))

    # The job cannot declare its own coverage. Every document link must be
    # accounted for in the lot manifest, and each amendment comes from a route.
    files = _index(rehearsal["required_files"], _FILE)
    links = {(r["reference"], r["url"]) for r in routes if r["role"] == "document"}
    require(links and links == {(ref, path) for ref, lot, path in files},
            "Expected a complete lot manifest for the cited documents")
    amendments = _index([{k: r[k] for k in _CHANGE.split()} for r in routes
                         if r["role"] == "amendment"], _CHANGE)
    require(amendments and all(key[0] in notices for group in (files, amendments) for key in group),
            "Expected document and amendment routes for the reviewed notices")
    restricted = {b["resource"].casefold() for b in sample["boundaries"]}
    for file in files.values():
        path = PurePosixPath(unquote(urlsplit(file["source_path"]).path))
        if restricted.intersection((path.stem.casefold(), path.name.casefold())):
            issues.append(dict(file, reason="login_required"))
    issues.extend(_compare("attachment", files, _index(job["attachments"], _FILE)))
    issues.extend(_compare("amendment", amendments, _index(job["amendments"], _CHANGE)))
    return deepcopy(dict(binding, job=job, required_files=rehearsal["required_files"],
                         notice_count=len(found), expected_notice_count=len(notices),
                         discrepancies=issues, disposition="shadow" if issues else "ready_for_review",
                         activation_allowed=False))


def evaluate(panel):
    """No rehearsal changes the tenant's shadow mode or grants permission."""
    fields(panel, "identity navigation samples rehearsals")
    base = {k: panel[k] for k in ("identity", "navigation", "samples")}
    result = samples.evaluate(base, extra=panel["rehearsals"])
    profiles = {p["source_key"]: p for p in result["profiles"]}
    for profile in profiles.values():
        profile["rehearsal"] = None
    for rehearsal in rows(panel["rehearsals"], "rehearsals"):
        fields(rehearsal, "source_key required_files job")
        profile = profiles.get(_label(rehearsal["source_key"], "source_key"))
        require(profile and profile["rehearsal"] is None, "Expected one job per verified tenant")
        profile["rehearsal"] = _review(profile, rehearsal)
    return result
