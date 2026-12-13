"""Hand off a C018 partition boundary without copying it into the discovery cursor."""
from budget.model import digest, encode, number
from cadence.core import source_key
from history import import_history
from policy.model import require

from .engine import claim_next
from .model import MAX_BYTES, check_job, permitted


def archive_resume(queue_state, source, history_input, partition, *, ready, before):
    """Build one ordinary archive job and its private restart instructions."""
    profiles = claim_next(queue_state)["sources"]
    require(isinstance(source, str) and source in profiles, "Unknown source")
    profile = profiles[source]
    job = dict(id="resume", source=source, kind="archive", ready=ready, before=before)
    check_job(job, profiles)
    require(profile["scope"] == "review_current" and permitted(profile, "archive", ready),
            "Archive review required")
    require(isinstance(history_input, dict) and len(encode(history_input).encode()) <= MAX_BYTES
            and source_key(history_input.get("source")) == profile["source_key"], "History scope mismatch")
    report = import_history(history_input)
    number(partition, len(report["windows"]) - 1, minimum=0)
    window = report["windows"][partition]
    require("cursor" in window and not window["complete"] and "boundary_unconfirmed" in window["problems"]
            and set(window["problems"]) <= {"interrupted", "missing_pages", "boundary_unconfirmed",
                                           "count_mismatch"}, "No resumable partition")
    checkpoint = {k: window[k] for k in ("start", "end", "first_id", "after_id", "cursor",
                                        "last_id", "resume_at")}
    checkpoint.update(source_key=report["source_key"], partition=partition,
                      history_sha256=digest(history_input))
    job["id"] = "resume-" + digest([profile["entry"], source, checkpoint, ready, before])
    return dict(job=job, checkpoint=checkpoint)
