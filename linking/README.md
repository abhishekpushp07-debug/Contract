# Link a reviewed amendment to its invitation and lots

Use Python 3.11+ with independent evidence of the authority, buyer, portal
and exact units covered. This offline reader replays the saved register and
invitation panels. It does not verify signatures or publishers, fetch files,
infer permissions, publish data or change persistent records.

## Try two submission changes

Run from the repository root in a new private directory. The example uses
synthetic notices on a reserved domain. The archive regression test reads
the two Saharsa submission changes from `data/sample.json` under Bihar
NIT-04/2026-27. It supplies illustrative register captures, receipts,
original issue day and observation times. It checks the entire unchanged
Darbhanga lot as well as the three submission dates.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from linking import resolve_parent, validate, apply_deadline
from linking.fixtures import invitation, request
from lots import inspect

notice = invitation("NIT-04/2026-27", ("01", "02"), financial_year="2026-27")
for number, issued, old, new in [(1, "2026-05-26", 10, 15), (2, "2026-06-13", 15, 22)]:
    panel = request(notice, ("02",), native=f"C-{number}", issued_on=issued,
                    observed_at=issued+"T12:00:00Z", citation="Page 1, item 1",
                    deadline=dict(before=f"2026-06-{old}T15:00", after=f"2026-06-{new}T15:00"))
    report = resolve_parent(**panel)
    assert validate(panel, report) and report["status"] == "linked"
    assert [row["lot"] for row in report["links"]] == ["02"]
    notice, = apply_deadline(panel)
    with Path(f"private/order-{number}.json").open("x", encoding="utf-8") as out:
        json.dump(panel, out, sort_keys=True)
one, two = inspect(notice)["lots"]
assert len(one["history"]) == 1 and one["deadline"] == "2026-06-10T15:00"
assert len(two["history"]) == 3 and two["deadline"] == "2026-06-22T15:00"
PY
./tenderctl linking resolve-parent --input private/order-2.json --out private/second
```

Read `private/second/linking-decision.json` after a zero exit. The CLI uses
regular, unique-key UTF-8 JSON and fresh outputs on a POSIX filesystem
supporting hard links. The file and its sorted serialization with standard
spacing must each fit in 4 MiB. Keep inputs and reports in trusted private
directories, with no personal data, credentials, restricted material or
signed links. Treat all text and links as untrusted.

## Build a caller panel

Supply `amendment` and `candidates` to `resolve_parent`, or the whole object
to `replay(panel)`. Invalid panels raise `ValueError`. The CLI exits nonzero
for invalid evidence or write failures. Inspect `status` even on success.

* Supply zero to 16 distinct, complete [C033](../lots/README.md) invitations.
  Include `delivery` and the full `events` chain with a matching `expected`
  manifest. Omit view selectors. Use the exact C031 fields `reference`,
  `portal_id`, `extra_division`, `financial_year` and `round` where available.
  Include only established issuer actions before the current amendment.
* In `amendment.discovery`, give a [C061](../amendments/README.md) input.
  Set `amendment.id` to its checked candidate ID and
  `amendment.body_sha256` to the matching discovery row's digest of the
  decoded Body text. Select a complete `new_id` with one observation and a
  linked Corrigendum. Review incomplete, syndicated, revised or file-only
  candidates separately. This reader expects a reviewed JSON transcript
  as Body. Use only material approved for local processing. If working
  from transcriptions, retain the source documents and original captures
  separately and identify the transcription as such.
* Body requires `issued_on` as YYYY-MM-DD, plain-text `citation`,
  `key_kind` and `parents`. An order's issue date may be no later
  than the Indian civil date of the earliest known publication, visibility
  or register observation. Optional `payload` is an opaque
  object for a subsequent reader. It cannot change the link scope.
  The optional `deadline` contains exact C033 `before` and `after` dates.
  Only explicit same-source, unconditional submission changes with known
  prior values are supported. Other types of change need separate review.

An example of the decoded Body text follows.

```json
{
  "issued_on": "2026-05-26",
  "citation": "Page 1, item 1",
  "key_kind": "reference",
  "parents": [
    {"reference": "NIT-04/2026-27", "financial_year": "2026-27", "lots": ["02"]}
  ],
  "deadline": {"before": "2026-06-10T15:00", "after": "2026-06-15T15:00"}
}
```

Each of one to eight parent claims needs one to 32 exact, distinct `lots`.
A printed register lot must agree with every claim. For several lots leave
the register cell blank and enumerate each affected unit. Match division,
financial year and round on both sides, including absence. Use claim keys
`division`, `financial_year` and `round`. Provide all applicable identifiers.
Every supplied identifier must agree.

| Claim field | Required evidence |
| --- | --- |
| `reference` | Verbatim buyer reference. Optional `package` must equal the reference, slash and single lot code. |
| `portal_id` | Exact portal code scoped by buyer, source, tenant, selector and HTTPS origin. |
| `href` | Exact static same-origin URL of the original issuer receipt and a matching Documents anchor on the row. |
| `worksheet` | Reviewed BOQ citation with `filename`, `sheet`, `cell`, `sha256` and `value` equal to the portal ID. The caller verifies the workbook, digest and cell reading separately. |
| `alias` | Cited cross-portal mapping from a supplied `portal_id`. Give target `source_id`, `source_key`, `origin`, `portal_id` and a `citation`. Buyer, tenant and selector must agree. Do not combine aliases with worksheet or href evidence. |

Set `key_kind` to `reference`, `portal_id` or `worksheet` for the single
value printed in Tender ID. Use `docket` only when the register identifies
the order itself, with identical Tender ID and Corrigendum codes. This
allows a single signed order to cite several parents.

## Interpret associations and review history

Only `linked` returns active `links`. Require every named parent and
lot to resolve. Check `warnings`, `history`, `discovery_warnings` and
individual `candidates`. Missing evidence can leave a case `unresolved`.
Contradictions and ties require `review`. Use `parent_key(notice)` and
the exact `lot` to select the input record. This key includes the
founding delivery and original event. Reused references can yield the
same C033 tender ID even across different observations. Each link retains
the C033 scope, lot ID, local code, portal ID, qualifiers, supporting
claim index and an association ID. Use the original panel and
`validate(panel, report)` to check saved output before use.

For each claim, exact eligible candidates score 1. Other scores are for
review only. Rule r5 weights title token overlap by 90% and target lot
presence by 10%. Rule r4 uses 80% and 20%. Scores are capped at 0.95 for
ineligible candidates. Titles use case-folded, NFC-normalized token sets
with combining marks and intersection over union. This is a heuristic
without language-specific segmentation. The review sample includes
scores between 0.70 and 0.80 inclusive. Even perfect title overlap needs
independent identifier evidence.

Optional `amendment.steps` contains one to 16 strictly increasing UTC
assessments with `at` and `rule` (`r4` or `r5`). Use seconds and trailing
Z. By default r5 runs at the discovery `as_of`. Start at or after that
cutoff. Each complete invitation enters only once all its observation
and receipt clocks permit. All must be available by the last assessment.
The total number of lot targets times assessments must be at most 256.

A step may include a single-claim `review` with `operator`, `case`,
`reason`, `citation`, `parent` and `action`. Use `approve` to choose an
eligible target, `replace` to correct an active selection or `revoke`
to detach that selection. Preserve the entire sequence. The caller
authenticates reviewer authority and maintains the decision log. A new
assessment without review rechecks the evidence. A revoked link stays
detached until approved. Inspect `history[].rebuilt` for the original
and revised timelines of changed associations. For a linked deadline,
`apply_deadline(panel)` returns detached candidate panels in input order
with the affected C033 events appended. Use those as the next order's
inputs. Replay from the original panels to correct a historical link.

Optional `amendment.audit` takes up to 512 distinct logged associations
with `id`, `citation`, `recorded` and `verified`. Each side needs an exact
`parent` and `lot`. The false-link fraction compares these supplied labels.
An absent sample produces null. The result makes no coverage claim.

## Verify saved examples

```sh
python3 -B -m unittest discover -s linking/tests
./tenderctl linking resolve-parent --case P062.10 --out private/tie
./tenderctl linking resolve-parent --case C062.23 --out private/pair
./tenderctl linking resolve-parent --case all --out private/examples
```

Each P062.01 through P062.26 produces its own decision, with independent
facts, an altered result checked for its specific failure and a second
run from serialized input. C062.23 covers P062.23 and P062.24.
C062.24 and C062.25 advance by one. Default outputs go to `evidence/linking`.
