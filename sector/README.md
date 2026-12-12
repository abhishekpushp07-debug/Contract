# Inspect saved sector registers

Use Python 3.11+ with approved local CSV exports or transcriptions. This
reader works offline. It makes no requests, verifies no live coverage and
grants no permission to collect, retrieve or publish material. The caller
checks the original publication, directory citation, access conditions and
accuracy of any transcription. Keep both the input and report private.

## Try a two-station railway notice

From the repository root, run this synthetic example in a fresh directory.

```sh
umask 077
mkdir -p private/rail
python3 -B - <<'PY'
from base64 import b64encode
from pathlib import Path
import json
from sources.onboarding import evaluate

url = "https://route.example/track/central"
scope = dict(buyer="rail-office", source_id="rail-board", tenant="central", selector="works")
citation = dict(kind="official", source="Sample route directory p. 4",
                observed_at="2026-05-02T11:00:00Z")
identity = dict(candidates=[dict(scope, url=url, display_name="Track works")],
                links=[dict(scope, url=url, evidence=citation)])
key = evaluate(identity)["profiles"][0]["source_key"]
body = ("Tender No,Work Description,Tenant,Zone,Zone Code,Buyer Division,Unit Code\n"
        "T/03/7,Renew drains from station QL to station XY,central,Central,C0,Hill,009\n")
capture = dict(source_key=key, url=url, mime="text/csv", body_b64=b64encode(body.encode()).decode(),
               observed_at="2026-05-03T11:00:00Z", fetched_at="2026-05-03T11:01:00Z",
               processed_at="2026-05-03T11:02:00Z")
page = dict(family="railway", channel="ireps", access="public", identity=identity,
            request=dict(scope, operation="listing"), capture=capture)
panel = dict(pages=[page], worksite=dict(kind="station", value="XY"),
             lookup=dict(source_key=key, raw_id="T/03/7", zone_code="C0"))
with Path("private/rail/input.json").open("x", encoding="utf-8") as handle:
    json.dump(panel, handle)
PY
./tenderctl sector inspect --input private/rail/input.json --out private/rail/result
```

Open `private/rail/result/sector-source-map.json`. There is one record.
Its `worksites` contain station codes `QL` and `XY`, and its single
`sections` entry gives those endpoints in order. The buyer's `division`
is `Hill`, its `division_parent` is `Central` and its `unit_code` is
`009`. The `lookup` and worksite `matches` point to the same observation.
For Python callers, `from sector import inspect` and `inspect(panel)`
return the same decision.

## Supply a register

Use a regular UTF-8 JSON file up to 2 MiB with 1–16 `pages`. Use a trusted
private output directory on a filesystem with hard links. Each output name
is published once. Competing writers cannot replace the finished report.
Use a new destination after a partial batch. Keep personal data, signed
links, credentials and restricted material out of the input.

Each page extends the [adapter capture panel](../adapter/README.md).
Include the exact buyer, source, tenant, selector, static HTTPS URL, cited
identity, three UTC clocks and base64-encoded bytes. An optional capture
`sha256` pins those bytes. Adapter `max_bytes` and `budget_ms` apply per
page to parsing and cell projection. Parsing allows up to 512 KiB and
defaults to 1000 ms, with a cooperative limit up to 5000 ms. Use separate
process limits for the entire job. Specify one reviewed `family` and
`channel` per source key and selector. Only explicit page `access` of
`public` reaches the reader. This caller declaration does not establish
rights. Declare a separate source for each independent channel.

Use MIME `text/csv`, UTF-8, comma delimiters and standard double quoting.
Include 1–256 complete data rows with up to 48 unique, case-sensitive
headers. Columns can be reordered. Use printable text limited to 2048
characters per cell or 8192 for the description. Use buyer, tenant, source
and selector labels up to 256 characters.

* Require `Tender No`, `Work Description` and `Tenant`. The tenant must
  match the reviewed page on every row. Optional `Family`, `Channel` and
  `Access` columns must agree with the page. Contradictions, common access
  challenges and malformed CSV reject the page. Header-only data cannot
  confirm an empty listing.
* Common columns include `Issuing Agency`, `Ministry`, `Office`, `Unit Code`,
  `Category`, `Status`, `Transaction`, `Notice Type` and `Document Reference`.
  Printed terms survive in `evidence`. Known statuses distinguish technical
  and commercial opening, award and cancellation. Purchase tenders and
  procurement are separate from scrap sales and auctions. Unknown terms
  stay unresolved with warnings. Unknown columns retain header and cell
  position in warnings, with their values withheld.
* `Drawing List` and `Submission Portal` accept canonical static HTTPS
  destinations. These appear only as references in the record's `manifest`.
  This reader accepts URLs only in those two columns. A short advertisement
  can reference an SBD. The `complete_sbd` flag stays false because this
  reader cannot establish completeness from a register row.

| Family | Channels | Extra columns and interpretation |
| --- | --- | --- |
| `railway` | `ireps`, `zonal` | `Zone`, `Zone Code`, `Buyer Division`. The division's parent uses only the zone on that row. |
| `psu` | `hq`, `unit` | `PSU`, `Plant`, `GeM Source Key`, `GeM Bid`. Use one row per plant. |
| `gem` | `bids` | Original bid register. Put the exact GeM number in `Tender No`. |
| `airport` | `aai`, `airport` | `Airport` supplies the operating site. The commissioning `Office` stays with the buyer. |
| `roads` | `state`, `scheme` | `State`, `Scheme`, `Package`. Keep separate rows for sibling packages under one reference. |
| `infrastructure` | `notices`, `results` | `Award`, `NIT Source Key`, `NIT No`. Only the results channel produces an outcome. |
| `other` | `notices` | Common fields only. |

Station extraction uses a bounded grammar for railway descriptions.
Write `station CODE` or a list such as `NAD and RTM stations` or
`NAD, RTM and UJN stations`. Plural lists accept two or three uppercase
codes joined with commas, “and” or “&”. A code starts with an uppercase
ASCII letter and contains up to eight uppercase letters or digits. The
reader skips common prose and non-railway phrases such as “power station”.
Review `station_unresolved` when a marker cannot be interpreted. Use up
to 32 mentions per row. Repeated codes share one worksite in printed order.
Only `from station A to station B` creates a section. Zero-based character
offsets use an exclusive end. The span covers the full `station CODE`
phrase or the individual code when several share one “stations” marker.
An uppercase word can still be ambiguous. Verify codes against the source
before use. No station directory, geographic resolution or city inference
is performed.

## Lookups and evidence

For `request.operation` of `detail`, supply the precise `official_id` in
the request. Railway detail also requires `zone_code` on the page, and
road detail requires `package`. A missing scope holds the detail request
before the reader touches the bytes. A mismatch releases no rows.

An optional panel `lookup` searches local records using `source_key` and
`raw_id` plus the same railway or road scope. Missing context or multiple
matches produce a held lookup. A different code or unknown reference
yields no match. An optional `worksite` filter takes `kind` of `station`
or `airport` and an exact `value` for the code or airport name. Both
queries leave the original observations intact.

A PSU cross-post or infrastructure outcome links to an `original` only
when the target source key, printed number, buyer, family and route role
identify exactly one supplied observation. The source key includes the
target tenant. Unresolved citations remain separate. The reader never
joins by title or hostname.

Check `status` after a successful command. A `partial` result includes
only parsed pages. A `held` result contains no records. Read each
`registry` entry for the page status. For parsed pages, follow the
one-based `page` from the record to its registry entry for the cited URL,
tenant, clocks and body digest. Each record keeps its observation
`reference`, recognized raw fields and one-based cell coordinates.
A route's `capabilities` reflect only the observed offline listing or
detail. Document capability and overall coverage stay null.

## Repeat the checks

```sh
python3 -B -m unittest discover -s sector/tests
./tenderctl sector inspect --case P025.07 --out private/section
./tenderctl sector inspect --case C025.02 --out private/zone
./tenderctl sector inspect --case all --out private/sector
```

Each P025.01–26 writes its own `P025.nn/sector-source-map.json` under
the chosen directory, defaulting to `evidence/sector-inspect`. C025.02
runs both P025.02 and P025.03. Later C selectors shift by one. The
synthetic checks rerun independent copies, compare fixed expectations
and require each damaged example to fail on its intended field.
