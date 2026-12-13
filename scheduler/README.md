# Schedule local work and check queue health

Use Python 3.11+ and an owner-controlled local directory on Linux. This scheduler
allocates local leases and checks supplied evidence. It never contacts a source,
starts an external worker, buys processing, authenticates a review or establishes
live coverage. Keep jobs, journals, decisions and worker messages private. Use
opaque references in place of actual documents, credentials or personal data.

## Claim an amendment check

Save this synthetic journal as `private/queue.json`. Each source has one exact
entry. Its review carries an evidence ID, operator, allowed actions and limits,
review interval and reference to the withdrawal procedure.

```json
{
  "seed": "new-trial",
  "hosts": {"board.example": {"concurrent": 2, "per_minute": 10}},
  "sources": {"east": {
    "identity": {"buyer": "port", "source_id": "board", "tenant": "east"},
    "entry": "https://board.example/east/corrections",
    "review": {
      "actions": ["amendment"], "reference": "trial-1", "operator": "desk",
      "withdrawal": "stop-eastern-board", "concurrent": 1, "per_minute": 5,
      "valid_from": "2026-12-01T00:00:00Z", "renew_at": "2026-12-02T00:00:00Z"
    }
  }},
  "steps": [
    {"op": "enqueue", "at": "2026-12-01T09:00:00Z", "jobs": [
      {"id": "correction-3", "kind": "amendment", "source": "east",
       "ready": "2026-12-01T09:01:00Z", "before": "2026-12-01T09:02:00Z"}
    ]},
    {"op": "claim", "worker": "reader", "at": "2026-12-01T09:01:00Z"}
  ]
}
```

Run from the repository root. Each CLI call replays the supplied history from
the beginning. Use a fresh output directory on a filesystem supporting hard
links. Concurrent writes to one name leave the first complete file intact.

```sh
umask 077
./tenderctl scheduler claim-next --input private/queue.json --out private/check
```

Inspect `decision.events[-1]` in `private/check/scheduler-decision.json` for
`status="leased"`, the job, owner, attempt, fencing token and exclusive expiry.
An idle worker gets a null job and counts of blocked eligible candidates.
A zero exit means the scheduler wrote its report. Check refusals, outcomes
and warnings before using a result.

## Continue across processes

`claim_next(queue_state)` accepts the same dictionary and returns the decision
directly. For competing callers, use `append` on **one** private SQLite file.
It serializes the read, full replay, validation and save under a write lock.
The first call takes an initial header. A subsequent caller supplies only new
events. The following example creates a fresh trial.

```python
from pathlib import Path
import json
from scheduler import append, claim_next

raw = json.loads(Path("private/queue.json").read_text())
preview = claim_next(raw)
db = Path("private/queue.sqlite")
events = raw.pop("steps")
saved = append(db, events, initial=raw)
grant = saved["events"][-1]
assert grant == preview["events"][-1] and grant["status"] == "leased"
receipt = append(db, [dict(
    op="commit", at="2026-12-01T09:01:02Z", complete=True,
    reference="local-receipt-3", job=grant["job"], source=grant["source"],
    worker=grant["worker"], token=grant["token"])])
assert receipt["flow"]["completed"] == 1
```

Keep all competing work and starts together. Separate files have separate
budgets. Use a fresh seed per independent trial. Tokens fence attempts inside
one trusted journal. They are reproducible and confer no identity or access
rights. Authenticate callers and the clock separately. A committed transaction
may survive its caller. Reopen with a `tick` and inspect history before retrying.
The checksum detects inconsistent saved input. Back up the private file with
SQLite's backup mechanism and prevent untrusted changes or rollback. A
`restart` event also exercises writing and restoring the active state from a
temporary file during replay.

## Supply work and reports

Use whole UTC seconds ending in `Z`, in nondecreasing event order. Equal times
follow list order. IDs accept 1–128 ASCII letters, digits, dots, underscores
and hyphens starting with a letter or digit. Use one reviewed static HTTPS
path without redirects, credentials, percent escapes, queries or fragments.
The scheduler uses [onboarding](../sources/onboarding.md) identity keys,
[frontier](../frontier/README.md) private storage checks and the
[retry](../retry/README.md) backoff rule. Review each action and entry
independently. Unsupported sources stay link-only. Use the
[host budget](../budget/README.md), applicable source rights, retry pauses,
network policy and retention controls separately before any outside operation.

| Operation | Required information and effect |
| --- | --- |
| `enqueue` | Submit a nonempty `jobs` list with unique IDs and start windows including `ready` and excluding `before`. Each job names one source alias and kind. Missing, expired, withdrawn or insufficient review prevents admission. |
| `claim` | Supply a worker ID. Optional `lane` selects `metadata`, `files`, `cpu` or the default `any`. A worker can hold one lease. |
| `renew` | Report a heartbeat before expiry. The lease can extend up to its wall budget or review expiry. |
| `commit` | Give an opaque evidence `reference` and `complete: true` only after verification. Incomplete reports leave work uncommitted. |
| `fail` | Give a safe `sample` reference and a `reason`. Interrupted work (`interrupted`) or `invalid_format` can retry. A `parser_error` quarantines immediately. An `access_denied` also withdraws the affected source. |
| `shutdown` | Release the worker's lease. No partial result is exposed. Attempts stay charged. |
| `withdraw` | Supply `source`. Stop further grants and revoke this source's open work. Use a separate reviewed plan to resume. |
| `sample`, `tick` | Set the backlog baseline or advance to a later observation. Every event sweeps expired leases and reviews. |

All steps require `op` and `at`. Worker reports require `job`, `source`,
`worker` and `token` from the claim. On rejection, discard the stale result.
A lost lease is eligible for immediate reassignment within the original start
window. A wall timeout schedules a delayed retry. Supply `target` and positive
`revision` together to revoke earlier derived work for that target within its
source. For discovery pagination give a positive `page`. Only the next
contiguous page can start, and only a completed report advances its source's
cursor. Start page numbering at one for a new journal.

## Resume a history partition

Use the private input journal from [history import](../history/README.md)
with the same buyer, source ID and tenant. The following example continues
an existing queue with a current archive review and selects the first
partition of an interrupted import.

```python
from scheduler.backfill import archive_resume

handoff = archive_resume(queue_state, "east", history_input, 0,
                         ready="2026-12-01T09:04:00Z", before="2026-12-01T09:05:00Z")
queue_state["steps"].append(dict(op="enqueue", at="2026-12-01T09:04:00Z",
                                 jobs=[handoff["job"]]))
```

The helper replays both journals and returns an ordinary archive job plus
a private checkpoint tied to the input digest, source and zero-based window.
Keep the checkpoint with the caller. On a grant, supply a new read at
`checkpoint.resume_at` with `restart: true` to the history importer. It checks
the saved boundary before advancing. A failed lease or a scheduler commit
alone cannot move a history cursor. Discovery pagination stays separate.
The helper rejects complete, changed or unavailable partitions. It takes a
history input up to 4 MiB.

## Allocation and metrics

* Host and source review ceilings apply to all IO concurrency and rolling
  60-second starts. A start frees its charge exactly 60 seconds later. Local
  OCR, preview and raster work uses CPU alone. File allocations reserve one IO
  worker and, where the ceiling exceeds one, one host and source slot and
  start for metadata. With just one IO worker file work stays deferred.
* Metadata (`amendment`, `discovery`) precedes processing (`ocr`, `preview`,
  `raster`) and `download`. Archive backfills (`archive`) come last. A ready
  metadata queue or degraded live workload pauses archive claims. Use dedicated
  lane workers for continued file and CPU progress. Within a lane, rotate
  sources by least recent grant. On alternate metadata grants an amendment due
  within 60 seconds takes priority. Break remaining ties by start deadline,
  amendment priority, eligibility time and insertion order.
* Optional `limits` overrides the defaults in [model.py](model.py). Defaults
  are 8 IO workers, 4 file workers within IO, 4 CPU workers, 3 OCR and 1 preview
  per onboarding identity (buyer, source ID and tenant). Matching tenant names
  in different sources have separate CPU budgets. The default also allows
  20 archive starts per minute and a backlog threshold of 1,000
  for nonmetadata admission. The lease lasts 15 seconds with a 30-second wall
  budget. Two missed 5-second heartbeats raise suspicion. These are logical
  leases. Worker isolation and cancellation of running code require an executor.
* Optional `attempts` maps kind to a limit of 1–10 total starts. The default
  is 4 for amendments, 3 for discovery and downloads and 2 otherwise. Exhaustion
  adds a dead letter. Delayed retries use the larger of 30 seconds and
  5 seconds doubled per previous retry, plus deterministic jitter of 0–15 seconds.
* `oldest_seconds` includes due, unleased jobs waiting on capacity. Future work,
  page gaps and cooling retries stay excluded. `amendment_lag_seconds` is
  measured separately. Workload health tracks suspect workers, failures and
  waits exceeding `lag_seconds` (300 by default). A recent completion is required
  for `on_time`. Historical failures can keep the trial degraded.
* Backlog includes queued and leased work. The slope compares current depth
  with the last `sample`. The drain forecast divides backlog by observed
  completions minus admissions per minute. The estimate stays null with no
  elapsed sample, a nonpositive net rate or removals other than completion.

Use bounded trials of at most 4 MiB of UTF-8 JSON (also checked after canonical
encoding), 128 hosts, 128 sources, 4,096 total submissions, 2,048 steps and
eight restart events. The product of submissions and steps cannot exceed
one million. Unknown fields and duplicate JSON members fail validation. The
durable helper replays all history on each write. Keep it for local trials.

## Verify

```sh
python3 -B -m unittest discover -s scheduler/tests
python3 -B -m scheduler.exit_check
./tenderctl scheduler claim-next --case C081.09 --out private/renew-recover
./tenderctl scheduler claim-next --case all --out private/full
```

The timed check uses the host clock, an isolated SQLite journal, 1,000
synthetic drawing jobs and three occupied CPU leases. It measures when
two local readers receive their claims and requires both starts inside
their five-second windows. It performs no OCR, publisher requests or
production latency measurement.

Each P081.01–26 writes its own `scheduler-decision.json`. C081.09 covers
P081.09 and P081.10, with later pockets shifted by one. Each example verifies
expected facts, replays sorted JSON and checks for one specific fault. The
suite reloads every receipt from disk and exercises competing local writers.
