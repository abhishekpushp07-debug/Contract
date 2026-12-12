# Check an offline HTTP history

Use Python 3.11 or later. This tool processes supplied GET exchanges. It makes
no requests, resolves no hosts and issues no permissions. It leaves the
website, queues and network client unchanged.

## Try a revision

Save this synthetic sequence as `private/trial.json`. The base64 values decode
to the three bytes `NIT` and `BOQ`. The middle check confirms the original
body. The last one supplies a different body.

```json
{
  "resources": [
    {"source_key":"ferry","url":"https://bids.example/notice","mime":"text/plain","recheck":true,"retain":true}
  ],
  "freshness_seconds": 3600,
  "full_seconds": 86400,
  "diagnostics": true,
  "steps": [
    {
      "source_key":"ferry","url":"https://bids.example/notice",
      "checked_at":"2026-04-01T00:00:00Z","status":200,
      "headers":{"Content-Type":"text/plain","Content-Length":"3","ETag":"\"1\""},
      "body_b64":"TklU","published_at":"2026-03-31T18:00:00Z"
    },
    {
      "source_key":"ferry","url":"https://bids.example/notice",
      "checked_at":"2026-04-01T01:00:00Z","status":304,
      "conditional":{"If-None-Match":"\"1\""},"headers":{"ETag":"\"1\""}
    },
    {
      "source_key":"ferry","url":"https://bids.example/notice",
      "checked_at":"2026-04-01T02:00:00Z","status":200,
      "conditional":{"If-None-Match":"\"1\""},
      "headers":{"Content-Type":"text/plain","Content-Length":"3","ETag":"\"2\""},
      "body_b64":"Qk9R"
    }
  ],
  "as_of":"2026-04-01T02:00:00Z"
}
```

```sh
./tenderctl http revalidate --input private/trial.json --out private/run-1
```

Read `private/run-1/representation-history.json` after exit code zero. Look for
three `checks` with results `stored`, `reused` and `changed`. The first two
`current_sha256` values match. The one representation has two `versions`.
Compare the timestamps in each accepted check. The successful 304 advances
`checked_at` and leaves `full_at` and `published_at` unchanged. A changed
observation without publication evidence gets a null publication time.

Use a fresh output path for each input file. A nonzero exit means invalid
input or an unsuccessful run. Valid histories can contain failed transfers.
Read the individual results and `next` plans before acting.

## Connect private observations

Build `resources` from the trusted caller's current review. Supply one entry per
exact [Frontier](../frontier/README.md) source key and canonical static public
HTTPS URL. Use the complete onboarded buyer, source and tenant identity. Match
the effective URL, MIME type and resource to the approved evidence. For each
resource, derive `recheck` from the current permission for retrieval and
`retain` from the separate permission to retain. Require both before
accepting a body. Reject unknown combinations. Never derive these flags from a
response or untrusted submission.

The operator must verify the [source rights](../rights/README.md), policy
revision, job lease and [network route](../network/README.md) separately.
Start a new store when any permission, scope or retention period changes.
A plan for a full or conditional check has no authority to dispatch one.
This offline rehearsal does not change the live client's supported statuses.

Use the same JSON object with `validators.revalidate(panel)`. For incremental
use, import `ValidatorStore`. Supply actual request headers and bytes from the
caller. The following example uses the synthetic JSON above.

```python
import json
from pathlib import Path
from validators import ValidatorStore

panel = json.loads(Path("private/trial.json").read_text())
store = ValidatorStore(panel["resources"])
target = dict(source_key="ferry", url="https://bids.example/notice")
first, second, third = panel["steps"]
event = store.observe(**target, checked_at=first["checked_at"], status=200,
                      headers=first["headers"], body=b"NIT",
                      published_at=first["published_at"])
plan = store.plan(**target, at=second["checked_at"])
assert plan["conditional"] == second["conditional"]
assert store.observe(**second)["result"] == "reused"
store.observe(**target, checked_at=third["checked_at"], status=200,
              headers=third["headers"], body=b"BOQ", conditional=third["conditional"])
key = event["key"]
assert store.read(key, event["current_sha256"]) == b"NIT"
assert store.read(key) == b"BOQ"
history = store.report(panel["as_of"], diagnostics=True)
assert history["representations"][0]["byte_revision_count"] == 2
assert history["estimated_avoided_body_bytes"] == 3
```

Use one serial store per session. It retains approved versions and check
history in memory until discarded. Each read verifies the stored digest.
The report contains metadata, validators and references without response
bodies. A report cannot restore the cache. To restart, replay permitted
observations or begin empty and require a full check. Respect the source's
retention period for memory, reports, backups and caller inputs. Use synthetic
data when rehearsing restricted responses. The CLI cannot remove material
already written in its input file. Keep real material that forbids storage
out of files and logs. Do not supply credentials or signed URLs.

## Interpret the result

* Provide every public negotiation field in `request`. Supported fields are
  `Accept`, `Accept-Language` and `Accept-Encoding`. Omitted means absent.
  The representation key binds the source, URL and all of those supplied
  values even without Vary. Names are case-insensitive. Values stay exact.
  A changed Vary selection retires incompatible sibling validators. An
  unexpected change on a 304 requires a full check.
* Supply `conditional` separately with the exact validators actually sent.
  An omitted map means unconditional. For a 304 the map must match the
  nonempty plan, including both validators if present. Contradictory tags,
  dates, types, lengths, a body on a 304 or an unavailable predecessor prevent
  reuse. A 304 without Content-Length preserves the verified length. A missing
  validator on a new 200 clears that validator. Unconditional complete 200
  responses still compare by SHA-256.
* `next.due` becomes true at the deadline. The default local ceiling is
  3,600 seconds. Age, Date, max-age, s-maxage, no-cache and Expires can
  shorten freshness. For max-age and s-maxage use the shorter limit.
  The default full interval is 86,400 seconds from the last verified full
  body. A 304 cannot reset it. Set either option to a positive integer of
  at most 30 days in seconds. Future server dates cannot extend either limit.
  All caller clocks are UTC seconds with a trailing Z in chronological order.
  Use canonical HTTP dates in GMT. Publication is supplied independently.
* An error, incomplete transfer, empty body or class mismatch leaves the
  last verified bytes accessible for historical reads. Treat that selection
  as stale. Recovery requires a complete unconditional response. An orphan
  304 requests a full recheck only if permitted. A blocked plan takes
  precedence over `due`.
* A denied retention flag, no-store, private, ambiguous cache policy, Set-Cookie,
  wildcard Vary or unsupported Vary dimension excludes the exchange. Only
  status, crawler time and exclusion result remain for that check. Existing
  approved history is kept stale and cannot supply conditional headers.
* Supply complete, identity-encoded bodies up to 32 MiB with decimal
  Content-Length and a matching Content-Type. The class check recognizes
  UTF-8 plain text, common UTF-8 HTML starts and PDF header and EOF markers.
  For `application/vnd.ms-excel`, supply a UTF-8 SpreadsheetML 2003 XML
  workbook with a table in a named worksheet. The class check rejects DTDs,
  XML deeper than 64 elements, binary XLS and zipped XLSX. It does not
  evaluate cells, parse a PDF or certify the content of a notice. Range,
  compressed and chunked transfers are unsupported. Use standard padded
  base64 in JSON. The CLI accepts a regular input file up to 48 MiB.
  Header maps accept up to 100 unique fields and 32,768 total name and
  value bytes. Omit framing whitespace. Reject duplicate fields and
  control characters. Bound session length to available memory.

## Inspect diagnostics

Set `"diagnostics": true` in the JSON passed to `--input` or
`revalidate(panel)`, or call `store.report(as_of, diagnostics=True)`. Omitting
the flag keeps the original report format. The flag only changes the report.

* Each representation's `byte_revision_count` counts distinct verified
  SHA-256 digests. A new digest at the same URL adds a capture to `versions`
  with its size, MIME type and first observation time. Returning to a known
  digest keeps the earlier capture. Every full check records its own time.
* Compare the last two accepted responses for the same representation.
  When both have ETags, a full check marks `etag_changed_same_bytes` for a
  changed tag with identical bytes. A repeated tag with different bytes adds
  `validator_conflict` alongside the previous and current hashes. Inspect
  `strength` before drawing conclusions. A weak tag can legitimately identify
  different byte sequences. The complete verified body still becomes current.
* Each successful 304 credits the verified predecessor's size to
  `estimated_avoided_body_bytes`. The top-level field sums those estimates.
  The example above avoids three body bytes. Headers, transport overhead and
  compression are outside this estimate. Failed checks and all 200s earn zero.
* `stale_by_source` lists cached representations due for another check at
  `as_of`. Match each `key` to its representation for the request fields.
  `expired` means the freshness deadline arrived. `periodic` means a full
  response is due. `recovery` includes failures before expiry, so
  `overdue_seconds` can be zero. A resource without verified bytes has no
  cached copy to flag. A successful check under another source cannot clear it.

## Replay the cases

```sh
./tenderctl http revalidate --case C015.01 --out private/pair
./tenderctl http revalidate --case P015.23 --out private/workbook
./tenderctl http revalidate --case all --out private/history
python3 -B -m unittest discover -s validators/tests
```

C015.01 runs P015.01 and P015.02 separately. C015.02 through C015.25 map to
P015.03 through P015.26. Each original produces
`evidence/http-revalidate/P015.nn/representation-history.json` by default.
A compact synthetic recipe regenerates the input bytes. Each check compares
observations with independent expected facts, runs a fresh replay and tests
a deliberate error. P015.22 through P015.26 include diagnostics. P015.24
uses a 4 MB body (4,000,000 bytes). P015.26 uses two sources sharing one
URL so the fresh copy and the overdue copy can be inspected together.
