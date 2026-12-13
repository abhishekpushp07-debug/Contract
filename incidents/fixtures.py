"""Synthetic, editable incident evidence from a fictional works board."""
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256

from sources.onboarding import evaluate


def at(clock, day=12):
    return f"2026-05-{day:02}T{clock}:00Z"


def binding(panel):
    return {k: panel["review"][k] for k in ("source_key", "selector", "url")}


def example():
    route = dict(buyer="ports", source_id="board", tenant="coastal", selector="works",
                 url="https://port.example/register")
    citation = dict(kind="official", source="Synthetic port directory", observed_at=at("00:00", 1))
    identity = dict(candidates=[dict(route, display_name="Coastal works")],
                    links=[dict(route, evidence=citation)])
    scope = dict(source_key=evaluate(identity)["profiles"][0]["source_key"],
                 selector=route["selector"], url=route["url"])
    monitor = dict(identity=identity, access=dict(scope, reference="summary-review", retention="summary"),
                   jobs=[], adapter_version="works-3", normalization_version="cells-2", now=at("11:15"))
    return dict(incident="episode-3", owner="files-team", monitor=monitor,
                review=dict(scope, citation="review-6", retrieval="allowed",
                            since=at("00:00", 1), until=at("00:00", 31)))


def job(panel, stamp, outcome, feed="listing", body=None):
    jobs = panel["monitor"]["jobs"]
    trace = f"{len(jobs)+1:032x}"
    item = dict(binding(panel), feed=feed, attempted_at=stamp, trace_id=trace)
    if isinstance(outcome, int) or outcome == "timeout":
        item["status"] = outcome
    else:
        data = body if body is not None else (trace + outcome).encode()
        item.update(status=200, response=dict(observed_at=stamp, fetched_at=stamp, processed_at=stamp,
                                               result=outcome, sha256=sha256(data).hexdigest()))
        if outcome == "parsed":
            item["response"]["rows"] = 1
    jobs.append(item)
    return trace


def file_check(panel, stamp, outcome, notice="T1", lot="A", document="prices", revision="R1"):
    trace = job(panel, stamp, outcome, "documents")
    item = dict(binding(panel), notice=notice, lot=lot, revision=revision, document=document,
                role="boq", trace_id=trace)
    if outcome == "parsed":
        item["receipt"] = dict(citation="file-" + trace,
                               sha256=panel["monitor"]["jobs"][-1]["response"]["sha256"])
    if outcome == 410:
        item["expired_link_review"] = "expiry-review-" + trace
    panel.setdefault("checks", []).append(item)
    return trace


def manifest(panel, stamp, notice="T1", lot="A", count=1):
    docs = [dict(document=f"annex-{n}", role="drawing") for n in range(1, count)]
    held = [item["document"] for item in docs]
    docs.append(dict(document="prices", role="boq"))
    item = dict(binding(panel), notice=notice, lot=lot, revision="R1", citation="manifest-" + notice + lot,
                observed_at=stamp, published=docs, held=held)
    panel.setdefault("manifests", []).append(item)


def repair(panel, trace):
    panel["repair"] = dict(binding(panel), triaged_at=at("07:05"), repaired_at=at("08:00"),
                           replayed_at=at("08:01"), citation="interval-review", verified_trace=trace)


def _page(panel, clock, layout, outcome):
    labels = ["Tender ID", "Title", "File role", "Documents"]
    values = ["A1", "Pier", "BOQ", '<a href="file.pdf">Price</a>']
    if layout == "moved":
        labels[2:] = reversed(labels[2:])
        values[2:] = reversed(values[2:])
    if layout == "renamed":
        labels[2] = "Document type"
    head = "".join(f"<th>{label}</th>" for label in labels)
    row = "".join(f"<td>{value}</td>" for value in values)
    body = f"<table><tr>{head}</tr><tr>{row}</tr></table>".encode()
    trace = job(panel, at(clock), outcome, body=body)
    panel.setdefault("snapshots", []).append(dict(binding(panel), trace_id=trace,
                                                  body_b64=b64encode(body).decode()))


def fixture(n):
    panel = example()
    route = binding(panel)
    if n in (5, 7, 16):
        panel["monitor"]["now"] = at("08:10")
    if n == 1:
        job(panel, at("06:00"), "parsed")
        job(panel, at("06:01"), "exception", "documents")
    elif n == 2:
        del panel["owner"]
        job(panel, at("06:00"), "timeout")
    elif n == 3:
        job(panel, at("06:05"), "unreadable")
        panel["alert_at"] = at("06:15")
    elif n == 4:
        for i in range(1, 5):
            file_check(panel, at(f"06:0{i}"), 503 if i in (1, 4) else "parsed", f"T{i}")
    elif n == 5:
        file_check(panel, at("07:00"), 503)
        job(panel, at("07:10"), "parsed")
    elif n == 6:
        _page(panel, "07:00", "moved", "exception")
        panel["monitor"]["jobs"][0]["headers"] = {"Cookie": "[redacted]"}
    elif n == 7:
        job(panel, at("07:00"), "incomplete")
        job(panel, at("07:15"), "parsed", "amendments")
    elif n == 8:
        job(panel, at("07:00"), "parsed")
        job(panel, at("08:00"), 503)
    elif n == 9:
        file_check(panel, at("06:30"), "parsed")
        file_check(panel, at("07:00"), "access_boundary")
        panel["checks"][-1]["consent_gate_review"] = "new-consent-gate"
    elif n == 10:
        panel["review"]["retrieval"] = "withdrawn"
        job(panel, at("07:00"), 403)
    elif n == 11:
        trace = job(panel, at("07:00"), "empty_render")
        panel["projection"] = dict(route, previous_count=30, trace_id=trace)
    elif n in (12, 13, 21):
        _page(panel, "06:00", "moved" if n == 13 else "original", "parsed")
        _page(panel, "07:00", "moved" if n == 12 else "renamed", "template_changed")
    elif n == 14:
        job(panel, at("07:00"), "exception")
        sample = [f"W{i}" for i in range(1, 6)]
        panel["canary"] = dict(route, authorization="approved-sample-5", notices=sample,
                               checks=[dict(route, notice=name, trace_id=job(panel, at(f"08:0{i}"), "parsed"))
                                       for i, name in enumerate(sample)])
    elif n in (15, 17):
        job(panel, at("07:00"), "timeout", "amendments")
        trace = job(panel, at("08:02"), "parsed", "amendments")
        repair(panel, trace)
        panel["repair"].update(replay_start=at("07:00"), replay_end=at("08:00"))
        if n == 17:
            panel["amendments"] = [dict(route, notice="T1", lot="A", amendment="C9",
                                        published_at=at("07:30"), trace_id=trace, citation="order-9")]
    elif n == 16:
        manifest(panel, at("07:00"), count=5)
        job(panel, at("08:02"), "parsed", "documents")
        repair(panel, file_check(panel, at("08:05"), "parsed"))
    elif n == 18:
        job(panel, at("07:00"), "timeout", "amendments")
        panel["alerts"] = [dict(route, id=f"alert-{i}", notice="T1", lot="A", status="closed",
                                recovered_at=at("08:10")) for i in (1, 2)]
    elif n == 19:
        job(panel, at("07:00"), "incomplete", "amendments")
        panel["correction"] = dict(route, prior_notice="notice-11", prior_recipients=["a", "b", "c"],
                                   notice="T1", lot="A", sent_at=at("06:30"), prior_deadline=at("12:00", 14),
                                   corrected_deadline=at("12:00", 15), observed_at=at("08:10"), citation="order-2")
    elif n == 20:
        for day in range(5, 12):
            for hour in range(24):
                job(panel, at(f"{hour:02}:00", day), 503)
        repair(panel, job(panel, at("10:50"), "parsed"))
        panel["trend"] = dict(window_minutes=90, ttl_minutes=60, checks=3)
    elif n == 22:
        job(panel, at("07:00"), "incomplete")
        panel["sample"] = [dict(route, notice=f"U{i}", lot="1", found=i >= 8, citation=f"truth-{i}")
                           for i in range(50)]
    elif n in (23, 26):
        if n == 23:
            file_check(panel, at("07:00"), 410)
            feed, cause = "documents", "expired_link"
        else:
            _page(panel, "06:00", "original", "parsed")
            _page(panel, "07:00", "renamed", "template_changed")
            feed, cause = "listing", "file_role_label_changed"
        panel["history"] = [dict(route, incident=f"episode-{i}", opened_at=at("07:00", i+1),
                                 cause=cause, feed=feed, citation=f"review-{i}") for i in (1, 2)]
    elif n == 24:
        for i in (1, 2):
            manifest(panel, at("07:00"), lot=str(i))
            file_check(panel, at(f"07:0{i}"), 404, lot=str(i))
        repair(panel, job(panel, at("10:20"), "parsed", "documents"))
        job(panel, at("11:00"), "parsed", "documents")
    elif n == 25:
        job(panel, at("10:00"), 503)
        panel["repair"] = dict(route, triaged_at=at("10:05"), edit_at=at("10:11"),
                               repaired_at=at("10:50"), replayed_at=at("10:55"), citation="repair-report",
                               verified_trace=job(panel, at("11:00"), "parsed"))
    else:
        raise ValueError("Unknown incident example")
    return panel


def expand(panel):
    """Recreate the synthetic Cookie value in memory only."""
    panel = deepcopy(panel)
    for job_item in panel["monitor"]["jobs"]:
        if job_item.get("headers") == {"Cookie": "[redacted]"}:
            job_item["headers"]["Cookie"] = "session=fictional-test-cookie"
    return panel
