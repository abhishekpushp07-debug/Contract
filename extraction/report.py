"""Offline, scoped decisions for one frozen release candidate."""
from collections import Counter, defaultdict
from decimal import Context, Decimal, localcontext
import json
import re

from budget.model import code, digest, encode, fields, number
from policy.model import require
from validators.metadata import utc
from .evidence import reopen, reconcile, reviewed_route
from .grading import counts, grade, previous, text


MAX_INPUT = 8 * 1024 * 1024
GROUP = ("language", "file_type", "route", "quality")


def review_key(batch):
    """Bind an independent approval to the entire immutable sample and candidate."""
    return digest(dict(frozen=batch["frozen"], run=batch["run"]))


def _hash(value):
    require(type(value) is str and re.fullmatch("[0-9a-f]{64}", value), "Invalid SHA-256")
    return value


def _contract(batch):
    fields(batch, "frozen freeze_sha256 run", "approval")
    frozen, run = batch["frozen"], batch["run"]
    fields(frozen, "source guidelines blind frozen_at train_sha256 register documents gate")
    require(batch["freeze_sha256"] == digest(frozen), "Frozen sample changed")
    source = frozen["source"]
    fields(source, "family source_key tenant")
    for value in source.values():
        require(code(value).casefold() not in ("unknown", "na", "pending", "null"), "Missing source identity")
    guide = frozen["guidelines"]
    fields(guide, "version locked_at instructions")
    require(frozen["register"]["end"] <= frozen["frozen_at"][:10], "Sample window must precede the freeze")
    code(guide["version"])
    text(guide["instructions"])
    require(frozen["blind"] is True and utc(guide["locked_at"]) < utc(frozen["frozen_at"]) <
            utc(run["at"]), "Blind freeze must precede grading")
    gate = frozen["gate"]
    fields(gate, "min_documents accuracy_bp deadline_bp")
    number(gate["min_documents"], 128)
    number(gate["accuracy_bp"], 10000)
    number(gate["deadline_bp"], 10000)
    train = frozen["train_sha256"]
    require(type(train) is list and len(train) <= 4096 and
            len({_hash(v) for v in train}) == len(train), "Invalid training register")
    fields(run, "mode parser operator at citation predictions",
           "elapsed_ms cost_paise history links old_index public")
    code(run["parser"])
    require(run["mode"] in ("candidate", "shadow", "monitor"), "Unknown run mode")
    excluded = {code(run["operator"]).casefold()}
    approved = False
    if "approval" in batch:
        approval = batch["approval"]
        fields(approval, "reviewer at batch_sha256 citation approved")
        reviewer = code(approval["reviewer"]).casefold()
        code(approval["citation"])
        require(type(approval["approved"]) is bool and reviewer not in excluded and
                utc(run["at"]) < utc(approval["at"]) and approval["batch_sha256"] == review_key(batch),
                "Approval does not cover this run")
        approved = approval["approved"]
        excluded.add(reviewer)
    docs = frozen["documents"]
    require(type(docs) is list and 1 <= len(docs) <= 128, "Invalid sample size")
    ids, hashes, packets = set(), set(), {}
    for d in docs:
        fields(d, "id packet kind tender_id sha256 route quality language request labels")
        name, sha = code(d["id"]), _hash(d["sha256"])
        require(name not in ids and sha not in hashes, "Duplicate holdout document")
        ids.add(name)
        hashes.add(sha)
        code(d["kind"])
        require(packets.setdefault(code(d["packet"]), code(d["tender_id"])) == d["tender_id"],
                "Packet crosses tender boundary")
    require(type(run["predictions"]) is dict and run["predictions"].keys() == ids,
            "Predictions must cover each document once")
    require(sum(len(d["labels"]) for d in docs) <= 2048, "Too many labels")
    return approved, excluded, sorted(hashes.intersection(train))


def _packet_summary(docs):
    packets, facts = defaultdict(list), defaultdict(dict)
    for d in docs:
        packet = d["packet"]
        lot_id = reviewed_route(d["scope"])["lot_id"]
        packets[packet].append(dict(id=d["id"], kind=d["kind"], sha256=d["sha256"]))
        for row in d["labels"]:
            ident = packet, lot_id, row["key"], row["field"]
            facts[ident][d["id"]] = row
    conflicts = []
    for (packet, lot_id, key, field), observations in sorted(facts.items()):
        different = [which for which in ("expected_value", "observed_value")
                     if len({r[which] for r in observations.values()} - {None}) > 1]
        if different:
            conflicts.append(dict(packet=packet, lot_id=lot_id, key=key, field=field,
                                  files=sorted(observations), differing=different))
    return dict(packets), conflicts


def _summary(documents, gate, conflicts, approved, mode):
    labels = [r for d in documents for r in d["labels"]]
    scores = counts(labels)
    fields_seen = sorted({r["field"] for r in labels})
    metrics = {k: counts([r for r in labels if r["field"] == k]) for k in fields_seen}
    deadlines = metrics.get("deadline", counts([]))
    reasons = []
    if len(documents) < gate["min_documents"]:
        reasons.append("undersampled")
    if scores["exact"]*10000 < scores["n"]*gate["accuracy_bp"]:
        reasons.append("below_accuracy")
    if deadlines["exact"]*10000 < deadlines["n"]*gate["deadline_bp"]:
        reasons.append("below_deadline_threshold")
    # A single critical miss remains a veto even when a rounded or pooled rate looks good.
    critical = [r for r in labels if not r["exact"] and r["field"] in ("deadline", "emd", "fee")]
    if critical:
        reasons.append("critical_error")
    if scores["bad_locators"] or scores["false_certainty"] or scores["unresolved"]:
        reasons.append("unverified_fields")
    if any(d["id"] in conflict["files"] for d in documents for conflict in conflicts):
        reasons.append("conflicting_evidence")
    if any(set(d["warnings"]) - {"deadline_review"} for d in documents):
        reasons.append("reader_warning")
    if mode != "candidate":
        reasons.append(mode+"_only")
    status = "held" if reasons else "approved" if approved else "pending"
    if not approved:
        reasons.append("approval_required")
    group = {k: documents[0][k] for k in GROUP}
    return dict(group, **documents[0]["source"], documents=len(documents),
                by_class=dict(Counter(d["kind"] for d in documents)), scores=scores, fields=metrics,
                critical_errors=len(critical), release=status, reasons=reasons)


def _links(links, old_index, docs):
    index = {d["sha256"]: (n, d) for n, d in enumerate(docs, 1)}
    require(type(old_index) is list and len(old_index) == len(index) and set(old_index) == index.keys(),
            "Reindex must retain the source hashes")
    require(type(links) is list and 1 <= len(links) <= 128, "Invalid pointer count")
    resolved = []
    for link in links:
        fields(link, "sha256 locator text")
        position, doc = index[_hash(link["sha256"])]
        matches = [r for r in doc["labels"] if r["locator"] == link["locator"]
                   and r["evidence"]["raw"] == link["text"]]
        require(len(matches) == 1, "Evidence pointer no longer resolves")
        resolved.append(dict(link, id=doc["id"], resolved=True, previous_position=old_index.index(doc["sha256"])+1,
                             position=position, evidence=matches[0]["evidence"]))
    return resolved


def _operations(report, docs, run):
    pages = sum(d["pages"] or 0 for d in docs)
    if "elapsed_ms" in run or "cost_paise" in run:
        require(all(d["pages"] for d in docs), "Page counts unavailable for part of batch")
        performance = report["measurements"] = dict(pages=pages, basis="caller_observed_totals")
        if "elapsed_ms" in run:
            elapsed = number(run["elapsed_ms"], 10**12)
            performance.update(elapsed_ms=elapsed, seconds_per_page=round(elapsed/(pages*1000), 6))
        if "cost_paise" in run:
            cost = number(run["cost_paise"], 10**12, minimum=0)
            performance.update(cost_paise=cost, inr_per_page=format(Decimal(cost)/(pages*100), ".2f"))
    if "links" in run or "old_index" in run:
        report["links"] = _links(run["links"], run["old_index"], docs)
    if "history" in run:
        report["history"] = previous(run, docs)
        regressed = {r["id"] for r in report["history"]["regressions"]}
        for group in report["groups"]:
            if any(d["id"] in regressed and all(d[k] == group[k] for k in GROUP) for d in docs):
                group["release"] = "held"
                group["reasons"].append("regression")
    if run["mode"] == "monitor":
        first = docs[:50]
        failures = [d["id"] for d in first if any(not r["exact"] and
                    r["field"] in ("deadline", "emd", "fee") for r in d["labels"])]
        report["monitor"] = dict(sample_n=len(first), affected=failures, threshold=1,
                                 response="pause_and_review" if failures else
                                 "incomplete_sample" if len(first) < 50 else "continue_observation")
    if run["mode"] == "shadow":
        public = run["public"]
        require(type(public) is dict and public and public.keys() <= run["predictions"].keys(),
                "Missing public snapshot")
        for name, existing in public.items():
            require(type(existing) is dict and existing and existing.keys() <= run["predictions"][name].keys(),
                    "Invalid snapshot")
            for value in existing.values():
                text(value)
        report["shadow"] = dict(before=public, after=public, writes=[])
    else:
        require("public" not in run, "Public snapshots belong to shadow comparisons")


def _evaluate(batch):
    approved, excluded, overlap = _contract(batch)
    frozen, run = batch["frozen"], batch["run"]
    source, gate = frozen["source"], frozen["gate"]
    guide = frozen["guidelines"]
    register = reconcile(frozen, frozen["documents"], run["citation"])
    report = dict(source=source, parser=run["parser"], mode=run["mode"], register=register,
                  guidelines=guide, freeze_sha256=batch["freeze_sha256"], batch_sha256=review_key(batch),
                  approval=batch.get("approval"), gate=gate, status="evaluated", sample_n=0,
                  coverage="unknown", scope="blind_sample_only", access="private",
                  publisher_authenticated=False, publication_allowed=False, network_started=False,
                  download_allowed=False, production_changed=False, alerts=[], groups=[], warnings=[])
    if overlap:
        report.update(status="rejected", overlap=overlap, warnings=["holdout_overlap"])
        return report
    docs = []
    by_group, by_language = defaultdict(list), defaultdict(list)
    for spec in frozen["documents"]:
        reading = reopen(spec, source)
        labels = grade(spec, reading, run["predictions"][spec["id"]], guide["version"], excluded)
        doc = {k: v for k, v in spec.items() if k not in ("request", "labels")}
        doc.update(source=source, scope=reading.scope, file_type=reading.file_type, labels=labels,
                   pages=reading.pages, warnings=sorted(reading.warnings), reader_sha256=reading.reader_sha256)
        docs.append(doc)
        by_group[tuple(doc[k] for k in GROUP)].append(doc)
        by_language[doc["language"]].extend(labels)
    packets, conflicts = _packet_summary(docs)
    groups = [_summary(group, gate, conflicts, approved, run["mode"]) for _, group in sorted(by_group.items())]
    languages = {k: counts(v) for k, v in sorted(by_language.items())}
    percentages = [v["accuracy_pct"] for v in languages.values()]
    gap = round(max(percentages)-min(percentages), 6) if len(percentages) > 1 else None
    report.update(sample_n=len(docs), documents=docs, packets=packets, conflicts=conflicts,
                  by_class=dict(Counter(d["kind"] for d in docs)), languages=languages,
                  language_gap_points=gap, groups=groups, scores=counts([r for d in docs for r in d["labels"]]),
                  warnings=sorted({w for d in docs for w in d["warnings"]}))
    _operations(report, docs, run)
    return report


def evaluate(frozen_batch):
    """Grade a bounded, privately captured batch. Never change a production release."""
    try:
        encoded = encode(frozen_batch).encode()
        require(len(encoded) <= MAX_INPUT, "Batch exceeds byte limit")
        with localcontext(Context(prec=80)):
            return _evaluate(json.loads(encoded))
    except (KeyError, TypeError, IndexError, AttributeError, RecursionError, ArithmeticError, UnicodeError):
        raise ValueError("Malformed batch evidence") from None


def compare(expected, actual, path="report"):
    require(type(expected) is type(actual), "Mismatch at "+path)
    if type(expected) is dict:
        require(expected.keys() == actual.keys(), "Mismatch at "+path)
        for key, value in expected.items():
            compare(value, actual[key], path+"."+key)
    elif type(expected) is list:
        require(len(expected) == len(actual), "Mismatch at "+path)
        for i, item in enumerate(expected):
            compare(item, actual[i], path+"."+str(i))
    else:
        require(expected == actual, "Mismatch at "+path)


def validate(frozen_batch, decision):
    """Replay against the source evidence and reject changes at a named report path."""
    compare(evaluate(frozen_batch), decision)
    return True
