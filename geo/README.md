# Phase 2 · Dated jurisdiction directory

Use Python 3.11 or later from the repository root. The resolver runs offline with the standard library. The [bundled directory](data/directory.json) covers all states and union territories, all Bihar districts and selected other districts. Read its `metadata` for source limits. The keys are project IDs. The first supported day is the edition date. Earlier boundaries require their own records.

## Try a dated lookup

This example uses the bundled register and a **synthetic** notice. It retains the published Hindi phrase, resolves the worksite to `IN-BR-DARBHANGA` and returns `demo-17` for the Bihar filter.

```sh
mkdir -p evidence/geo-demo
python3 -B - <<'PY'
import json
from pathlib import Path
release = json.loads(Path("geo/data/directory.json").read_text(encoding="utf-8"))
stamp = release["snapshot"]
panel = {
    "releases": [release], "as_of": stamp, "coverage": "district",
    "notices": {"demo-17": [
        {"id": "office", "role": "issuer", "raw": "Patna", "kind": "district",
         "date": stamp, "source": "example/17/header"},
        {"id": "job", "role": "worksite", "raw": "दरभंगा", "kind": "district",
         "date": stamp, "source": "example/17/lot-2", "parent": "IN-BR"}
    ]},
    "worksite_filter": "IN-BR"
}
Path("evidence/geo-demo/input.json").write_text(json.dumps(panel, ensure_ascii=False), encoding="utf-8")
PY
./tenderctl geo resolve --input evidence/geo-demo/input.json --out evidence/geo-demo
```

Read `evidence/geo-demo/jurisdiction-resolution.json` or call `geo.cli.evaluate(panel)`. Keep separate output directories for separate runs. Reports include the source assertions and should have the same access controls as the inputs.

## Data and query rules

- Supply one or more complete `releases`. Each has a unique `release` ID, a unique `snapshot` day, a `source` reference and a `regions` array. The latest snapshot on or before `as_of` supplies the directory. Each notice has its own required `date`. Use calendar dates in `YYYY-MM-DD` format throughout.
- Each region requires a stable `key`, `kind`, `label` and inclusive `start`. The optional `end` is inclusive. Omit it or use null for an open interval. States, UTs (`ut`) and nationwide scope (`national`) have no parent. A district requires a state or UT `parent` and matching `state_code`. A town, city or municipality belongs to a district. A ward belongs to any of these local units or directly to a district. The parent chain must cover every day of the child’s interval.
- Preserve older versions under the same key for a rename. Their official labels can locate that key across versions. The output label always follows the notice date. Search-only `aliases` and `hi` apply during their own interval. A split or merger uses new keys and one `changes` entry per link, with `before`, `after` and `date`. The old unit ends the preceding day. Request `lineage` as a list of keys to inspect the links.
- Supply independent `assertions` or group them by notice ID under `notices`. Each assertion needs a unique `id` within its group, exact `raw` text, `date` and document `source`. Optional `kind` and ancestor `parent` narrow the search. Supply `key` only for a separately established identifier. Explicit `nationwide: true` needs a national directory row. An empty place alone implies no location.
- Set `role` to `issuer`, `responsibility`, `district` for a source district claim, or `worksite` (default). Ambiguous or missing matches keep their original claims for review. Conflicting district and worksite claims remain disputed. A `worksite_filter` key matches the verified worksite or its ancestors and excludes disputed notices.
- A region defaults to unverified. Setting `verified` to true requires an `evidence` reference. The caller must authenticate source documents and supplied IDs. `chain_verified` also requires verified ancestors and the matched name’s supporting row. Request `coverage` by kind to count named and verified paths on the selected day. These counts measure register entries only.

## Check and roll back

```sh
python3 -B -m unittest discover -s geo/tests -v
./tenderctl geo resolve --case C002.09
./tenderctl geo resolve --case all
```

The 25 controlled cases produce 26 synthetic receipts in `evidence/geo-resolve/P002.nn/`. C002.09 runs both inclusive boundary checks. P002.13 checks historic search under both names. P002.25 tests a corrected alias across 50 regions.

Retain each immutable release, its original assertions and the prior report. Set `compare` to an earlier release ID to diff keys and replay independent assertions. The CLI reconstructs the baseline first. For rollback with trusted saved outputs, use `geo.replay(current, prior, results)` with two `geo.Directory` objects. This checks the baseline revision, inspects changed candidates, ancestor paths and new alias matches, and re-resolves affected claims. Rebuild grouped notices and counts against the prior directory. Compare with retained evidence before switching readers back. Preserve the failed edition for review.
