# Link a fresh invitation to earlier procurement lots

Use `link_successor(new_notice)` for a private, offline comparison of one
fresh call with earlier invitations. It keeps the printed portal IDs, stable
tender IDs, individual lots and document references separate. A verified
edge records the two lots and the issuer's exact clause. Verification means
the supplied evidence agrees under these rules. The caller must verify the
publisher, authority, extraction, permissions, file authenticity and any
reviewer's identity independently.

## Read both calls for a road

Use Python 3.11+ with SQLite and a trusted private POSIX filesystem that
supports hard links. From the repository root, generate two fictional
issuer extracts. The first has a fee, a deposit and a BOQ. The second has a
new closing date and cites the prior lot by its zero-padded code.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
from base64 import b64encode
import json
from pathlib import Path
from retenders import link_successor
from retenders.fixtures import invitation

file = b"work,km\ncanal road,12\n"
first = invitation("BR71", "Works-07", "First call",
                   {"02": dict(deadline="2026-06-10T09:00", emd=4200)},
                   issued="2026-05-12", title="Canal road repairs", fee=240, boq=file)
next_call = invitation("BR95", "Works-09", "Second invitation",
                       {"E": dict(deadline="2026-07-12T10:00")},
                       issued="2026-06-15", title="Canal road repairs",
                       lineage="Replaces BR71 | Works-07 | 2026-27 | First call | Package 02 -> Package E")
panel = dict(current="BR95", invitations=[first, next_call], orders=[],
             files={"BR71": b64encode(file).decode()}, lookup="BR71",
             as_of="2026-06-18T11:00", known_at="2026-06-19T09:00:00Z")
result = link_successor(panel)
prior, fresh = [result["records"][k] for k in ("BR71", "BR95")]
assert prior["tender_id"] != fresh["tender_id"]
assert result["detail"]["successors"][0]["portal_id"] == "BR95"
assert fresh["predecessors"][0]["portal_id"] == "BR71"
assert prior["fee_inr"] == 240 and len(prior["documents"]) == 1
assert fresh["fee_inr"] is None and fresh["lots"]["E"]["emd_inr"] is None
assert fresh["documents"] == []
with Path("private/canal.json").open("x", encoding="utf-8") as out:
    json.dump(panel, out)
PY
./tenderctl retenders link-successor --input private/canal.json --out private/canal-review
```

Read `private/canal-review/retenders-decision.json`. The CLI refuses to
overwrite a decision. Keep each original input separately and use
`verify_lineage(panel, saved_result)` before trusting a stored projection.
Keep restricted data, credentials, signed links and personal information out
of these files. The reader makes no requests, sends no notifications and
grants no download, access or publication permission.

## Prepare a panel

Use one regular UTF-8 JSON file with unique keys. Both that file and its
sorted JSON representation must fit in 4 MiB. Supply the following fields.

* `current` is the exact printed portal ID. Optional `lookup` selects one
  record for `detail`. All records remain available by ID in `records`.
  IDs must be unique across the supplied register, even across channels.
* `invitations` contains 1–16 distinct, visible [rounds](../rounds/README.md)
  invitations, each with a single founding event and a complete lot
  manifest. Supply `orders` (up to 128), `as_of` in issuer local time and
  `known_at` in UTC with seconds and Z using the same rounds contract.
  Include all relevant issuer decisions, including reversals. Both the
  captured notice and the schedule receipt must have a UTC observation
  date on or after the issue day. Check time zone boundaries externally.
* Use a [C031 delivery](../identity/README.md) of kind `detail` per issuer
  call. This reader supports a specific reviewed text format. Each
  `observation.fields` entry contains only `name`, `raw` and `kind` set to
  `text`. The base64 response is the exact UTF-8 sequence of
  `name = value` lines in field order, one LF between lines, no final LF.
  Include `title`, `portal_id`, `reference`, `round`, `financial_year` and
  the evidenced `extra_division` and `extra_district`. Omit missing optional
  facts. `extra_fee_inr` is a printed whole INR amount, including explicit
  zero. `extra_reason` preserves the issuer's exact reasoning on each edge.
* Use up to 64 lots and 64 documents per event under the
  [lot register](../lots/README.md) rules. This adapter accepts issuer
  schedules encoded as JSON with the event fields `id`, `scope`,
  `predecessor` (null), `issued_on`, `expected`, `add` and optional
  `documents`, `estimate`, `emd`. The receipt in the added `evidence`
  member must supply the SHA-256 of that schedule *excluding* the receipt.
  Use the UTF-8 bytes of `json.dumps(schedule, ensure_ascii=False,
  sort_keys=True, allow_nan=False)` with default separators. Never assign
  this digest to an unrelated source format.
* A lot's optional `extra` object may name an `award`, an ordered string of
  earlier deadlines in `prior_closes` separated by ` -> `, or the three
  text fields `item`, `unit` and `quantity` (a positive integer up to 12
  digits). Use issuer-local ISO dates with time to minutes or seconds.
  Up to 16 prior closes must strictly increase through the registered
  deadline. These are historical facts from that call's schedule.
  Quantity changes require one-to-one mappings with identical item and
  unit. An absent fee or deposit stays null.
* For a call with one named file, optional `files` maps its portal ID
  to the standard base64 file bytes. Include `extra_file_sha256` in that
  call's delivery. [Cross-post adjudication](../dedup/README.md) checks the
  digest. Reports retain the digest and scoped references. Preserve the
  original bytes separately. Other bundles contain references only.
  Reused URLs are flagged for review.
* Optional `syndication` contains up to 24 independent listing or detail
  deliveries. Each must repeat the exact fields of the new call. For
  syndication include the literal whole-invitation qualifiers
  `extra_package` and `extra_lot` equal to `all` in the original and all
  copies, only where explicitly supported. All copies must adjudicate
  into the issuer's single group. Exact retries collapse. The expanded
  deduplication panel must also fit in 4 MiB.

## Cite a split or merged package

Use `extra_lineage` on the fresh call. This direct comparison accepts an
exact mapped clause in place of the narrower C036 `extra_predecessor`
format. Supply earlier founding records without earlier lineage clauses.
For example, an issuer may split A and preserve B.

```text
Replaces T8 | Road 08 | 2026-27 | First call | Package A -> Package East; Package A -> Package West; Package B -> Package B
```

The four identity cells name the earlier portal ID, reference, financial
year and round. Repeat a destination for a merged package. Join clauses
for distinct predecessor calls with ` || `. Cover all new lot labels
exactly, with at most 64 distinct pairs and 2,048 characters in the field.
Preserve spelling, case and leading zeros. The check requires a new ID, a
later day and a higher call number. Supported markers are first through
tenth or 1–99 with optional correct ordinal suffix followed by call,
invitation or round. A date extension cannot establish a new round.

An edge needs matching buyer, source, origin, tenant, selector, division
and district. Explicitly different worksite sets block verification.
The prior lot must already have elapsed, been withdrawn or been cancelled
before the new issue day under the rounds projection. Intraday precedence,
conflicts and unsupported call markers require manual review. An absent
prior record produces an `unresolved` citation. A matching title or
district can only place a suggestion in `review_queue`.

## Review an edge

First run without `reviews` and inspect each edge's evidence and two IDs.
Then append up to 128 findings, each containing the exact `edge` ID,
`action`, `operator`, UTC `at` and a plain-text `citation`. Use
`action="audit"` with boolean `correct` once per edge. Use
`action="revoke"` without `correct` to withdraw a mistaken edge. Reviews
must follow the evidence and fall within the knowledge cutoff. Keep the
ordered input and original projections in controlled storage. A reversal
preserves the old decision and removes both navigation links. The sample
reports observed precision only, including any audited link later revoked.
An empty sample gives null. An adverse finding suppresses alerts pending
review. It takes an explicit reversal to remove navigation.

A fully verified call with an open lot can yield one logical
`new_opportunity` alert across lots and syndicated copies. Use its stable
ID for idempotence across runs. All output describes the supplied panel
only and establishes no live availability.

## Replay the examples

```sh
python3 -B -m unittest discover -s retenders/tests
./tenderctl retenders link-successor --case C066.21 --out private/navigation
./tenderctl retenders link-successor --case all --out private/retenders
```

Each P066.01–26 selects an individual case. C066.21 covers P066.21 and
P066.22. Subsequent C selectors advance by one. Each case checks independent
facts, an intentionally wrong decision and a second replay with the
invitations reordered. The default directory is
`evidence/retenders-link-successor/P066.nn`.
