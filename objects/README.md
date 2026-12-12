# Reconcile private object references

Use Python 3.11+ on a trusted local POSIX filesystem with SQLite and hard
links. This module replays saved evidence. It makes no network requests and
does not publish anything. The CLI and `reconcile` build a temporary file
store and a private in-memory reference ledger. A trusted Python caller can
separately opt in to a durable private snapshot.

## Try two grants on one body

Run from the repository root. Both fictional buyers supplied the same
document. The second allows linking and private retention. Only the first
allows distribution.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
from pathlib import Path
import json

from objects import reconcile, validate
from objects.fixtures import source, request

body = b"%PDF-1.7\nSample contract conditions\n%%EOF"
first = source("pier", "marine", "south", body)
second = source("field", "parks", "inland", body, mirror=False)
panel = dict(sources=[first, second], grace_seconds=300, ttl_seconds=45,
             steps=[dict(op="acquire", at="2026-04-07T12:00:00Z", refs=["pier", "field"]),
                    request(first), request(second)])
received = []
report = reconcile(panel, deliver=lambda ref, data: received.append((ref, data)))
assert received == [("pier", body)]
assert len(report["inventory"]["objects"]) == 1
assert [r["allowed"] for r in report["audit"]] == [True, False]
assert validate(panel, report)
with Path("private/originals.json").open("x", encoding="utf-8") as output:
    json.dump(panel, output)
PY
./tenderctl objects reconcile --input private/originals.json --out private/reconciliation
```

Inspect `private/reconciliation/object-references.json`. Use a fresh output
directory. The CLI accepts a regular UTF-8 JSON file with unique members.
It creates a private receipt without overwriting any earlier one. A zero
exit indicates successful evaluation. Inspect the decisions for denials,
rejected acquisitions and incomplete or unavailable inventory. Invalid
inputs raise `ValueError` in Python. `validate(panel, report)` repeats
the whole replay and rejects altered evidence in the report.

## Supply caller evidence

Keep the panel and full report private. The caller must verify source
identity, the bytes, permissions, snapshots, clock, operator review and
permitted handling of all evidence. This checks their consistency. It
cannot authenticate a publisher, a review authority or a user. Supply
only approved offline inputs free of credentials and personal information.

Use at most 4 MiB both on disk and in sorted-key JSON. Set `ttl_seconds`
to 1–3,600 and `grace_seconds` to 1–86,400. Provide 1–8 `sources` and
1–64 ordered `steps`. Each source needs these fields.

* Give it a unique `id` of up to 48 ASCII letters, digits, underscores
  or hyphens, starting with a letter. Use a private `name` such as
  `Schedule.pdf`, an opaque filename of up to 128 ASCII letters, digits,
  hyphens, dots or underscores starting with a letter or digit. An unknown
  or conflicting extension withholds delivery. The receipt records the
  name, extension claim, reported MIME and minimal transfer inspection.
  Perform independent content and format checks before any actual reuse.
* Include a complete [transfer panel](../transfers/README.md) as
  `transfer`, its exact static `url`, and the complete original
  `body_b64` in canonical padded standard base64. Set `algorithm` to
  `sha256` and `digest` to the 64 lowercase hex digits. A missing
  algorithm prevents admission. The final transfer must be verified and
  visible to the authorized metadata reviewer. The body, URL and transfer
  reference must agree. A transfer can only back one reference per run.
* Set `kind` to `original` or `extracted`. The latter denotes a supplied
  private evidence file. This module performs no extraction. Supply
  `policy` with the reviewed `kind`, the exact `binding` and
  `transfer_id` from `transfers.verify(transfer)` (respectively
  `binding` and `history[-1].reference`), and complete dated
  [rights snapshots](../rights/README.md) under `snapshots`. Use at
  most eight versions with up to 16 rules per version. The transfer
  supplies the buyer as owner and the document role as class. Match the
  actual URL path and origin. A scoped `retain` grant is required.
  Public access requires a continuous `mirror` grant from capture and
  current retention rights. A link grant alone cannot serve bytes.
  Private extracted evidence also requires an `extract` grant at capture
  and at use. An operator needs an independent `operator_review` reference
  in this policy and a matching `review` on each request.

## Replay actions

Every step has `op` and `at`. Use nondecreasing UTC timestamps with
seconds and a final Z, beginning after all transfers finish. The ledger
preserves transfer precision. The rights engine rounds capture down to
seconds so the retention period cannot be extended by fractional seconds.

| Operation | Evidence and effects |
| --- | --- |
| `acquire` | Supply 1–4 uncommitted IDs in `refs`. Concurrent workers install immutable read-only content by hard link, check the stored hash and commit each eligible reference in its own SQLite transaction. A single upload may specify an expected `target` key of the form `sha256:<digest>`. |
| `download` | Supply `ref`, transfer `binding` and `audience` of `public` or `operator`. An optional `via` may be `direct` or `intermediary`. The response always specifies private, no-store caching. |
| `issue`, `redeem` | Use download fields plus an opaque `ticket` label. The run signs claims with an ephemeral HMAC key. Redemption checks the signature, scope, audience, exclusive expiry, current policy, reference state and actual object. Policy transitions can shorten the configured lifetime. No token leaves the replay. |
| `hash` | Supply a content `key`. Direct delivery is always unavailable, regardless of inventory. |
| `withdraw` | Stop access through `ref` and remove its retention justification. Other references keep their own rights. |
| `collect` | Supply a `key`. Check every active retention basis before deleting. A successful deletion records a dated audit and closes associated references. |
| `abandon`, `clean` | Stage an abandoned upload for `ref`, then clean eligible staging files. Retention restrictions take precedence over grace. |
| `storage`, `lose` | Set boolean `online` to replay an outage or recovery. Use `lose` with a `key` to model loss of a physical copy. Offline inventory is unknown. |
| `restore` | Supply `ref`, archived `body_b64`, `algorithm` and `digest`. Check an active reference, admission rights, ledger checksum and installed readback before serving. |

For single-reference failure drills, `acquire` accepts `readback_b64`
for a fresh object's observed bytes or `fault` set to `rollback` to force
a database constraint failure after promotion. An orphan has no delivery
route. A new `acquire` can verify and claim it, or `collect` can remove it.

Only authorized `download` and `redeem` actions produce bytes for the
optional Python `deliver(ref, bytes)` callback. The callback receives those
historical results in order after the whole replay validates. Use a trusted
offline sink. The CLI writes no body for caller input. The ledger, event
log, audit, inventory and manifest are private diagnostics. The manifest
describes public eligibility under the supplied evidence. It issues no
route. Schedule collection, enforce cache policy and confirm any required
purge separately in an operational system.

## Keep a private snapshot and check it after restart

Only a trusted operator can choose a destination. Pass an absolute path
outside this repository, below an existing operator-owned directory with
mode 0700. Choose a fresh name. Use the operator's verified UTC clock as
`at` on both calls. A panel cannot specify a filesystem destination.

This example uses the synthetic timeline above. The second Python process
reads the saved ledger and files with the original checksum. Keep that
checksum independently, with access controls and a separate audit trail.

```sh
umask 077
export PRIVATE_STORE="$(mktemp -d)"
python3 -B - <<'PY'
import json, os
from pathlib import Path
from objects import save_snapshot

panel = json.loads(Path("private/originals.json").read_bytes())
root = Path(os.environ["PRIVATE_STORE"])
receipt = save_snapshot(panel, root / "contracts", at="2026-04-07T12:01:00Z")
with (root / "pin").open("x") as log:
    log.write(receipt["snapshot_sha256"])
PY
python3 -B - <<'PY'
import os
from pathlib import Path
from objects import check_snapshot

root = Path(os.environ["PRIVATE_STORE"])
checked = check_snapshot(root / "contracts", expected_sha256=(root / "pin").read_text(),
                         at="2026-04-07T13:00:00Z")
assert checked["integrity"] == "verified"
assert checked["objects"] == 1 and checked["references"] == 2
assert not checked["download_allowed"]
PY
```

Saving replays the input from scratch and requires a complete, online
inventory with no orphan or staged files. Every supplied reference must
be committed, active and eligible for retention at the operator's time.
Unresolved MIME, a required purge or expired transfer evidence blocks
the entire snapshot. A current private retention grant may cover a
link-only reference. It confers no distribution rights.

The writer creates an exclusive 0700 directory, stores each verified body
once under its content key and binds the scoped reference records to those
keys in `ledger.json`. It syncs the read-only files and writes `COMPLETE`
last. Retain the returned `snapshot_sha256` outside that directory. The
read-only check requires this original ledger digest, rejects unexpected,
missing, writable or linked members and rehashes every body. It returns
counts and integrity status. It never serves bytes, renews permissions or
recreates tickets. A failed write can leave private partial files. A
missing completion record or pin makes the snapshot unusable. Use a new
directory for a retry.

The earliest retention deadline, transfer expiry or known change to the
relevant terms limits the snapshot check. Respect the exclusive
`verify_before` time. **The operator is responsible for deletion**, including
all replicas, failed writes and any copies created by this example. Purge
earlier on withdrawal or changed permissions. No background job enforces
retention or learns of new restrictions. Keep these plaintext files on
protected storage. Owner-only modes and checksum verification cannot
prevent modification by the owner or authenticate a replacement pin.

## Check the synthetic evidence

```sh
python3 -B -m unittest discover -s objects/tests -v
./tenderctl objects reconcile --case P045.07 --out private/rights-check
./tenderctl objects reconcile --case C045.01 --out private/key-check
./tenderctl objects reconcile --case all --out private/all-checks
```

The default output root is `evidence/objects-reconcile`. Each case places
`object-references.json` inside its P directory with the synthetic input,
input checksum, expected facts, decision, detected deliberate error and
serialized replay result. C045.01 selects P045.01 and P045.02 together.
C045.02 through C045.25 select P045.03 through P045.26 respectively.
