"""Blind assignment and optional, post-selection reconciliation of local observations."""
from copy import deepcopy
from datetime import datetime, timedelta

from audit import baseline
from policy.model import fields, require
from registry.model import instant, items, key, label
from .design import IST, bounded, digest, draw, number


def _assign(manifest, reviewer):
    sources = {s["id"]: s for s in manifest["frame"]["directory"]["sources"]}
    tasks = []
    for unit in manifest["units"]:
        source = sources[unit["source"]]
        tasks.append(dict(id=unit["id"], source=unit["source"], day=unit["day"],
                          route=source["route"], buyers=source["buyers"], archive=unit["archive"],
                          scope_reference=source["reference"]))
    return dict(reviewer=key(reviewer), tenant=manifest["tenant"], frame_sha256=manifest["frame_sha256"],
                timezone=manifest["timezone"], tasks=tasks)


def assign(frame, seed, reviewer):
    """Export only named development tasks to an independent enumerator."""
    return _assign(draw(frame, seed), reviewer)


def _snapshot(record, source, unit, start):
    proof = record["snapshot"]
    fields(proof, "route captured_at reference page_count pages zero_confirmed")
    require(proof["route"] == source["route"], "Wrong source route")
    captured = instant(proof["captured_at"])
    require(captured >= start + timedelta(days=1), "Capture before end of local day")
    if source["until"] is not None:
        require(captured.astimezone(IST).date().isoformat() <= source["until"], "Capture outside scope")
    total = number(proof["page_count"], 1, 512)
    pages, invitations, closed = set(), [], set()
    for page in items(proof["pages"], total):
        fields(page, "number entries")
        index = number(page["number"], 1, total)
        require(index not in pages, "Repeated page")
        pages.add(index)
        for row in items(page["entries"], 2048):
            fields(row, "id published_at closed_at")
            invitations.append(dict(id=key(row["id"]), published_at=row["published_at"]))
            if row["closed_at"] is not None:
                require(source["archive"] and instant(row["published_at"]) < instant(row["closed_at"]) <= captured,
                        "Invalid archive candidate")
                closed.add(row["id"])
            else:
                instant(row["published_at"])
    require(pages, "No captured page")
    missing = sorted(set(range(1, total + 1)) - pages)
    require(type(proof["zero_confirmed"]) is bool and
            (not proof["zero_confirmed"] or (not missing and not invitations)), "Unsupported zero")
    # Reuse the independent register's exact invitation identity and local-date rules.
    reference = dict(origin="manual", citation=key(proof["reference"]),
                     invitations=invitations, zero_confirmed=proof["zero_confirmed"])
    batch = dict(source=source["id"], stratum=unit["category"], reference=reference, collector=None,
                 windows=[dict(label=unit["id"], start=unit["day"], end=unit["day"])])
    counted = baseline(dict(batches=[batch]))["windows"][0]["reference_count"]
    return dict(pages=sorted(pages), missing_pages=missing, closed_candidates=sorted(closed),
                rows=len(invitations), distinct_observed=counted)


def _review(record, unit, source):
    start = datetime.fromisoformat(unit["day"]).replace(tzinfo=IST)
    if "outage" in record:
        fields(record, "unit frame_sha256 outage")
        outage = record["outage"]
        fields(outage, "reference start end")
        key(outage["reference"])
        require(instant(outage["start"]) <= start and instant(outage["end"]) >= start + timedelta(days=1),
                "Outage does not cover day")
        return dict(status="unavailable", count=None)
    fields(record, "unit frame_sha256 snapshot snapshot_sha256 reviews resolution")
    require(record["snapshot_sha256"] == digest({k: record[k] for k in ("frame_sha256", "unit", "snapshot")}),
            "Snapshot changed")
    facts = _snapshot(record, source, unit, start)
    reviewers, counts = set(), set()
    for check in items(record["reviews"], 8):
        fields(check, "reviewer count")
        alias = key(check["reviewer"]).casefold()
        require(alias not in reviewers, "Repeated reviewer")
        reviewers.add(alias)
        counts.add(number(check["count"], 0, 10**7))
    require(reviewers, "Missing review")
    observed = facts["distinct_observed"]
    resolution = record["resolution"]
    disputed = len(counts) > 1
    count = None
    if resolution is not None:
        fields(resolution, "by count rationale")
        require(disputed and not facts["missing_pages"] and observed is not None
                and key(resolution["by"]).casefold() not in reviewers
                and number(resolution["count"], 0, 10**7) == observed
                and label(resolution["rationale"]), "Unsupported adjudication")
        status, count = "adjudicated", observed
    elif facts["missing_pages"]:
        status = "partial"
    elif disputed:
        status = "disputed"
    elif observed is None or counts != {observed}:
        status = "unconfirmed"
    else:
        status, count = "enumerated", observed
    return dict(status=status, count=count, disputed=disputed, **facts)


def _check_selection(expected, proposed):
    ids = items(proposed, 8192)
    require(all(type(uid) is str for uid in ids), "Invalid source-day")
    require(len(ids) == len(set(ids)), "Duplicate source-day")
    require(ids == expected, "Different source-days")
    return "accepted"


def replay(request):
    """Draw first. No observation, assignment or cross-check can influence the draw."""
    bounded(request)
    fields(request, "frame seed", "reviewer observations proposed_ids")
    result = draw(request["frame"], request["seed"])
    if "reviewer" in request:
        result["assignment"] = _assign(result, request["reviewer"])
    if "proposed_ids" in request:
        try:
            status = _check_selection(result["selected_ids"], request["proposed_ids"])
        except ValueError as error:
            status = "rejected"
            result["rejection"] = str(error)
        result["proposal_status"] = status
    if "observations" in request:
        remaining = {u["id"]: u for u in result["units"]}
        sources = {s["id"]: s for s in result["frame"]["directory"]["sources"]}
        reviews = []
        for record in items(request["observations"], len(remaining)):
            fields(record, "unit frame_sha256", "outage snapshot snapshot_sha256 reviews resolution")
            uid = record["unit"]
            require(type(uid) is str and uid in remaining and record["frame_sha256"] == result["frame_sha256"],
                    "Observation outside draw or repeated")
            unit = remaining.pop(uid)
            facts = _review(record, unit, sources[unit["source"]])
            reviews.append(dict(evidence=deepcopy(record), **facts))
        result.update(observations=reviews, unobserved_ids=sorted(remaining))
    return result
