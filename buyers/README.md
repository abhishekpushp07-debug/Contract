# Legal buyers and issuing offices

Run from the repository root with Python 3.11 or later. Lookup runs offline. This first part of Phase 3 covers two synthetic cases. C003.01 returns one legal buyer for two issuing divisions. C003.02 links a branch to its legal parent.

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

Only explicit IDs establish links. Missing, unknown or conflicting IDs leave the observation in `results` with a reason and no assignment. Matched buyers and offices appear once each in first-seen order. Names, aliases and portal accounts cannot create links in this version.

Keep reports as private as the input. For a correction, retain the old edition and report, restore the trusted links and replay the same observations into a separate directory.
