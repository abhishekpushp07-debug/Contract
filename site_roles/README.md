# Resolve worksite and delivery locations by lot

Use Python 3.11+ with an IANA time-zone database. This offline reader joins
reviewed lot extracts to a dated geography directory. It returns private
assertions and a list of matching assertion IDs. No remote lookup, download,
publication or change to access rights occurs.

## Try a two-lot invitation

From the repository root, use this synthetic example in a new private directory.
The building and airport share a word. The first lot has a Bihar consignee,
while the second has a Delhi buyer office.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
from pathlib import Path
import json
from site_roles import resolve, select
from site_roles.fixtures import feature, panel, unit

example = panel(
    unit("03", sites=["River House, New Delhi"], consignee_address="District Gaya"),
    unit("3", sites=["River Airport"], buyer_office="Delhi"))
example["features"] = [feature("building", "River House", "NEW"),
                       feature("airport", "River Airport", "DB")]
example["query"] = dict(role="worksite", place="BR")
with Path("private/sites.json").open("x", encoding="utf-8") as output:
    json.dump(example, output, ensure_ascii=False)
report = resolve(example)
by_id = {r["id"]: r for r in report["assertions"]}
assert [by_id[i]["lot"] for i in report["matches"]] == ["3"]
delivery = select(report, dict(role="delivery", place="BR"))
assert [by_id[i]["lot"] for i in delivery] == ["03"]
PY
./tenderctl worksites resolve --input private/sites.json --out private/sites-run
```

Read `private/sites-run/location-assertions.json`. Each assertion retains
its raw text, role, lot code, scoped lot ID, observation, issue date and
confidence. Use `evidence.event` to retrieve the issuer receipt from the
report's `evidence` object. Each lot field retains its own revision ID,
citation and revision date. For a detail cell, join by exact lot code to
`details` and check the URL, digest, row and column.

## Prepare an input

* Supply `invitation` as one full [lot panel](../lots/README.md) containing
  `delivery` and `events`. This resolves the source, tenant, selector,
  tender and current field history before looking up any names. A field
  keeps the citation of its most recent change. Every lookup uses that
  lot's original issue day, including after a revision. Withdrawn lots
  remain visible but never match.
* Supply `directory` as one pinned [geography release](../geo/README.md).
  Use entries with verified evidence and a verified parent chain for the
  issue date. The snapshot can document earlier boundaries. The bundled
  release has partial coverage and limited dates. Keep the full input to
  reproduce a result. The output records the release, revision and hashes
  of the supplemental lists.
* Optionally add up to 16 [saved detail panels](../detail/README.md) as
  `details`, one per exact lot, without the optional notice. Supply
  Tender ID, Reference, Title, Lot (code alone) and Issue Date rows. The
  detail needs the same source profile identifiers, selector and origin,
  the delivery's exact `portal_id` and reference, and the lot's issue day.
  Work Location and Inviting Authority supply worksite and buyer office.
  A few original labels in the detail reader's unmapped rows are also
  recognized here, including Delivery Address, Head Office and Pre-bid
  Venue. See [the label map](resolver.py). The complete detail report
  keeps unfamiliar fields and its original warnings.
* Verify the capture, issuer, lot assignments, claims, citations, dates,
  directory accuracy, authority and permissions separately. This reader
  processes supplied extracts and one narrow detail table grammar. It
  cannot authenticate evidence, parse general prose or extract from PDFs.

### Location fields

Use `worksites` on a lot for an explicit list of sites. Other supported
issuer fields are text values in that lot's `extra` object. Use these keys
only after confirming what each source field represents. The exact original
text stays in `raw`. Unknown keys are preserved with a warning.

| Field | Interpretation |
|---|---|
| `work_location`, `work_district` | One site or one explicitly named district |
| `nit_clause` | A reviewed text clause such as `Clause 1: Worksite: Benipur Road`. The clause number remains in evidence. |
| `railway_station_code`, `station_code` | Only the former establishes railway context. A verified rail register entry is also required. |
| `road_corridor` | Two distinct endpoints separated by ` -> `. Both must resolve for the single corridor to match. |
| `consignee_address`, `delivery_states` | Delivery place or semicolon-separated state names, up to 36 |
| `buyer_office`, `meeting_venue`, `submission_address`, `contact_address` | Separate buyer office, meeting, submission and contact roles |

A lot title ending in ` at <place>` provides an inferred candidate only.
The invitation title and general contact text supply no worksite.

### Directory and place syntax

Use whole names or approved aliases. A level prefix narrows an ambiguous
name, for example `District Patna` or `City Patna`. Separate a parent by
a comma, as in `Ward 04, Municipality Nadi` or `Block Meadow, District Gaya`.
A ward needs a city, town or municipality. A block needs a district. The
context must identify one verified ancestor. The reader also understands
`<registered feature> in <place>`. An unknown building cannot resolve from
its first word or a trailing city alone. State and district assertions have
no invented city. No coordinates are generated.

The optional `features` list maps exact names to directory keys. Each row
needs `kind` (building, airport, road, station or block), `label`, `target`,
`start`, boolean `verified` and a plain-text `evidence` citation. A station
label is its exact uppercase alphanumeric code. A block points to a district.
Other features can point to a district, city, municipality or town. Keep
only the supported precision. A feature keeps its name and its jurisdiction
separately.

An optional `lgd` list binds a numeric string `code` to a `target` directory
key with `start`, boolean `approved` and plain-text `evidence`. The code
belongs to the named jurisdiction. Attach it only for a unique, approved
mapping in both directions. Both supplemental lists support optional
inclusive `end` dates. Use YYYY-MM-DD throughout.

## Read the decision

Use `query` with a required `role` and optional exact `lot` code and `place`
directory key. Roles are `worksite` (the default when query is absent),
`delivery`, `buyer_office`, `meeting`, `submission` and `contact`. A place
matches its exact key or an ancestor of a verified claim, including either
endpoint of a corridor. Match IDs refer to individual assertions. A lot
may have several corroborating sources. Use `lot_id` to count distinct
lots. Query restrictions affect only `matches`. Keep the entire report
private. Call `select` only on trusted, fresh output and re-run `resolve`
from original input to check an edited report.

Review `warnings` and assertion `status` before using a reading. Ambiguous
names retain candidates. A conflicting pair of direct claims stays visible
under the same lot and role, with both excluded. Explicit lists can describe
multiple sites. Where a parallel claim lacks a clear position in that list,
the group awaits review. Missing names, unsupported suffixes and title
hints cannot supply a match.

For a measured city sample, supply `adjudications` with one row per
distinct sampled lot, each containing `lot`, an independently checked
`city` key and a text `citation`. Each sampled lot needs exactly one
distinct verified active worksite city. An invalid sample is rejected.
The audit uses every supplied adjudication regardless of query, gives
the correct and measured counts, and leaves precision null without a
sample. It makes no estimate for other lots.

Use a regular UTF-8 JSON file with unique members. The file and its sorted
JSON serialization must each fit in 4 MiB. Limits include 4,096 region
rows, 32 aliases per row, 1,024 features, 4,096 code rows, 32 candidates
per lookup and 512 assertions with a 16 MiB serialized budget. Use trusted
private directories with POSIX hard-link support and a new destination.
Exclude personal information, signed links, credentials and restricted
material. Treat source text as untrusted.

## Verify the synthetic examples

```sh
python3 -B -m unittest discover -s site_roles/tests
./tenderctl worksites resolve --case C039.13 --out private/aliases
./tenderctl worksites resolve --case all --out private/examples
```

Each P039.01 through P039.26 emits its own `location-assertions.json` under
the case ID. C039.13 runs P039.13 and P039.14. Later C selectors advance
one P number. Each decision checks independent facts, a specific deliberate
defect and a fresh run. The default output root is `evidence/worksites-resolve`.
