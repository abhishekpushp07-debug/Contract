# Schedule local collection work

Use this queue on one Linux host with a trusted local filesystem, Python 3.11 or newer and SQLite 3.38+ with JSON support. The private database stores instructions, result references and any material you explicitly stage. The queue never contacts a publisher, activates an onboarded profile or authorizes collection. Use synthetic work for the examples below. Keep the database, journals, worker inputs and receipts in a private directory outside the website.

## Try the queue

From the repository root, run this example with a fresh database.

```python
from frontier import Frontier

queue = Frontier("private/trial/queue.sqlite")
job = dict(buyer="harbour", source_id="exchange", tenant="north",
           kind="detail", target="Jetty-7", entry="https://harbour.example/detail/7",
           request="amendment", urgency="closing_revision",
           window="2026-01-01T00:00:00Z", expires="2100-01-01T00:00:00Z")

receipt = queue.enqueue(job)
key = receipt["job"]["key"]
queue.enqueue(job)
queue = Frontier("private/trial/queue.sqlite")
print(len(queue.snapshot()))  # 1
lease, = queue.claim("reader", "detail", seconds=60)
queue.finish(key, "reader", lease["token"],
             dict(kind="amendment", entry=job["entry"], reference="Rev-2"))
print(queue.history(key)[0]["outcome"])  # completed
```

Each call opens a separate connection and takes a SQLite write lock before reading the clock. The operation commits before returning. Independent workers can share the same database. Change the path to start a new isolated trial. A completed request stays deduplicated after a restart.

For the command line, save this synthetic request in `private/submit.json`.

```json
{
  "op": "enqueue",
  "job": {
    "buyer": "harbour",
    "source_id": "exchange",
    "tenant": "north",
    "kind": "detail",
    "target": "Jetty-7",
    "entry": "https://harbour.example/detail/7",
    "request": "amendment",
    "window": "2026-01-01T00:00:00Z",
    "expires": "2100-01-01T00:00:00Z"
  }
}
```

```sh
./tenderctl frontier claim --db private/demo/queue.sqlite --input private/submit.json --out private/demo/01
```

Use the same database and a **fresh output directory** for each subsequent command. Read `frontier-receipt.json` inside that directory after a zero exit status. The receipt contains `op` and `result`. To claim one item, put `{"op":"claim","worker":"reader","pool":"detail"}` in a new input file. Keep the returned lease token private. Pass it back through a protected input file. Avoid printing it or checking it into version control.

| Operation | Required JSON fields beside `op` | Result and optional fields |
| --- | --- | --- |
| `enqueue` | `job` | Returns `inserted` and the persisted job. |
| `claim` | `worker`, `pool` | List with job, worker, attempt, deadline, token and priorities. Optional positive integer `limit` defaults to 1. Lease `seconds` defaults to 60. |
| `renew` | `key`, `worker`, `token` | Returns heartbeat time and deadline. Optional `seconds` defaults to 60. |
| `finish` | `key`, `worker`, `token`, `evidence` | Validates and stores a result, then closes this reservation. |
| `fail` | `key`, `worker`, `token`, `reason` | Records a short failure code and immediately releases the job for retry. |
| `terminate` | `key`, `worker`, `token`, `reason` | Closes the job without evidence. Accepts only `"unavailable"`. Returns `attempt`, `state` and `reason`. |
| `history` | `key` | Attempts in sequence, including prior attempt number, deadlines, renewals and outcomes. |
| `snapshot` | None | Stored jobs in insertion order with current state and result. |
| `replay` | `key`, `attempt`, `approval` | Returns `inserted` and a durable intent for the next retry. |
| `replays` | `key` | Approved intents in predecessor order. |
| `pause` | `source_key` | Stops new grants and returns the original pause time. |
| `pauses` | None | All active pauses in source key order. |
| `resume` | `source_key` | Releases one active pause. |
| `depth` | None | Pending counts in all four classes. Optional `source_key` limits the scope. |
| `drain` | None | Timestamp, counts by state and `drained` flag. Optional `source_key` limits the scope. |
| `stage` | `key`, `worker`, `token`, `content_b64` | Stores bytes and returns the staging attempt, SHA-256 digest and size. |
| `staged` | `key` | Stored material metadata, or null before staging. |
| `publish` | `key`, `worker`, `token`, `digest` | Returns `inserted` and local result evidence. |
| `revisions` | None | Local publication records in insertion order. |
| `starvation_alerts` | `bound_seconds` | One alert per queue class over the wait limit, sorted by class. Supply a positive whole number of seconds that fits in a signed 64-bit integer after conversion to microseconds. |

The Python methods use the same argument names except that `stage` takes raw `content` as bytes. The CLI accepts a single JSON object per invocation. A database operation can commit before the receipt reaches disk. On an output error, check the snapshot and history before retrying. If a token is lost, let the lease expire. Only its digest is stored in the database.

### Permanently unavailable resource

When the holder of a live lease has established permanent unavailability, call
`queue.terminate(key, "reader", lease["token"], "unavailable")`. For the CLI, substitute the values from the same claim in a private file.

```json
{"op":"terminate","key":"KEY","worker":"reader","token":"TOKEN","reason":"unavailable"}
```

The job and its current attempt close together. The snapshot shows `state="terminal"`, `reason="unavailable"` and a null result. History records the same reason, a `terminal` outcome, the end time and the link to any previous attempt. Repeating the same job returns the stored row. A later window can still run. Use `fail` for transient failures. It always allows retry, even for the code `unavailable`. The queue makes no inference from HTTP status codes.

### Approve a recheck

After a retryable failure, record the operator's approval before another worker claims the job. For example, submit `{"op":"replay","key":"KEY","attempt":1,"approval":"Review-38"}`. Use an opaque, unique approval ID from your own review process. The trusted caller must check the authorization. Only the latest failed attempt on a pending job can receive a new approval. Repeating that request returns the original intent. Reusing its approval ID elsewhere or approving the same attempt twice with different IDs fails.

The intent names the work key and predecessor attempt. It appears on the next grant and the corresponding history entry. The scheduled job keeps its key and deadline. A retry never opens a second queue slot or revives a closed window. Ordinary retries still work without approvals. If review must occur before dispatch, pause the source first.

### Pause and inspect one source

Use the `source_key` from the job receipt. It identifies the buyer, source and tenant together. `queue.pause(source_key)` covers existing and newly submitted work in every class for that source. Existing holders can still renew, finish or relinquish their leases. Other tenants can keep claiming. The hold survives restart until `queue.resume(source_key)`. Unknown sources are rejected.

`queue.depth(source_key)` includes future and paused pending jobs. A leased job returns to depth after a missed deadline if the job itself has time left. `queue.drain(source_key)` reports pending, leased, completed, expired and terminal counts after the same sweep. It returns `drained=true` only when both pending and leased counts are zero. It never cancels jobs, consumes pending work or blocks later submissions. Omit the source key for the whole database.

### Recover staged bytes

To keep a small local capture across a crash, call `queue.stage(key, worker, token, content)` under a live lease. Supply 1 byte to 8 MiB. The CLI accepts standard base64 in `content_b64`. Restaging identical bytes returns the same record. The first committed bytes are immutable for that work key. Store a changed observation under a different target or window.

On recovery, let the old lease lapse and claim the job again. Read `material = queue.staged(key)` and use `queue.publish(key, worker, token, material["digest"])` with the new token. Publishing rechecks the stored bytes and commits the local revision, job result and attempt outcome together. A stale owner cannot publish. Use `publish` to complete a staged job because `finish` accepts only jobs without staged bytes.

Identical content for the same source, class and target produces one revision across windows. Each successful observation still closes its own job. The database retains staged bytes even after completion or expiry. Account for that space in backups and apply the applicable retention policy to all copies. Publication here means a local SQLite entry only. External storage and delivery need separate safeguards against duplicate effects.

## Define a job

Use the exact `buyer`, `source_id` and `tenant` from the [onboarded source](../sources/onboarding.md). The queue reuses their source key calculation. The caller is responsible for verifying the profile and assigning a stable, tenant-local `target` ID for each distinct item or revision. Identifiers and short codes accept 1–128 ASCII letters, digits, underscores, periods and hyphens, starting with a letter or digit. Use opaque IDs, never credentials or free-form logs. Supply a static public HTTPS `entry` page without any query or fragment. The optional `transient_url` is discarded. Never supply real credentials.

The work key hashes the source key, work class, target and UTC window start. Reobserving those fields gives the same job even while leased or after completion. Conflicting instructions under one key are rejected. Supply a different window for an intentional later observation. Keep changed targets distinguishable even if they share a landing page.

| Class and matching worker pool | Allowed `request` |
| --- | --- |
| `listing` | `listing` |
| `detail` | `notice`, `amendment` |
| `attachment` | `attachment`, `amendment`, `drawing` |
| `binary` | `attachment`, `drawing` |

Choose `binary` for local file processing. A result needs `kind` equal to the requested evidence, the exact `entry` page and an opaque `reference` to the captured source record. The association is checked against the job. Verifying the underlying capture remains a separate responsibility.

## Timers and ownership

* Supply `window`, optional `earliest` and mandatory `expires` in full ISO date and time with seconds, up to six fractional digits and `Z` or a known numeric offset such as `+05:30`. The earliest time defaults to the window start and cannot precede it. Work becomes eligible exactly at that time and expires at the hard deadline.
* The CLI uses the host clock. Tests can inject an aware Python datetime using `Frontier(path, clock=callable)`. Each operation detects regression against the last committed instant. Check clock synchronization before resuming after a clock failure.
* Lease durations are whole seconds from 1 to 3600, capped at the job expiry. Renew before the existing deadline. A heartbeat must advance it. Attempts after lease loss need a new token, even for the same worker. The next queue operation records any elapsed expiry or lost lease.
* A worker ID can hold at most ten active leases across all pools. Treat the worker name and token together as the reservation. Handle `frontier.LeaseLost` by abandoning that attempt. Fence external side effects separately. A process can die after doing work but before reporting it.
* Optional `urgency` sets the initial score. Archive work (`archive`) starts at 0, default `routine` at 3 and `closing_revision` at 8. Closing revisions require an amendment request. Waiting jobs gain one point per complete hour since the later of insertion and eligibility. Higher scores win, then earlier eligibility in the queue, then original insertion order. Retry attempts retain that age.

Call `queue.starvation_alerts(60)` or submit `{"op":"starvation_alerts","bound_seconds":60}` to check all four classes. The check uses the same start time as priority aging and measures the oldest eligible pending job in each class. Exactly 60 seconds yields no alert. One microsecond later the result for a single overdue detail queue is `[{"queue_class":"detail","oldest_wait_us":60000001}]`. If no queue exceeds the bound, the result is `[]`.

The check applies the normal expiry and lease sweep. A job that lost its lease counts again with its original age. Future, paused, actively leased, completed, terminal and expired jobs are excluded. Checking never reserves work or changes priority. Alerts contain no job or worker identifiers and are returned only on request.

## Upgrade and rollback

Keep the database in an owner-controlled directory as a single-link regular file with owner-only permissions. Before opening a v1 or v2 database, pause dispatch, stop old workers and make a private, consistent SQLite backup. Allow space for a copy of both tables, indexes and the rollback journal. First open upgrades to v3 under one write lock, preserving the clock, queue order, history, terminal decisions and live leases. Lease deadlines keep running. A failed migration rolls back the transaction. Earlier workers reject v3.

For a source incident, stop new submissions for that source and pause it. Check `drain(source_key)` until existing leases close or lapse. While paused, pending jobs stay queued. Reconcile them against the snapshot and history. Resume only the affected source when safe to process the backlog. Confirm both pending and leased counts reach zero before retiring its workers. Leave other sources, closed jobs and prior evidence intact.

To revert the database before any new work, stop all workers and restore the original backup. After new work, stop submissions and dispatch, let active leases close or lapse and preserve the v3 database privately. Reconcile the snapshot, history, pauses, approvals and staged or published material by work key. If necessary, start a separate older queue with only eligible outstanding instructions. Keep holds and closed keys out of rediscovery. Isolate any work requiring v3 recovery until a compatible worker can finish it. Never lower the schema version manually or overwrite newer decisions with an earlier snapshot.

## Replay the examples

```sh
./tenderctl frontier claim --case C011.11
./tenderctl frontier claim --case P011.15 --out private/check
./tenderctl frontier claim --case all --out private/whole-phase
```

The selectors cover C011.01–25 and P011.01–26. C011.11 runs P011.11 and P011.12 separately. Each case runs in fresh temporary databases, compares observations with an independent expectation, repeats the run and checks a deliberately damaged result. P011.11 races ten submissions before reopening and scheduling the following day. P011.15 exercises stale acknowledgements after reassignment and checks the persisted link to the preceding attempt.

C011.19 runs P011.20. It checks the exact wait limit, reopens the queue a microsecond later and verifies that only the overdue class appears. The control removes the class from a copy of the alert while keeping the input intact.

C011.20 runs P011.21. After a timeout, the next worker attempt reports permanent unavailability. The check reopens the queue past the lease deadline, repeats the submission and checks the stored decision, linked attempts and absence of further claims. The control deletes `decision.reason` from a copy while retaining the fixture and attempt history.

| Pocket | Case | Check and control |
| --- | --- | --- |
| C011.21 | P011.22 | Approve a retry and check its persisted link. Remove the binding and read history again. |
| C011.22 | P011.23 | Pause one tenant during dispatch. Delete that hold in a disposable database and repeat the claim. |
| C011.23 | P011.24 | Count two listing pages and five attachments. Remove the attachment total. |
| C011.24 | P011.25 | Exit a worker process after staging, reclaim its lease and publish once. Duplicate the revision in the report. |
| C011.25 | P011.26 | Compare active and drained states. Remove the terminal count from the final report. |

The default output is `evidence/frontier-claim/P011.nn/frontier-receipt.json`. The temporary runs and outputs provide evidence for independent review. They confer no release approval.
