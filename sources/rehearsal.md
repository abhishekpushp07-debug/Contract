# Rehearse a shadow import

This offline comparison checks the output of a supplied job against a [reviewed sample set](samples.md) and [cited routes](navigation.md). It never runs an adapter, contacts a publisher, grants collection rights or activates a tenant.

## Replay the full example

Use a fresh private folder. This extracts the two-tenant example from the synthetic exit check and runs it through the ordinary input path.

```sh
./tenderctl sources onboard --case P006.26 --out private/exit-01
python3 - <<'PY'
import json
from pathlib import Path

root = Path("private/exit-01")
report = json.loads((root / "P006.26/onboarding-dossier.json").read_text())
(root / "panel.json").write_text(json.dumps(report["phase_check"]["fixture"]))
PY
./tenderctl sources onboard --input private/exit-01/panel.json --out private/replay-01
```

In the new `onboarding-dossier.json`, check `profiles[0].rehearsal`. North has a verified empty listing followed by notice NIT-1 and amendment A-1. Its clean result is `ready_for_review`. South shares the homepage but has no sample review or rehearsal. Both remain inactive in shadow mode. The original case report also includes `phase_check.failed_attachment` and `phase_check.failed_amendment`. Each omission produces a discrepancy and a `shadow` disposition.

## Supply your own observations

Keep the reviewed panel and add a `rehearsals` array. For each participating tenant, supply one object with its verified `source_key`, a `required_files` array and the observed `job`. Use only approved, sanitized observations.

- List each required file by notice `reference`, `lot` and `source_path` in the manifest. Use the exact static HTTPS URL from the cited document route. Cover every document link, including every lot sharing one file. Keep the manifest independent of the job output.
- Record the job’s actual `source_key`, `adapter_version`, `sample_set` and `reviewer`. These must match the independent review. Include official `evidence` with the job capture’s source and UTC observation time.
- Use `empty_page` to identify a successful zero-result page dated by the sample citation. Supply `new_reference` and `listed_at` for a later cited detail observation. That same notice must have a cited amendment after the detail observation and by the time of the job capture.
- Record extracted `notices` as reference strings, `attachments` in the manifest format and `amendments` as pairs of `reference` and `amendment_reference`. The review requires at least one document and one amendment route. Leave omitted observations out of the job and retain their expected entries.

A successful command writes the comparison even when discrepancies remain. Check `disposition` and `discrepancies` before proceeding. P006.24 shows a missing notice, P006.25 identifies the missing bill of quantities by lot and path, and P006.26 records a crossed tenant identity. Missing citations or malformed manifests fail the command. Keep the last known-good profile in shadow mode while resolving any gaps. A clean comparison permits further human review only.
