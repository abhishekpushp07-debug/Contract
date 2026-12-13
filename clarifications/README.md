# Read pre-bid questions beside the issuer's replies

`parse_minutes(packet)` produces a private, offline observation. It replays
[the invitation and lot association](../linking/README.md) for each register
entry and can reopen [the clause index](../clauses/README.md) for the applicable
bidding document. The caller checks the issuer, permissions, signatures,
transcription, date of effect and current edition independently. Hashes check
local consistency. The reader sends no alerts, makes no requests, grants no
rights and never edits terms, deadlines or eligibility.

## Reopen a cited condition

Use Python 3.11+ from the repository root on Linux. The following fictional
notice requests a waiver. The reply points back to the existing conditions.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from clauses.fixtures import sample
from linking.fixtures import request
from manifest.fixtures import invitation

document = sample(["8 Two completed contracts are required.",
                   "8(a) Include certificates.", "8(b) Only public works qualify."])
row = dict(id="Q31", page=2, row=4, lot="1", question="Please relax clause 8.",
           answer="Refer to clause 8")
payload = dict(notice=dict(heading="Pre-bid conference", meeting="M17"),
               minutes=dict(meeting="M17", url="https://board.example/east/minutes.json",
                            rows=[row]), document_hash=document["hash"])
panel = request(invitation(), ["1"], payload=payload, native="PB-17",
                observed_at="2026-04-07T13:10:00Z")
with open("private/meeting.json", "x", encoding="utf-8") as file:
    json.dump(dict(orders=[panel], document=document), file, sort_keys=True)
PY
./tenderctl clarifications parse-minutes --input private/meeting.json --out private/meeting-run
python3 -B - <<'PY'
import json
from pathlib import Path
from clarifications import parse_minutes, validate
from clauses import open_section

packet = json.loads(Path("private/meeting.json").read_bytes())
result = json.loads(Path("private/meeting-run/clarifications-decision.json").read_bytes())
assert result == parse_minutes(packet) and validate(packet, result)
question, = result["revisions"][0]["questions"]
assert question["status"] == "reference" and question["accepted_lot"] is None
assert result["applied_changes"] == result["alerts"] == []
print(question["question"], question["answer"])
link = question["clause"]
for sid in [link["section_id"], *link["context"]]:
    section = open_section(packet["document"], sid)
    print(section["raw"], section["citations"][0]["locator"]["page"])
PY
```

## Supply a packet

Supply a regular UTF-8 JSON file with unique object members. The file and
the standard sorted JSON encoding must each fit in 4 MiB. Choose a fresh
destination on a trusted filesystem supporting hard links. An existing
report is never replaced. Invalid evidence raises `ValueError` in Python
and fails the CLI with a nonzero exit.

* `orders` holds one to eight complete C062 input panels in observation
  order. Each must resolve locally to one parent claim with active lots,
  no alias or deadline edit, and the same complete invitation, lot set,
  buyer, tenant, selector, portal and meeting across revisions. Each panel
  must independently identify its order. The reviewed transcription below
  goes in the `payload` member of the cited register Body JSON. C061 limits
  Body to 16,384 characters. Keep each original capture with the output.
* Optional `document` accepts a C057 request containing `source` and
  `hash`. Include the same `document_hash` in every payload. Use a reviewed
  SBD copy for one linked lot and the same invitation. The PDF grant must
  remain valid at the last association decision. All passages and their
  context IDs remain in `terms.passages` in index order. Follow the section
  IDs with `open_section` to inspect physical source regions and warnings.
  Omit both members when the terms are unavailable. Missing, ambiguous,
  incomplete and other-lot references cannot establish a prior criterion.
* `notice` requires a `meeting` code and a `heading` of “Pre-bid conference”
  or “Pre-bid meeting”. Optional `lines` accepts up to 16 distinct facts.
  Supported forms include “Meeting on 2026-08-07”, “Meeting shifted from
  2026-08-05 to 2026-08-07”, “Queries close 2026-05-02”, “Bids close
  2026-05-06”, “Mandatory attendance for site visit only”, “Venue: Online”
  and “Venue: In person”. Dates are civil days with no implied time.
  Optional `footer` cannot supply a venue. A single notice may stand alone.
* `minutes` requires the same `meeting`, a static same-origin HTTPS `url`
  and up to 256 ordered `rows` with unique, increasing positive `page` and
  `row` coordinates. A question starts with a unique full `id` such as
  `Q02.1(a)`, a `question` and optional `lot` and `answer`. Omit an absent
  answer. Preserve original wording, including internal line feeds. A
  continuation has the coordinates, `continuation` equal to the active ID,
  and `answer`. It must follow immediately on the same page or continue
  on the next page. An ambiguous reply has the coordinates, `answer` and
  `candidates` naming two to 16 earlier IDs. Review all candidates. The
  reply stays in `unpaired`. Text cells allow up to 1,024 characters and
  joined answers up to 4,096. Optional `attachments` contains up to 32
  distinct `label` and static `url` objects. “Drawing D2” identifies a
  supplementary drawing. No attachment contents are assumed.
* Keep contacts out of the input when possible. Optional
  `minutes.attendees` accepts up to 128 objects with a `phone` field.
  These entries and the footer are excluded from the decision. The
  reader also rejects likely contacts in displayed text, including email
  markers and sequences of seven or more digits separated by punctuation
  or spaces. This can exclude legitimate codes, dates or amounts. It
  cannot reliably detect names or obfuscated contacts. Check and protect
  all inputs and outputs privately. Keep credentials and signed URLs out.
  Treat quoted text as untrusted.
* For a signed replacement include `supersedes` beside `minutes`. Give
  the preceding revision's `sha256`, `signed` set to true and the
  independent `signature_review` record code. The issue day must advance.
  The hash covers the sorted JSON minutes transcription excluding `url`,
  using unescaped Unicode and standard spacing. The register digest and
  Body digest separately bind the original observation. An unsigned
  change to the transcription produces a comparison and holds current
  selection for review. Superseded questions remain available.

## Read the decision

Use `revisions[].evidence`, the meeting URL, and each fragment's page and
row to locate a response. Compare replies by full ID and lot. The audit
counts paired replies separately from decisions. A deferred answer can
count as a reply. A missing answer remains in `unanswered`.

The narrow English reader recognizes whole replies such as “not agreed”,
“as per existing bid”, “Refer to clause 3.1(ii)”, “accepted for lot B”,
“decision to follow in C4” and “Refer to C7”. Corrigendum references are
unverified pointers. A lot column, a sole linked lot or an explicit ending
such as “for Lot B only?” can scope a question. Only the lot explicitly
named in an acceptance can be accepted. A different or unknown target,
bare yes or no, unfamiliar wording or ambiguous alignment calls for review.

“Clause 8 is relaxed for lot 1” can generate a private material alert when
a direct relaxation request matches that clause and the linked lot has
a unique, unconditional bidder requirement. The supported forms cover
completed works or contracts, years of experience and certificates.
Examples include “Two completed works are required” and “Each bidder
must submit a valid registration certificate”. A request naming the
criterion must agree with its type. Negation, exceptions, other parties,
other lots, unresolved context and unfamiliar wording require review.
This limited wording check cannot judge legal effect. Check every warning
and the complete source before relying on an answer. The reader assumes
a reviewed table transcription. It does not recover layouts from scans
or authenticate issuer statements.

## Verify the examples

```sh
python3 -B -m unittest discover -s clarifications/tests -v
./tenderctl clarifications parse-minutes --case P067.13 --out private/locator
./tenderctl clarifications parse-minutes --case C067.06 --out private/pair
./tenderctl clarifications parse-minutes --case all --out private/every-case
```

Case mode uses synthetic records and produces one `clarifications-decision.json`
per P directory. The default root is `evidence/clarifications`. C067.06
runs P067.06 and P067.07. Higher C selectors advance one P number. Each
saved fixture can be passed directly to `parse_minutes`. The examples
check expected observations, reject an altered decision and replay
serialized input.
