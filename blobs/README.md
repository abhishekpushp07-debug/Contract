# Check and retain original document streams

Use Python 3.11+ with SQLite on a trusted POSIX filesystem supporting hard links.
The service handles approved offline inputs in a private, single-writer workspace.
No network operation, public route or paid service runs. The caller authenticates
the publisher, operator, job, evidence, current permissions and UTC clock.
This code checks their consistency. Keep inputs, outputs and checkpoints private.
Use evidence free of credentials and personal information.

## Try a private original

Run at the repository root. These fictional captures include an independently
reviewed [C045 source](../objects/README.md) for comparison with the incoming bytes.

```sh
umask 077
export PRIVATE="$(mktemp -d)"
python3 -B - <<'PY'
from pathlib import Path
import json, os

from blobs import BlobStore, commit_stream, save_checkpoint
from blobs.fixtures import manifest, commit, action, SCOPE, NOW

data = b"%PDF-1.7\nDock layout\n%%EOF"
m = manifest("docks", data)
parts = [data[:9], data[9:]]
assert commit_stream(m, iter(parts))["committed"]

root = Path(os.environ["PRIVATE"]).resolve()
received = []
query = action(m, "download")
with BlobStore(SCOPE) as store:
    receipt = store.commit_stream(m, iter(parts))
    assert receipt["status"] == "committed"
    store.request(query, deliver=lambda ref, body: received.append((ref, body)))
    assert received == [("docks", data)]
    pin = save_checkpoint(store, root / "archive", at=NOW)

with (root / "pin").open("x") as f:
    f.write(pin["sha256"])
with (root / "panel.json").open("x") as f:
    json.dump(dict(scope=SCOPE, steps=[commit(m, *parts), query]), f)
PY
./tenderctl blobs commit-stream --input "$PRIVATE/panel.json" --out "$PRIVATE/results"
```

Read `$PRIVATE/results/blobs-decision.json`. Exit zero means evaluation completed.
Inspect commit status, references, incidents, staged files, warnings and actual
delivery decisions. Caller-mode output omits original bytes, raw source URLs and
ticket values. Publication uses a private temporary file and exclusive hard link.
A second writer cannot replace a receipt. Use a fresh output directory.

## Restore a lost working ledger

The saved directory holds one verified body per visibility class and digest,
a ledger of scoped manifest hashes and a final completion marker. Keep the pin
and exact original manifests separately from this plaintext directory. In the
example they share a scratch parent for convenience. Run another process with
the same `PRIVATE` variable.

```sh
python3 -B - <<'PY'
from pathlib import Path
import json, os
from blobs import restore_checkpoint

root = Path(os.environ["PRIVATE"]).resolve()
panel = json.loads((root / "panel.json").read_text())
m = panel["steps"][0]["manifest"]
at = "2026-04-07T12:04:00Z"
with restore_checkpoint(root / "archive", [m], scope=panel["scope"],
                        expected_sha256=(root / "pin").read_text(), at=at) as store:
    assert store.request(dict(panel["steps"][1], at=at))["allowed"]
    assert len(store.report()["objects"]) == 1
PY
```

Choose a new absolute destination outside the repository under an existing
owner-only directory with mode 0700. Checkpoints accept complete, healthy hot
originals at their original location with active retention and no replicas,
staging, removals or incidents. Restore requires a trusted pin, the complete
original manifest set, matching scope and a time before the exclusive
`verify_before` deadline. It checks every member and replays each original
through admission before returning a context. Tickets and working state are
ephemeral. Exact retries cannot duplicate references. Before using any snapshot,
check for changed permissions or withdrawals independently. The operator must
purge expired or revoked snapshots, manifests, partial writes and other copies.
No background task enforces disposal, hold expiry or changed terms.

## Caller contract

* `commit_stream(manifest, stream)` checks one iterable of nonempty `bytes`
  in a fresh context. The receipt includes its final `inventory`. For multiple
  references or deliveries use `with BlobStore(scope) as store`, then
  `store.commit_stream(manifest, stream)`, `store.request(step, deliver=...)`,
  `store.action(step)` and `store.report()`. Supply a trusted local synchronous
  callback taking `(reference_id, bytes)`. Only a successful download or
  redemption passes bytes to it. The store takes its own copy of the manifest.
  Returned receipts and reports can be edited without changing retention,
  access decisions or subsequent reports. Close the context to discard temporary files.
* Scope identifies `source_id`, `tenant`, `buyer` and `job` by opaque ASCII
  codes. Use the same scope in the store, manifest and each request. Each
  manifest contains an original C045 `source` with verified transfer, rights
  history, filename, reference ID, digest and full expected body. Give the
  manifest `at`, HTTP `status`, exact `mime`, optional integer `content_length`,
  `region` code and `zone` of `public` or `restricted`. Use nondecreasing UTC
  timestamps with seconds and final Z. Use an independent job per trust boundary.
* Admission requires retention, original evidence, valid transfer and matching
  scope. Public copies also require continuous mirror permission. Restricted
  copies use separate storage and cannot be served. A local `expires_at` may
  shorten retention. An optional `hold` with `id` and later `until` keeps the
  object private after local expiry, subject to source rights. Every time
  advance rechecks rights. Another eligible reference to the same content can
  independently justify retaining it. A hold cannot extend source grants.
* The service hashes all parts and checks the saved transfer, length, MIME,
  login/error envelope and staged contents. An `OSError` or `EOFError` from
  the iterator interrupts the transfer. A verified prefix may stay private
  until cleanup. Retry with the complete stream. Promotion uses an exclusive
  link, read-only bytes, readback verification and a separate SQLite reference
  transaction. An unreferenced object has no delivery route. A failed retry
  cannot replace an active reference. Refetch a changed file under a new ID
  and a new dated transfer. This preserves the old observation.
* Limit each part to 64 KiB, each stream to 1,024 parts and 4 MiB, and all
  streamed bytes per context to 8 MiB. Use at most 128 references, 256 timed
  operations and 4 MiB of combined JSON manifests. The CLI accepts a regular
  UTF-8 JSON file up to 4 MiB, including its canonical sorted representation,
  with unique keys. Full evidence and encoded parts consume this budget.
  Caller-mode CLI panels contain `scope` and ordered `steps`. Each commit
  has `op` set to `commit`, a `manifest`, and `parts_b64` as canonical standard
  base64 strings. Optional booleans `interrupted` and `rollback` exercise a
  stopped iterator or a real constraint failure after installation.
* Every other step includes `scope`, `op`, `at` and, for a specific original,
  its `ref` and C045 policy `binding`. Python `replay(panel)` returns the same
  private decision as input mode. `validate(panel, decision)` recomputes it
  and rejects changes at the first differing field.

| Operation | Evidence and effect |
| --- | --- |
| `download`, `issue`, `redeem` | Public access only. The latter two require an opaque `ticket` label. Signed offline grants expire after at most 600 seconds, clipped at known policy changes and expiry. Redemption rechecks scope, reference, actual bytes and current rights. No token or working URL leaves the context. |
| `move`, `transition` | Supply a destination `region` or positive `after_days` threshold. Move one local copy between region or tier directories. |
| `restore_start`, `restore_finish` | Record the supplied interval for a cold copy and rehash before returning it to the hot tier. Local steps model regions and archive times. They do not measure provider latency. |
| `retention`, `scrub` | Inspect retention after advancing time or verify the stored copies. Hash damage quarantines the version across its active references. |
| `replicate`, `damage`, `lose`, `detach` | Private fault drills only. Create one or two additional `copies`, flip a byte in zero-based `copy`, remove the primary, or clear a reference pointer. These operations affect only disposable working files. |
| `recover` | Reattach only the original `sha256` after checking the detached reference and local bytes. |
| `orphans`, `clean`, `ages` | Job-wide actions omit `ref` and `binding`. Find or remove abandoned parts after 600 seconds, or count physical originals by age. |
| `egress` | Job-wide. Supply `meter_id`, `outbound_bytes` and `paise_per_gb`. Cost uses decimal GB rounded half up to paise. Supplied meter evidence is separate from replay delivery counts. |

The SHA-256 and format checks establish consistency with supplied evidence.
They do not establish authenticity, full document validity, malware safety or
operational availability. The owner can modify local files and replace a
co-located pin. Protect the local workspace and independently retain audit
evidence. This service supplies no user authentication or production backend.

## Verify the drills

```sh
python3 -B -m unittest discover -s blobs/tests -v
./tenderctl blobs commit-stream --case P083.04 --out "$PRIVATE/interruption"
./tenderctl blobs commit-stream --case C083.07 --out "$PRIVATE/dedup"
./tenderctl blobs commit-stream --case all --out "$PRIVATE/checks"
```

P083.01 through P083.26 each write a `blobs-decision.json` in their own
directory with synthetic input, expectations, decision, mutation rejection
and serialized replay result. C083.07 covers P083.07 and P083.08 together.
The remaining C083 pockets select their corresponding single cases.
