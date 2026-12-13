# Dated geography reference releases

Use `gazetteer.apply_reference_release(snapshot)` to import one source's complete local editions and resolve dated notice claims. The API returns a detached dictionary. It stores nothing between calls. Python 3.11+ and the standard library suffice. The CLI uses POSIX directory descriptors and hard links for private output.

The caller authenticates the publisher, reviewer, evidence references, identifiers and right to use each record. The importer checks local consistency. A `validated` release, `verified` record or `boundary_review` reference represents a caller assertion. A digest identifies supplied content. These checks establish no live coverage or permission to publish.

## Try a synthetic lookup

Run from the repository root in a fresh private directory under `evidence/`.

```sh
umask 077
mkdir -p evidence/places-demo
python3 -B - <<'PY'
from pathlib import Path
import json
from gazetteer import apply_reference_release

scope = dict(tenant="sample", source="atlas")
records = []
def place(key, name, parent=None):
    records.append(dict(key=key, name=name, parent=parent, start="2020-01-01",
                        evidence=f"atlas-{len(records)}", verified=True))

place("state:X", "Example State")
place("state:X/district:D", "Delta", "state:X")
place("state:X/district:H", "Hills", "state:X")
place("state:X/village:12", "Rampur", "state:X/district:D")
place("state:X/village:23", "Rampur", "state:X/district:H")
place("state:X/city:12", "Delta", "state:X/district:D")
release = dict(**scope, id="A", published="2025-07-01", downloaded="2025-07-08",
               evidence="edition-A", status="validated", records=records)
claim = dict(date="2024-02-29", raw="Rampur", kind="village", evidence="tender-p4")
snapshot = dict(**scope, releases=[release], queries=[
    dict(claim, id="west", district="Delta"),
    dict(claim, id="east", district="Hills"),
    dict(claim, id="area", raw="Delta", kind="district")])
a, b, area = apply_reference_release(snapshot)["results"]
assert (a["key"], b["key"]) == ("state:X/village:12", "state:X/village:23")
assert (area["precision"], area["city"], area["point"]) == ("district", None, None)
Path("evidence/places-demo/input.json").write_text(json.dumps(snapshot), encoding="utf-8")
PY
./tenderctl gazetteer apply-reference-release --input evidence/places-demo/input.json --out evidence/places-demo
```

Inspect `evidence/places-demo/gazetteer-decision.json`. Keep reports under the same access controls as their inputs. They retain raw assertions, records and withdrawn editions. A repeated write to the same filename fails. Use a fresh output path for each replay.

## Input and decision rules

- Each snapshot has a `tenant`, `source` and `releases`. Every release repeats that scope. Queries and rows inherit it and may repeat it only if identical. Use separate calls for separate namespaces. Identifiers, codes, pins and evidence references are case sensitive. Each component starts with an ASCII letter or digit and has up to 48 ASCII letters, digits, hyphens or underscores. Keep leading zeroes.
- Each release has a unique `id`, a unique official `published` day, `downloaded` day on or after publication, `evidence`, `status` and complete `records`. Use `validated` or `withdrawn`. An optional top-level `pin` chooses a validated ID. Otherwise the latest validated publication wins. A notice date selects effective rows inside that edition. To reconstruct what an older edition knew, pin that earlier edition.
- Each row supplies a typed `key`, official `name`, `start` and `evidence`. Set `verified` to true only for reviewed records and names. The default is false. `short` is display text. Each child uses a typed `parent`. Use `state:CODE` or `ut:CODE` for roots. Within each root the pair of kind and code identifies one place, for example `ut:AB/village:07`. A directory using district-local codes needs reviewed state-wide identifiers before import.
- Districts belong to states or UTs. A district can contain a subdistrict, subdivision, block, village, agglomeration, municipality, city or town. Subdistricts and subdivisions can also contain blocks and villages. Blocks can contain villages. Agglomerations can contain municipalities, cities or towns. Those three kinds can contain wards. The [dated jurisdiction directory](../geo/README.md) checks upper levels and supplies the dated state path. The importer validates local links for the entire child interval. An omitted parent gives an incomplete mapping. A missing referenced parent or uncovered interval causes quarantine. Contradictory types and cross-state references reject the input.
- Calendar dates use `YYYY-MM-DD`. Both endpoints are inclusive. Omit `end` or use null for an open interval. Renames and transfers use adjoining versions of the same typed key. An explicit retirement can list `successors` beginning the next day. Membership determines the retirement. The archive keeps each source's original ordering. Old keys stay historical. Gaps, overlapping versions and reuse after an explicit retirement fail validation. Review a proposed boundary move before supplying its `boundary_review` evidence ID on the affected version. Unconfirmed changed paths and ward transfers effective the day after a split stay on review, including when the old and new versions are supplied in separate validated editions. Approval belongs to the new version. Withdrawing an edition excludes its records from comparisons. Pinning an earlier release excludes later approvals from its results.
- Optional `names` entries each have `text`, `evidence` and a `form` of `historical`, `hi` or `transliteration`. They share the record's dates. Split the row if a spelling has a shorter interval. Search folds case, repeated whitespace and Latin accents with C002 normalization. Original text, including Hindi combining marks, remains intact.
- Optional `queries` require distinct `id` values, exact `raw` notice text, `date` and `evidence`. Optional `kind`, stated district name `district`, typed ancestor `parent` and independently known `key` must agree. The default `mode` is `exact`. Only a single verified match without withheld alternatives resolves. Homonyms stay ambiguous. An incomplete or quarantined homonym can conservatively withhold an otherwise unique match. `mode: "suggest"` returns dated, type-labelled prefix candidates with no selection.
- Read `results` for each original assertion, scoped join, release digest, candidates and withheld reasons. `precision` follows the selected unit. District-only claims never provide a city. No coordinates, polygons, free-text address extraction or fuzzy guesses are produced. Review `warnings` and `diffs` before adopting the edition. Adjacent validated editions are compared by typed key. `archive` retains every supplied edition in publication order. Preserve the input and report externally to replay a prior pin. Mark a faulty edition withdrawn and rerun against a validated pin with unchanged queries.

## Limits and regression checks

Use a regular UTF-8 JSON file up to 1 MiB, with one object and no duplicate fields. Links, unsupported fields and nonstandard numeric inputs are rejected. Text is limited to 512 printable characters, with support for joiners. The importer accepts 1–8 editions, 1–512 records per edition, at most 1,024 records overall, up to 12 names and 12 successors per version, 64 queries and 1,024 total returned or withheld candidates. Use appropriately scoped, complete extracts within these bounds. Coverage and completeness depend on the supplied records.

```sh
python3 -B -m unittest discover -s gazetteer/tests -v
./tenderctl gazetteer apply-reference-release --case C071.08 --out evidence/places-pair
./tenderctl gazetteer apply-reference-release --case all --out evidence/places-all
```

`C071.08` covers both P071.08 and P071.09. The full run writes 26 independent synthetic receipts under the original case IDs. Each checks specific expected facts, injects a corresponding error and repeats the calculation from fresh input.
