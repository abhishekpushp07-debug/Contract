"""Compare tenant-bound observations without editing a last-known-good revision."""
from collections import Counter
from itertools import zip_longest
import json
import re

from adapter import replay
from detail.values import interpret
from policy.model import fields, require, rows, text
from .reader import HTML, PDF, MONEY, REQUIRED, Register, digest

MAX_INPUT = 4 * 1024 * 1024


def _ratio(count, size):
    return dict(count=count, total=size, percent=round(count * 100 / size, 2) if size else None)


def _statistics(records):
    size = len(records)
    result = {"rows": size}
    for name in ("reference", "deadline", "documents"):
        if size and name in records[0]:
            present = sum(bool(row[name]) for row in records)
            if name == "documents":
                result["file_links"] = _ratio(present, size)
            else:
                result["missing_" + name] = _ratio(size - present, size)
    for name in ("language", "status"):
        if size and name in records[0]:
            result[name] = dict(Counter(row[name] for row in records if row[name]))
    return result


def _row_issues(reader):
    seen, issues, amounts = set(), [], []
    required = [name for name in REQUIRED if name in reader.columns]
    for number, record in enumerate(reader.records, 2):
        for name in required:
            if record[name] is None:
                issues.append(dict(code="missing_value", field=name, row=number))
        ref = record.get("reference")
        if ref:
            count = len(re.split(r"[;|,\n]", ref))
            if count != 1:
                issues.append(dict(code="cardinality", field="reference", row=number, count=count))
            if ref in seen:
                issues.append(dict(code="duplicate_reference", field="reference", row=number))
            seen.add(ref)
        for name in ("deadline", "status", *MONEY):
            if name not in record or (name == "deadline" and record[name] is None):
                continue
            role = "submission_end" if name == "deadline" else name
            detail, warning = interpret(role, record[name] or "")
            if warning:
                issues.append(dict(code=warning, field=name, row=number))
            if name in MONEY:
                amounts.append(detail["amount"])
        if "language" in record and not record["language"]:
            issues.append(dict(code="missing_value", field="language", row=number))
    if amounts and all(value == 0 for value in amounts):
        issues.append(dict(code="all_money_zero", fields=[k for k in MONEY if k in reader.columns]))
    return issues


def _distribution_changed(old, new):
    # Total variation of at least one half, without rounding.
    a, b = sum(old.values()), sum(new.values())
    return bool(a and b and sum(abs(old.get(k, 0)*b - new.get(k, 0)*a)
                                for k in old.keys() | new.keys()) >= a*b)


def _compare(base, reader, stats, tenant):
    issues = []
    old = base["statistics"]
    if reader.layout != base["layout"]:
        issues.append(dict(code="layout_changed"))
    elif reader.structure != base["structure"]:
        # Only the reviewed second release permits this exact header migration.
        for old_label, label in zip(base["headers"], reader.headers):
            if old_label != label and not (reader.release == 2 and old_label == "Reference"
                                           and label == "Bid Reference"):
                issues.append(dict(code="header_changed"))
                break
    if stats.get("missing_deadline", {}).get("count") and stats["missing_deadline"]["count"] == stats["rows"]:
        issues.append(dict(code="deadline_null", tenant=tenant, field="deadline"))
    for name in ("status", "language"):
        if name not in old or name not in stats:
            continue
        added = sorted(stats[name].keys() - old[name].keys())
        if added or _distribution_changed(old[name], stats[name]):
            issues.append(dict(code=name + "_shift", new_labels=added))
    if "file_links" in old and "file_links" in stats:
        a, b = old["file_links"], stats["file_links"]
        if 2 * b["count"] * a["total"] < a["count"] * b["total"]:
            issues.append(dict(code="link_drop"))
    return issues


def observe(check, capture, *, baseline=None, release=1):
    fields(capture, "http_status body_b64 mime url source_key observed_at fetched_at processed_at", "sha256")
    status = capture["http_status"]
    require(type(status) is int and 100 <= status <= 599, "Invalid HTTP status")
    mime = text(capture["mime"], "mime")
    require(re.fullmatch(r"[a-z0-9+.-]{1,48}/[a-z0-9+.-]{1,64}", mime), "Unsupported MIME")
    expected = baseline["declared"] if baseline else mime
    require(expected in (HTML, PDF), "Unsupported baseline")
    reader = Register(status, mime, expected, release)
    panel = dict(identity=check["identity"], request=check["request"],
                 capture={k: v for k, v in capture.items() if k != "http_status"})
    report = replay(panel, reader=reader)
    source = report["source"]
    require(source and "sha256" in source and report["status"] != "timeout",
            "Unbound, oversized or timed out capture")
    if baseline:
        before = baseline["source"]
        require(source["source_key"] == before["source_key"]
                and source["observed_at"] > before["observed_at"], "Stale or unrelated capture")
    stats = _statistics(reader.records)
    issues, diff = [], []
    if reader.state in ("listing", "unconfirmed_empty"):
        for name in REQUIRED:
            if name not in reader.columns:
                issues.append(dict(code="missing_column", field=name))
        issues.extend(_row_issues(reader))
        if baseline:
            issues.extend(_compare(baseline, reader, stats, source["tenant"]))
            for i, (old, new) in enumerate(zip_longest(baseline["headers"], reader.headers), 1):
                if old != new:
                    diff.append(dict(column=i, before=old, after=new))
        if reader.state == "unconfirmed_empty":
            issues.append(dict(code=reader.state))
        elif report["status"] != "parsed":
            issues.append(dict(code="projection_failed"))
    elif reader.state not in ("confirmed_empty", "file_class_match"):
        issues.append(dict(code=reader.state))
        stats["rows"] = None
    if reader.state == "confirmed_empty" and report["status"] != "empty":
        issues.append(dict(code="projection_failed"))
    warnings = sorted({item["code"] for item in report["warnings"]
                       if item["code"] != "unknown_column" and reader.state == "listing"})
    issues.extend(dict(code=warning) for warning in warnings)
    unmapped = [i for i, name in enumerate(reader.columns, 1) if name.startswith("extra:")]
    return dict(source=source, http_status=status, declared=mime, observed=reader.observed,
                state=reader.state, structure=reader.structure, layout=reader.layout,
                headers=reader.headers, columns=reader.columns, records=reader.records,
                unmapped_columns=unmapped, header_diff=diff, statistics=stats,
                issues=issues, accepted=not issues)


def _redact(sample):
    """Under summary policy omit source cells, label text and row-level observations."""
    result = {k: v for k, v in sample.items()
              if k not in ("headers", "columns", "records", "header_diff", "issues", "statistics")}
    result["statistics"] = {k: v for k, v in sample["statistics"].items()
                            if k not in ("language", "status")}
    result["issues"] = [{k: v for k, v in issue.items() if k != "new_labels"}
                        for issue in sample["issues"]]
    return result


def _inspect(check):
    fields(check, "identity request baseline current revision retention", "repair proposed_withdrawals")
    fields(check["request"], "operation buyer source_id tenant selector")
    require(check["request"]["operation"] == "listing", "Expected listing scope")
    require(check["retention"] in ("fields", "summary"), "Explicit retention choice required")
    revision = text(check["revision"], "revision")
    base = observe(check, check["baseline"])
    require(base["accepted"] and base["state"] != "confirmed_empty", "Unusable baseline")
    current = observe(check, check["current"], baseline=base)
    proposals = rows(check.get("proposed_withdrawals", []), "proposed_withdrawals")
    ids = {item["reference"] for item in base["records"]}
    require(all(text(ref, "reference") in ids for ref in proposals) and len(set(proposals)) == len(proposals),
            "Invalid withdrawal proposal")
    subject = current["source"]
    result = dict(retention=check["retention"], baseline=base, current=current,
                  disposition="accept" if current["accepted"] else "quarantine",
                  public=dict(before=revision, after=revision, withdrawals=[], suppressed=len(proposals),
                              last_good_sha256=base["source"]["sha256"]),
                  ticket=None)
    if not current["accepted"]:
        scope = {name: subject[name] for name in ("source_key", "tenant", "selector", "parser_version",
                                                  "sha256", "observed_at")}
        result["ticket"] = dict(scope, id=digest(scope), reasons=sorted({x["code"] for x in current["issues"]}))
    if "repair" in check:
        require(check["retention"] == "fields" and result["ticket"] and base["declared"] == HTML,
                "Repair requires retained fields and a quarantined listing")
        from .repair import assess
        result["repair"] = assess(check, base, current)
    if check["retention"] == "summary":
        result.update(baseline=_redact(base), current=_redact(current))
    return result


def diagnose(panel):
    """Read bounded offline evidence. An accepted sample still grants no public update."""
    fields(panel, "checks")
    checks = rows(panel["checks"], "checks")
    require(1 <= len(checks) <= 32 and
            len(json.dumps(panel, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()) <= MAX_INPUT,
            "Invalid panel size")
    return dict(checks=[_inspect(check) for check in checks], fetch_allowed=False, publish_allowed=False)
