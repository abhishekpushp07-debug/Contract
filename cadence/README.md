# Simulate a source calendar

Use Python 3.11 or newer on Linux. This local model makes no external requests and never activates an onboarded source or enqueues work. Supply the verified buyer, source ID and tenant from [onboarding](../sources/onboarding.md). Each decision includes their source key. Verify permission separately. A source's advertised refresh interval supplies no evidence of a new notice.

## Try an hour

From the repository root, save this example in `private/hour.json`. Use an owner-controlled directory. Inputs and outputs include the observations you supply.

```json
{
  "source": {"buyer": "quay", "source_id": "panel", "tenant": "coast"},
  "op": "calendar",
  "inputs": {
    "host": "quay.example",
    "hourly_cap": 4,
    "start": "2026-06-01T10:00:00Z",
    "end": "2026-06-01T11:00:00Z",
    "interval_minutes": 15,
    "observations": [
      {"id": "one", "published": "2026-06-01T10:00:00Z", "visible_at": ["2026-06-01T10:12:00Z"]},
      {"id": "two", "published": "2026-06-01", "visible_at": []}
    ]
  }
}
```

```sh
./tenderctl schedule simulate --input private/hour.json --out private/hour-run
```

Inspect `decision.result` in `private/hour-run/cadence-decision.json`. Four checks fall due at 10:00, 10:15, 10:30 and 10:45 UTC. The second can observe item one. Its measured publication lag stays at 12 minutes. Item two has no observed visibility time. Calendar matches assume that a visible notice stays available. A match predicts what the check could see. Only supplied observations establish visibility.

Use `from cadence import simulate` to pass the same JSON object as a Python dictionary. The return value is the decision. Each CLI invocation stages the receipt and `cadence-trace.jsonl` together. Use a new directory for a changed input. An identical repeat checks both existing files byte for byte. The receipt contains the SHA-256 of the exact JSON Lines bytes. Each line records a request, decision or synthetic check. Keep the pair and its original input privately.

## Input conventions

* Use whole-minute timestamps with seconds set to `00` and a known UTC offset such as `Z` or `+05:30`. Durations and counts are whole numbers. Keep times within the supported datetime range. Use 1–128 ASCII letters, digits, dots, underscores and hyphens for IDs, host labels and evidence references. Start with a letter or digit.
* A publication can be a timestamp, a calendar day or null. Supply affirmative observations in `visible_at`. An empty array leaves visibility unknown. Measured lag needs both a minute-precise publication and a first observation. Resolve contradictory clocks before using them.
* `calendar` generates listing jobs at the start and subsequent intervals strictly before the end. It rejects a proposed rate beyond the hourly cap. Prior consumption and outages may push actual simulated starts past the end. Use at most 100,000 proposed jobs. Optional `maintenance` and `previous_starts` work as in `dispatch`.

### Other operations

Keep the source object and replace `op` and `inputs`. See [synthetic examples](fixtures.py) for complete fields.

| Operation | Inputs and interpretation |
| --- | --- |
| `refresh` | Supply `events` with distinct `refreshed_at` times. The median gap estimates the native interval. |
| `frequency` | Supply proposed `polls` with `due_at` times and an `hourly_cap`. Inspect `permitted` and `peak_polls` across rolling hours. Optional processing timestamps never set the rate. |
| `visibility` | Supply `published` and `visible_at` for one item. |
| `traffic` | Supply complete local `hours` with top-of-hour `start` and `arrivals`, using one fixed offset per analysis. Weekday and weekend means use sampled hours only. Month-end totals use the final local calendar day. Bursts require adjacent samples and a rise to at least `factor` times the previous count, using one as the minimum baseline. The default factor is three. |
| `plan` | Map one or more `channels` to their `last_checked` times and positive `interval_minutes`. Ties sort by channel name. An optional amendment `watch` sets positive `priority` only if `risk_confirmed` is true and the `deadline` lies after `as_of` and within `within_minutes`. These due times still need host checks. |
| `health` | Give `monitored_since`, `as_of`, `interval_minutes`, `idle_minutes`, publication times in `publications` and `reads` with `at`, boolean `valid` and opaque `reference`. A valid read stays current through its interval. After it expires, the alert identifies the source and any last good read. Only current coverage can establish idleness. An empty publications array means the observer recorded none in the window. |
| `timing` | Supply `due_at` and `started_at`. Optional `finished_at` enables fetch latency. `processed_at` only checks event order. |
| `headroom` | Supply `capacity`, `interval_minutes` and `demand` counts for equal intervals. A negative result measures excess peak demand. |
| `band` | Supply distinct `observations` as in the calendar. The period spans known samples' first visibility times. Nearest-rank median and 90th percentile exclude unknown lags. The report retains the full count and unknown count. |

### Shared host demand

`dispatch` needs one `host`, its `hourly_cap` and a `jobs` array. Include all demand competing for this budget, including retries and other queues. Separate invocations share no state. Give each job a unique `id`, `due_at`, and `channel` from `listing`, `detail`, `amendment` and `archive`. Optional `priority` defaults to zero. Each point buys one hour of waiting time. Priority changes ordering among eligible jobs only.

* Include previous host starts up to the earliest due time in `previous_starts`. Each start consumes one unit for exactly 60 minutes. A zero cap blocks all jobs. Prior usage must respect the supplied limit.
* Supply `maintenance` windows with inclusive `start` and exclusive `end`. A held job can resume at the end of the last overlapping window.
* Optional `jitter_minutes` bounds the deterministic offset before other holds. The simulation spreads simultaneous jobs across available integer minutes before reusing slots. To stagger worker starts, give each job a `worker` and supply `restart` with `at` and `spread_minutes`. Allow at least one slot per worker. Even after a shared hold, first starts occupy separate minutes.
* `volume` takes a dispatch request in `workload` and an integer `factor` of at least two. It repeats amendment demand only and compares both queues under the same host rules. Leave room for unique numbered suffixes on cloned job IDs. The expanded workload may contain at most 100,000 jobs.

### Restore a previous plan

`versions` takes an ordered `history`, a revision name in `read` and the outstanding `pending` jobs. Every snapshot has a unique `revision`, its immediate `previous` name (null at the root), and positive minute `intervals` by channel. Keep the complete journal. To simulate rollback, set `restore_as` to a fresh revision name. The returned history appends the retrieved settings and records their origin in `restored_from`. Pending amendment IDs, priorities and due times stay intact. Save this history and pending set for the next read. This operation checks the supplied chain locally. Independently authenticate the journal before relying on it.

## Replay and verification

```sh
./tenderctl schedule simulate --case C012.15 --out private/pair
./tenderctl schedule simulate --case all --out private/examples
python3 -B -m unittest discover -s cadence/tests
python3 -B scripts/check_replays.py
```

Selectors cover P012.01–26 and C012.01–25. C012.15 runs P012.15 and P012.16 separately. The default example directory is `evidence/schedule-simulate/P012.nn/`. Each example checks a literal expectation, repeats the calculation and requires a deliberate fault to fail. P012.25 tests restoring a prior cadence with pending amendments. P012.26 adds an hourly `phase_check` with quiet checks, a burst, an observed delay and an unobserved date-only release. The verifier checks the traces against the receipts and the receipts against the aggregate digest. These controlled checks grant no permission or release approval.
