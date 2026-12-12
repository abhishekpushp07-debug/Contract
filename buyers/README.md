# Legal buyers and issuing offices

Run from the repository root with Python 3.11 or later. Lookup runs offline. The 25 work pockets cover 26 controlled cases. C003.21 runs the registration conflict and approval checks together. C003.25 includes the final test that keeps two similarly named universities and three same-label offices distinct.

```sh
./tenderctl buyers lookup --case P003.01
./tenderctl buyers lookup --case C003.02
./tenderctl buyers lookup --case all
python3 -B -m unittest discover -s buyers/tests -v
```

Each case writes `evidence/buyers-lookup/P003.nn/buyer-hierarchy.json`. The receipt includes a synthetic registry and notices, the input digest, the decision, the expected links and the results of replay and deliberate corruption. Use `--out DIR` to keep runs separate.

## Query one registry edition

This example replays the first case with the second notice’s office ID removed.

```sh
python3 -B - <<'PY'
import json
from pathlib import Path
root = Path("evidence/buyers-lookup")
receipt = json.loads((root / "P003.01/buyer-hierarchy.json").read_text(encoding="utf-8"))
panel = receipt["fixture"]
del panel["observations"][1]["office_id"]
(root / "example.json").write_text(json.dumps(panel, ensure_ascii=False), encoding="utf-8")
PY
./tenderctl buyers lookup --input evidence/buyers-lookup/example.json --out evidence/buyers-example
```

Read `evidence/buyers-example/buyer-hierarchy.json` or call `buyers.evaluate(panel)`. The first notice resolves to buyer `U1` through office `east`. The second stays unresolved with its exact printed name and source.

Supply one trusted edition with three arrays. The caller must authenticate the cited documents and ensure every ID refers to that edition. The resolver checks references locally and never fetches documents.

| Array | Fields |
| --- | --- |
| `legal_buyers` | Unique `id`, registered `name` and `evidence` for legal identity. |
| `offices` | Unique `id`, `name` and `evidence` for the office and its link to legal parent `buyer_id` when known. Buyer and office IDs must be distinct. |
| `observations` | Unique notice `id`, original `printed_name`, `source` and, when known, `office_id`. An optional `buyer_id` checks the parent link. |

The simplest lookup uses an explicit office ID. [Cited aliases and dated names](names.md) add tenant-specific portal accounts, state-specific abbreviations and historical names. Check corroborating evidence when a name or account could belong to several offices. An unsupported observation stays in `results` with a reason.

[Organization paths and roles](organization.md) cover controlling bodies, issuing divisions and other parties to a bid. A proposed merge cannot change the published register. Reports count resolved issuers once in the order first observed. Use [the private review queue](../data/buyer-review.md) to prepare observations from an archive.

## Reproduce the phase checks

```sh
./tenderctl buyers lookup --case C003.21 --out evidence/pair
./tenderctl buyers lookup --case C003.25 --out evidence/exit
```

The first command writes P003.21 and P003.22. The second writes P003.26. In its `phase_check`, three offices share a display label. Removing their authority references leaves three unresolved observations. Forcing them into a single buyer fails the ownership check. The university names are real, while these demonstration links, identifiers and notices are synthetic.

Keep reports as private as the input. For a correction, retain the old edition and report, restore the trusted links and replay the same observations into a separate directory.
