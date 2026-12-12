# Reconcile saved listing pages

Use Python 3.11+ from the repository root. This check covers one cited
source, tenant, selector and UTC issue-date interval. It reads normalized
public listing transcripts supplied by the caller. It makes no requests,
grants no access, and cannot establish live coverage, withdrawals or rights
to collect, retain or publish. Review those separately. Keep transcripts,
original captures and reports private.

## Run the capped-window exercise

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from pages.fixtures import partitioned

journal = partitioned(days=5, each=80, limit=100)
for name, count in (("partial", 4), ("full", 5)):
    with Path(f"private/{name}.json").open("x", encoding="utf-8") as stream:
        json.dump(dict(journal, partitions=journal["partitions"][:count]), stream)
PY
./tenderctl pages reconcile --input private/partial.json --out private/check-4
./tenderctl pages reconcile --input private/full.json --out private/check-5
```

Inspect `listing-partition.json` in each destination. The parent advertises
400 notices but exposes only 100. Four verified days yield 320 distinct IDs
and an uncovered day. With five days, `distinct` reaches 400, `complete`
becomes true and `proof` contains the five page receipts. The capped
parent itself remains incomplete. A successful CLI exit means a report
was written. Use fresh private destinations on a local filesystem with
hard links. Competing writers cannot replace a published report.

## Prepare another journal

The Python entry point is `from pages import reconcile`, then
`decision = reconcile(journal)`. Supply the same JSON object to the CLI.
Here is a one-page synthetic example with literal caller data.

```python
from pages import reconcile
from pages.evidence import digest
from sources.onboarding import evaluate

when = "2026-05-01T12:00:00Z"
scope = dict(buyer="pier", source_id="board", tenant="port", selector="works")
route = dict(scope, url="https://port.example/listing")
citation = dict(kind="official", observed_at=when, source="Synthetic official directory")
identity = dict(candidates=[dict(route, display_name="Port board")],
                links=[dict(route, evidence=citation)])
key = evaluate(identity)["profiles"][0]["source_key"]
body = dict(access="public", start="2026-04-01", through="2026-04-30",
            partition_by="issue_date", snapshot="edition-42", status="all",
            order="oldest", total=1, cap=250, base=0, number=0, size=50,
            terminal=True, mode="number", token=None, next_token=None,
            rows=[dict(id="007", title="Pier survey", issued="2026-04-21T09:00:00Z")])
page = dict(source_key=key, url=route["url"], observed_at=when, fetched_at=when,
            processed_at=when, body=body, sha256=digest(body))
journal = dict(identity=identity, request=dict(scope, operation="listing"), window=[page])
decision = reconcile(journal)
assert decision["complete"] and decision["canonical_ids"] == ["007"]
```

Use the [adapter identity and clocks](../adapter/README.md) with one
candidate and one exact official citation. The adapter checks those fields
and reads canonical UTF-8 JSON bytes through the transcript reader.
`sha256` binds the normalized body using Python
`json.dumps(body, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()`.
Keep the original source evidence independently. A matching digest detects
transcript changes but cannot authenticate the source, the transcription,
the snapshot or its advertised totals.

* `window` holds ordered captures for the parent query. Each optional
  `partitions` entry is a separate list of captures for a proper subinterval.
  All captures use the same cited endpoint. Input is a regular UTF-8 JSON
  file up to 4 MiB, without duplicate keys. Limit each body to 512 KiB and
  each journal to 512 captures, 366 partitions and 366 days per interval.
* Each body records inclusive `start` and `through` calendar dates. Reported
  intervals include `start` and exclude `end`. Use `partition_by="issue_date"`
  only with evidence of that filter. Null disables splitting. A cap on a
  single day remains unresolved. The daily schedule is an offline proposal.
* Record `total` as a whole count, a lower bound like `"100+"`, or null.
  Supply `cap` as a positive integer, `"none"` for a verified absence of a cap,
  or null. Use `status` for the actual filter on each page, either `"all"`,
  `"open"` or null. The requested scope is all statuses. Give a stable public
  snapshot label or null. Unknowns here withhold completion.
* `base` is 0 or 1. Advance `number` consecutively from the base. `size` is
  the selected upper bound from 1 to 1000. `terminal` records an explicit
  end signal. Use `mode="number"` with null tokens, or `mode="cursor"`
  with safe opaque labels for incoming and outgoing cursors. The first
  input and final output tokens are null. Only token digests enter the
  caller report. Never supply credentials, signed URLs or restricted data.
* Supply actual trimmed native IDs and titles, up to 128 and 500 printable
  characters respectively, with issue times in UTC to the second. Rows must
  follow `newest` or `oldest` order, then ascending native ID as literal text.
  This format assumes one ID per notice across a snapshot. Unsupported
  layouts, ambiguous IDs and unavailable controls require separate review.

## Interpret gaps and resume

Inspect `warnings`, `gaps` and the individual page evidence before using
a count. Page fingerprints hash the ordered IDs independently of page
numbers. A repeated page, token loop or cursor reset retains the offending
boundary and stops admission. `unprocessed` counts subsequent captures.
Order changes, duplicate IDs within a query, unsupported filters and
empty intermediate pages prevent verification. Each complete segment
retains the ordered first and last IDs, fingerprints and body digests.

A split must cover every requested day with independently complete queries
in the same snapshot. Adjacent queries can overlap. Shared days must have
identical ID sets, and repeated IDs must agree on title and issue time.
The union must reproduce the parent's observed prefix and exact count.
The parent contributes no additional IDs. A shortfall is relative to the
reported number. A zero shortfall alone cannot close a gap.

Optional `previous` holds up to two earlier scans of the same interval,
oldest first. Supply a fresh full `window` starting from the base after
an insertion. Review `changes` for earlier IDs that disappeared or were
recovered after a missed boundary. Partial data from different snapshots
never fills a gap. A disappearance cannot prove cancellation.

For an uncertain checkpoint, supply `checkpoint` with the claimed `page`
and a `tests` list of later, independent captures of earlier pages.
`window.resume` recommends repeating the last matching boundary in a
continuous prefix. A changed boundary requires a restart at the base.
The checkpoint itself cannot certify completion.

## Replay synthetic cases

```sh
python3 -B -m unittest discover -s pages/tests
./tenderctl pages reconcile --case C028.05 --out private/order-cases
./tenderctl pages reconcile --case all --out private/listing-checks
```

C028.05 runs P028.05 and P028.06. Each P case writes its own
`P028.nn/listing-partition.json`, verifies independent expectations,
repeats from serialized input and rejects a targeted defect. The case
files include their synthetic fixtures. Caller reports omit the input body.
