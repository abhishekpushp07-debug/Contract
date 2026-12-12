"""Interpret one saved detail observation and an optional notice for the same tender."""
from adapter import replay
from policy.model import fields, require
from .readers import DetailReader, NoticeReader
from .values import interpret, role


def _evidence(source, **locator):
    return dict(source_key=source["source_key"], url=source["url"], sha256=source["sha256"],
                **locator)


def _shared_utc(left, right):
    """Compare complete UTC dates and clocks only as far as both sources specify."""
    width = 16 if "minute" in (left["precision"], right["precision"]) else 19
    return left["utc"][:width], right["utc"][:width]


def _earlier(left, right):
    if left["utc"] and right["utc"]:
        first, second = _shared_utc(left, right)
        return first < second
    if not left["date"] or not right["date"]:
        return False
    # Compare only the precision both sources state, in a common calendar.
    if left["timezone"] and right["timezone"] and left["timezone"] != right["timezone"]:
        return False
    if left["date"] != right["date"]:
        return left["date"] < right["date"]
    if left["reason"] == right["reason"] == "missing_timezone":
        width = min(len(left["time"]), len(right["time"]))
        return left["time"][:width] < right["time"][:width]
    return False


def _review(report):
    facts, warnings = report["fields"], report["warnings"]
    held = set()

    def hold(reason, *names):
        held.update(names)
        warnings.append(dict(code=reason, fields=list(names)))

    end = facts.get("submission_end")
    if end is None:
        warnings.append(dict(code="missing_field", field="submission_end"))
    notice = report["notice"]
    chosen = end
    if notice:
        printed = notice["time"]
        # A more precise notice may refine a stated day. Do not stitch together
        # a date from the web and an isolated time from the notice.
        if not end or not printed["utc"]:
            hold("unconfirmed_notice", "submission_end", "notice")
        else:
            web = end["time"]
            if web["utc"]:
                web_clock, notice_clock = _shared_utc(web, printed)
                if notice_clock != web_clock:
                    hold("notice_conflict", "submission_end", "notice")
                elif web["precision"] == "minute" and printed["precision"] == "second":
                    chosen = notice
            elif (web["reason"] == "missing_time" and web["date"] == printed["date"]
                  and web["timezone"] in (None, printed["timezone"])):
                chosen = notice
            else:
                hold("notice_conflict", "submission_end", "notice")
    start, opening = facts.get("submission_start"), facts.get("bid_opening")
    if chosen and start and _earlier(chosen["time"], start["time"]):
        hold("end_before_start", "submission_start", "submission_end")
    if chosen and opening and _earlier(opening["time"], chosen["time"]):
        hold("opening_before_end", "submission_end", "bid_opening")
    if "submission_end" in held and notice:
        held.add("notice")
    report["held_for_review"] = sorted(held)
    if chosen and chosen["time"]["utc"] and "submission_end" not in held:
        report["cutoff"] = dict(time=chosen["time"], evidence=chosen["evidence"])


def _notice(panel, source, official_id):
    parsed = replay(panel, reader=NoticeReader())
    require(parsed["status"] == "parsed", "No reliable notice evidence")
    notice = parsed["source"]
    require(all(source[k] == notice[k] for k in ("source_key", "selector", "tenant"))
            and source["url"] != notice["url"], "Notice outside review scope")
    row = parsed["observations"][0]
    require(row["raw_id"] == official_id, "Different notice tender")
    cell = row["fields"][2]
    data, reason = interpret("submission_end", cell["raw"])
    evidence = _evidence(notice, page=cell["cell"]["row"], line=3)
    return dict(label=cell["label"], raw=cell["raw"], source=notice,
                evidence=evidence, **data), reason


def inspect(panel):
    """Build a private report. A malformed scope raises, an unreadable page has no facts."""
    fields(panel, "identity request capture", "nit max_bytes budget_ms")
    web = {k: v for k, v in panel.items() if k != "nit"}
    parsed = replay(web, reader=DetailReader())
    source = parsed["source"]
    report = dict(status=parsed["status"], source=source, fields={}, unmapped=[],
                  notice=None, cutoff=None, held_for_review=[], warnings=[],
                  fetch_allowed=False, publication_allowed=False, mapping_version="detail-1")
    if parsed["status"] != "parsed":
        report["warnings"] = parsed["warnings"]
        return report
    row = parsed["observations"][0]
    facts = report["fields"]
    warnings = report["warnings"]
    for index, cell in enumerate(row["fields"], start=1):
        name = role(cell["label"])
        evidence = _evidence(source, cell=dict(table="detail", row=index, column=2))
        item = dict(label=cell["label"], raw=cell["raw"], evidence=evidence)
        if name is None:
            report["unmapped"].append(item)
            warnings.append(dict(code="unmapped_label", cell=evidence["cell"]))
            continue
        require(name not in facts, "More than one row for a detail role")
        values, reason = interpret(name, cell["raw"])
        facts[name] = dict(item, **values)
        if reason:
            warnings.append(dict(code=reason, field=name))
    require("issuer_chain" not in facts or not {"organization", "office"}.intersection(facts),
            "Ambiguous issuer rows")
    if "emd" not in facts:
        warnings.append(dict(code="missing_field", field="emd"))
    if "nit" in panel:
        report["notice"], reason = _notice(panel["nit"], source, row["raw_id"])
        if reason:
            warnings.append(dict(code=reason, field="notice"))
    _review(report)
    return report
