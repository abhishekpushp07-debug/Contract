"""Scoped replay coordinator for one saved document and its transfer attempts."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier, BrokenBarrierError
from urllib.parse import urlsplit

from budget import Budget
from budget.model import bind, code, fields, number
from identity.model import MAX_INPUT, encode, key
from locators import resolve
from network.rules import review
from policy.model import require
from validators.metadata import stamp, utc
from .stream import Archive, CAP, receive, restore


def _route(locator, ordinal):
    report = resolve(locator)
    page_id = report["cursor"]["page_id"]
    coordinate = dict(page_id=page_id, anchor=number(ordinal, 32))
    event, = [row for row in report["events"] if row["evidence"] == coordinate]
    require(event["kind"] == "static" and event["state"] in ("unverified", "verified")
            and report["scope"]["access"] == "reviewed_copy"
            and len(event["hops"]) == 1 and event["url"] and "?" not in event["url"],
            "No reviewed static locator")
    route = dict(scope=report["scope"], policy_id=report["policy_id"], evidence=coordinate,
                 url_sha256=sha256(event["url"].encode()).hexdigest(), as_of=report["as_of"])
    return route, event["url"]


def binding(locator, ordinal):
    """Compute the review coordinate for a specific C043 input and final anchor."""
    route, _ = _route(locator, ordinal)
    return key("binding", route)


def history_before(report, attempt):
    """Follow the actual predecessor chain as it stood before a one-based attempt."""
    row = report["attempts"][number(attempt, len(report["attempts"])) - 1]
    refs = {entry["reference"]: entry for entry in report["history"]}
    cursor = row["predecessor"]
    found = []
    while cursor is not None:
        require(cursor in refs, "Broken history")
        entry = refs.pop(cursor)
        found.append(entry)
        cursor = entry["predecessor"]
    return list(reversed(found))


def _run(panel, directory):
    fields(panel, "locator anchor plan grant max_bytes total_ms steps")
    locator = panel["locator"]
    route, url = _route(locator, panel["anchor"])
    scope_id = key("binding", route)
    grant = panel["grant"]
    fields(grant, "binding review collection metadata valid_from expires")
    require(grant["binding"] == scope_id and type(grant["collection"]) is bool
            and type(grant["metadata"]) is bool, "Unbound grant")
    valid, expiry = utc(grant["valid_from"]), utc(grant["expires"])
    require(valid < expiry, "Inconsistent grant")
    limits = review(locator["policy"])["limits"]
    limits["max_bytes"] = number(panel["max_bytes"], min(CAP, limits["body_bytes"]))
    duration = timedelta(milliseconds=number(panel["total_ms"], limits["total_ms"]))
    identity = locator["history"][-1]["detail"]["request"]
    base = {k: identity[k] for k in ("buyer", "source_id", "tenant")}
    base.update(url=url, kind="file", max_bytes=limits["max_bytes"])
    suffix = urlsplit(url).path.rsplit(".", 1)[-1].lower()
    steps = panel["steps"]
    require(isinstance(steps, list) and 0 < len(steps) <= 16, "Invalid replay length")
    clock = utc(route["as_of"])
    budget = Budget(directory / "budget.sqlite", plan=panel["plan"], clock=lambda: clock)
    archive = Archive(directory, scope_id)
    attempts, warnings = [], []
    partial = parent = deadline = pending_id = None
    for index, step in enumerate(steps, 1):
        fields(step, "at binding workers", "response restored_b64 advertised_bytes")
        start = utc(step["at"])
        workers = step["workers"]
        require(clock <= start and step["binding"] == scope_id and isinstance(workers, list)
                and 1 <= len(workers) <= 4 and len({code(w) for w in workers}) == len(workers),
                "Ambiguous saved attempt")
        require(len(workers) == 1 or (not parent and not partial and not pending_id and index == len(steps)),
                "Concurrent replay requires a final fresh observation")
        clock = start
        if not deadline:
            deadline = start + duration
        advertised = step.get("advertised_bytes")
        if "advertised_bytes" in step:
            number(advertised, 10**12, minimum=0)
        denied = ("collection_denied" if not grant["collection"] else
                  "grant_expired" if start >= expiry else "not_yet_valid" if start < valid else
                  "total_deadline" if start > deadline else
                  "byte_limit" if advertised and advertised > limits["max_bytes"] else None)
        active = []
        prior = archive.history[-1]["reference"] if archive.history else None
        for pos, worker in enumerate(workers, 1):
            job = dict(base, id=pending_id or f"step-{index}-{pos}")
            if parent:
                job.update(previous=parent, via="retry")
            scope = bind(panel["plan"], job)
            require(scope["source_key"] == route["scope"]["source_key"]
                    and scope["evidence"] == code(grant["review"]), "Wrong budget evidence")
            row = dict(id=job["id"], worker_sha256=sha256(worker.encode()).hexdigest(),
                       at=stamp(start), binding=scope_id, advertised_bytes=advertised,
                       network_started=False, download_allowed=False, dispatched=False,
                       events=["grant_checked"], predecessor=prior, access="private",
                       request_offset=0, read_bytes=0, reason=denied)
            attempts.append(row)
            if denied:
                if partial:
                    partial.path.unlink()
                    partial = None
                row.update(state="blocked", plan="stop")
                continue
            partial = restore(partial, step, row)
            if row.get("invalid_partial_removed"):
                row.update(reason="corrupt_partial", state="failed", plan="clean_fetch")
                continue
            hold = budget.reserve(worker, job)
            row["events"].append("budget_checked")
            if hold["state"] == "held":
                row["reserved_bytes"] = job["max_bytes"]
                hold = budget.start(worker, hold["token"])
            if hold["state"] != "active":
                if len(workers) == 1:
                    pending_id = job["id"]
                row.update(state="deferred", reason=hold["reason"], plan="wait_for_budget")
                continue
            row["events"].extend(["budget_active", "read_saved_response"])
            pending_id = None
            row["dispatched"] = True
            active.append((worker, hold["token"], row))
        if not active:
            warnings.append(attempts[-1]["reason"])
            # A pending retry has not spent its parent or partial. Replaying the
            # entire saved sequence later can include a subsequent eligible start.
            if attempts[-1]["state"] == "blocked":
                require(index == len(steps), "Blocked transfer cannot continue")
            continue
        warnings.extend(r["reason"] for r in attempts[-len(workers):] if not r["dispatched"])
        response = step["response"]
        barrier = Barrier(len(active))

        def consume(row):
            barrier.wait(timeout=10)
            return receive(response, row, archive, partial, start, deadline, expiry, limits, suffix)

        if len(active) > 1:
            with ThreadPoolExecutor(max_workers=len(active)) as pool:
                outcomes = list(pool.map(consume, (entry[2] for entry in active)))
            require(all(part is None for part in outcomes), "Ambiguous interrupted transfer")
        else:
            partial = consume(active[0][2])
        clock = start + timedelta(milliseconds=response["end_ms"])
        parent = None
        for worker, token, row in active:
            success = row["state"] == "verified"
            retry = (row["plan"] != "stop" and row["reason"] not in
                     ("grant_expired", "total_deadline") and not success)
            outcome = "ok" if success else "transient" if retry else "failed"
            event = budget.finish(worker, token, row["read_bytes"], outcome,
                                  retry_after=row.get("retry_after"))
            row["charged_bytes"] = event["actual_bytes"]
            if event["cooling_until_us"]:
                row["cooling_until_us"] = event["cooling_until_us"]
            if row["reason"]:
                warnings.append(row["reason"])
            if retry:
                parent = row["id"]
            elif not success:
                require(index == len(steps), "Terminal failure")
            else:
                deadline = None

    show = grant["metadata"] and valid <= clock < expiry and attempts[-1]["access"] != "restricted"
    return dict(route=route, binding=scope_id, grant_id=key("grant", grant),
                plan_id=key("plan", panel["plan"]), attempts=attempts,
                state=attempts[-1]["state"], warnings=warnings, resumable=partial is not None,
                history=archive.history, objects=list(archive.objects.values()),
                manifest=[dict(entry) for entry in archive.history] if show else [],
                pending=budget.summary()["pending"], network_started=False,
                fetch_allowed=False, download_allowed=False, publication_allowed=False)


def verify(panel):
    """Verify a bounded JSON observation. Never retain a raw exception or saved bytes."""
    try:
        raw = encode(panel).encode()
        require(len(raw) <= MAX_INPUT, "Input too large")
        with TemporaryDirectory() as directory:
            return _run(json.loads(raw), Path(directory))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, AssertionError,
            OverflowError, OSError, RecursionError, sqlite3.Error, BrokenBarrierError):
        pass
    raise ValueError("Invalid transfer evidence")


def validate(panel, decision):
    """Reject altered receipts with a stable field path and no supplied text."""
    expected = verify(panel)

    def compare(a, b, path):
        require(type(a) is type(b), "Incorrect " + path)
        if isinstance(a, dict):
            for k in a:
                name = path + "." + k
                require(k in b, "Incorrect " + name)
                compare(a[k], b[k], name)
            require(len(a) == len(b), "Incorrect " + path)
        elif isinstance(a, list):
            require(len(a) == len(b), "Incorrect " + path)
            for i, (x, y) in enumerate(zip(a, b)):
                compare(x, y, path + "." + str(i))
        else:
            require(a == b, "Incorrect " + path)
    compare(expected, decision, "report")
    return True
