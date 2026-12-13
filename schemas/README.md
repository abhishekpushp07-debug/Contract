# Upgrade a private tender ledger and reverse the change

This offline migration adds an indexed alert address to an existing
[revision and outbox ledger](../revisions/README.md). It preserves issuer
references, source citations, original dates, changed fields, revision IDs
and every watch state. A new reader can use the address only after all
rows agree with the old reader. The old client can continue writing
throughout the change.

Use Python 3.11+, SQLite 3.35.5 or newer with foreign key support, local
time zone data and a trusted private POSIX directory. Back up the ledger
before changing it. Verify publisher identity, authority, permissions,
retention, watcher consent and the caller's access to **every** stream
independently. These checks establish internal consistency. No command
collects or publishes data, sends a notification or grants access.

## Rehearse a change

Run from the repository root in a fresh directory. This example uses
invented records on a reserved domain. Both requests are material, so
there are two pending inbox alerts.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from revisions import Ledger
from revisions.fixtures import notice, amend

first = notice("Canal-77", mode="current")
requests = [first, amend(first)]
plan = dict(action="migrate", retention="approved_private", batch_size=1,
            steps=["expand", {"batches": 1}, "reopen", "finish", "cutover"])
with Path("private/rehearse.json").open("x") as out:
    json.dump(dict(plan, requests=requests), out)
with Ledger("private/copy.sqlite") as ledger:
    for request in requests:
        ledger.publish(request)
with Path("private/switch.json").open("x") as out:
    json.dump(dict(plan, scopes=[first["scope"]]), out)
PY
./tenderctl schemas apply-revision --input private/rehearse.json --out private/check
./tenderctl schemas apply-revision --input private/switch.json --database private/copy.sqlite --out private/switch
```

The first command seeds a disposable ledger from the supplied requests.
The second changes the existing copy. Read the private
`schemas-decision.json` in each output directory. The final step should
show version 2, zero gaps and `served` set to `route`. A successful command
writes a report even when a requested cutover was held. Inspect `blocked`
and each step's status before relying on the new reader.

## Compare readers and reverse

```python
from pathlib import Path
import json
from schemas import apply_revision, read_snapshot

path = Path("private/copy.sqlite")
plan = json.loads(Path("private/switch.json").read_text())
scopes = plan["scopes"]
original = read_snapshot(path, scopes, reader="old")
assert read_snapshot(path, scopes, reader="new") == original
report = apply_revision(dict(plan, steps=["reverse"]), database=path)
assert report["steps"][0]["version"] == 1
assert read_snapshot(path, scopes) == original
```

`apply_revision(schema)` accepts the same JSON-compatible object as the
CLI. For a new rehearsal provide 1–256 [C040 requests](../revisions/README.md)
in `requests`. Each includes a [C031 delivery](../identity/README.md).
The resolver checks their shared identity bindings before the import.
For a durable migration pass `database=path` separately and replace
`requests` with `scopes`. Supply exactly one C040 scope for every stream.
This operation covers one whole private ledger. Use separate ledgers where
access differs. The caller must have reviewed private retention before
supplying `retention="approved_private"`. Keep secrets, restricted bytes,
personal details and signed URLs out of requests.

Choose a `batch_size` from 1 to 256 and supply 1–24 ordered `steps`.

| Step | Effect |
|---|---|
| `"inspect"` | Check the DDL checksum, scope inventory, foreign keys, history, alert eligibility and both readers. |
| `"expand"` | Add nullable `outbox.route`, a unique index, progress records and triggers. A C040 insert derives its new address within the same commit. |
| `{"batches": 4}` | Commit at most four batches. Each transaction fills previously missing addresses and saves the corresponding row journal and checkpoint together. |
| `"reopen"` | Close the connection and resume from the same SQLite file. |
| `"restore"` | Reconstruct lost checkpoints from committed row entries. Backfill and cutover do this automatically. |
| `"finish"` | Continue until no addresses are missing. Copy order uses the original scope, event, watcher and channel. |
| `"cutover"` | Stay on the legacy address if any are missing. Compare the complete candidate against reconstructed C040 events and alerts in one write transaction before switching. |
| `"retire"` | Postpone dropping legacy components. C040 clients and the original integrity constraints still depend on them. |
| `"reverse"` | In one transaction remove the derived address, index, triggers and migration tables. Keep all original history and delivery state, including changes made since expansion. |

SQLite transactions use snapshot reads and `BEGIN IMMEDIATE` for writes.
The migrator sets a two-second busy timeout for the single SQLite writer.
This is database-level exclusion. The operating system may resume a waiting
process later. A failed run can leave earlier commits intact. Stop on
schema drift or damaged evidence. Resolve discrepancies against the private
backup. After an interruption, rerun `expand`, `finish` and `cutover` with
the same complete scope inventory. If a new stream has arrived, review
access and refresh that inventory. The original columns remain authoritative
until cutover. Within a read, the new client uses one address format for
all rows. It rejects broken active addresses.

Each snapshot includes all events and all delivery states. A report
summarizes the counts and hashes, includes source-specific revision
evidence and preserves register warnings. Pending counts exclude leased,
ambiguous, confirmed and suppressed attempts. Inspect the full snapshot
for unresolved leases and ambiguous outcomes. Delivery IDs are private.
A CLI report uses a new owner-only file with exclusive installation after
the database commit. A report failure can require a fresh destination.

## Limits and diagnostics

* Use one UTF-8 JSON file with unique fields. The file and sorted input
  serialization are each limited to 4 MiB. Use an owner-only regular ledger
  up to 64 MiB, 256 revisions, 16 MiB of observation plus projection text
  and 4,096 alerts. The migration targets bounded local copies. Protect the
  database, backups and sidecars from direct writes and untrusted users.
* Temporary rehearsals also allow `online_expand`, `old_client`,
  `lose_checkpoint`, `rollback_batch` and terminal `drift`. These exercise
  a WAL reader across DDL, the original client, lost progress, a failed
  transaction and unexpected DDL. Fault injection is confined to a new
  rehearsal store.
* [Example inputs](examples.py) cover identity and foreign keys, orphan
  file references, half-open date partitions, repeated writes, two writers,
  process loss, WAL snapshots, bounded locks and synthetic query plans.
  Partition tests drop disposable date segments while retaining canonical
  event evidence. Performance probes run on generated SQLite tables with
  up to one million rows. Their plan and page results can vary by SQLite
  release. No production latency or capacity is inferred.
* The insert example retains nine alternating local measurement pairs on
  SQLite 3.53.1 and Python 3.12.14. It remeasures page growth using
  [write_sample](plans.py). Throughput uses the supplied median elapsed
  nanoseconds. The release example retains a separate monotonic measurement
  of `apply_revision` before attaching its timing receipt. Input and snapshot
  hashes bind the receipt. Replays verify those bindings and reuse the
  original timing sample. Verify the clock and measurements independently.

```sh
python3 -B -m unittest discover -s schemas/tests
./tenderctl schemas apply-revision --case C082.16 --out private/pair
./tenderctl schemas apply-revision --case P082.25 --out private/rollback
./tenderctl schemas apply-revision --case all --out private/examples
```

C082.16 runs P082.16 and P082.17. Later selectors shift by one case.
Each exercise writes a separate decision containing the fixture, expected
facts, a targeted negative check and a second run from sorted JSON.
