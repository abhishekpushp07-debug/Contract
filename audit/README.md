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

## Sample by publication time

Use a panel of `batches` when the source records span several windows. Each batch names a single source and stratum and cites the register and export covering its periods. In this example the register shows Friday evening in UTC. The invitation belongs to Saturday in India and is missing from the weekend export.

```json
{
  "batches": [{
    "source": "hill",
    "stratum": "district site",
    "windows": [
      {"label": "Friday", "start": "2026-08-07", "end": "2026-08-07"},
      {"label": "Weekend", "start": "2026-08-08", "end": "2026-08-09"}
    ],
    "reference": {
      "origin": "manual",
      "citation": "Hill register 7–9 August",
      "invitations": [{"id": "H8", "published_at": "2026-08-07T18:30:00Z"}]
    },
    "collector": {"citation": "Hill export 7–9 August", "invitations": []}
  }]
}
```

- Supply `id` and `published_at` for each observation on both sides. Use publication time with seconds, up to six fractional digits and a known UTC offset (`Z` or `±HH:MM`). Only manual observations may include `lots`.
- Declare inclusive dates in Indian Standard Time (UTC+05:30). Every observation must fit one window in its own batch. Overlapping windows for a source fail validation, even across batches. For adjacent months, midnight on the first day belongs to the new month.
- The report follows the declared window order. Within each window, `reference_publications` and `collector_publications` preserve each ID and timestamp in input order, including repeats. An unavailable snapshot produces null. An empty reference window remains unconfirmed unless the entire batch register is empty and explicitly confirmed zero.

## Compare invitation status and events

Use `lifecycles` for a snapshot at the end of each named period. Here the export contains the invitation but missed its revised bill of quantities (BOQ).

```json
{
  "lifecycles": [{
    "source": "hill",
    "stratum": "district site",
    "label": "Canal maintenance",
    "start": "2026-10-01",
    "end": "2026-10-31",
    "reference": {
      "origin": "manual",
      "citation": "Hill October bulletin and amendments, page 5",
      "invitations": [{"id": "H8", "status": "open", "lots": ["01", "02"]}],
      "events": [{
        "invitation": "H8", "id": "BOQ-2", "kind": "boq_revision",
        "published_at": "2026-10-09T10:00:00+05:30", "raw": "Revised BOQ · issue 2"
      }]
    },
    "collector": {
      "citation": "Hill October export",
      "invitations": [{"id": "H8", "status": "open"}],
      "events": []
    }
  }]
}
```

- Use nonoverlapping windows per source. Cite the status and events on each side together. Keep each invitation’s ID stable across lots and revisions. Repeated rows must agree on status and any closure timestamp. Only the register accepts lots.
- Supply `open`, `closed` or `unknown` from each snapshot. An open invitation on one side with unknown status on the other appears in `lifecycle.open.unresolved`. An invitation missing entirely from the export appears in the window’s `missing` list.
- Set `events` to null if the event history is unavailable or to an array for a checked history. An empty array means zero observed events. Missing snapshots and unconfirmed reference populations leave the corresponding lifecycle record and comparisons null.
- Attach each event to an invitation on the same side. Use a stable event ID unique within that invitation and a short, permitted, verbatim excerpt in `raw`. Use the publication timestamp format above. Event dates must fall in the window in India.
- A `boq_revision` contributes one entry to `updates`. A `cancellation` enters `cancellations` and an `award` enters `outcomes`. Both require a closed invitation. For an award, include `closed_at` on the invitation and show publication strictly after that instant. Closure may precede this window.
- Inspect `lifecycle.reference` and `lifecycle.collector` for status lists, closure times and each side’s original event `observations` in order. Repeats count once per event ID. Conflicting versions on one side fail validation. Across sides, the invitation ID, event ID, kind, instant and raw text must agree. Review differences in `lifecycle.events` against the cited records.

In this example H8 appears once in `matched` and once in `lifecycle.open.matched`. The revision appears in `lifecycle.reference.updates` and `lifecycle.events.missing`. The audit checks evidence of the revision. It does not inspect the BOQ file.

## Compare linked documents

Use `documents` when both the register and the export identify files by invitation. In this example the collector captured H8 and its bidder-only drawing but missed an annexure for lot 02.

```json
{
  "documents": [{
    "source": "hill",
    "stratum": "district site",
    "label": "Water works",
    "start": "2026-11-01",
    "end": "2026-11-07",
    "reference": {
      "origin": "manual",
      "citation": "Hill bulletin 45, attachment index, page 7",
      "invitations": [{"id": "H8", "lots": ["01", "02"]}],
      "files": [
        {"invitation": "H8", "lot": "02", "id": "Annexure B", "kind": "annexure", "status": "public"},
        {"invitation": "H8", "id": "Plan-4", "kind": "drawing", "status": "bidder_only"}
      ]
    },
    "collector": {
      "citation": "Hill export 45, attachment list",
      "invitations": ["H8"],
      "files": [
        {"invitation": "H8", "id": "Plan-4", "kind": "drawing", "status": "bidder_only"}
      ]
    }
  }]
}
```

- Use nonoverlapping windows per source. On each side cite the record covering the invitations and file list. Each file must name an invitation on that side. Omit `lot` for an invitation-wide file. A reference lot must appear in the register for that invitation. Enter collector lot IDs as observed so the report can expose a wrong lot.
- Supply a stable `id` such as `अनुलग्नक १.pdf`. Start with a letter, number or underscore. Remaining characters may also include combining marks, spaces, dots, hyphens and parentheses. Use a lowercase ASCII `kind` beginning with a letter and containing letters, digits or underscores, such as `boq`.
- Record the listing status as `public` or `bidder_only`. Neither status grants permission. The audit compares references offline and never requests file contents. Remove links and credentials before transcription. Document panels reject common link and credential markers including `//`, `?`, `=`, `\`, `@`, `data:`, `blob:` and bearer tokens. Review all identifiers and citations yourself.
- Set `files` to null when the list is unavailable or `[]` for a checked empty list. A missing snapshot or unconfirmed reference population also leaves that side’s file evidence unknown. With unknown evidence, all three file comparisons stay null. Invitation comparisons remain separate.
- The report lists distinct `files.reference` and `files.collector` records. The same file ID can recur under a different invitation or lot. Conflicting kinds or statuses for one ID on the same invitation and lot within a snapshot fail validation. Across snapshots every field must match exactly. Differences appear in `files.missing` and `files.collector_only`.

For the example above, `matched` contains H8 once, `files.matched` contains Plan-4 with `bidder_only` status and `files.missing` contains Annexure B for lot 02.

## Run and read the results

```sh
./tenderctl audit baseline --input private/sample.json --out private/run-01
```

Open `private/run-01/independent-sample.json`. In the first example Hill has two reference invitations. H1 appears in `matched`, H2 in `missing` and H3 in `collector_only`. Review H3 against the original records before drawing conclusions. Bay has zero reference invitations and no collector evidence.

In the second example H8 appears in `missing` for Weekend. Friday remains unconfirmed. All three comparison fields are null when either side lacks evidence. Each window retains its own citations and IDs.

Use a fresh output directory for each run. Require a successful exit before using a report. Invalid inputs can leave earlier reports in place. If a label or citation was wrong, mark the affected run invalid in your records, preserve the original snapshots and rerun a corrected panel separately.

## Replay the twelve synthetic checks

```sh
./tenderctl audit baseline --case C007.01
./tenderctl audit baseline --case C007.02
./tenderctl audit baseline --case C007.03
./tenderctl audit baseline --case C007.04
./tenderctl audit baseline --case C007.05
./tenderctl audit baseline --case C007.06
./tenderctl audit baseline --case C007.07
./tenderctl audit baseline --case C007.08
./tenderctl audit baseline --case C007.09
./tenderctl audit baseline --case C007.10
./tenderctl audit baseline --case C007.11
python3 -B -m unittest discover -s audit/tests -v
```

The first two commands check invitation counts and separate source strata. C007.03 checks a busy week and a quiet month. C007.04 checks a missed Saturday invitation. C007.05 checks two publications one microsecond apart across midnight at month end.

C007.06 checks four open invitations and one closed invitation. C007.07 preserves a cancellation order. C007.08 checks a BOQ revision listed against two lots. C007.09 checks an award published after closing.

C007.10 keeps two public annexures and detects the omission of one from the export. C007.11 preserves a bidder-only drawing and rejects a report with the bulletin citation removed.

Run any one case with `--case P007.01` through `--case P007.12`. Each receipt at `evidence/audit-baseline/P007.nn/independent-sample.json` records the input digest, expectation, decision, replay and rejected alteration. These checks cover the first eleven groups and make no claim about live coverage.
