# Prioritise the next source review

Run this offline on a POSIX machine with Python 3.11+ and local file locking. The tool compares cited samples and writes a private backlog. It never calls a publisher, grants permission, activates collection or adds a candidate to the coverage baseline.

## Try a district archive

Save the following synthetic example as `private/panel.json`. The national catalogue already contains M1. Two copies of M1 add no discoveries. The district register adds three invitations at the same cost.

```json
{
  "revisions": [{
    "id": "first",
    "predecessor": null,
    "as_of": "2026-01-15",
    "baseline": [{
      "id": "central",
      "citation": "January export",
      "buyers": ["roads"],
      "notices": [{"id": "M1"}]
    }],
    "targets": [
      {"id": "roads", "state": "Hills", "kind": "state"},
      {"id": "town", "state": "Hills", "kind": "urban"}
    ],
    "regions": ["east", "west"],
    "candidates": [
      {
        "id": "district", "region": "east", "citation": "District bulletin 4",
        "cost": 2, "cadence_days": 1,
        "rights": {"collect": true, "mirror": true, "citation": "Access review D"},
        "archive": {"start": "2026-01-01", "end": "2026-01-15", "citation": "District index"},
        "notices": [
          {"id": "D1", "buyer": "town", "district": "Upper Vale"},
          {"id": "D2"}, {"id": "D3"}
        ]
      },
      {
        "id": "mirror", "region": "west", "citation": "Municipal bulletin 9",
        "cost": 2, "cadence_days": 1,
        "rights": {"collect": true, "mirror": true, "citation": "Access review M"},
        "notices": [{"id": "M1"}, {"id": "M1"}]
      }
    ]
  }]
}
```

```sh
./tenderctl rollout rank --input private/panel.json --out private/backlog
```

Read `source-priority.csv` in rank order, filtering to `selected=true`. District scores 1.5, mirror scores zero and town remains an urban gap until its buyer approval appears in the baseline. Inspect `source-priority.json` for the original strings, all prior positions and the CSV checksum. In Python use `from rollout import rank` and inspect `rank(panel)["history"]`.

To record lost permission, append a copy of the full revision with ID `second`, predecessor `first`, a later date, an updated rights citation and `"mirror": false` on the district record. Run the same command. The district moves behind the other candidate under an access hold. Supply top-level `"read": "first"` to restore the earlier view. The latest entry and all later evidence stay in the log. Each revision links the previous decision digest, and existing output requires an unchanged history prefix. Keep an independent copy of the input and accepted digests. Hashes do not authenticate edits or reviewers.

## Input and evidence

Use printable, trimmed strings, dates in `YYYY-MM-DD`, JSON booleans and positive integer cost and cadence. Use one common observation period and stable canonical identifiers across all registers. Matching is exact, including case and zeros. Check tenant identity, citations, permissions and period comparability independently. A renamed copy of a register can evade identity checks. Keep secrets, personal details, session URLs and document bodies out of the input.

- Supply at least one complete revision. IDs must be unique, dates nondecreasing and each predecessor the immediately preceding ID, with null for the first. Each revision needs at least one cited baseline and one candidate. Use different source IDs and separate evidence for candidates and baseline.
- Each baseline lists its approved buyer IDs separately from invitations. Only those approvals address optional `targets` identified by unique buyer ID and labelled by state and kind (`state` or `urban`). The regional check lists areas absent from the first three positions with credited yield. The scope defaults to observed regions. Include `regions` to check wholly absent areas too.
- A notice requires `id`. Optional strings are `buyer`, `sector` and `district`, the last only for a verified work district. Add `lots` and `languages` as lists of IDs. Add `amendments` as records such as `{"id":"R1","kind":"extension"}`. Add `documents` as records such as `{"id":"schedule","lot":"02","accessible":true}`, omitting lot for a notice-wide file. A referenced lot must exist. Set `boq` true only with evidence of a complete bill of quantities.
- Repeated invitations merge by ID. Count a lot and amendment within an invitation and each document within its invitation and optional lot. Conflicting observations for the same property within a sample fail. Missing observations add no positive evidence. Lot density, district precision, sector shares and BOQ completeness use all distinct invitations. Document access uses all observed references. Empty denominators give no ratio. Sample uncertainty is `empty`, `small` below ten, otherwise `standard`. The threshold flags small samples without estimating a confidence interval.
- For this workflow both collection and mirroring need affirmative cited rights. Missing or unvalidated rights hold a source for review. Optional `archive` records only the validated interval ending on or before the assessment. No earlier access is inferred.
- Optional `maintenance` gives `since`, `repairs` and `changes`. Both lists take incidents like `{"id":"ticket-7","date":"2026-01-05"}` in the inclusive window through `as_of`. Count distinct repair IDs and distinct unannounced layout changes. Optional `requests` take `id`, `vertical` and `citation` and retain each distinct request per vertical.
- Optional `dependencies` lists outstanding approval IDs shared across connectors. A source stays on hold until all clear. A `pilot` needs `validated` and a `target_percent` from 1 to 100. Both validation and meeting the BOQ threshold on a nonempty sample are required to lift these holds. A pilot has its own tier. Other sources with `national` true and at least ten distinct buyers are national anchors. Remaining samples below ten invitations are long-tail, otherwise regional.
- Optional `defer` requires an exact `reason` and a `review_on` date. A due review stays on hold until a later revision resolves it.

## How the queue is ordered

The model is a planning heuristic. One new invitation is worth one point and a unique amendment half a point. Effort is base cost plus one unit per language and one per estimated repair over 30 days. Stability is observed days divided by observed days plus seven days per unannounced change. Missing maintenance remains null and uses zero extra cost and a neutral stability of one. This can favour poorly observed sources. Inspect uncertainty and demand alongside the score.

```text
score = (new invitations + 0.5 × new amendments) × stability / (effort × cadence_days)
```

`new_ids`, `overlap_ids` and `potential_score` compare each candidate independently with the baseline. Select the largest score, then remove already credited invitation and amendment IDs before choosing the next candidate. This greedy order avoids double counting and may miss a better combination under a fixed budget. Sum only `credited_ids` and `credited_amendments` for the proposed sequence. Held sources follow by potential value with zero credit. Exact fractions determine ordering, source ID breaks ties and the display rounds to six decimals. Geography, documents, sector mix, tier and requests are review evidence without extra points.

The output uses private file permissions and JSON cells for lists and objects. Formula-like text gets a leading apostrophe in CSV. Import identifiers and ratios as text to avoid spreadsheet conversions. Local writers share an advisory directory lock. Read both files after completion and verify `csv_sha256`. After an interruption, rerun with identical input to finish a pending publication before appending changes.

Replay the synthetic checks with `./tenderctl rollout rank --case all`. `C008.01` runs two cases. `P008.26` demonstrates cadence and permission changes across three revisions. The supplied examples use separate case folders under `evidence/rollout-rank` by default.
