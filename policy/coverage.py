"""Project one immutable panel under each requested scope revision."""

from collections import defaultdict

from .model import (directory, fields, instant, labels, link, require, rows,
                    source_panel, text, unique)


def _decision(row, revision):
    visibility = text(row["visibility"], "visibility")
    if visibility != "public":
        return visibility if visibility in {"draft", "private"} else "unverified_visibility"
    if row.get("published_at") is None:
        return "publication_unknown"
    published = instant(row["published_at"])
    if not instant(revision["start"]) <= published < instant(revision["end"]):
        return "outside_window"
    if row["category"] in revision.get("exclude", []):
        return "category_excluded"
    return None


def _identity(row, sources):
    source = text(row["source"], "source")
    require(source in sources, f"Undeclared source {source}")
    text(row["category"], "category")
    return sources[source]["buyer"], text(row["procurement"], "procurement")


def _document(item):
    fields(item, "id official_url accessible", "reuse receipt grant")
    require(type(item["accessible"]) is bool, "accessible must be a boolean")
    reuse = item.get("reuse", "unknown")
    require(reuse in ("mirror", "link_only", "unknown"), "Invalid reuse policy")
    for name in ("receipt", "grant"):
        if item.get(name) is not None:
            text(item[name], name)
    available = bool(item["accessible"] and reuse == "mirror"
                     and item.get("receipt") and item.get("grant"))
    return dict(id=item["id"], official_url=link(item["official_url"]),
                accessible=item["accessible"], reuse=reuse, mirror_available=available,
                grant=item.get("grant"), receipt=item.get("receipt"))


def _opportunity(key, invitations, amendments):
    buyer, procurement = key
    category = invitations[0]["category"]
    require(all(r["category"] == category for r in invitations), "Conflicting categories")
    published = min(instant(r["published_at"]) for r in invitations)
    observed = min(instant(r["observed_at"]) for r in invitations)
    delay = (observed - published).total_seconds()
    result = dict(buyer=buyer, procurement=procurement, category=category,
                  observations=sorted(r["id"] for r in invitations),
                  sources=sorted({r["source"] for r in invitations}),
                  amendments=sorted({text(r.get("amendment"), "amendment") for r in amendments}),
                  amendment_observations=sorted(r["id"] for r in amendments),
                  published_at=published.isoformat(), first_seen=observed.isoformat(),
                  delay_minutes=delay / 60 if delay >= 0 else None,
                  clock_conflict=delay < 0)
    for name in ("lots", "languages", "schemes", "roles", "sectors"):
        result[name] = labels([item for r in invitations for item in rows(r.get(name, []), name)], name)
    files = unique([item for r in invitations for item in rows(r.get("files", []), "files")], "files")
    result["files"] = [_document(files[k]) for k in sorted(files)]
    return result


def _sample(sample, sources, revision, invitations):
    if sample is None:
        return dict(status="unknown", denominator=None, matched=None)
    fields(sample, "evidence members", "quiet")
    evidence = text(sample["evidence"], "sample.evidence")
    expected, sampled_sources = set(), set()
    for item in rows(sample["members"], "sample.members"):
        fields(item, "source procurement category visibility", "published_at")
        key = _identity(item, sources)
        if _decision(item, revision) is None:
            expected.add(key)
            sampled_sources.add(item["source"])
    quiet = {}
    for audit in rows(sample.get("quiet", []), "sample.quiet"):
        fields(audit, "source start end evidence")
        source = text(audit["source"], "quiet.source")
        require(source in sources, "Unknown quiet source")
        receipt = text(audit["evidence"], "quiet.evidence")
        start, end = instant(audit["start"]), instant(audit["end"])
        require(start < end, "Invalid quiet window")
        if start == instant(revision["start"]) and end == instant(revision["end"]):
            require(source not in sampled_sources, "Conflicting quiet-source evidence")
            require(quiet.setdefault(source, receipt) == receipt, "Conflicting quiet audit")
    found = invitations.keys()
    matched = len(expected & found)
    conflicts = {row["source"] for group in invitations.values() for row in group
                 if row["source"] in quiet}
    metric = dict(status="sampled" if expected else "empty", denominator=len(expected),
                  matched=matched, evidence=evidence, sources=sorted(sampled_sources | quiet.keys()),
                  quiet_sources=quiet,
                  missing=[list(key) for key in sorted(expected - found)])
    if conflicts:
        metric.update(status="conflict", quiet_conflict_sources=sorted(conflicts))
    elif expected:
        metric["recall"] = matched / len(expected)
    return metric


def _approval(revision, panel, metric):
    blockers = []
    for name in ("owner", "reviewer", "population_evidence", "review_evidence"):
        value = revision.get(name)
        if value is None or value == "":
            blockers.append("missing_" + name)
        else:
            text(value, name)
    owner, reviewer = revision.get("owner"), revision.get("reviewer")
    if owner and reviewer and owner.casefold().split() == reviewer.casefold().split():
        blockers.append("self_review")
    reviewed = labels(revision.get("reviewed_sources", []), "reviewed_sources")
    if reviewed != sorted(panel):
        blockers.append("source_scope_mismatch")
    if reviewed != metric.get("sources", []):
        blockers.append("sample_scope_mismatch")
    if not panel or any(item["status"] == "unverified" for item in panel.values()):
        blockers.append("unverified_sources")
    if metric["status"] == "conflict":
        blockers.append("quiet_source_conflict")
    elif metric["status"] != "sampled":
        blockers.append("no_measured_sample")
    return dict(status="blocked" if blockers else "approved", blockers=blockers,
                publishable=not blockers, scope="declared_sample_only",
                approved_source_ids=[] if blockers else reviewed)


def _project(revision, buyers, sources, records, sample):
    fields(revision, "id start end",
           "exclude owner reviewer reviewed_sources population_evidence review_evidence")
    require(instant(revision["start"]) < instant(revision["end"]), "Empty or reversed window")
    labels(revision.get("exclude", []), "exclude")
    invitations, amendments = defaultdict(list), defaultdict(list)
    out = {}
    for oid, row in records.items():
        fields(row, "id source procurement category visibility event",
               "published_at observed_at prepared_at processed_at amendment lots languages "
               "schemes roles sectors files")
        key = _identity(row, sources)
        reason = _decision(row, revision)
        if reason:
            out[oid] = reason
            continue
        instant(row.get("observed_at"))
        require(row["event"] in ("invitation", "amendment"), "Invalid notice event")
        if row["event"] == "invitation":
            invitations[key].append(row)
        else:
            text(row.get("amendment"), "amendment")
            amendments[key].append(row)
    for key in amendments.keys() - invitations.keys():
        for event in amendments[key]:
            out[event["id"]] = "no_eligible_invitation"
    opportunities = [_opportunity(k, invitations[k], amendments[k]) for k in sorted(invitations)]
    files = [f for opp in opportunities for f in opp["files"]]
    counts = dict(opportunities=len(opportunities),
                  observations=sum(len(o["observations"]) for o in opportunities),
                  amendments=sum(len(o["amendments"]) for o in opportunities),
                  lots=sum(len(o["lots"]) for o in opportunities),
                  references=len(files), accessible=sum(f["accessible"] for f in files),
                  mirrored=sum(f["mirror_available"] for f in files))
    by_buyer = dict.fromkeys(buyers, 0)
    for buyer, _ in invitations:
        by_buyer[buyer] += 1
    metric = _sample(sample, sources, revision, invitations)
    return dict(policy=revision, counts=counts, opportunities=opportunities, excluded=out,
                by_buyer=by_buyer, sample=metric, approval=_approval(revision, sources, metric))


def evaluate(request):
    """Compute coverage without I/O. Inputs are declared records, never network targets."""
    fields(request, "revisions authorities sources observations", "sample")
    revisions = unique(request["revisions"], "revisions")
    require(revisions, "At least one revision is required")
    buyers = directory(request["authorities"])
    sources = source_panel(request["sources"], buyers)
    records = unique(request["observations"], "observations")
    reports = {key: _project(rev.copy(), buyers, sources, records, request.get("sample"))
               for key, rev in revisions.items()}
    return dict(target="All publicly advertised Indian government opportunities across "
                       "central, state and union territory bodies, including local bodies and PSUs",
                national_coverage="unverified", authorities=buyers, sources=sources,
                reports=reports)
