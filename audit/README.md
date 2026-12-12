# Compare a sample of invitations

Use `audit.baseline(panel)` or `./tenderctl audit baseline` to compare independently transcribed official registers with local collector snapshots. The audit reads only the data you supply. It checks counts within each named period and leaves overall `coverage` at `unknown`.

## Prepare a private panel

Choose the windows and transcribe each register before inspecting the collector output. Cite both records separately and verify that each covers the same source and dates. The caller verifies provenance, completeness and permission to retain these references. The program cannot authenticate a transcription or detect a renamed copy of a collector export.

Save a UTF-8 JSON file such as `private/sample.json`. Use only permitted identifiers and citations. Keep credentials, session links and raw documents out of the panel.

```json
{
  "windows": [
    {
      "source": "hill",
      "stratum": "district site",
      "label": "Drainage  works",
      "start": "2026-06-01",
      "end": "2026-06-07",
      "reference": {
        "origin": "manual",
        "citation": "Hill works bulletin 23, page 2",
        "invitations": [{"id": "H1", "lots": ["01", "02"]}, {"id": "H2"}]
      },
      "collector": {"citation": "Hill export 23", "invitations": ["H1", "H1", "H3"]}
    },
    {
      "source": "bay",
      "stratum": "municipality",
      "label": "Quiet month",
      "start": "2026-06-01",
      "end": "2026-06-30",
      "reference": {
        "origin": "manual",
        "citation": "Bay register, June close, page 6",
        "invitations": [],
        "zero_confirmed": true
      },
      "collector": null
    }
  ]
}
```

- Supply at least one window. Use inclusive `YYYY-MM-DD` dates. Each combination of source, start and end appears once. Labels preserve printable text including spacing. Assign strata and labels explicitly.
- Use trimmed printable strings for source keys, strata, citations, invitation IDs and optional lot IDs. Matching is exact within each window. Repeated invitation IDs count once and retain the union of their lots.
- Use `reference: null` if the register is missing. An empty reference without explicit confirmation has status `unconfirmed`. In either case `reference_count` is null. Only a cited manual check with an empty list and `zero_confirmed` set to true establishes `confirmed_zero`.
- Use `collector: null` if no snapshot is available. A cited export with an empty list means there were no collector observations in that window. A collector citation cannot double as a reference citation.

## Run and read the results

```sh
./tenderctl audit baseline --input private/sample.json --out private/run-01
```

Open `private/run-01/independent-sample.json`. The example gives Hill two reference invitations. H1 appears in `matched`, H2 in `missing` and H3 in `collector_only`. Review H3 against the original records before drawing conclusions. Bay has zero reference invitations and no collector evidence. All three comparison fields are null when either side lacks evidence. Each window retains its own citations and IDs.

Use a fresh output directory for each run. Require a successful exit before using a report. Invalid inputs can leave earlier reports in place. If a label or citation was wrong, mark the affected run invalid in your records, preserve the original snapshots and rerun a corrected panel separately.

## Replay the four synthetic checks

```sh
./tenderctl audit baseline --case C007.01
./tenderctl audit baseline --case C007.02
./tenderctl audit baseline --case C007.03
python3 -B -m unittest discover -s audit/tests -v
```

The first two commands check invitation counts and separate source strata. C007.03 checks a busy week and a quiet month. Run any one case with `--case P007.01` through `--case P007.04`. Each receipt at `evidence/audit-baseline/P007.nn/independent-sample.json` records the input digest, expectation, decision, replay and rejected alteration. These checks cover only the first three groups and make no claim about live coverage.
