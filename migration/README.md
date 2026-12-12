# Rehearse a portal migration

Use Python 3.11+ to compare two offline snapshots for one buyer. The command
produces a private comparison and a preview of discoverable records. It sends
no requests, changes no live traffic or public catalogue, and grants no rights.
Keep approved original files, observations and review evidence in their
permitted stores. This tool preserves links and citations only.

## Check an overlap

From the repository root, run the synthetic example. The second command saves
its input for editing in an owner-controlled directory.

```sh
umask 077
./tenderctl migration reconcile --case P020.15 --out private/example
python3 -B -c 'import json; from migration.fixtures import fixture; print(json.dumps(fixture(15), indent=2))' > private/pair.json
./tenderctl migration reconcile --input private/pair.json --out private/run-1
```

In `private/run-1/migration-comparison.csv`, filter `section` to `opportunities`.
NIT-01/26 has both evidence origins in one row. NIT-02/26 appears once with
status `new_only`. Under `public`, the first invitation retains its legacy BOQ
file alongside the new official link. The `continuity` row counts one verified
overlap, two replacement invitations and zero unresolved legacy invitations.
The addition means exact parity is false.

Try changing the replacement title for the first notice. Save the comparison
in a new directory. The queue identifies a title discrepancy, traffic stays
on the old route and the new invitation remains private until the hold clears.

Use the same input from Python to look up a historical alias.

```python
import json
from pathlib import Path
from migration import predecessor, reconcile, resolve

panel = json.loads(Path("private/pair.json").read_text())
report = reconcile(panel)
original = predecessor(report)["source"]
assert resolve(report, original, "NIT-01/26")["evidence"] == "quay-page-1"
assert report["public"][0]["archive_files"] == ["https://quay.example/archive/1/boq.pdf"]
```

## Prepare a comparison

Use a regular UTF-8 JSON file up to 8 MiB. Use UTC seconds ending in Z and
half-open intervals, including the start and excluding the end. IDs and
evidence references take 1–128 ASCII letters, digits, underscores or hyphens.
Labels use 1–256 printable, trimmed characters. Use canonical static HTTPS
URLs of at most 2,048 characters. Omit credentials, personal details,
temporary links, query strings and document content. Duplicate keys,
unexpected fields, ambiguous scope and repeated observations fail validation.

* Supply `as_of`, the decision clock, and `cutover_at`, the comparison boundary
  at or before it. Include `old` and `new` snapshots, a `mode`, the requested
  whole `new_percent` from 0 to 100 and the proposed separate recovery allowance
  `legacy_slots` from 0 to 1,000,000.
* Each portal has a `source` with the [onboarded](../sources/onboarding.md)
  `buyer`, `source_id` and string `tenant`. Use one buyer and distinct source
  IDs. The `mapping` ID cites each authority assignment independently. Use
  disjoint `base` URL prefixes ending in slash. Supply `status` at the decision
  clock as `up`, `down` or `unknown`. Optional `retired_on` takes precedence
  from the start of that UTC date, in YYYY-MM-DD format.
* Give each portal a `snapshot` with `at`, a `cursor` ID and an `evidence` ID
  for the export. It must precede retirement and be no later than cutover.
  The caller selects comparable exports and confirms their completeness.
  The watermark records both cursors and clocks.
* Each `notices` array holds up to 1,000 distinct invitations. Supply a
  `reference` label including any round suffix, a `title` label, a scoped
  `url`, an observation `evidence` ID, `issued_at`, `seen_at` and up to 64 unique
  `amendments` IDs. Use the same issuer event IDs across both sources. Supply
  one observation per reference per source, with distinct URLs and citations.
  Exact reference matching preserves zeros, spelling and suffixes.
* Each optional portal `review` binds that exact `source` and `base`. Supply
  `ownership` as `publisher` for independently confirmed ownership or `claim`
  for an unsupported assertion. Include the review `evidence` ID, `terms`
  revision ID, `start`, `end` and explicit `collect`, `metadata`, `link` and
  `mirror` booleans. Use a distinct review for the replacement. A current
  publisher review permitting collection, metadata and links is required for
  an active route. Mirror decisions stay separate. Confirm these assertions
  with the [rights review](../rights/README.md) before use.
* Optional `archives` holds up to 1,000 unique old file URLs. Each entry
  supplies its old `reference`, static `url`, check `evidence` ID, `checked_at`
  and boolean `reachable`. Public links require an affirmative portal link
  decision and a current file `review` naming the old `source`, exact `url`,
  `evidence`, `start`, `end` and boolean `link`. A failed check or pre-retirement
  check after retirement keeps the file in private inventory only.
* Optional `release` has `at`, a `notice` label and `evidence`. Optional
  `maintenance` and `gap` each have `start`, `end` and `evidence`. Only the
  declared legacy downtime suppresses a down alert within its window.
  A gap must already have ended and contain no supplied observations.
  The exact backfill window is scheduled only with available legacy capacity.

## Interpret the decision

`candidate` and `shadow` modes preserve the prior public preview. `rollback`
returns traffic to the available prior route and retains both snapshots.
`switch` applies the requested replacement share only after both reviews,
a reachable replacement, nonempty verified legacy coverage, a recovery
allowance and no detection regression. A partial switch also requires an
available prior route. Unroutable traffic is held. With a positive share,
the preview uses verified replacement links and includes new discoveries.

Under `traffic`, `legacy_slots` records the reservation for an approved,
unretired predecessor. A temporary outage or unknown status preserves the
reservation but sets `usable_legacy_slots` to zero. Backfill waits until the
route is available again. Loss of approval or retirement releases the reserve.
A new switch with no effective reserve is held with `no_recovery_budget`.
Retirement also sets `prior_retired`. Use a separate operator plan for a
post-retirement transition. The comparison retains the historical evidence.

Overlap compares titles, issue times and amendment sets. A missing or changed
legacy record enters the queue even if the total counts agree. A blind window
blocks coverage. The latency report subtracts the old median detection lag
from the new median across verified pairs. An empty sample yields null.
New references remain separately identified. The caller verifies that each
reference is unique to one procurement in the chosen buyer and period.

Read the private CSV and sibling `migration-decision.json` after a successful
exit. Import identifiers as text. Formula-like references receive a leading
apostrophe in the CSV display column. `detail_json` retains exact values.
The JSON decision binds the canonical input and CSV bytes by SHA-256.
Existing output must match both files exactly. Keep the private input for
replay. Digests cannot authenticate publisher evidence or freshness. This
simulation takes a fixed snapshot and does no polling, gap discovery,
[queue admission](../frontier/README.md) or [retry dispatch](../retry/README.md).

## Replay the checks

```sh
./tenderctl migration reconcile --case C020.04 --out private/routes
./tenderctl migration reconcile --case all --out private/replays
python3 -B -m unittest discover -s migration/tests
```

P020.01 through P020.26 have individual folders under
`evidence/migration-reconcile` by default. C020.04 runs the predecessor and
replacement cases separately. Later C selectors advance by one P number.
Each synthetic receipt contains its input, expected facts, replay result
and detected defect. The checks reread CSV details, reverse input rows,
and challenge the same assertions with deliberate changes.
