# Read a private lot result

Use `classify_outcome(source_event)` from Python 3.11+ or run the CLI from
the repository root. Each read reconstructs one issuer invitation from
approved offline records. A ranking cannot fill in a successful bidder.
A letter of acceptance applies to its exact lot. The submission history
and previous provisional results stay available for inspection.

## Try a ranking followed by a letter

This example uses a fictional [lifecycle](../lifecycle/README.md) delivery
helper to make the posting and closing notices. The two result rows are
separate UTF-8 register extracts. Use a fresh private directory.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
from hashlib import sha256
import json
from pathlib import Path
from awards import classify_outcome
from lifecycle.fixtures import delivery
from lots import scope

posting = delivery("invite", "published", "2026-04-02T09:00:00Z", "Drainage contract")
binding = scope(posting)
rows = [dict(label="Lot " + code, citation="Schedule row " + code) for code in ("1", "2")]
receipt = dict(url="https://issuer.example/north/schedule", access="official_link_only",
               sha256=sha256(json.dumps(rows).encode()).hexdigest(),
               observed_at="2026-04-02T11:00:00Z")
issue = dict(id="schedule", scope=binding, predecessor=None, issued_on="2026-04-02",
             evidence=receipt, add=rows, expected=["1", "2"])
close = delivery("close", "closing", "2026-05-03T17:00:00Z", "Submissions closed")
panel = dict(invitation=dict(delivery=posting, events=[issue]), actions=[close], results=[],
             as_of="2026-06-15T16:00:00Z", known_at="2026-06-16T08:00:00Z")

def add(event_id, notice, when, assertion, **details):
    row = dict(id=event_id, buyer="parks", tenant="north", selector="works",
               reference="NW-017", lot="2", effective_at=when, published_at=when,
               notice=notice, assertion=assertion, **details)
    body = json.dumps(row)
    seen = "2026-06-15T18:00:00Z"
    panel["results"].append(dict(scope=binding, url="https://issuer.example/north/" + event_id,
        observed_at=seen, fetched_at=seen, processed_at=seen, body=body,
        sha256=sha256(body.encode()).hexdigest()))

add("rank", "L1 list", "2026-05-10T11:00:00Z", "Prices only", ranking=["Oak", "Pine"])
first = classify_outcome(panel)
assert first["results_index"] == []
add("accepted", "Letter of acceptance", "2026-06-10T09:00:00Z", "Order accepted",
    award_reference="LOA/2026/44", allocations=[dict(name="Pine")])
second = classify_outcome(panel)
assert second["lots"]["1"] == first["lots"]["1"]
assert second["lots"]["2"]["rankings"] == first["lots"]["2"]["rankings"]
assert [r["lot"] for r in second["results_index"]] == ["2"]
with Path("private/result-input.json").open("x", encoding="utf-8") as out:
    json.dump(panel, out)
PY
./tenderctl awards classify-outcome --input private/result-input.json --out private/result-run
```

Read `private/result-run/awards-decision.json` after a zero exit. Inspect
`review_required`, `warnings`, `invitation_warnings` and the lot's `audit`
before relying on a result. These are private decisions. No collection,
file access, mirroring, publication or bidding permissions are granted.

## Prepare a panel

* Supply a full [lots](../lots/README.md) input under `invitation`. Its
  `delivery` must be an issuer detail declaring a C034 `published` event
  with `extra_scope="package"`. Supply the complete lot history, without
  selection or cutoff. Use 1–64 exact lot codes in the common C033 and
  C034 alphabet of letters, digits, underscores and hyphens. The reserved
  code `package` cannot name a lot. Keep leading zeros and case.
* Use `actions` for 0–127 more C034 detail deliveries from the same official
  issuer, source, tenant, selector, origin and exact reference. Supported
  kinds are `closing`, `extension`, `clarification`, `bid_opening`, `withdrawn`
  and `cancelled`. Keep each logical event ID unique across submissions
  and results. Supply one round, without mirrors or duplicate deliveries.
* Give `as_of` for effective decisions and `known_at` for available evidence.
  Use UTC seconds ending in Z. Include only events effective and available
  within these cutoffs. Out-of-view entries reject the panel. C033 issuer
  dates apply on the stated day, with same-day lot revisions in issuer
  order. Review intraday applicability before including them.
* Supply 0–128 `results` captures like the example. Each has the exact
  `scope` from `lots.scope`, a static same-origin HTTPS `url`, the original
  JSON text in `body` and its lowercase UTF-8 `sha256`. Each row is limited
  to 65,536 bytes. Its `effective_at` is the signature time for an award,
  or the time the cited event took effect. It must precede or equal
  `published_at`. Both `observed_at` and `fetched_at` must be at or after
  publication and no later than `processed_at`. Retain the original
  approved data separately for verification.
* Use the example's common row fields and exact buyer, tenant, selector,
  reference, lot and applicable `round` and `financial_year`. Include an
  `assertion` of up to 2,048 printable characters. Optional `extra` accepts
  up to 32 named text columns. The reader preserves these fields and uses
  the literal `notice` and structured facts for classification.

| Issuer notice | Required facts and effect |
| --- | --- |
| `Award notification`, `Letter of acceptance` | Give the verbatim `award_reference`. At most one award per lot. |
| `Tentative rank list`, `L1 list` | Give `ranking` in issuer order. Each remains provisional. |
| `Decision pending` | An explicit pending status. Missing or unfamiliar notices stay unresolved. `Letter of invitation` confers no award. |
| `Contract value amendment` | Give the exact prior amount in `previous_amount` and a different `amount` in the same currency. |
| `Annulment of award` | Removes the current award from the index. The separate tender status is unchanged. |
| `Archived result` | The capture URL is the new issuer location. The prior URL remains in history. |
| `Awardee register` | Supply `names` from another issuer record. Different exact names hold the result for adjudication. |

The last four forms require the same `award_reference` and a `predecessor`
naming the current award or its latest amount amendment. The revision must
be later in effective time and cannot predate the prior publication.
Conflicting chains, duplicate IDs and an award preceding its opening or
closing fail the read. Replay the complete panel to apply another change.

An award can have `allocations` with 1–64 distinct `name` values. To give
counts, include positive whole `quantity`, text `unit` and positive whole
`units` per allocation. Each count is at most a trillion. The awarded sum
may be partial. The same 64-name bound applies to rankings and disclosures.

For the optional award `amount`, use INR, USD, EUR or GBP followed by one
space, or the ₹ symbol directly before the digits. Supply up to 15 integer
and six fractional digits, with optional lowercase `m` for millions. The
value equals `coefficient` times ten to the `exponent`. The literal, decimal
places and currency survive. Optional `tax` accepts `includes GST` or
`excludes GST`. Missing basis stays unknown, including on a revision.

An optional `document` on an award, amendment or annulment has a same-origin
static HTTPS `url` and `access`. Use `official_link_only` with a lowercase
`sha256` receipt, or `bidder_sign_in` or `deleted` without a hash. Restricted
or broken attachments produce audit items. A separate issuer declaration
can still support the event. No document is verified or fetched. An award
may include a different-origin `syndicated_copy` URL for attribution only.

## Interpret the result

`timeline` retains source metadata and orders by effective time, keeping
the lifecycle order first at a tie, followed by result IDs. Use each result's
`revision_id` with `lot_histories` and `lot_evidence` to find its exact bid
unit. `submission_history` preserves the original C034 projection. The lot's
`current_award` and `results_index` exclude annulled and conflicted awards.
Review `award_history` and the timeline for earlier assertions. Open or
withdrawn windows and tender cancellations conflicting with an award require
review. The reader checks the lot's C034 deadline in force at signature.
A signature before that cutoff requires a closing for the same lot,
effective strictly after its latest deadline declaration and no later than
signature. A later extension supersedes an earlier close for this check.
A simultaneous extension and closing with an outstanding deadline require
review unless a subsequent closure resolves the overlap. An extension
opening a submission window after signature also triggers review.
The lot's `conflicts` entry cites the award, deadline event and applicable
prior closing, even where the underlying C034 submission status is closed.
Advancing the projection clock or amending the price cannot
resolve a contradiction. No result creates an entry in `opportunities_index`.

The reader checks consistency of supplied evidence. The caller verifies the
issuer, document receipts, signature, lot assignments, exact tenant paths,
meaning of the statements and authority to use them. This reader accepts one
structured register format. It cannot authenticate the publisher, parse an
arbitrary notice or determine legal finality. Keep credentials, signed
links, personal and restricted content out of the panel. All text is
untrusted. Keep input and output private.

Use a regular UTF-8 file up to 4 MiB. The sorted, reserialized panel must
also fit. Duplicate JSON members and symlink inputs fail. Use a fresh
trusted directory on a POSIX filesystem supporting hard links. Competing
writers cannot replace an existing decision.

## Run the checks

```sh
python3 -B -m unittest discover -s awards/tests
./tenderctl awards classify-outcome --case P068.12 --out private/annulment
./tenderctl awards classify-outcome --case C068.03 --out private/milestones
./tenderctl awards classify-outcome --case all --out private/outcomes
```

Each P068.01–26 produces a separate `P068.nn/awards-decision.json`.
C068.03 runs P068.03 and P068.04. Later C selectors advance by one.
Each check requires the expected facts, detection of a specific faulty
interpretation and a deterministic replay. The default output root is
`evidence/awards-classify-outcome`.
