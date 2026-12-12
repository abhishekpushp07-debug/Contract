"""Offline inspection of bounded, synthetic public listing recordings."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory

from policy.model import require
from .model import validate
from .session import blank


MAX_PANEL_BYTES = 4 * 1024**2


def _run(rule, job, browser):
    message = json.dumps([rule, job, browser], ensure_ascii=False).encode()
    limit = rule.get("limits", {}).get("timeout_ms", 3000) / 1000
    # Bound startup and cleanup separately from the session's own deadline.
    with TemporaryDirectory() as private:
        env = {k: os.environ[k] for k in ("PATH", "CHROMIUM_BIN") if k in os.environ}
        env.update(HOME=private, TMPDIR=private, LANG="C.UTF-8")
        with subprocess.Popen(
            [sys.executable, "-B", "-m", "render.worker"],
            cwd=Path(__file__).resolve().parents[1], env=env, start_new_session=True,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
        ) as proc:
            try:
                output, _ = proc.communicate(message, timeout=limit + (15 if browser else 2))
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
                return dict(blank(job, "timeout"), status="incomplete")
            require(proc.returncode == 0, "Worker failed")
            return json.loads(output)


def _retire(release, reviews, results):
    source = release["source_key"]
    rule = reviews.get(source)
    sample = {r["id"]: r for r in results if r["source_key"] == source}
    same_scope = rule and all(rule[k] == release[k] for k in ("url", "revision"))
    matched = bool(sample) and sample.keys() == release["samples"].keys() and all(
        row["status"] == "complete" and row["rows"] == release["samples"][job_id]
        for job_id, row in sample.items())
    eligible = bool(same_scope and matched and release["approved"])
    return dict(source_key=source, revision=release["revision"], url=release["url"],
                feed=release["feed"], matched=matched, eligible=eligible)


def _inspect(panel, browser, run):
    require(type(browser) is bool and
            len(json.dumps(panel, ensure_ascii=False, allow_nan=False).encode()) <= MAX_PANEL_BYTES,
            "Invalid panel or mode")
    reviews = validate(panel)
    results = []
    for index, job in enumerate(panel["jobs"], 1):
        rule = reviews.get(job["source_key"])
        if rule is None or job["url"] != rule["url"]:
            record = blank(job, "route")
        elif not all(rule[action] for action in ("listing", "extract", "retain")):
            record = blank(job, "rights")
        else:
            record = run(rule, job, browser)
            record.update(context=f"context-{index}", disposed=True)
        results.append(record)
    complete = sum(r["status"] == "complete" for r in results)
    report = dict(mode="local-chromium" if browser else "recording", jobs=results,
                  attempted=len(results), complete=complete, success=f"{complete}/{len(results)}")
    if "release" in panel:
        report["retirement"] = _retire(panel["release"], reviews, results)
    return report


def inspect(panel, *, browser=False):
    """Fresh process per authorized job. A successful call can report blocked jobs."""
    return _inspect(panel, browser, _run)
