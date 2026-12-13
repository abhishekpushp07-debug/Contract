# Find a clause and reopen its evidence

Use Python 3.11+ and approved local PDF evidence. The index follows one
source, tenant, lot, document revision, transfer and PDF digest. It checks
consistency using the [private PDF reader](../pdftext/README.md). The
operator must separately verify the publisher, current edition, authorizations,
reviewers and clock. Store the request, report and original privately. The
module has no network or publication path and grants no further rights.

## Open one passage

Run from the repository root on Linux. Use a new directory on a trusted
filesystem supporting hard links. This example generates fictional PDF bytes
and review evidence for a walkway project.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
from pathlib import Path
import json
from clauses.fixtures import sample

document = sample(
    ["Walkway conditions", "9 EMD payable by NEFT.",
     "10 Performance guarantee shall be 10% of the contract value.",
     "11 Paving works qualify, except maintenance contracts."],
    queries=["performance guarantee", "paving works"], excerpt_limit=32)
with Path("private/walkway.json").open("x") as file:
    json.dump(document, file, sort_keys=True)
PY
./tenderctl clauses extract-sections --input private/walkway.json --out private/index
python3 -B - <<'PY'
import json
from pathlib import Path
from clauses import extract_sections, open_section, validate
from pdftext import Reader

document = json.loads(Path("private/walkway.json").read_bytes())
report = json.loads(Path("private/index/clauses-decision.json").read_bytes())
assert validate(document, report)
assert report == extract_sections(document)
hit, = report["searches"][0]["hits"]
section = open_section(document, hit["section_id"])
assert section["number"] == "10"
assert section["fields"]["performance_guarantee"]["rate"] == "10%"
assert section["fields"]["pre_bid_deposit"] is None
print(section["raw"])
reader = Reader(document["source"], "A")
for citation in section["citations"]:
    location = reader.reopen(citation["locator"])
    print(location["page"], [r["upright"] for r in location["rectangles"]])
PY
```

## Prepare a request

Supply the same `source` and `hash` as a whole-document PDF request. The
source includes the [routing evidence](../ingestion/README.md) with the file,
transfer, checklist and current PDF grant. Every physical page must be
authorized, including any required completed manual reviews. Neither a
prewritten passage nor a digest alone is sufficient. For additional synthetic
examples use `clauses.fixtures.sample(["1 First page."], ["2 Second page."])`.

The optional request members are as follows.

* `queries` takes up to 16 printable strings of 1–128 characters for normalized
  search. To select a mode explicitly, use a list of objects such as
  `{"text":"net-worth","mode":"raw"}`. Raw search is literal and case
  sensitive. Normalized search folds case and whitespace. The index returns
  non-overlapping hits with the original spelling, raw character range,
  section ID and zero-based citation indices. Search never joins sections.
  Display hit warnings and follow every `context_ids` entry with
  `open_section` before interpreting the hit.
* `parser` defaults to V5, which also treats hyphens between letters and at
  alphabetic line wraps as spaces. V4 retains the hyphens. Each parser uses
  PDF reader A for traceable source lines. To retain an old reading, create
  `prior = extract_sections(dict(source=source, hash=digest, parser="V4"))`
  and pass it as `previous` to V5. The old index can have its own excerpt
  limit. Omit queries, estimates and annotations when preparing the prior.
  The reader reconstructs and checks that complete V4 decision against the
  same scoped source. V4 and V5 section IDs differ.
* `excerpt_limit` ranges from 16 to 512 characters and defaults to 240.
  Always show the continuation label when present. Open its `section_id`
  with `open_section` and read the full passage. The offset points to the
  first omitted character and `citation` selects the next affected line.
* `annotations` contains up to 64 entries, one per section ID. Each has
  `section_id`, an initial `reading` and up to 16 ordered `corrections`.
  Each correction carries `previous`, `corrected`, a reviewer code in
  `reviewer`, a nonblank `reason` and `at` in UTC with seconds and Z.
  Times must increase after the grant starts through the observation clock.
  Each reading must occur verbatim in that section and match the previous
  step. The `review` record keeps the initial and latest readings and full
  history, separate from source facts. Protect that history independently.
* `estimates` can hold a caller's unverified turnover string. Supplying it
  emits a warning and never fills a field. A null or absent field means
  unknown. No field is inferred from a different clause or parser.

## Interpret the evidence

Each section includes its decoded body lines in `raw`, with inferred spaces
and line breaks. `body_start` skips the heading. All ranges use zero-based
Unicode character offsets with exclusive ends. Each citation locates a
physical page starting at one, source runs, character ranges and rectangles.
The highlight covers the cited line. Consult the hit range for the matching
substring. Treat all extracted text as untrusted plain text.

Numeric headings begin a line, optionally with “Clause” or “Section”.
Explicit numbers retain zeros and parenthesized suffixes. `ancestry`
records the lexical path, including the section itself. Only a preceding
unique parent on the active path gets a `parent_id`. Standalone relative
labels remain unresolved. A quoted term followed by “means”, “refers to”
or “is defined as” can link later uses back to an earlier definition.
Schedule and annexure references use exact identifiers within this PDF.
Attachment headings should stand alone or separate the title with punctuation.
Missing or ambiguous targets have no resolved ID. Explicit schedules,
annexures, sections, chapters and parts establish a `container_id`. A new
container resets clause numbering, definition and conflict scope. This
reader treats recognized divisions as consecutive boundaries. It cannot
reconstruct an implicit end to a schedule.

A section's `context` links to explicit descendants and possible limitations
in ancestors or sibling branches. For example, opening 9(a) also points to
an exception written under 9 or 9(b). The reader uses the same first clause
number, document segment and container, even if intermediate headings are
missing. A governing schedule or section heading with limiting wording also
gets a link. The reader checks English markers such as “except”, “only”,
“exempt” and “waived”. It can miss unusual wording or mark an unrelated
restriction under the same root number for review.

Links carry previews and their own continuation indicators. The reader
withholds standalone field extraction when a section has contextual passages.
Check `review_subclauses`, `review_qualifying_ancestor` and
`review_qualifying_sibling` in both search and section warnings. Read the
linked passages together. Keep a set of visited IDs when following links
because a parent and child can link back to each other.

A repeated header or footer might contain a qualification. Each repeated
text run on an otherwise readable page appears as a searchable `margin`
section, apart from numeric page markers. These entries follow the body
sections and link from the affected passages with a
`review_repeated_margin` warning. Their citations use `margin` in place of
a body `locator`. Use `open_section` to check the original PDF span ID, page,
stream offset, wording and rectangles. Even harmless repeated text can
cause a field to be withheld until review. No applicability is assumed.

The index retains exceptions, negations and modal wording with source ranges.
`fields` uses a narrow English grammar for a single whole provision, including
experience, turnover, payment, exemption certificates, JV shares, duration,
annual value, bid validity, performance guarantees and deposits. Amounts keep
currency and printed digits. Use ungrouped numbers, Indian grouping for INR
or ₹ and three-digit groups for USD. Ordinary amounts allow up to two decimal
places. Crore and lakh figures allow four. Explicit alternatives between two
through eight work-count and percentage routes retain the OR operator.
Like-for-like minimum turnover values in a resolved branch are compared
within one document segment, preserving both conflicting passages without
selecting a value. The index cannot decide applicability, eligibility,
supersession or legal force. Review full source context and warnings.

Incomplete, ambiguous or unnumbered passages have no extracted amounts.
Body lines are joined within a paragraph. Recognized dangling phrases or
leading exceptions can connect adjacent paragraphs and pages. A blank,
failed, mixed, partial or warned page breaks the segment and marks the
preceding passage incomplete. Such pages and sideways layouts require
separate review. Missing physical content, unusual numbering, layouts,
terminology, standalone exceptions and implicit continuations can evade
these heuristics. Check the PDF visually before relying on a reading.

## Limits and checks

Use a regular UTF-8 JSON file with unique keys up to 4 MiB on disk and in
sorted-key encoding. The PDF reader limits also apply. The index accepts
up to 1,024 lines of 512 printable characters each, 131,072 total line
characters, 512 sections of 8,192 characters each, 128 defined terms,
1,024 definition and attachment links, 4,096 context links per index and
per search result set, and 1,024 search hits. It fails closed on unquotable lines,
unsupported input or an existing destination. Oversized jobs require
separate review in a restricted environment.

```sh
python3 -B -m unittest discover -s clauses/tests -v
./tenderctl clauses extract-sections --case P057.24 --out private/page-check
./tenderctl clauses extract-sections --case C057.09 --out private/security-check
./tenderctl clauses extract-sections --case all --out private/all-checks
```

The default directory is `evidence/clauses-extract-sections`. Case mode
writes one `clauses-decision.json` inside each selected P directory.
C057.09 runs P057.09 and P057.10. Higher C selectors map to the next P
number. Each saved `fixture` replays directly with `extract_sections`.
