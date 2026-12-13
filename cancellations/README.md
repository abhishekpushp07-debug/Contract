# Apply cancellation and withdrawal orders offline

Use Python 3.11+ with SQLite. The reducer reconstructs one invitation and
its complete lot register from reviewed local records. It checks consistency.
The caller verifies the issuer, any signature, source bytes, access, legal
interpretation and completeness independently. No requests, file downloads,
publication, bidding or notification delivery occur here.

## Try a scoped order

From the repository root, use a fresh private directory. These helpers
create synthetic evidence on reserved domains.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from cancellations import apply_cancellation, validate
from linking import parent_key
from linking.fixtures import invitation, request

source = invitation("Canal-8", ["2", "02"], division="North")
claim = request(source, ["02"], native="Stop-3", issued_on="2026-05-18",
                observed_at="2026-05-18T12:02:00Z", citation="Order 3, page 1",
                payload=dict(action="Cancel only Lot 02", effective_at="2026-05-18"))
watch = dict(parent=parent_key(source), lot="02", id="watch-7")
notice = dict(candidates=[source], orders=[claim["amendment"]], watches=[watch],
              as_of="2026-05-18T18:00", known_at="2026-05-18T12:30:00Z")
result = apply_cancellation(notice)
assert validate(notice, result)
assert result["active_lots"] == ["2"]
assert result["lots"]["02"]["submission"] is None
assert len(result["intents"]) == 1 and not result["sent"]
with Path("private/notice.json").open("x", encoding="utf-8") as stream:
    json.dump(notice, stream, sort_keys=True)
PY
./tenderctl cancellations apply-cancellation --input private/notice.json --out private/decision
```

After exit zero, read `private/decision/cancellations-decision.json`. The
CLI accepts regular UTF-8 JSON files with unique keys. Both input and sorted
serialization must fit in 4 MiB. Use trusted local directories on a POSIX
filesystem with hard links. The CLI rejects existing destinations and
symlink inputs. Protect reported labels, evidence, text and links. Keep
personal information, restricted material and credentials out of inputs.
An invalid or unsupported notice raises `ValueError` or exits nonzero.

## Supply evidence

* Pass 1–16 complete [C033 invitations](../lots/README.md) as `candidates`.
  Give each founding event an explicit `expected` manifest. Only verified,
  earlier revisions to submission deadlines may follow it. Use
  [C062](../linking/README.md) `apply_deadline` to build these revisions.
  Keep the original inputs for verification. No reissue or transfer to a
  different invitation is performed.
* Supply 1–16 `orders`, each the `amendment` input to C062. Keep the
  product of candidate count and order count at most 64. Every order must
  resolve to the same single invitation via an exact issuer match. Include
  exact division, year, round and printed lot codes. For a whole tender,
  enumerate all units active in the founding register. Every effective or
  pending terminal order must target precisely its linked units.
  Corrections that also change deadlines or use a cross-portal alias need
  separate review.
* Give each order a unique C036-compatible Corrigendum ID. In the captured
  Body, supply a reviewed `payload` with `action` and `effective_at`.
  Optional `case` is a local audit ID. Optional `reason` needs an exact
  `excerpt` and positive integer `page`. Omitted reasons remain null.
  A reason, register title or an active listing cannot independently close
  or reopen a tender.
* Use Indian issuer-local time (UTC+05:30), `YYYY-MM-DDTHH:MM` with optional seconds for `as_of`
  and `effective_at`. For confirmed day-level effect, `effective_at` may
  be `YYYY-MM-DD`. An unknown effective date needs review before applying
  an order. Use UTC seconds ending in Z for `known_at` and log clocks.
  Supply only evidence assessed by `known_at`. A later effective action
  appears in the audit as pending. Rebuild at the desired cutoff to
  activate it. Publication, visibility, observation and decision clocks
  stay separate.

| Exact reviewed action | Effect |
| --- | --- |
| `Cancel entire NIT` | Cancel the complete invitation. |
| `Administrative withdrawal of entire NIT` | Mark the invitation withdrawn. |
| `Cancel only Package 2` | Cancel one printed unit. Use the exact [C036 unit type and code](../rounds/README.md). |
| `Revoke cancellation C-4` | Reverse that cancellation on precisely its lots. Other orders and expiry still apply. |
| `Bid opening postponed` | Record a postponement without changing submission dates. |
| `Bidder K withdraws offer` or `Supplier A withdraws during evaluation` | Record the named bidder's withdrawal. |
| `Corrigendum 3 hereby cancelled` | Record the named revision's revocation. Rebuild any affected register revisions separately before use. |

A C033 deadline revision can carry an internal event key that differs
from the printed corrigendum number. If an effective revocation covers
a revised lot, the reducer keeps its submission history and flags
`deadline_rebuild_required`. It withholds the current deadline and bid
action until the register is rebuilt with independent evidence. It
preserves an existing terminal status. The original invitation and
unaffected lots stay intact.

Replace example IDs with the reviewed codes. Unrecognized wording fails.
Use exact retries for duplicate deliveries. A later receipt for the same
unchanged issuer order adds evidence to one audit row. Conflicting reuse
of a native ID fails. The C036 transcript hash covers a reconstruction
from the verified fields. The audit keeps the original C062 Body digest,
source capture digest, anchor, linked lots and citation separately. None
of these establishes a publisher's authenticity.

## Read the private projection

`lots` contains the authoritative projection for each code. An open
window has a current `submission`. Every submission revision remains in
`submission_history` with its citation and receipt ID. Cancelled, elapsed,
withdrawn, undated and disputed lots have no bid action or current date.
`active_lots` is the active-only index. `bid_enabled` models that local
display only. `bid_allowed` is always false. Documents retain their exact
links, historical marker, scope and applicable `current_lots`. Inspect
`warnings`, `register_warnings`, `review_required` and the evidence in
each audit row before relying on a result.

Optional inputs support additional local checks.

* `watches` and `reminders` accept up to 256 rows each with an opaque
  `id`, exact `parent` from `linking.parent_key` and `lot`. Supply
  active subscriptions and queued reminders only. A closed lot invalidates
  queued reminders. Rescission never revives them. Each watch on a
  cancelled or withdrawn lot yields one unsent intent per lot.
* `alerts` accepts up to 16 historical log entries with `order`, UTC
  `at` and `citation`. A visibility timestamp enables measured delay in
  seconds. A UTC `cutoff` flags late observations independently of when
  the issuer published. No clock is inferred for missing alerts.
* `echoes` accepts up to 32 rows with `order`, a reviewed syndication
  `citation` and a single-row [C061](../amendments/README.md) corrections
  page as `capture`. The other origin must agree on the buyer, tenant,
  selector, native identity, publication, Body and register facts. An
  echo supplies corroboration only.
* `listings` accepts up to 32 single-row C061 notices pages on the same
  issuer channel. Use the buyer reference as Tender ID and an explicit lot.
  Body contains JSON with the exact `parent` key and `status` equal to
  `Active`. The reducer compares the observed time in Indian civil time
  with the cancellation and reinstatement intervals. An observation made
  while a terminal order stood remains a historical conflict after a
  rescission. Earlier observations and those beyond `as_of` cannot create
  a conflict. The listing never overrides an issuer order.

## Run the offline checks

```sh
python3 -B -m unittest discover -s cancellations/tests
./tenderctl cancellations apply-cancellation --case C065.07 --out private/withdrawals
./tenderctl cancellations apply-cancellation --case all --out private/examples
```

P065.01 through P065.26 each write one decision under their own directory.
C065.07 runs P065.07 and P065.08. Later C selectors advance by one. The
default output root is `evidence/cancellations`. For a saved case record,
`apply_cancellation(record["fixture"])` must reproduce `record["decision"]`.

The separate archive regression uses `data/sample.json` for Bihar
NIT-82/2025-26. It applies the 4 May extension and the 19 May cancellation
order. The archive records a withdrawal. Both that reading and a separate
formal cancellation example retain 27 May solely in submission history.
The test supplies illustrative captures, receipts, issue day and clocks.
