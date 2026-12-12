# Coordinate traffic across collection workers

All cooperating workers on one Linux host use **one private SQLite file**, including browser and file pools for different tenants. A worker checks the actual outbound host immediately before every attempted transfer. One writer lock covers the clock, allowance check, reservation, counters and event. Never use separate copies, network filesystems or a different database per pool. Use Python 3.11 or newer with SQLite 3.30 or newer.

These operations are offline. They neither send traffic nor approve collection. The operator supplies the reviewed scope, source evidence and limits. Enforce rights, safe destinations, transport byte bounds and authorization separately. Use synthetic data for trials. Keep all inputs, receipts, the database and its journals outside the website in an owner-controlled directory.

## Start a trial

Save this as `private/plan.json`. The source ID groups tenants under a shared source limit. Each tenant has one buyer, an opaque policy evidence reference and a list of permitted hosts. Match the exact [onboarding identity](../sources/onboarding.md), [document hosts](../sources/navigation.md) and [reviewed request limits](../sources/samples.md). The coordinator computes the same source key and checks scope membership. It cannot establish whether an evidence reference is genuine or current.

```json
{
  "op": "init",
  "plan": {
    "hosts": {
      "docs.example": {"per_minute": 12, "concurrent": 1, "bytes_per_day": 4000000}
    },
    "sources": {
      "port": {
        "per_minute": 6,
        "tenants": {
          "east": {"buyer": "harbour", "per_minute": 2, "evidence": "terms-8", "hosts": ["docs.example"]}
        }
      }
    }
  }
}
```

Save this as `private/request.json`. Give every physical attempt its own globally unique ID.

```json
{
  "op": "admit",
  "worker": "files",
  "job": {
    "id": "plan-8-1",
    "buyer": "harbour",
    "source_id": "port",
    "tenant": "east",
    "kind": "file",
    "url": "https://docs.example/plans/8",
    "max_bytes": 3000000
  }
}
```

Run from the repository root with a fresh database and a new output directory for each operation.

```sh
./tenderctl budget admit --db private/run/shared.sqlite --input private/plan.json --out private/run/01
./tenderctl budget admit --db private/run/shared.sqlite --input private/request.json --out private/run/02
```

After a successful exit, read `budget-decision.json` in the output directory. Its `result` holds the receipt. The SHA-256 digest binds the accompanying `dispatch-ledger.jsonl` to that receipt. This file covers the operation's result only. Read the persistent ledger to see automatic expirations and restores as well. Keep tokens in protected input and receipt files. Database events and JSONL omit them.

## Dispatch lifecycle

Each row gives the JSON fields alongside `op`. Python callers use `from budget import Budget`, initialize once with `Budget(path, plan=plan)`, reopen with `Budget(path)` and use the same method names and arguments. Only controlled tests should supply an aware `clock` callable. Workers use the local UTC clock after taking the lock. Clock regression fails closed.

| Operation | Fields | Effect |
| --- | --- | --- |
| `init` | `plan` | Installs one immutable plan in an empty file. Reinitialization fails. |
| `admit` | `worker`, `job` | Returns `active` with a private token or `pending` with a reason. Only an active receipt permits starting the budgeted attempt. |
| `reserve` | `worker`, `job`, optional `seconds` | Holds one slot and allowance for 1–30 seconds, default 10. A hold can also be denied. |
| `start` | `worker`, `token` | Rechecks all ceilings, including new restrictions. A successful start replaces the hold token with an active token. An expired hold returns to pending. |
| `recover` | `worker`, `token` | Checks a private credential against a still-live hold or transfer. The result has `dispatch=false` and never grants or restarts work. |
| `finish` | `worker`, `token`, `actual_bytes`, optional `outcome`, `retry_after` | Releases the slot, retains the request charge and records bytes, including failed attempts. Outcome defaults to `ok`. Other options are `failed`, `transient` and `redirect`. A Retry-After duration of 1–31,536,000 whole seconds extends the host cooldown. |
| `summary` | None | Returns cumulative suppressed checks and distinct pending counts per class with oldest wait in microseconds. |
| `ledger` | Optional `after` | Up to 100 committed events in order. Pass the last sequence number to continue. |
| `override` | `host`, `per_minute`, `seconds`, `actor`, `reason` | Temporarily lowers a host limit for 1–86,400 seconds. Only one pending change per host is allowed. |
| `rollback` | `host`, `version`, `actor`, `reason` | Ends that specific override early and records a linked restoration. |
| `history` | `host`, optional `after` | Up to 100 linked limit changes. Continue after the last version number. |

To release the example slot, place `{"op":"finish","worker":"files","token":"TOKEN","actual_bytes":2700000}` with the private active token in a new file and submit it with the same database. Never log the token.

* Recheck a pending attempt with the same job and ID. Changing any job field under that ID or spending it twice fails. The worker may change while pending. A denied check increments suppression each time. `remaining` reports unspent rolling host requests. Other applicable constraints may still block dispatch.
* Use `listing`, `detail`, `file`, `archive` or `amendment` for `kind`. Optional boolean `urgent` cannot bypass a ceiling. Optional `due_us` is the original due time in whole Unix microseconds, at or before submission. Otherwise age starts on first submission.
* The default `via` is `direct`. Use `browser` and an opaque `navigation` ID on each individual browser request. For each redirect or retry supply `via` equal to `redirect` or `retry`, a **new ID** and `previous` equal to the preceding attempt's ID. Finish that attempt first with `redirect` or `transient` respectively. A retry retains the URL. Redirects charge their destination host. Linked attempts keep the class and tenant. Only one successor per attempt is accepted.
* Supply a static public HTTPS URL of at most 2,048 characters without credentials, signed parameters, fragments, percent escapes, repeated slashes or traversal. Opaque IDs and codes take 1–128 ASCII letters, digits, periods, underscores or hyphens, starting with a letter or digit. Use lowercase DNS names in the plan. A URL's hostname is case insensitive.
* Keep inputs under 512 KiB and the serialized plan within 500,000 bytes. Each plan mapping accepts 1–256 entries. Numeric limits are positive integers up to 100,000 unless specified otherwise.

## Optional host rules

The rolling 60-second window excludes requests exactly 60 seconds old. Caps apply across the entire host, source and tenant separately. All must permit the request. Concurrent transfers occupy slots until completion. Unspent holds count against capacity until their deadline or conversion. All times below are UTC.

| Field | Meaning |
| --- | --- |
| `per_day` | Up to 10,000,000 starts per calendar day. |
| `bytes_per_day` | Reserve the supplied `max_bytes` on every job at this host. Keep the reservation across midnight. Replace it with actual bytes on the completion day. Both quantities support up to 10¹² bytes. An actual count may be zero. An overrun is recorded in full and marked `exceeded`. Stop reading at the reservation in the transport itself. |
| `burst` | Rolling one-second ceiling, including live holds. Idle time never accumulates extra allowance. |
| `classes` | Map permitted classes to rolling minute caps, for example `{"listing":4,"file":8}`. Their sum must fit the host ceiling. Other classes are disabled. |
| `amendment_reserve` | Subtract this many slots from the ordinary minute allowance. Amendments still count against the shared ceiling. |
| `paths` | Map lowercase path prefixes such as `{"/plans":3}` to rolling minute caps. Every matching prefix applies, ignoring case and respecting slash boundaries. Omit trailing slashes. |
| `maintenance` | Daily block such as `{"utc_minute":0,"duration_minutes":30,"evidence":"hours-8"}`. Start at minute 0–1439, lasting 1–1440 minutes. Blocks may cross midnight. |

## Recovery and rollback

For a temporary reduction, take `result.change.version` from the override receipt. Submit a matching rollback on the same database or let the next operation at or after its deadline restore the previous limit. Both preserve pending jobs, active transfers, live holds, charges and history. Recheck pending jobs normally. Inspect `history` for the restoring actor, reason and predecessor. Actor IDs are assertions by trusted operators.

Before committing a grant, the CLI stages the receipt privately in the output directory. A staging failure rolls back admission, including any conversion of a hold. A process may exit between commit and final publication. Never send traffic on an ambiguous result.

1. Stop the affected worker. Look for `budget-decision.json` in that operation's output folder or under its hidden `.pending/` directory. Treat either receipt as unverified after a failure.
2. In a new protected input file, use `{"op":"recover","worker":"files","token":"TOKEN"}` with the worker and token from the receipt. Use the original database and a fresh output folder. A failed check gives no permission to act. Check the ledger for an expired hold, a replaced token, completion or an uncommitted request.
3. A confirmed hold can lapse. For a confirmed active grant, first establish that no transfer remains in flight. Use `finish` with that worker and token and the actual outcome and byte count. For a transfer that never started, report `failed` and zero bytes. The original request remains charged. Use a new attempt ID for later work. The recovery check itself never issues another token.

Python clients can pass `stage_grant=callback` to `Budget` to durably escrow a private receipt before commit. Raising from the callback aborts the transaction. Never dispatch from the callback. Active grants stay occupied across restarts to prevent overlap. If all copies of an active token are lost, pause dispatch and reconcile externally. Keep the database and its records. Do not clear the slot by rotating databases.

For software rollback, stop new admissions, finish active transfers, let holds lapse and retain a consistent private SQLite backup with all pending work. Resume only with a compatible coordinator using current state. An older snapshot can reissue spent capacity. Event and attempt history accumulate on disk, so monitor storage.

## Replay checks

```sh
./tenderctl budget admit --case P013.18
./tenderctl budget admit --case C013.10 --out private/pair
./tenderctl budget admit --case all --out private/replay
python3 -B -m unittest discover -s budget/tests
```

The default replay root is `evidence/budget-admit`. Each P selector writes one decision and one JSONL ledger under its case ID. C013.10 covers P013.10 and P013.11. Synthetic checks repeat in fresh databases, compare committed events and literal expectations, and challenge the result with a targeted mutation. The parallel cases assign interchangeable worker and job suffixes in lock order for stable replay. The final summary and any history read follow the committed events in the synthetic ledger. Replay checks confer no release authorization.
