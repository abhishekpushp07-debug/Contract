# Diagnose drift in a saved register

Compare a caller-selected last good capture with a newer response from the
same reviewed source, tenant, URL and selector. Use Python 3.11+ with time
zone data. The command reads local JSON only. Its private report keeps the
public revision and baseline digest intact. Even a confirmed empty list
cannot withdraw an invitation.

## Replay three HTTP 200 responses

Run from the repository root with a fresh private directory. This example
uses a synthetic register on a reserved domain.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
from base64 import b64encode
import json
from pathlib import Path
from sources.onboarding import evaluate

url = "https://harbour.example/public"
scope = dict(buyer="port", source_id="harbour", tenant="docks", selector="piers")
route = dict(scope, url=url)
citation = dict(kind="official", source="Port directory p. 9", observed_at="2026-02-12T09:00:00Z")
identity = dict(candidates=[dict(route, display_name="Pier works")],
                links=[dict(route, evidence=citation)])
key = evaluate(identity)["profiles"][0]["source_key"]

def capture(markup, day):
    prefix = f"2026-05-{day:02}T10:15:"
    return dict(url=url, source_key=key, http_status=200, mime="text/html",
                observed_at=prefix+"00Z", fetched_at=prefix+"01Z", processed_at=prefix+"03Z",
                body_b64=b64encode(markup.encode()).decode())

good = """<main id="tenders"><table>
<tr><th>Reference</th><th>Title</th><th>Submission End</th></tr>
<tr><td>009</td><td>Quay</td><td>2026-06-08 14:00 IST</td></tr>
</table></main>"""
pages = ['<main id="tenders"><p>No tenders found</p></main>',
         good.replace("Reference", "Bid Reference"), "<p>Scheduled maintenance</p>"]
checks = [dict(identity=identity, request=dict(scope, operation="listing"), revision="R-01",
               baseline=capture(good, 1), current=capture(page, day), retention="fields")
          for day, page in enumerate(pages, 2)]
with Path("private/responses.json").open("x", encoding="utf-8") as handle:
    json.dump(dict(checks=checks), handle)
PY
./tenderctl drift diagnose --input private/responses.json --out private/comparison
```

Read `private/comparison/parser-drift.json`. The first check accepts
`confirmed_empty`. The second quarantines a missing reference column and
records the rename. The third quarantines `maintenance`. A zero command exit
means a report was written. Inspect each `disposition`, `current.issues`
and `ticket`. Python callers can pass the same object to `drift.diagnose(panel)`.

## Supply a comparison

Use a regular UTF-8 JSON file up to 4 MiB with unique keys and 1–32
independent checks. A new output name is required on a local filesystem
supporting hard links. Verify source identity, access, extraction and retention
rights independently. Keep credentials, personal data, signed URLs and
restricted material out of both input and output. Treat text as untrusted.

* Each check uses the [adapter](../adapter/README.md) identity and listing
  request. Supply two standard captures with an additional integer
  `http_status`. Each needs its own UTC clocks, canonical base64 bytes
  (at most 512 KiB decoded) and exact route. An optional lowercase hexadecimal
  `sha256` pins the bytes. The one-second cooperative adapter deadline applies
  separately to each parse. Invalid, unbound, stale, oversized or timed out
  evidence can abort the panel. Use a reviewed, populated, passing baseline.
* Set `revision` to the current public revision. Optional
  `proposed_withdrawals` lists distinct exact baseline references to suppress.
  These proposals never leave the report as public changes.
* Set `retention` explicitly. Use `summary` when permitted to store source
  metadata, digests, counts, positions and alarm codes only. Use `fields`
  when also permitted to keep headers, original nonblank values, distribution
  labels and file paths. Neither mode stores response bodies. The operator
  remains responsible for the original input, any private reports and expiry.
* Use MIME `text/html` for saved static listings. A separate class-only
  check uses an `application/pdf` baseline and [signature
  recognition](../validators/metadata.py) to reject replacements such as
  HTML errors. Matching a PDF signature establishes neither validity nor
  safety. No PDF contents are extracted.

### Supported listing and alarms

Use the exact XML-compatible HTML form in the example. Optional outer
`html` and `body` wrappers, one `section` around the table and one `tbody`
around all rows are supported. Use explicit closing tags and text cells.
Only a lone, visible paragraph with “No results” or “No tenders found” inside
the expected main landmark confirms empty. Attributes, apart from the
landmark ID and file href, hidden content, forms, scripts, DTDs, comments
and ambiguous replacements fail closed. Common sign-in and maintenance
messages are detected outside cells. This grammar cannot render CSS or
authenticate a portal.

Use up to 256 data rows, 32 columns and 8192 elements. Labels allow 128
characters and cells 2048. Row 1 is the header. A unique Reference acts as
the ID on this register. Comma, semicolon, pipe and newline separate
multiple IDs. Title and a fully zoned Submission End (or Deadline) are
mandatory. The [detail interpreter](../detail/values.py) checks money,
deadline and status wording. A blank becomes null. An unsupported deadline,
unknown status, unresolved price or all-zero money sample triggers review.
Unknown columns retain their labels and positions. A Documents cell is
blank or a single anchor with a static absolute path on the same origin.

The report fingerprints wrappers and ordered headers independently of row
count. A header or layout change quarantines the sample. Ratios use all
readable physical rows, including rows with missing identifiers. Missing
columns or unavailable rows cannot provide a ratio. File coverage below
half the baseline proportion trips an alarm. The Language and Tender Status
distributions use literal cell values. A new label or total variation of
at least 50% triggers review. These are conservative sample checks. A
healthy reading cannot establish coverage, continued permission or absence
of drift elsewhere.

## Check a proposed repair

For a quarantined listing with field retention, add a `repair` object.
See the editable example panels from `drift.fixtures.fixture(24)` for
per-record review and `fixture(26)` for incident handling.

* Supply `goldens.baseline` and `goldens.current` with independent expected
  `records` in source order and the matching body `sha256`. In the example,
  the expected record has `reference` equal to `009`, `title` equal to `Quay`
  and `deadline` equal to `2026-06-08 14:00 IST`. Include all fields for
  richer tables. For Documents use null or an object with `path` and `label`.
  The candidate reader handles the exact Reference to Bid Reference
  migration. Both releases replay both captures. A failed historic check
  or failed candidate check blocks shadow comparison and release.
* Shadow comparison pairs exact references and reports field differences.
  Optional `approvals` binds every entry in `reviews` to `source_key`,
  `selector`, `url`, `observed_at`, `sha256` and candidate `parser_version`.
  Use the exact verified current capture URL, including its path. A move
  to another host or path requires fresh reviews even when the tenant key
  and page bytes stay the same. A missing or mismatched URL rejects the
  clearance. Check `release.approval_scope` alongside the record decisions.
  Each review requires a distinct reference, reviewer, citation and boolean
  approved decision. Missing or denied reviews hold the record. The released list
  is a private recommendation. Verify reviewers and citations independently.
* Optional `incident` supplies inclusive UTC dates `first` and `last` over
  at most 31 days, a later `health` capture and an array of daily `replays`.
  The interval starts on the quarantined observation date. Its first replay
  must match that observation and digest. The local closure simulation needs
  a successful repair comparison, a healthy populated sample and a passing
  corrected replay for every day. The command schedules and dispatches
  nothing.

## Run checks

```sh
python3 -B -m unittest discover -s drift/tests
./tenderctl drift diagnose --case C030.22 --out private/shadow
./tenderctl drift diagnose --case all --out private/drift-cases
```

Case mode writes each P030.01 through P030.26 to its own
`P030.nn/parser-drift.json`. C030.22 selects both P030.22 and P030.23.
Subsequent C selectors shift by one. Each case verifies independent expected
facts, runs a second pass and checks a specific defect. The summary case
stores a synthetic recipe and digests. Use `drift.fixtures.expand` on its
stored fixture to regenerate the test panel in memory.
