# Keep a revision history and pending watch alerts

Run this offline tool with Python 3.11+, SQLite, IANA time zone data and
a private local POSIX directory. A single transaction records a lot revision
and the pending alerts for its eligible watchers. No action contacts a
provider, advertises a live notice, authenticates an issuer or grants access.
Keep the database and reports private. They include opaque watch IDs and
reviewed source evidence.

## Commit an extension and open the ledger again

From the repository root, create a fresh private directory. This example uses
a fictional [conflict panel](../conflicts/README.md) on a reserved domain.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from conflicts.fixtures import invitation, revise
from revisions import Ledger, scope

panel = invitation()
target = scope(panel, "2")
with Ledger("private/trams.sqlite") as ledger:
    ledger.publish(dict(id="start", kind="notice", mode="backfill", prior=0,
                        scope=target, panel=panel, watches=[]))
revise(panel)
watch = dict(watcher="reader12", channel="inbox", scope=target)
request = dict(id="later", prior=1, scope=target, kind="amendment", mode="current",
               panel=panel, watches=[watch, watch, dict(watch, channel="email")])
with Path("private/extension.json").open("x", encoding="utf-8") as output:
    json.dump(request, output)
PY
./tenderctl revisions publish --input private/extension.json --database private/trams.sqlite --out private/extension
python3 -B - <<'PY'
from revisions import Ledger
import json

with open("private/extension.json", encoding="utf-8") as stream:
    request = json.load(stream)
with Ledger("private/trams.sqlite") as ledger:
    target = request["scope"]
    previous = ledger.as_of(target, "2026-06-09", "2026-06-15T16:00:00Z")
    assert previous["revision"]["facts"]["deadline"] == "2026-06-22T14:00"
    event = ledger.publish(request)
    assert event["revision"] == 2
    assert len(ledger.timeline(target)) == 2
    pending = ledger.audit(target)["unresolved"]
    assert [entry["channel"] for entry in pending] == ["email", "inbox"]
    print(event["summary"])
PY
```

Read `private/extension/revision-outbox.json` for the committed event and
a subsequent audit of the stream. The change moves the deadline to 30 June.
The repeated inbox subscription contributes one intent. The Python
`publish(request, database=...)` wrapper returns the same structure.
Omitting the database uses a new, empty, in-memory ledger, suitable for one
founding notice. Reuse a file to retain revisions across invocations.

## Supply one reviewed change

* Use one [C037](../conflicts/README.md) panel under `panel` with policy
  `v2`. Its resolver checks the founding invitation, applies
  [signed amendments](../amendment/README.md) and reconstructs the
  [submission window](../lifecycle/README.md). Include the reviewed issuer
  time zone for dates and times. The selected lot's supplied fields must
  be resolved, free of comparison warnings and traceable to the register
  or its signed amendments. Check the retained register warnings separately
  for omissions or observations that lacked a zone in the original tree.
  Unspecified fields stay absent. Review the register for completeness and
  confirm status, eligibility and access independently.
* Bind `scope` to the exact source key, tenant, selector, tender ID and
  printed lot code. Use `scope(panel, lot)` to obtain the key. The caller
  verifies that watch scopes, authority, receipts, signatures, clock
  evidence and citations are accurate. The ledger checks their consistency.
  Preserve original requests independently for evidence review. No
  credentials, contact details, signed links or restricted bytes belong here.
* Use an opaque `id` scoped to this stream. IDs for requests, watchers and
  workers take 1–128 ASCII letters, digits, underscores or hyphens. Begin
  with `kind="notice"`, `prior=0` and no orders for the selected lot. For
  each successive `amendment`, supply the last canonical revision number
  in `prior` and append one signed order for this lot. Preserve all earlier
  orders for that lot in sequence, including superseded changes. Keep the
  original register and clock citation. The resolver validates the full
  panel, including any intervening orders for sibling lots. Those orders
  stay outside this lot's revision chain and notification scope. The
  resulting event groups every field changed by this order. Each BOQ
  retains the exact version ID and link, with no retrieval rights.
* For a corrected founding register before signed orders, provide the
  preceding request ID in `corrects`. An `official_correction` requires a
  replacement register with a fresh issuer event and receipt digest. A
  `platform_correction` requires the same file receipt, issuer event and
  effective day and a changed `parser` ID. Supply the reviewed register
  transcription with the correction applied. Preserve the original
  identity delivery and selected field set. Correction notices link
  to the prior public event ID. Other kinds of correction need review.
* `mode="backfill"` is always silent. With `mode="current"`, material
  changes enqueue one pending intent per matching watcher and channel.
  A changed deadline must also be eligible under C037. A purely cosmetic
  edit creates a revision without intents. The cosmetic rule covers
  whitespace runs and a trailing full stop in specification or eligibility
  text. Other fields compare exactly. `summary` limits descriptions to
  field names, dates and amounts. The enclosing event is private.
* Supply up to 128 current `watches`. Each requires `scope`, `watcher` and
  a `channel` of `email`, `inbox` or `push`. Identical effective watches
  collapse within this event. Siblings and other tenants are excluded.
  A retried request needs the same full payload, including its watch
  snapshot. An exact retry returns the original event without replacing
  any delivery state. A changed payload with a reused ID fails.
* Use issuer-local `as_of` and independent UTC `known_at` as documented
  in C037. `first_seen` is the observation on the event's receipt.
  `processed_at` is when the evidence was processed. The ledger uses the
  panel's `known_at` as its availability time. Availability and effective
  day must each be nondecreasing. `as_of(scope, effective_on, known_at)`
  returns the latest event satisfying both inclusive cutoffs, or a null
  revision. Use YYYY-MM-DD and UTC seconds ending in Z. `timeline(scope)`
  rebuilds from the stored observations and checks the recorded projections,
  predecessor chain and IDs. `audit(scope)` recalculates the material digest,
  checks that all eligible intents exist and lists unresolved deliveries.

## Model a receipt or cancellation

Use the four positional arguments `scope, event_id, watcher, channel` for
each method. Supply verified UTC times with seconds as `at`. A call to
`ledger.claim(*address, worker="local", at=now, seconds=60)` returns a
lease with an increasing `fence`, or null when unavailable. The lease
lasts 1–3,600 seconds and expires at its stated instant. Reclaiming an
expired lease invalidates the previous fence even for the same worker.

Call `ledger.record(*address, worker="local", fence=lease["fence"], at=now,
outcome="confirmed")` to record a supplied result during that lease. Use
`ambiguous` for an uncertain receipt. The attempt then remains unresolved
for manual review without an automatic retry. Use `ledger.cancel(*address,
at=now)` on a pending or leased intent when a subscription ends. Remove
the watch from future snapshots separately. No method sends messages.
Exactly-once provider delivery is outside this model.

## Limits and verification

The UTF-8 JSON request and its sorted serialization with standard spacing
must each fit in 4 MiB. Selected evidence is capped at 128 KiB per revision,
with 256 revisions per stream and C037's separate order and panel limits.
Use trusted directories on a local filesystem supporting SQLite locks and
hard links. Keep the database owner-only. Use one connection per caller.
The CLI refuses duplicate keys, symlink inputs and report replacement.
Report creation follows database commit. If writing the report fails,
retry the same request with a fresh destination. Audit integrity relies on
trusted local storage and retention of the submitted evidence.

```sh
python3 -B -m unittest discover -s revisions/tests
./tenderctl revisions publish --case C040.05 --out private/pair
./tenderctl revisions publish --case P040.24 --out private/crash
./tenderctl revisions publish --case all --out private/examples
```

C040.05 runs both P040.05 and P040.06. Later pocket selectors advance by
one original case. Each P040.01–26 writes one `revision-outbox.json` under
its own case directory with expected facts, a targeted negative control
and a second run. The default output root is `evidence/revisions-publish`.
