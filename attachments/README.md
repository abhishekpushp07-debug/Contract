# Audit attachment coverage in a private sample

Compare a frozen issuer checklist with reconstructed [lot packs](../packs/README.md).
Operate offline with Python 3.11+, SQLite, time-zone data and a trusted
local POSIX filesystem supporting hard links and directory locks. The audit
makes no network requests. A person must authenticate the publisher, terms,
independent transcription, source identity, clocks, checks and log entries
and verify permission to store and process the evidence.

## Reproduce a ten-file audit

From the repository root, choose fresh private paths. The synthetic sample
includes eight verified downloads. The eighth lacks a current-version
timeline. Two other files are listed as official links only. Two copies have
matching mirror grants.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from attachments.fixtures import exit_example
with Path("private/sample.json").open("x", encoding="utf-8") as stream:
    json.dump(exit_example(), stream, sort_keys=True, ensure_ascii=False)
PY
./tenderctl attachments audit --input private/sample.json --out private/results
python3 -B - <<'PY'
from hashlib import sha256
import json
from pathlib import Path
from attachments import validate, csv_bytes
root = Path("private/results")
source = json.loads(Path("private/sample.json").read_bytes())
record = json.loads((root / "attachment-audit.json").read_bytes())
table = (root / "attachment-audit.csv").read_bytes()
report = record["decision"]
assert validate(source, report)
assert table == csv_bytes(report)
assert sha256(table).hexdigest() == record["csv_sha256"]
metrics = ("declared_files", "downloads", "mirror_grants", "verified_current")
assert [report["counts"][k] for k in metrics] == [10, 8, 2, 7]
print(report["counts"], report["holds"])
PY
```

The CLI places the CSV and one JSON decision in an empty destination.
Read the pair only after a successful exit. It stages complete files, then
links the table and finally the JSON without replacement under a directory
lock. An interrupted run can leave an incomplete directory. Preserve it
separately and choose another destination. The CSV uses UTF-8, CRLF, quoted
cells, empty fields for null or inapplicable facts and sorted-key JSON for
nested values. Text beginning with a non-alphanumeric character receives a
leading apostrophe for spreadsheet safety. Import as text and use the JSON
for exact values, types, evidence and leading zeros.

## Prepare independent data

Use `attachments.audit(panel)` or a regular UTF-8 JSON file with unique
members, at most 4 MiB both on disk and after normal sorted-key JSON encoding.
Supply a nonempty array of at most 32 `samples`, each covering a different
source and tender pair. Freeze the complete array including its order.

```python
from budget.model import digest
panel = dict(samples=samples, sha256=digest(samples))
```

Archive that digest separately. Recomputing it after arbitrary changes
can conceal changes. This consistency check cannot establish trust.
Keep credentials, personal data, signed links and unapproved content out of
inputs. All reports are private. Only the synthetic case output includes
the original input.

Each sample has three fields.

* `pack` is the original C049 input with all supporting material. The
  evaluator rebuilds the pack, requires an effective revision at delivery
  and checks each current row against the manifest from that publication.
  Select the exact lots under review. Withdrawn lots are unsupported.
* `reference` is a separately transcribed issuer checklist. Set `origin` to
  `manual`. Use a plain `citation`, the exact C049 header's `identity`
  (buyer, source_id, source_key, tenant, selector), its scoped `tender_id`,
  the printed `lots` and an `as_of` matching delivery. Record a source
  `family` code, `opened_at`, `closes_at`, `authority_notices` in the sampled
  register, whole `value_inr` and `files`. Supply null for an unknown closing
  time, notice count or value. Use UTC with seconds and a final Z. The
  age clock starts at the reported activation, which can differ from
  publication. One notice defines the small-authority stratum. Value bands
  split at one crore INR. Near-closing means more than zero and at most 24
  hours remaining. These definitions apply to this sample only.
* `collector` names a separate export `citation`, the observed
  `complete_badge` (boolean or null) and `failures`. Each optional entry
  in the latter array records the checklist `id` of a discovery miss,
  `decoder`, `owner` and an error log `citation`. The report groups these
  supplied attributions and checks for inconsistent owners. It cannot
  determine causation or contact an owner.

Supply one to 256 checklist files per tender. Each needs a unique local
`id`, printed `lot`, source `clause`, C041 `role` or null, `mandatory`
boolean, independently established current `version` label or null,
`access` (`public`, `office`, `restricted` or `unknown`) and `locator`.
Use `attachments.locator(url)` on the exact static issuer URL. For a named
item with no URL, use `attachments.clause_locator(source_sha256, page,
line, clause)` from the original notice bytes and one-based coordinates.
Other forms of unlocated evidence are outside this profile. The locator
must be unique within each lot. Use an alphanumeric initial followed by
letters, digits, hyphens, dots or underscores for codes and local IDs.
Use plain citations without links or credentials.

For a dated replacement, add both `replacement_visible_at` and the exact
`replacement_label` from the document register, including the expected
version as a separate word. Lag ends at the first matching source
observation of that label on the verified current reference. Earlier
captures of a shared URL alone cannot establish that date. Broken-link age
spans the first and last recorded HTTP 404 after the most recent success.

## Interpret the results

The [document baseline](../audit/README.md) compares public mentions by
tender, lot and locator within each source. The listing may describe a
restricted or office-only item. Its presence confers no file access.
One unmatched occurrence in a sibling lot paired with one absent
expectation is a misassignment. Ambiguous surpluses stay in
`collector_only` and cannot supply retrieval credit.

* `expected` counts scoped checklist rows. `declared_files` counts distinct
  locators within each source and tender. `discovered` counts matched
  checklist rows and `occurrences` counts their individual source mentions.
  `physical_files` counts distinct SHA-256 values of verified public receipts.
* `downloads` counts matched public references with a verified receipt,
  even if a later attempt failed. `mirror_grants` requires both policy
  layers to allow mirroring at generation and delivery on such a receipt.
  `archive_eligible` also requires the pack's continuous custody, safety
  and delivery checks. These counts convey no permission to republish.
  `link_only` counts explicitly link-only references with an official link.
  Office-only references keep the route and source coordinate. The public
  binary gap stays null where no public copy is expected.
* `pack_verified_current` preserves the pack's own result. The stricter
  `verified_current` or `correct` count also requires a matching public
  receipt, declared role and independently known current version.
  `version_denominator` includes every supplied version expectation,
  even when discovery or retrieval failed. Unknown versions earn no credit.
* `strata` retains counts by source, tenant, family, age, value band, role,
  closing window, authority size, access and lot. Use the full source key
  for exact tenant identity. The Wilson interval is illustrative for
  discovery among sampled references. Clustering and selection prevent
  extrapolation. `sample_size` counts tender snapshots.
* `misses` and `holds` preserve affected scopes and reasons. Complete
  badges with unresolved mandatory items fail the release check. A hold
  concerns the named document route only. An empty hold list grants no
  release or live coverage claim.

## Regression checks

```sh
python3 -B -m unittest discover -s attachments/tests -v
./tenderctl attachments audit --case P050.15 --out private/versions
./tenderctl attachments audit --case C050.11 --out private/reference
./tenderctl attachments audit --case all --out private/audits
```

By default each case writes a pair under
`evidence/attachments-audit/P050.nn/`. C050.11 selects P050.11 and P050.12.
Later C selectors select the next P number. The case record includes the
synthetic fixture, expected facts, specific rejected alteration and replay
after sorted JSON serialization.
