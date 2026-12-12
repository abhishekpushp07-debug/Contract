# Build a lot document checklist

Use Python 3.11+ with a time-zone database. This offline operation lists named
documents, including references in clauses and files that cannot be obtained.
It reads approved local material only. Source authenticity, applicable rights,
receipt accuracy and the coverage of the extracts require independent review.
The report grants no collection, download or publication permission.

## Run an example

From the repository root, use a fresh private directory. This example prepares
a synthetic invitation and two reviewed copies. The notice names a drawing
that has no URL. The filename extension has no bearing on retrieval status.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
from base64 import b64decode
import json
from pathlib import Path
from manifest import discover, lookup
from manifest.fixtures import BASE, detail, invitation, notice, review

panel = dict(invitation=invitation(), select="1", details=[detail(
    ("Notice Inviting Tender", "Group 1 | file=notice.txt | url=" + BASE + "notice.txt"),
    ("BOQ", "Group 1 | file=bill.txt | url=" + BASE + "bill.txt"))],
    notices=[notice("Group 1 | Clause 6 | Drawing A")])
docs = discover(panel)["documents"]
# The example helper makes synthetic copies and policy citations.
body = b64decode(panel["notices"][0]["capture"]["body_b64"])
panel["reviews"] = [review(docs[0], retrieved=True, contents=body),
                    review(docs[1], retrieved=True, contents=b"Harbour lights\n1 Lantern\n")]
assert lookup(panel, "1", docs[1]["document_id"])["state"] == "verified_retrieved"
with Path("private/checklist.json").open("x", encoding="utf-8") as output:
    json.dump(panel, output)
PY
./tenderctl manifest discover --input private/checklist.json --out private/documents
```

Read `private/documents/expected-documents.json`. Group 1 has three current
expectations, two obtained documents and one outstanding drawing. Its
`accessible_completeness` is `2/2`. The denominator counts only current
expectations explicitly reviewed for an offline copy. Always inspect
`outstanding`, even for a full fraction. A zero denominator gives null.
No result certifies that the issuer has supplied every document.

## Prepare an input

Give `discover(panel)` a JSON object with `invitation` containing a full
[C033 lot panel](../lots/README.md) with `delivery` and `events`. Each
issuer event contributes its scoped document references automatically.
Inherited documents stay link-only unless further restricted. Use the exact
printed buyer reference as the official ID in the additional panels below.
They must use the same tenant, selector and static HTTPS origin, with an
official citation for each capture URL. Give each reference the exact
printed lot label. A missing or ambiguous assignment rejects the input.

A printed reference may repeat across financial years or bidding rounds.
The founding delivery's `financial_year` and `round` define the required
qualifiers. Give the exact same values, including leading zeros, on each
matching listing row, detail table and notice page. Omit a qualifier only
when the founding delivery omits it. Use `Financial Year` and `Round`
as column or row headings. The [heading matcher](sources.py) also accepts
common aliases such as `FY` and `Call No.`. Duplicate, missing, extra or
conflicting qualifiers reject the whole input, including in a lot-specific
view. Rows with a different reference are ignored. Only the documented
explicit fields establish qualifiers. Verify upstream that the founding
scope is complete and unique.

The report and its source records retain the matched `qualifiers`. The
C033 event scope already includes the tender ID derived from the founding
delivery and its qualifiers. Rebuild reviews after any change to the
reference evidence or parser version.

* `listings` accepts [adapter listing panels](../adapter/README.md).
  Matching register rows use a Lot cell. Documents or File cells contain
  labelled anchors separated by whitespace or one standalone text label.
  Each anchor retains its ordinal and cell. A dotted final URL path segment
  supplies the listing filename. Use dedicated document columns.
  Multiple rows can list attachments for the same reference and lot.
  Each occurrence retains its own row and anchor, including repeated
  links. Within one capture, those rows must agree on the title and any
  unmapped columns that could carry additional identity information.
  Different lots under the same reference remain separate.
* `details` accepts [two-column detail panels](../detail/README.md)
  without a nested notice. After removing the qualifier rows, all
  unmapped rows are document rows. Put the issuer label in the header
  and the lot label followed by optional attributes in the value.
  A heading such as `Form for second round` paired with
  `Group 1 | file=offer.pdf` retains the entire issuer label. Only a
  recognized qualifier heading can supply a year or round.
* `notices` accepts adapter panels with operation `detail` and MIME
  `text/plain`. Each UTF-8 page starts with the two heading lines shown
  below. Separate pages with form feeds. Use the same heading throughout
  each capture, choosing `Notice Inviting Tender`, `Corrigendum` or
  `Pre-bid responses`. Where applicable, add separate lines such as
  `Financial Year: 2026-27` and `Round: 02` immediately after the tender ID
  on every page. Each subsequent line gives the lot, clause and
  label, followed by optional attributes. Page, line and clause remain in
  the evidence. The reader supports this explicit register layout only.

```text
Notice Inviting Tender
Tender ID: HAR-071
Group 1 | Clause 3 | See Annexure C
Group 1 | Clause 4 | BOQ | file=BOQ_A.XLS | size=130 KB | url=https://board.example/east/BOQ_A.XLS
Group 2 | Clause 5 | External reference 71 | issuer=Water ministry | url=https://water.example/manual/71
```

Use literal space-pipe-space separators. Omit unavailable attributes.
`file` is a basename and `size` is the published quantity with its unit
(B, KB through TB or KiB through TiB). Neither implies a verified copy.
Unsupported URLs produce a warning and a digest in place of the locator.
An external reference needs both issuer and URL. Only an amendment may
specify `replaces=BOQ-I`. The predecessor must have that exact label,
the same known role and the same lot. Cycles and ambiguous replacements
are rejected. The predecessor remains visible as `superseded` and leaves
the current checklist. See [the role vocabulary](sources.py) for the
recognized label prefixes. Unknown roles stay null with a warning.

Each named occurrence keeps a `reference_id` and a source locator. Join
`evidence.source_id` to `sources` for its capture URL, digest and clocks.
The `document_id` groups references only for the same lot, known role,
issuer and usable URL. Unknown roles and unlocated references retain
separate identities. Repeated names alone cannot establish equivalence.
The `revision_id` binds the complete set of references to that document.
Use `discover(panel, select="1")` or top-level `select` to project a
single printed lot code. The full input is validated first.
`lookup(panel, lot, document_id)` replays the lot view and requires an
exact match. Treat returned dictionaries as editable private reports.

## Review access and retrieval

First run discovery without `reviews`. For each independently reviewed
document, add a row to that array with the returned `document_id`,
`revision_id`, a policy `citation`, `observed_at` and `access`. The review
must cover the latest source observation. All clocks use UTC to the second.

| Access | Meaning in the checklist |
| --- | --- |
| Omitted review | A link is `first_seen`. A missing locator is `expected_unlocated`. C033 restrictions still apply. |
| `official_link_only` | Retain the official URL as `link_only`. |
| `restricted` | Require a plain-text `route` such as an office inspection instruction. |
| `reviewed_copy` | An independently approved, located expectation counts toward accessible completeness, even before an attempt. |

Only `reviewed_copy` supports `attempts`. External documents and URLs subject
to any explicit restriction cannot use that mode. Each attempt needs the
exact resource `url`, a UTC `at` timestamp and an `outcome`. Start at or
after review and use strictly increasing times. For `failed`, include a
plain-text `reason`. For `retrieved`, include `complete: true`, a positive
byte `length`, lowercase `sha256` and the original `body_b64` in padded
standard base64. The evaluator checks length and digest and omits the body
from its report. A failed retry retains `last_success_at` and earlier
receipts but counts as outstanding until a later success.

The caller verifies the access policy, identity of the copied bytes,
successful transport, file type and completeness declaration. There is no
live retrieval, content inspection, PDF parsing, arbitrary prose extraction,
archive expansion or automatic reconciliation of ambiguous references.

## Limits and checks

Use regular UTF-8 JSON with unique members, up to 4 MiB both on disk and
serialized with sorted keys and ordinary JSON spacing. Supply up to 16
captures per family, 512 KiB per capture or copy, 128 notice pages,
4096 characters per notice entry, 512 total occurrences after shared
references expand, 512 reviews and 64 attempts per review. The upstream
adapter, detail and lot limits also apply. Use trusted private directories
on a POSIX filesystem supporting hard links. Output names are exclusive.
Exclude credentials, personal data, signed URLs and restricted contents.
Treat all issuer text as untrusted.

```sh
python3 -B -m unittest discover -s manifest/tests
./tenderctl manifest discover --case C041.24 --out private/pair
./tenderctl manifest discover --case P041.26 --out private/route
./tenderctl manifest discover --case all --out private/checks
```

Each P041.01 through P041.26 produces its own
`P041.nn/expected-documents.json` with a synthetic input, expected facts,
decision, targeted negative control and fresh deterministic replay.
C041.24 covers P041.24 and P041.25. C041.25 covers P041.26.
The default root is `evidence/manifest-discover`.
