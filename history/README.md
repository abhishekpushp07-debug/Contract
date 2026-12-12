# Import archive pages alongside scheduled scans

Use Python 3.11 or newer with SQLite. This local tool consumes observations for one buyer, source and tenant. It makes no external requests. The receipt describes the supplied history and a simulated schedule. It cannot verify a publisher's assertions, grant collection permission, reserve real host capacity or approve a public coverage claim.

## Try a private import

Save this synthetic example as `private/import.json` in an owner-controlled directory. It covers one UTC day with one notice, a repeated final read and an extension arriving between live scans.

```json
{
  "source": {"buyer": "pier", "source_id": "public-board", "tenant": "estuary"},
  "plan": {
    "cutoff": "2026-07-01", "end": "2026-07-02", "as_of": "2026-07-02",
    "retention_days": 90, "partition_days": 1, "byte_limit": 1024
  },
  "observations": [{
    "start": "2026-07-01", "end": "2026-07-02", "reported": 1, "page_count": 1,
    "attempts": [
      {"page": 1, "bytes": 240, "evidence": "first",
       "rows": [{"id": "bridge", "published": "2026-07-01", "revision": 1, "kind": "notice"}]},
      {"page": 1, "bytes": 242, "evidence": "repeat",
       "rows": [{"id": "bridge", "published": "2026-07-01", "revision": 1, "kind": "notice"}]}
    ]
  }],
  "schedule": {
    "first_scan": "2026-07-02T00:00:00Z", "interval_minutes": 10, "lookback_minutes": 30,
    "total_slots": 3, "live_slots": 2, "archive_workers": 2,
    "changes": [
      {"visible_at": "2026-07-02T00:05:00Z", "changed_at": "2026-07-02T00:02:00Z",
       "row": {"id": "bridge", "published": "2026-07-01", "revision": 2,
               "kind": "extension", "deadline": "2026-07-20T12:00:00Z"}}
    ]
  }
}
```

From the repository root, run the CLI with a new output directory.

```sh
./tenderctl history import --input private/import.json --out private/run-1
```

Read `private/run-1/window-receipt.json` after a successful exit. Expect one tender with two revisions, an extension in the 00:10 scan, a cursor of 1, 482 archive bytes charged and no gaps. The Python API `from history import import_history` accepts the same object and returns the receipt. Each invocation starts empty. To simulate resumption, preserve the original input, append attempts and replay the entire journal. Only the caller's input and the written receipt survive process exit.

Keep both files private. The receipt contains supplied identifiers, dates and evidence references. Use trusted local paths, UTF-8 JSON under 16 MiB and opaque identifiers of 1–128 ASCII letters, digits, dots, underscores or hyphens, starting with a letter or digit. Duplicate keys and unexpected fields fail validation. Counts are whole numbers through 2,147,483,647.

## Plan and supply evidence

* Use UTC calendar dates `YYYY-MM-DD`. A window includes its start and excludes its end. The plan starts at the later of `cutoff` and `as_of` minus `retention_days`. Its end cannot exceed `as_of`. The retention rule applies to the caller's fixed snapshot. Supply an empty `observations` list first to inspect the plan and its gaps.
* The planner advances by `partition_days`. Optional `overlap_days` moves only the query start backward, by less than a partition. Overlap stops at the cutoff, permitted horizon and any unavailable interval. List unsupported ranges under `unavailable` as objects with `start` and `end`. Their counts stay unknown. With `inclusive_midnight: true`, a portal's extra midnight row belongs to the next window. Supply `reported` for the retained query interval, including overlap and excluding that next midnight.
* Optional `id_range` with integers `first`, `after` and `step` partitions each supported interval into half-open numeric ID ranges. Include `first_id` in each observation. Use canonical unsigned decimal strings in strictly increasing order within and across pages of each range. The checkpoint records the last committed ID.
* Each observation names a planned `start`, `end` and `reported` distinct ID count. With a positive `portal_cap`, a count at or above the cap requires splitting. Give the parent count alone, then observations for each half, dividing after half the days rounded down. Each child must verify independently and the unique ID union must reconcile. A capped single day remains unverified.
* For uncapped reads provide a positive `page_count` and ordered `attempts`. Each has a one-based `page`, positive `bytes`, a unique `evidence` reference and ordered `rows`. The local model trusts supplied byte costs, counts and evidence references. All admitted reads consume the partition's `byte_limit`, including retries. The first over-budget attempt defers further work in that partition.
* A row needs an `id`, positive integer `revision`, `kind` of `notice`, `extension` or `amendment`, and `published`. Supply a month, date or full timestamp with known offset. Optional `deadline` uses a timestamp. A month stays month-precise. Partial overlap with an uncertain publication month withholds completion. Consistent copies link to one revision. Conflicting data for the same ID and revision fails. A tender stays `archive_only` until a live observation is admitted.

## Checkpoints and gaps

Rows, page marker and contiguous cursor commit in the same local SQLite transaction. To model interruption after staging, add `"crash": true` on a new page. The worker rolls back that page and any new revisions. Resume on the last contiguous page, or page 1 if none committed. After a clean stop, put `"restart": true` on the resumed read.

Supply independent repeat observations with distinct evidence references to validate boundaries. Changed ordered rows trigger a recheck and stop further attempts in that partition. A successful final repeat after all page markers is mandatory, even for an empty result. Missing markers, differing counts and unsupported intervals appear in `gaps`. The `predecessor` field links zero-based partition indices. The coverage read follows that chain and withholds `approved` when the plan is empty or any partition is incomplete. Committed partial data can still appear in `tenders`. A successful CLI exit means the receipt was written.

## Model live pressure

The optional `schedule` uses exact minutes with known UTC offsets. Set `first_scan` on or after `as_of`. Each scan reserves slots 1 through `live_slots` exclusively for live changes. Ordered archive attempts use the remaining slots, up to `archive_workers`. Each worker can run one attempt per interval. This deterministic simulation serializes commits. It models neither network duration nor cross-process locking.

Each change supplies `visible_at` and a `row`. For edits supply `changed_at` to search by edit time independently of publication. An exact publication time must be at or before the edit, and the edit at or before visibility. Day and month values only establish possible time ranges. A check looks back one interval plus `lookback_minutes`. The first eligible live sighting of each ID and revision enters the queue in visibility order, including promotions of archive-only records. Deferred changes remain queued. Identical sightings of pending or admitted revisions consume no additional slots. The `skipped_live` count includes these duplicates and ineligible sightings. A conflicting revision fails even when a later sighting falls outside the lookback. The optional top-level `throughput` object takes `backlog`, positive `completed`, `from_at`, `through_at` and `processed_at`. The drain estimate uses the observed interval alone.

The [frontier](../frontier/README.md), [cadence](../cadence/README.md) and [budget](../budget/README.md) tools cover persistent work, scheduling and host admission separately. This model shares their source identity and time conventions. It never issues a lease or sends a request through those tools.

## Replay the synthetic checks

```sh
./tenderctl history import --case P018.07 --out private/flood
./tenderctl history import --case C018.09 --out private/resume
./tenderctl history import --case all --out private/examples
python3 -B -m unittest discover -s history/tests
```

The flood trial admits a new notice and a deadline extension at the next scheduled check while 100 archive pages are being imported. The paired checkpoint trial runs P018.09 and P018.10 separately. Each original case produces one receipt containing its fixture, input digest, expected facts, decision, replay and detected mutation.
