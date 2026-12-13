# Audit a bid packet offline

Use `completeness.compare_manifest(truth, published)` to compare a manually
enumerated issuer checklist with private observations of an exported product.
A missing current BOQ can leave nine accessible files and no complete packet.
All figures apply only to these tender and lot snapshots. The report checks
internal consistency. Authenticate the publisher, timestamps, manual evidence,
inspection permissions and mirror terms independently. No live check, access
grant, national estimate or release authorization follows from this audit.

## Reproduce a revision gap

Run at the repository root on Linux with Python 3.11+ and a trusted local
filesystem supporting hard links. Choose new private paths. The example uses
invented files and keeps a working link to the superseded BOQ.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from completeness import compare_manifest
from completeness.examples import exit_example

request = exit_example()
assert compare_manifest(**request)["packs"]["complete"] == 1
rows = request["published"]["rows"]
rows.remove(next(r for r in rows if r["id"] == "BOQ" and r["version"] == "V2"))
with open("private/packet.json", "x", encoding="utf-8") as out:
    json.dump(request, out, sort_keys=True)
PY
./tenderctl completeness compare-manifest --input private/packet.json --out private/packet-audit
python3 -B - <<'PY'
import json
from pathlib import Path
from completeness import validate

data = json.loads(Path("private/packet.json").read_bytes())
result = json.loads(Path("private/packet-audit/completeness-decision.json").read_bytes())
assert validate(data, result)
assert (result["files"]["present"], result["files"]["expected"]) == (9, 10)
assert (result["packs"]["complete"], result["packs"]["expected"]) == (0, 1)
print(result["critical_gaps"])
PY
```

## Supply evidence

Use one regular UTF-8 JSON file with unique keys. Both the input and its
sorted-key JSON encoding must fit 1 MiB. Keep credentials, personal data,
signed links and any material outside your inspection rights out of the
input. The CLI writes a new private 0600 decision and rejects symlinks
and concurrent replacement. Only synthetic case receipts include the input.
Keep original evidence and independent digests securely. Treat all labels
as untrusted text.

The input has `truth` and `published`. Both require exactly the same `scope`
and `as_of`. Give the scope a `tenant`, `source_id`, named `buyer` and static
HTTPS issuer `route`. Use UTC with whole seconds and a final Z except for
explicit local expiry times. Use opaque alphanumeric identifiers starting
with a letter or digit, up to 80 characters, with dots, underscores or
hyphens after the initial character. Use the named labels accepted by
[the scope register](../registry/README.md).

* Give `truth` an `inspection_review` with `reference`, `effect="allow"`,
  `since` and `until` for lawful offline processing of the supplied material.
  The review must cover the audit instant. Review windows include their
  beginning and exclude their end. Verify current permission separately.
  Optional `sample` takes a [frozen frame and seed](../sampling/README.md).
  The auditor reruns the draw and checks the tenant, buyer, publisher route
  and issuer observation day in IST against selected development units.
  This check cannot establish that the tender was published that day.
* Give `truth.packets` one to 32 distinct `tender_id` and `lot` pairs. Each
  must supply `origin="manual"`, a `manifest`, `total` and `files`. The
  manifest has a `kind` of `register`, `screenshot` or `notice`, an independent
  `reference`, `observed_at` and the original's lowercase SHA-256 in `sha256`.
  This is an externally retained citation. The auditor cannot reconstruct a
  screenshot or verify its transcription. The total counts distinct current
  entries including gated items, up to 128. Use null for an open-ended list.
* Each file has a unique `id`, printed `label`, Boolean `critical` and one
  to 16 `versions`. The reader matches whole issuer headings using the
  [document labels](../documents/README.md) plus headings such as
  “Standard bid contract booklet”, “Priced schedule”, “Drawing R2” and
  “Annexure F”. Unrecognized labels stay UNKNOWN. This classifies headings
  only. Check that the declared role agrees with the contents separately.
* Each version needs a distinct `version`, `replaces` (null initially, then
  the preceding identifier), strictly increasing `effective_at`, `name`,
  same-origin static HTTPS `url` or null, `access` of `public`, `gated` or
  `unknown`, a `link` decision of `allow`, `deny` or `unknown`, and `mirror`.
  Use a null version for a single unknown edition. The latest effective
  revision wins even across renames. Current URLs must be unique per packet.
  A gated file can specify `gate` of `login`, `fee` or `unknown`.
* Supply `bytes` and lowercase `sha256` where declared. A replacement needs
  an official hash for credit. A null mirror review confers no copy credit.
  Otherwise give `effect` of `allow`, `deny` or `unknown`, `reference`, `since`,
  `until` and the exact reviewed `sha256`. Optional `expires_at` uses seconds
  with Z or an explicit offset such as +05:30. A cited issuer removal needs
  `removed` with `at` and `reference`. An HTTP failure alone cannot establish
  who removed a file. Expiry and removal affect the issuer link. A copy
  requires its own independent, current and unrevoked review.
* A ZIP needs a nonempty `members` index for credit. Supply up to 100
  entries with distinct `id`, exact relative `path`, `label`, Boolean
  `critical` and optional `bytes` and `sha256`. See
  `completeness.examples.fixture(22)` for a corrupt fourth member.
* Give `published` a separate export `reference` and up to 512 `rows`.
  Repeat `tender_id`, `lot`, `id`, `version` and issuer `url` exactly.
  Missing rows remain gaps. Duplicates, detached locators and out-of-scope
  rows fail validation. Old and future revisions are excluded explicitly.
  Optional `source` and `copy` checks each require a `reference`, HTTP
  `status`, `checked_at` and, for credit, a complete HTTP 200 `body_b64`
  in padded standard base64. A check must coincide with the audit second.
  Optional `issue` contains a missing-file `reference`, `opened_at` and
  `scheduled_at` or null. Closure needs a later successful check of that
  version matching the issuer digest. A scheduled retry alone stays open.

## Interpret counts and holds

`files.expected` counts public current downloads. `files.present` credits
each at most once. Source links and authorized copies also have separate
counts, which may overlap. A listed URL alone earns no credit. The locator
uses the [attachment audit](../attachments/README.md) URL fingerprint.
Official checks compare declared sizes and digests and inspect the actual
response format. Without an official digest, conflicting observations stay
unresolved. Each packet records its public-only result and a stricter
`complete` requiring at least one accessible file and no gated or missing
entries. `packs` counts whole packets. Unknown totals or unknown access
suppress the affected aggregate denominators. Never turn null or zero
denominators into a percentage.

`roles` counts public logical files, substituting indexed children for archive
containers. Each role also counts eligible packets and packets containing
every expected file for that role. Unclassified roles or absent public ZIP
indexes suppress role denominators. A usable source takes precedence over a
copy for this breakdown. A partial archive preserves independently checked
siblings from the best single inspection. A missing, unlisted, corrupt or
held member prevents packet credit. Inspect `critical_gaps`, each route's
reasons, `members` and warnings even after a successful CLI exit.

Each response is capped at 512 KiB. The [drawing reader](../drawings/README.md)
supplies in-memory classic ZIP, passive XLSX and simple PDF checks with shared
limits of 100 entries, 4 MiB expanded, two container levels, 100-fold expansion
per entry and 256 pages per audit. Inputs compete in checklist order. Only
direct PDF and XLSX members, including paths in subdirectories, can earn
member credit. Nested ZIPs, encrypted files, active-content indicators,
unsupported formats and reader warnings are held. No rendering, macro
execution, network requests or extraction to disk occur. These checks
cannot certify safety, provenance, a full workbook or document semantics.

## Verify the regression examples

```sh
python3 -B -m unittest discover -s completeness/tests -v
./tenderctl completeness compare-manifest --case C094.01 --out private/paired
./tenderctl completeness compare-manifest --case all --out private/all-packets
```

C094.01 selects P094.01 and P094.02. Later C numbers select the following
P number. Each case produces one `P094.nn/completeness-decision.json`.
Use `completeness.replay(receipt["fixture"])` to reproduce its decision
or `completeness.validate(request, decision)` to check every field.
