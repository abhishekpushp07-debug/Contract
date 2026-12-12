# Inspect saved GeM bid observations

Use Python 3.11+ for a **private offline review**. The reader accepts structured
register exports and separately recorded issuer page reviews. It groups exact
GeM numbers, compares successive direct observations and reports missing
evidence. It makes no requests, reads no PDF files and never grants retrieval,
retention or publication rights. Live coverage stays unknown.

## Try two observations

Run this synthetic example at the repository root. It creates a scoped register
entry and an independent reference printed by an issuer.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
from base64 import b64encode
from hashlib import sha256
from pathlib import Path
import json
from sources.onboarding import evaluate

scope = dict(buyer="water-board", tenant="east", source_id="market", selector="water")
url = "https://gem.example/register"
citation = dict(kind="official", source="Example directory, entry 9",
                observed_at="2026-02-22T12:00:00Z")
identity = dict(candidates=[dict(scope, url=url, display_name="Water board")],
                links=[dict(scope, url=url, evidence=citation)])
key = evaluate(identity)["profiles"][0]["source_key"]
number = "GEM/2026/B/00079"
row = dict(number=number, title="Water testing", listing_class="global",
           department="Quality", office="East office",
           consignees=[dict(location="North depot", quantity=8, unit="kit")],
           closes_at="2026-03-24T15:00:00+05:30",
           documents=[dict(kind="bid_pdf", label="Terms", access="public",
                           url="https://gem.example/terms.pdf"),
                      dict(kind="annexure", label="Site plan", access="bidder_only")])
body = json.dumps({"rows": [row]}, ensure_ascii=False).encode()
capture = dict(source_key=key, url=url, mime="application/json",
               body_b64=b64encode(body).decode(), sha256=sha256(body).hexdigest(),
               observed_at="2026-03-06T09:30:00Z", fetched_at="2026-03-06T09:30:01Z",
               processed_at="2026-03-06T09:31:00Z")
entry = dict(channel="gem", permission_ref="Example grant 12", identity=identity,
             request=dict(scope, operation="listing"), capture=capture)
page = dict(source_id="board", tenant="east", reference="N/06/04", number=number,
            url="https://board.example/notice.pdf", sha256="a"*64, page=1, pages=3,
            observed_at="2026-03-05T11:00:00Z")
panel = dict(sources=[entry], issuer_reviews=[page],
             sample=dict(evidence="Example register p. 8", numbers=[number, "GEM/2026/B/91"]))
with Path("private/gem.json").open("x", encoding="utf-8") as handle:
    json.dump(panel, handle)
PY
./tenderctl gem inspect --input private/gem.json --out private/gem-run
```

After a zero exit, open `private/gem-run/gem-bid-record.json`. The one opportunity
has two appearances, an issuer reference followed by a direct observation. The
sample has one match out of two. The annexure is restricted. Both attachment
and amendment verification remain outstanding. The same Python API works on an
issuer page alone.

```python
from gem import inspect

report = inspect({"issuer_reviews": [page]})  # page from the example above
item, = report["opportunities"]
assert item["gem_observed"] is False
assert item["outstanding"] == ["gem_listing", "attachments", "amendments"]
```

## Supply your own panel

Use a regular UTF-8 JSON file with unique keys and integer quantities. The file
and the decoded panel serialized with Python's default JSON spaces and UTF-8
characters must each fit in 2 MiB. Supply at least one source or issuer review.
Use **one tenant and buyer** per panel. Up to 32 registers, 256 issuer reviews
and 1,024 appearances in total are supported. Omit unavailable optional values.
Malformed records, ambiguous identities, unsupported fields, duplicate
observations and an adapter failure reject the panel as a unit.

* Each `sources` entry adds `channel` and a nonempty `permission_ref` to the
  [offline adapter panel](../adapter/README.md). Bind the exact HTTPS URL,
  source key, buyer, tenant and selector to an official directory citation.
  The caller checks authenticity, permission scope and dates separately. Use a
  permission reference for this source and offline use only. Keep credentials,
  signed URLs, private content and personal information out of all inputs.
* Use `gem` for GeM registers, `cppp` for central republications or `licensed`
  for an approved feed. The first two accept `gem.gov.in` and `eprocure.gov.in`
  respectively, including subdomains. Reserved `gem.example` and `cppp.example`
  stand in for them in tests. Keep the same origin and channel for a source ID.
  Only `gem` counts as a direct observation within this supplied panel.
* The capture is the caller's **register JSON**, never raw portal HTML.
  Encode the exact UTF-8 bytes of `{"rows": [...]}` as standard padded base64.
  Its optional digest pins those bytes. Use `application/json`, 1–256 rows and
  up to 512 KiB per decoded register. The adapter also accepts lower `max_bytes`
  and a cooperative `budget_ms` of 1–5000 (default 1000). Capture clocks use
  UTC to the second. For `detail`, supply one row and an exact `request.official_id`.
* Each `issuer_reviews` entry requires the fields in the example. Use the
  literal printed issuer reference and GeM number. Supply a static HTTPS PDF URL
  (encoded spaces allowed), lowercase SHA-256 of the reviewed PDF, one-based
  page, total pages and UTC observation time. Optional `notice_id`, `gap` and
  `permission_ref` record caller evidence. Match the review to the file manifest
  before submission. This path records a citation only. It cannot prove the
  contents of a GeM file or establish permission for a GeM listing.
* Optional `sample` requires an independent evidence label and 1–4,096 distinct
  numbers for this tenant. The sample denominator includes missing numbers.
  Optional `untested_classes` adds up to 64 labels to the coverage limitations.

### Register row fields

| Fields | Accepted observation |
| --- | --- |
| `number`, `title`, `listing_class` | Required. Keep the full uppercase `GEM/YYYY/B/digits` bid or an `R` or `RA` reverse auction, including 1–24 ASCII digits and any leading zeros. Views are `domestic`, `global` or `all`. |
| `ministry`, `department`, `organization`, `office`, `worksite`, `status` | Independent plain labels. Status is the source statement. Plain labels must be trimmed, printable and at most 512 characters. |
| `consignees` | Up to 128 objects with `location` and optional `name`, positive integer `quantity` up to 10¹⁵ and `unit`. Quantities stay with each destination. |
| `closes_at`, `opens_at`, `issuer_published_at`, `search_visible_at`, `listed_at` | Timestamps to the second with explicit offset or Z. Only direct GeM entries may assert search visibility. Search lag uses issuer publication and search visibility. Processing and list dates never fill an amendment time. |
| `documents` | Up to 64 references with `kind`, `label`, `access` and optional `url`. Kinds are `bid_pdf`, `annexure`, `amendment`, `specification` or `attachment`. Amendments must also give the same `number` and may give `effective_at`. |
| `specification` | Supply `version`, `minimum` and the page evidence below. Use a specification, bid PDF or amendment. |
| `pdf_closing` | Supply `closes_at` and page evidence from a bid PDF or amendment. The listing clock stays separate. Conflicts generate a warning. |

Document access can be `public`, `bidder_only` or `unknown`. Only static
same-origin public HTTPS destinations are retained as URLs. Unsupported and
restricted destinations produce a digest and warning. Page evidence requires
a one-based `document` index pointing to a public reference with a supported
URL, `page`, `pages` and the reviewed PDF's lowercase `sha256`. Within one row,
citations for the same URL must agree on digest and total pages. Keep the original
reviews privately. The reader trusts the supplied transcription and cannot
validate it against a PDF or tell whether an attachment set is complete.

## Interpret the result

Follow each history record's zero-based `source` index into `sources` for
provenance. Register evidence coordinates refer to logical columns of the
submitted JSON, number and title first, then remaining keys in sorted order.
The observation reference binds the source key, URL, export digest, observation
time, operation and row. An issuer record instead uses a digest of the review.

For the same full number, compare successive direct observations from the same
source key, selector, URL, operation and view, ordered by observation time.
A material revision records changed business fields present on both sides.
Missing fields are comparison gaps. Clocks representing the same instant compare
equal, including amendment effective times. History keeps the printed offsets
and order. Comparisons ignore the display order of consignees and documents
while counting repeated records. Documents use labels, kinds, retained URLs and
stated effective times. A revision records an observed change only. It cannot establish
when an amendment took legal effect. A missing row never implies withdrawal.

Coverage counts direct document references, including repeat appearances.
Verification of contents and live completeness remain open. Always check
`warnings`, `outstanding` and the source history before using dates or status.
A separate [network decision](../network/README.md) and permissions review
would be needed for any online acquisition.

## Recheck the examples

```sh
python3 -B -m unittest discover -s gem/tests
./tenderctl gem inspect --case P023.16 --out private/versions
./tenderctl gem inspect --case C023.04 --out private/numbers
./tenderctl gem inspect --case all --out private/register-check
```

Each P023.01 through P023.26 runs its own synthetic example, targeted error and
fresh replay. C023.04 selects P023.04 and P023.05. Each later C selector maps
to the next P number. The default case output is
`evidence/gem-inspect/P023.nn/gem-bid-record.json`. Use fresh destinations on
a private filesystem supporting hard links. Concurrent writers cannot replace
an existing decision.
