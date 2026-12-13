# Review an extraction candidate

`extraction.evaluate(frozen_batch)` checks a blinded, private document sample for
one source and tenant. Each language, file type, reader route and scan quality
gets its own release decision. A single wrong closing time holds that group
even when the overall score clears the gate. An approved group is an offline
recommendation. The harness never changes production, publishes data, starts a
network request or issues an alert.

Use Python 3.11+ on Linux and a private local filesystem with hard links.
Independently verify the publisher, copies, source family, corpus selection,
reader permissions, reviewers and timestamps. This checks consistency within
the supplied records. It cannot authenticate a reviewer or prove that a model
never saw the answers. Use only permitted, non-sensitive material. Protect
the batches, previous decisions and reports under the same retention rules as
their sources.

## Reproduce a missed minute

From the project root, select fresh paths. These helpers generate fictional
review evidence, a native English PDF and a Hindi scan. The example simulates
an evidence review of a new run after changing one candidate reading.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from extraction import evaluate, review_key
from extraction.fixtures import blind_example

batch = blind_example()
assert all(g["release"] == "approved" for g in evaluate(batch)["groups"])
batch["run"]["predictions"]["H"]["closing"]["value"] = "३०/११/२०२६ १५:०१ IST"
batch["approval"]["batch_sha256"] = review_key(batch)
with Path("private/batch.json").open("x", encoding="utf-8") as stream:
    json.dump(batch, stream, ensure_ascii=False, sort_keys=True)
PY
./tenderctl extraction evaluate --input private/batch.json --out private/grade
python3 -B - <<'PY'
import json
from pathlib import Path
from extraction import validate

batch = json.loads(Path("private/batch.json").read_bytes())
report = json.loads(Path("private/grade/extraction-decision.json").read_bytes())
assert validate(batch, report)
en, hi = report["groups"]
assert en["language"] == "en" and en["release"] == "approved"
assert hi["language"] == "hi" and hi["release"] == "held"
assert hi["critical_errors"] == 1
print(hi["fields"]["deadline"], hi["reasons"])
PY
```

The CLI accepts a regular UTF-8 JSON file with unique keys. The file and the
sorted-key representation must each fit in 8 MiB. It creates each private
decision without replacing an existing file. Require a successful exit and a
fresh result. Invalid evidence raises `ValueError` in Python. A valid negative
decision can have a successful command exit.

## Supply a batch

Use the generated JSON as a schema example. The outer fields are `frozen`,
`freeze_sha256`, `run` and optional `approval`. All digests use SHA-256 with
lowercase hex. For structured data, `budget.model.digest` uses UTF-8 JSON with
sorted keys, Unicode characters and no NaN. Keep the original digests in
independently controlled storage. Anyone able to rewrite both the input and
the digests could fabricate a consistent record.

1. Build `frozen.source` with `tenant`, `source_key` and `family`. Record
   `guidelines` with a version, instructions and UTC lock time. Use timestamps
   of the form `2026-04-08T10:00:00Z`. Specify a `gate` with `min_documents`,
   `accuracy_bp` and `deadline_bp` in basis points. The small examples use
   single-document minima for demonstration. Set the real minimum before
   drawing the sample.
2. Supply a manual [document register](../audit/README.md) with `start`, `end`
   and `reference`. The invitations use tender IDs. Each file uses the original
   byte digest as its ID and the reviewed role as its kind. This interface
   accepts only sampled public references with separate private evidence.
   Supply the complete `train_sha256` list, including prior training and
   tuning examples. Byte-identical overlap rejects the whole holdout with
   zero scored documents. Check near duplicates independently.
3. Provide 1–128 distinct `documents`, each with a local `id`, `packet`,
   `tender_id`, `kind`, `sha256`, `language` (`hi` or `en`), `route`, `quality`,
   `request` and `labels`. Packet IDs identify related files within a tender.
   A repeated key and field within a packet identify a shared fact only for
   the same reviewed lot ID. Give distinct lines their own keys. The upstream
   reader checks each declared kind against the reviewed document role, even
   when the supplied manual register and sample agree with each other.
4. Keep answers blind. Include 1–64 labels per document and at most 2,048 in all.
   Give each label a unique `key`, `locator`, `field`, locked `version` and
   `readings` mapping two to four independent reviewer IDs to literal values.
   Disagreement requires `adjudication` with a separate reviewer, citation ID
   and source-supported value. Unresolved disagreements stay in the denominator.
   Set `blind` to true and seal `frozen` at `frozen_at` after locking guidelines.
   Store `digest(frozen)` as `freeze_sha256`.
5. Feed only the source material and permitted tasks to the candidate.
   Supply its recorded `run` with parser version, operator ID, independent
   citation ID, UTC `at`, `mode` and `predictions` keyed by document ID then
   label key. Each prediction contains a string `value`, a `locator` and
   `confidence` of `high`, `normal` or `low`. Use JSON null for abstention.
   Omissions are rejected. An independent reviewer can provide an approval
   with `reviewer`, `citation`, `at`, boolean `approved` and `batch_sha256`
   equal to `review_key(batch)`. A changed run requires fresh review.

## Evidence addresses

Each address is local to the verified file hash. Reader warnings survive
grading. Use `native` quality except for scans, which require `clean` or `poor`.
The operator labels quality and language. Low contrast cannot be called clean.

| Route | Private request | Example address |
| --- | --- | --- |
| `pdftext` | [Native PDF](../pdftext/README.md) with source, hash and optional version | `p2.s3` for span 3 on page 2 |
| `scan` | [OCR](../ocr/README.md) with page geometry, locale and bundled recognizer, excluding answers and corrections | `p1.r2` for region 2 on page 1 |
| `workbook` | [Reviewed workbook](../workbook/README.md) | `Work!A2` for a literal cell, or `format` for file kind |
| `boq` | [One workbook, one edition](../boq/README.md) | `BOQ!D2` for the printed unit |
| `clause` | [Clause index](../clauses/README.md) with source, hash and optional parser | `section2` for the second indexed section |
| `archive` | [Verified ZIP inventory](../drawings/README.md) | `member1` for the first verified path |

The comparison uses exact wording for `text`, `clause`, `member`, `unit` and
`format`. A marked clause retains the entire numbered passage. For `deadline`,
`emd` and `fee`, use a complete literal value. On the source side supported
printed prefixes include `Closing: `, `Submission End: `, `अंतिम दिनांक `,
`EMD: `, `Fee: ` and `Tender Fee: `. The [value reader](../values/README.md)
compares complete minute-precision instants and unqualified amounts with
explicit currency. A correct value at the wrong location fails. Unknowns,
bad locations, false certainty, unresolved conflicts and critical errors
hold the affected group. Scan deadline warnings remain visible even after
the required manual readings. Other upstream warnings hold the group.
Legacy XLS can be inventoried but has no cell decoder.

## Operational checks

- `candidate` groups are held, pending review or approved. Scores count fields.
  Document counts and the breakdown by class show the actual sample size.
  Language gaps are descriptive percentage points. Results cannot establish
  national accuracy or live coverage.
- `shadow` requires a `public` snapshot keyed like the predictions, with literal
  values. It preserves the snapshot. `monitor` inspects up to the first 50
  documents in supplied order and recommends pausing on any critical error.
- Optional `elapsed_ms` and `cost_paise` are caller measurements across all
  pages. Rates require known page counts for every document. For reindexing,
  supply `old_index` as an ordered digest list and `links` with `sha256`,
  `locator` and literal `text`. Resolution follows the hash and address.
- `history.files` maps IDs to prior parser, hash and predictions. Same-file
  regressions keep both versions. An optional `faulty_parser` requires a
  complete impact register. With `repair` true, the repair pass re-extracts
  values at the original addresses only for affected files, preserving the
  other prior outputs and their hashes. The audit still verifies evidence for
  the whole sample. This local operation cannot rerun an external model.

## Offline checks

```sh
python3 -B -m unittest discover -s extraction/tests -v
./tenderctl extraction evaluate --case C060.24 --out private/repair
./tenderctl extraction evaluate --case all --out private/checks
```

Each P060.01 through P060.26 writes one `extraction-decision.json` inside
the case directory. C060.24 covers P060.24 and P060.25. The remaining
pockets each run one case. Each proof checks independent expectations,
reopens the serialized fixture, and challenges a specific altered result.
Replay any saved proof with
`extraction.validate(proof["fixture"], proof["decision"])`.
