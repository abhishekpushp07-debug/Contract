"""Compare adjudicated product results against a single frozen publisher corpus."""
from collections import Counter, defaultdict
from copy import deepcopy

from policy.model import fields, require
from registry.model import instant, items, key
from sampling.design import bounded, digest
from .evidence import (aliases, boundaries, check_blind, identity, registers, selection, tender,
                       _printed)
from .metrics import scores, summarize

EXPORT = "tenant corpus_sha256 version as_of reference complete rows"


def _classify(rows, selected, sources, records, linked, citations):
    groups, judgments, manual = defaultdict(list), {}, set()
    seen = {tender(k): k for k in records}
    for row in items(rows, 4096):
        fields(row, "identity via judgment citation", "reviewer candidates title closing_at")
        k = identity(row["identity"], selected, sources)
        require(seen.setdefault(tender(k), k) == k, "Inconsistent issue day")
        primary = linked.get(k, k)
        key(row["via"])
        require(key(row["citation"]) not in citations, "Reused reference proof")
        judgment = row["judgment"]
        require(judgment in ("notice", "news", "not_notice", "uncertain"), "Unknown judgment")
        if judgment != "notice":
            key(row.get("reviewer"))
        if "title" in row:
            _printed(row["title"])
        if row.get("closing_at") is not None:
            instant(row["closing_at"])
            if k in records and records[k].get("closing_at") is not None:
                require(row["closing_at"] == records[k]["closing_at"] or judgment == "uncertain",
                        "Closing conflict requires review")
        # Ineligibility removes a tender from recall. A displayed ineligible
        # item still counts against precision within the audited scope.
        record = records.get(k, {})
        status = record.get("status")
        if status == "excluded" and record["reason"] == "out_of_scope":
            outcome = "excluded"
        elif judgment in ("news", "not_notice"):
            require(status in (None, "excluded"), "Negative conflicts with register")
            outcome = "false"
        elif status == "excluded" and judgment == "notice":
            outcome = "false"
        elif status == "eligible" and judgment == "notice":
            outcome = "correct"
        else:
            outcome = "unresolved"
            if status == "eligible":
                manual.add(primary)
        if "candidates" in row:
            require(outcome == "unresolved", "Manual evidence on a settled result")
            for obj in items(row["candidates"], 32):
                alt = identity(obj, selected, sources)
                require(alt in records and alt[:4] == k[:4], "Invalid candidate scope")
                manual.add(linked.get(alt, alt))
        require(judgments.setdefault(primary, judgment) == judgment, "Conflicting result judgments")
        groups[primary].append(dict(row, outcome=outcome))
    return groups, manual


def _audit(export, corpus, tenant, selected, sources, records, linked, citations, cutoff):
    require(export["tenant"] == tenant and export["corpus_sha256"] == corpus
            and export["complete"] is True, "Incomplete or different corpus")
    require(instant(export["as_of"]) >= cutoff, "Export precedes the sample window")
    key(export["version"])
    require(key(export["reference"]) not in citations, "Product citation reused for reference")
    groups, manual = _classify(export["rows"], selected, sources, records, linked, citations)
    days = {uid: Counter() for uid in selected}
    missed, correct, pending = set(), set(), set()
    displays, false, unresolved, excluded = [], [], [], []
    for k, rows in sorted(groups.items()):
        outcome = rows[0]["outcome"]
        if outcome == "excluded":
            excluded.append(rows[0]["identity"])
        else:
            days[k[0]]["displayed"] += 1
            if outcome == "correct":
                correct.add(k)
            else:
                days[k[0]][outcome] += 1
                (false if outcome == "false" else unresolved).append(rows[0]["identity"])
        displays.append(dict(identity=records[k]["identity"] if k in records else rows[0]["identity"],
                             outcome=outcome, appearances=rows))
    for k, row in records.items():
        if k in linked:
            continue
        outcome = row["status"]
        if outcome == "eligible":
            if k in correct:
                outcome = "correct"
            elif k in manual:
                outcome = "pending"
                pending.add(k)
            else:
                outcome = "missed"
                missed.add(k)
        days[k[0]][outcome] += 1
    result = dict(displays=displays, false_positives=false, manual_review=unresolved,
                  excluded_displays=excluded, repeated_rows=len(export["rows"]) - len(groups),
                  correct=[records[k]["identity"] for k in sorted(correct)],
                  pending_truth=[records[k]["identity"] for k in sorted(pending)])
    return days, result, correct, missed


def _losses(traces, missed, records, selected, sources):
    stages = ["acquisition", "parsing", "classification", "indexing", "display"]
    diagnosed = {}
    for row in items(traces, 2048):
        fields(row, "identity completed failed reference", "reproduced")
        k = identity(row["identity"], selected, sources)
        require(k in missed and k not in diagnosed, "Unexpected loss trace")
        require(row["failed"] in stages and row["completed"] == stages[:stages.index(row["failed"])],
                "Incomplete pipeline trace")
        key(row["reference"])
        retry = None
        if "reproduced" in row:
            require(key(row["reproduced"]) != row["reference"], "Repeated trace reference")
            sid, day = k[0].split("@")
            retry = dict(action="reprocess", source=sid, day=day, timezone="IST", resolved=False,
                         requires_ingestion=True)
        diagnosed[k] = dict(identity=row["identity"], stage=row["failed"], trace=row, backfill=retry)
    return [diagnosed.get(k, dict(identity=records[k]["identity"], stage="unknown", trace=None, backfill=None))
            for k in sorted(missed)]


def score_matches(truth, observed):
    """Score a complete private export on one approved publisher-day partition."""
    bounded(dict(truth=truth, observed=observed))
    plan, sources, selected = selection(truth)
    boundaries(truth, selected, sources)
    records, proofs, citations = registers(truth, sources, selected)
    linked = aliases(truth, records, sources, selected)
    fields(observed, EXPORT, "traces previous blind")
    blind = check_blind(truth, observed, records, plan, sources)
    corpus = digest(truth)
    window = plan["frame"]["window"]
    inputs = (corpus, plan["tenant"], selected, sources, records, linked, citations, instant(window["end"]))
    days, results, correct, missed = _audit(observed, *inputs)
    results["false_negatives"] = _losses(observed.get("traces", []), missed, records, selected, sources)
    comparison = None
    if "previous" in observed:
        prior = observed["previous"]
        fields(prior, EXPORT)
        old, _, old_correct, _ = _audit(prior, *inputs)
        require(prior["version"] != observed["version"] and prior["reference"] != observed["reference"]
                and instant(prior["as_of"]) <= instant(observed["as_of"]), "Invalid version sequence")
        comparison = dict(corpus_sha256=corpus, previous=prior["version"], current=observed["version"],
                          prior_reference=prior["reference"], old=scores(sum(old.values(), Counter())),
                          new=scores(sum(days.values(), Counter())), change=len(correct) - len(old_correct),
                          gained=[records[k]["identity"] for k in sorted(correct - old_correct)],
                          lost=[records[k]["identity"] for k in sorted(old_correct - correct)])
    if blind is not None:
        blind["unseen_misses"] = [records[k]["identity"] for k in sorted(missed)]
    source_ids = sorted({uid.split("@")[0] for uid in selected})
    metrics = summarize(plan, days, sources, blind is not None, bool(linked))
    report = dict(
        scope=dict(kind=plan["frame"]["directory"]["kind"], tenant=plan["tenant"], unit="tender",
                   source_count=len(source_ids), sources=[sources[s] for s in source_ids],
                   start=window["start"], end_exclusive=window["end"], timezone=plan["timezone"],
                   partition="holdout" if blind else "development", source_days=sorted(selected),
                   as_of=observed["as_of"], version=observed["version"], export=observed["reference"]),
        origin=truth["origin"], frame_sha256=plan["frame_sha256"], corpus_sha256=corpus,
        observed_sha256=digest(observed), registers=proofs, reference_rows=len(records),
        reference=[records[k] for k in sorted(records)], canonical_units=len(records) - len(linked),
        links=truth.get("links", []), omissions=truth.get("omissions", []),
        document_exclusions=truth.get("exclusions", []), frame_exclusions=plan["exclusions"],
        confidence=dict(status="unavailable", cluster="publisher-day", clusters=len(days),
                        reason="Repeated publishers and clustered notices require design-based variance."),
        comparison=comparison, blind=blind, national_rate=None, live=False, publication_allowed=False,
        warnings=["Private sample only. Verify citations, completeness, permissions and independence externally.",
                  "Small denominators are unstable. No observed rate guarantees future capture.",
                  "Resolve uncertain matches manually. Ambiguous truth is outside the eligible count."],
        **results, **metrics)
    return deepcopy(report)


def replay(panel):
    fields(panel, "truth observed")
    return score_matches(panel["truth"], panel["observed"])
