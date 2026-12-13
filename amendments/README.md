# Discover possible amendments from saved notices and files

Use Python 3.11+ and independently reviewed offline evidence. This reader
compares saved register scans and file observations. Each candidate needs
review. A portal label cannot reopen a tender, and an attachment missing
from a page cannot authorize deletion. No network requests, notifications,
retrieval grants, publication or changes to tender history occur.

## Try a private run

From the repository root, use a new private directory. These helpers build
synthetic HTML and PDF captures on reserved domains. The files include the
underlying policy and transfer evidence.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
from pathlib import Path
import json
from amendments import discover_amendments, validate
from amendments.fixtures import row, stream, file_history

correction = row("HAR-071", "CR-17", title="Harbour lights", body="Revised inspection date")
before = row("HAR-071", title="Harbour lights", body="Repair lights")
after = row("HAR-071", title="Harbour lights", body="Repair  lights")
panel = dict(as_of="2026-04-07T14:00:00Z", files=file_history(), scans=[
    stream("notices", [[after]], [[before]]),
    stream("corrections", [[correction]], [[]])])
decision = discover_amendments(panel)
assert [c["trigger"] for c in decision["candidates"]] == ["new_id", "file_hash"]
assert decision["candidates"][1]["same_url"] and len(decision["cosmetic"]) == 1
assert validate(panel, decision)
with Path("private/changes.json").open("x", encoding="utf-8") as out:
    json.dump(panel, out, sort_keys=True)
PY
./tenderctl amendments discover-amendments --input private/changes.json --out private/run
```

On success read `private/run/amendments-decision.json`. Use private, trusted
directories on a POSIX filesystem supporting hard links. Each file is
created exclusively. Keep credentials, signed URLs, personal data and
unapproved material out of the panel. Reports retain original field text,
citations and static links. Treat the contents as untrusted. Keep source
bytes and reports separately under applicable retention rules.

## Supply evidence

The input is a regular UTF-8 JSON file with unique keys. Both the file and
the sorted JSON encoding with standard spacing must fit in 4 MiB. Supply
UTC `as_of` with seconds and a trailing Z and an array `scans`. At least
one scan or a `files` panel is required. Invalid evidence raises
`ValueError` in Python. A CLI failure returns a nonzero status.

Each scan has a `channel` and a `current` array of one to 16 complete
[C021 adapter panels](../adapter/README.md). Optional `previous` uses the
same format. Each panel contains exactly `identity`, `request` with
operation `listing`, and `capture` including a pinned SHA-256. Each page
needs its own verified directory citation. Include the whole chain
starting at page one. Every continuation must give a same-origin
`rel="next"` anchor with the next `data-page` number and exact next URL.
Supply pages in nondecreasing observation order. The citation must precede
or coincide with observation. Observation, fetch, processing and the
cutoff must be ordered. Complete all previous processing for a source
before any current observation.

Use one distinct route per channel on each source. Preserve the exact
buyer, source, tenant, selector, origin and entry URL across snapshots.
Up to 16 scans, 512 rows per snapshot and 1,024 rows in total are supported.
An explicit `<p>No results</p>` can represent an empty list. A bad link,
missing page, conflicting duplicate or login response fails the read.

* Use `notices` for ordinary notices and any corrections listed alongside
  them. Use `corrections` for a dedicated corrigendum list and `archive`
  for a comparable correction archive. Include both to check for archive
  entries absent from the supplied daily collection.
* Use `newspaper` for a cited clipping carried on a reviewed register.
  Supply its reference in Body. External mentions remain separate.
* Use `cursor` with `previous` to resume. Save
  `checks[i].current.cursor` from the previous result and supply its
  original page panels unchanged. The cursor binds scope, terminal page,
  time, row identities and digest of the entire prior snapshot. The reader
  validates both chains and compares from that boundary, clamped to the new
  last page. It looks back through page one and checks any extended tail.
  `overlap` shows changes of position by stable event ID. The reader has
  no persistent state. Keep earlier scans to investigate historical gaps.

### Supported register columns

Use the adapter's flat HTML table with Tender ID, Title and optional Lot.
The combination of source scope, tender code, exact lot or null, and
corrigendum code or null must identify a single event within the comparison
window. Use distinct panels for different rounds if the publisher reuses
codes. Codes are up to 96 ASCII letters or digits with single internal
hyphens, dots, slashes or underscores. Preserve leading zeros.

| Column | Interpretation |
| --- | --- |
| Corrigendum | A single static same-origin anchor with the exact printed code as its full cell text, required on correction and archive rows. The [C035 reader](../amendment/README.md) checks the corresponding linked board extract. The order itself remains unverified. |
| Body | Up to 16,384 characters of plain notice prose. SHA-256 covers the decoded UTF-8 cell text. Equal sequences of whitespace-delimited words with different spacing are cosmetic. Use a separate reader for layout-sensitive content. |
| Change label | Literal source wording for later classification. |
| Published, Visible, Changed by | UTC seconds with Z, or local YYYY-MM-DDTHH:MM:SS with Timezone explicitly set to UTC or Indian IST (UTC+05:30). Missing clocks stay null. |
| Manifest, Documents | Provide both. Use `complete` or `partial` and up to 64 static attachment anchors with unique stable codes as labels. Use literal `None` for an explicitly empty list. Only a complete later list supports a disappearance. |
| Required | Comma-separated file codes, such as `BOQ,SBD`. A missing required code queues a retry. |

The saved checks retain original column labels, raw cells, coordinates,
page digests and adapter warnings, including unfamiliar column notices for
the additional fields above. Unknown columns are preserved without
inferring changes from them. Compare manifests by exact label and URL.
Only independently confirmed list completeness supports absence claims.

### Optional evidence

* `files` takes a [C047 timeline panel](../versions/README.md) with the
  same `as_of`, `observations` and optional `orders`. Supply full originals,
  transfer receipts and reviewed rights. No reads or downloads are
  accepted. Comparisons use verified bytes within one C047 record.
  A known location is compared with its own last official observation.
  A new location can supply previously unseen content. Mirrors have no
  vote. The output keeps version warnings and any unresolved selection.
  Register and file candidates remain separate until independently linked.
* `syndications` accepts up to 64 reviewed `primary`, `secondary`, `citation`
  triples. Use exact current row references from the two adapter results.
  Each side must be a single new correction on a different source. Buyer,
  tenant, selector, tender, lot, native code, channel, publication, body,
  title, label, requirements and manifest must agree. Compare manifest
  extent and the exact mapping from label to resolved URL. The row,
  column and anchor positions remain available for each source. The
  primary determines the retained candidate identity. The caller confirms
  syndication. Matching words alone cannot authorize a merge.
* `watches` accepts up to 128 distinct `source_key`, `tender`, `lot`,
  `active` objects. An active boolean watch needs an observed parent.
  `outages` accepts up to 128 `source_key`, `start`, `end`, `citation`
  objects. Use UTC intervals including the start and excluding the end.
  No count can be inferred during an outage.

## Interpret a result

Follow candidate references to the checked rows or C047 observations.
Review `warnings`, `reconciliation`, `outages`, and the unsent `queue`.
A reconciliation gap means that an archived correction is absent from
the supplied dedicated daily list for that source. A copy in the general
notices still counts as evidence of the event.

For a register candidate, `first_seen` records the earliest observation of
the identity in the supplied history. `discovered_at` records the earliest
current observation showing the change. Follow `first_seen_reference`
and `discovery_reference` to the respective rows. The discovery row
supplies publication, visibility, acquisition and lag, even when it is a
secondary portal. Lag in seconds uses acquisition minus recorded visibility.
The C035 listing delay uses observation minus visibility. If two rows
are simultaneous, prefer the non-archive row, then the earlier acquisition
and then the lower reference. A first discovery in the archive at least
24 hours after publication is marked as late backfill. A later revision
to a known event keeps its own discovery clock.

An unchanged scan still records its last successful check. No result
certifies complete coverage. Digests check
local consistency. Independently confirm authority, source identities,
permissions, correctness of captures and completeness of each window.

## Verify examples

```sh
python3 -B -m unittest discover -s amendments/tests -v
./tenderctl amendments discover-amendments --case P061.05 --out private/pdf-test
./tenderctl amendments discover-amendments --case C061.10 --out private/pair
./tenderctl amendments discover-amendments --case all --out private/examples
```

Each P061.01 through P061.26 produces one decision under its own directory.
C061.10 runs P061.10 and P061.11. Later C selectors advance by one.
The default output root is `evidence/amendments`. Each example checks
independent expected facts, a specific altered result, and a fresh replay
from serialized input. `validate(observation, decision)` rebuilds each
section to check a saved caller result.
