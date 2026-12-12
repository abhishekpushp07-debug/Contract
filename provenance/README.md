# Trace a field back to an observation

Use Python 3.11 or newer and an IANA time-zone database. Work offline with
approved captures. This tool reads caller-supplied extracts and response bytes.
It makes no requests and grants no permission to collect, retain or publish.

## Inspect a deadline

Save the following example as `private/history.json`. The first capture is a
listing with a day only. The second links a local deadline to a different
response from the same fictional publisher.

```json
{
  "record_id": "water-46",
  "observations": [
    {
      "sequence": 1,
      "source_key": "water",
      "url": "https://water.gov.example/notices/46",
      "observed_at": "2026-03-04T11:06:00Z",
      "fetched_at": "2026-03-04T11:07:00Z",
      "processed_at": "2026-03-04T11:09:00Z",
      "body_b64": "ZGVhZGxpbmUgPSAyMDI2LTAzLTMxCg==",
      "parser_version": "reader-A",
      "normalization_version": "mapping-1",
      "fields": [{"name": "deadline", "kind": "time", "raw": "2026-03-31"}]
    },
    {
      "sequence": 2,
      "source_key": "water",
      "url": "https://water.gov.example/details/46",
      "observed_at": "2026-03-05T11:06:00Z",
      "fetched_at": "2026-03-05T11:07:00Z",
      "processed_at": "2026-03-05T11:09:00Z",
      "body_b64": "ZGVhZGxpbmUgPSAyMDI2LTAzLTMxIDE3OjAwIElTVAo=",
      "parser_version": "reader-B",
      "normalization_version": "mapping-2",
      "fields": [{"name": "deadline", "kind": "time", "raw": "2026-03-31 17:00 IST"}]
    }
  ]
}
```

```sh
./tenderctl evidence explain --input private/history.json --out private/history-run
```

Read `private/history-run/field-provenance.json` after exit code zero. Use a fresh
output path each time. The deadline history contains both wordings and their
respective response digests. The day-only entry has no UTC instant. The second
entry gives 11:30 UTC with minute precision.

Use the same input with the Python API. `explain` constructs a fresh report each
time. Save previous observations in a permitted store and include them again
to extend the history.

```python
import json
from pathlib import Path
from provenance import explain, parse_time

panel = json.loads(Path("private/history.json").read_text())
deadline = explain(panel)["fields"]["deadline"]
listing, detail = deadline["observations"]
assert listing["source_time"]["utc"] is None
assert detail["source_time"]["utc"] == "2026-03-31T11:30:00Z"
assert listing["evidence"]["sha256"] != detail["evidence"]["sha256"]
assert parse_time("31 March")["month_day"] == "03-31"
```

## Supply evidence

* Use one record across all its sources. Give each extraction or reparse a
  unique positive integer `sequence`. Supply stable IDs for the record,
  source, fields, tables and events using one to 128 ASCII letters, digits,
  underscores or hyphens. Use the full onboarded tenant key for `source_key`.
  Release IDs may also include dots and plus signs. The caller identifies
  the parser and normalization releases used for each extraction.
* Verify the [source permissions](../rights/README.md) and identity separately.
  Supply the exact static, canonical HTTPS URL for each capture. Keep
  credentials, personal information and signed URLs out of the input. Use
  standard padded base64 of the complete response, up to 32 MiB decoded,
  in a regular UTF-8 JSON file up to 48 MiB. Duplicate members are rejected.
  The optional observation field `sha256` pins the expected lowercase hex
  digest. For example, use the bytes and digest from the same verified
  [HTTP representation](../validators/README.md). The exporter recomputes
  SHA-256 and excludes the body from the private report. Exact extracted
  wording, URLs and citations remain sensitive. Apply retention limits to
  inputs, reports and backups.
* Give each observation at least one named field. Keep the same `kind` across
  observations. Use `text` for literal fields and `time` for dates and times.
  Preserve the original `raw` spelling, including an empty string for a blank.
  Unlocated literals must occur as UTF-8 in the response. For a formatted
  document, attach a positive integer `page` or a `cell` such as
  `{"table":"schedule","row":3,"column":2}`, or both. All indices start at
  one. The caller verifies the extraction and location. A page or cell
  reference allows decoded text to differ from the underlying bytes. The
  exporter checks coordinate structure and does no document parsing.
* Supply pipeline clocks as UTC seconds ending in Z. `observed_at` records
  observation, `fetched_at` records acquisition and `processed_at` records
  processing at or after both. Optional `server_at` supplies the source
  clock sampled at acquisition. Positive `skew_seconds` means the source
  clock was ahead. These clocks never supply a missing issuer deadline.
* Field histories are ordered by observation time and then sequence. Their
  `first_seen` and `last_seen` refer to that field across all supplied
  captures. For an evidenced effective time, add an observation member
  such as `"event":{"id":"extension-2","valid_from":"2026-03-05T08:00:00Z"}`.
  Repeat the same event ID and effective time for republication. The
  `effective_order` list groups dated events by ID and sorts by effective
  time, then lowest sequence. Undated observations stay in field history.
* Review `conflicts` for differing nonblank text, incompatible dates or
  differing resolved instants within an event. Undated observations form
  one group. A date and a clock on that same day can coexist. Ambiguous
  and incomplete readings still need review. No winner is selected.

## Interpret issuer times

`parse_time(raw, default_zone=None)` accepts ISO calendar dates or an English
day and full month, with an optional four-digit year. A time uses 24-hour
`HH:MM` with optional seconds, separated from the date by a space or T.
Time alone lacks a date. An explicit zone can be IST (Asia/Kolkata for
Indian issuers), UTC, Z or a signed offset such as `+05:30` or `UTC+05:30`.
The report retains the zone spelling, origin and precision. Numeric slash
dates are left unresolved. Check `reason` when `utc` is null. Missing time,
missing zone, ambiguous or nonexistent local times, and unsupported formats
do not produce an exact cutoff.

For a reviewed source default use its [sample timezone](../sources/samples.md)
as `default_zone` in Python. In a panel, add a top-level `defaults` object
keyed by source. The example below shows the value of that object. Supply
only approved defaults applicable to the entire panel. An explicit issuer
zone takes precedence.

```json
{
  "water": {
    "name": "UTC",
    "evidence": {
      "kind": "official",
      "source": "Water board time convention, section 2",
      "observed_at": "2026-02-20T08:00:00Z"
    }
  }
}
```

To check elapsed deadlines, add a top-level member such as
`"elapsed_status":{"deadline":"deadline","status":"status","as_of":"2026-03-31T12:00:00Z"}`.
Each elapsed exact deadline that is processed and effective by that time
can yield a separate `closed` inference linked by field and sequence.
Declared status remains in `fields`. An inference concerns its cited
observation only. Check amendments and conflicting records before relying
on any status.

## Replay original examples

```sh
./tenderctl evidence explain --case C019.17 --out private/pair
./tenderctl evidence explain --case P019.26 --out private/audit
./tenderctl evidence explain --case all --out private/replay
python3 -B -m unittest discover -s provenance/tests
```

P019.01 through P019.26 each produce a separate
`evidence/evidence-explain/P019.nn/field-provenance.json` by default.
C019.17 runs both the URL and response digest examples. Later C selectors
shift by one. Each decision checks independent expected facts, fresh and
reversed-input replays, and a deliberate defect. The processing-time
example substitutes the later reparse's processing time for the first.
