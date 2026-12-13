# Rehearse a private recovery

Use `recovery.restore(checkpoint)` to test when a scoped alert queue could resume after an outage. The rehearsal restores a separate SQLite ledger, reconciles later files against source evidence, reconstructs searchable revisions and compares each pending alert with the transport register. All working databases and object stores are disposable. Nothing reaches a publisher, subscriber, credential service or production database.

## Try a dated snapshot

Run at the repository root with Python 3.11+, SQLite, IANA time zone data and a trusted POSIX filesystem with hard links. Keep the scratch space, inputs and decisions private. The example uses a fictional board, a midnight backup and a revised bill of quantities (BOQ) acquired at 01:00.

```sh
umask 077
export PRIVATE="$(mktemp -d)"
export TMPDIR="$PRIVATE"
python3 -B - <<'PY'
import json, os
from pathlib import Path
from recovery import restore
from recovery.fixtures import panel

checkpoint = panel()
checkpoint["operations"]["regions"].update(prefer="B", disabled=["A"])
with (Path(os.environ["PRIVATE"]) / "input.json").open("x") as f:
    json.dump(checkpoint, f, sort_keys=True)

decision = restore(checkpoint)
assert decision["drill_signed_off"]
assert decision["versions"] == {"checkpoint": ["H1"], "post_checkpoint": ["H2"]}
assert decision["evidence"]["mismatched_links"] == 0
assert decision["dispatch"]["duplicate_deliveries"] == 0
old, changed = decision["dispatch"]["decisions"]
assert old["provider_id"] == "X" and old["key"] not in decision["resume_keys"]
assert decision["resume_keys"] == [changed["key"]]
assert decision["production_sends"] == 0
PY
./tenderctl recovery restore --input "$PRIVATE/input.json" --out "$PRIVATE/report"
```

Read `$PRIVATE/report/recovery-decision.json`. Exit zero means a private decision was recorded. A hold lists its `blockers`, empties the first fetch batch and releases zero alert keys. An eligible key still needs current authorization and a fresh worker check. A successful drill can have no eligible alerts, for example after a deletion.

```sh
python3 -B - <<'PY'
import json, os
from pathlib import Path
from recovery import restore, validate

d = Path(os.environ["PRIVATE"])
data = json.loads((d / "input.json").read_bytes())
report = json.loads((d / "report/recovery-decision.json").read_bytes())
assert validate(data, report)
data["operations"]["queues"][0]["attempted"] += 1
held = restore(data)
assert "cursor_unverified" in held["blockers"]
assert not held["resume_alerts"] and not held["resume_keys"]
PY
```

## Prepare an independent checkpoint

Use the JSON shape in [panel](fixtures.py). `restore` and `replay` return the same decision. `validate(checkpoint, decision)` replays the original inputs and rejects changes, including different JSON types. Use UTC timestamps with seconds and a final Z for operations. Keep request dates in their original format.

| Field | Contents |
| --- | --- |
| `scope` | One approved source ID, tenant, buyer and job. Keep distinct trust boundaries in separate drills. |
| `backup` | The same scope, a dated weekly full snapshot `at`, a key version label, original [revision requests](../revisions/README.md) and complete [file manifests](../blobs/README.md). Supply reviewed public evidence with explicit retention rights. |
| `marker_sha256`, `key_trials` | An independently stored digest of the logical backup and results of external key tests. Supply a key reference and the resulting plaintext digest or null per trial. Only the named version may reproduce the marker. A missing marker, absent match or ambiguous result prevents reconstruction. |
| `tail`, `tail_sha256` | An independently reviewed continuation through the verification instant, its digest and a `for_marker` reference to the backup. Include the complete replay log, newer manifests, link inventory, registry, deletions, dispatch history and transport audit. |
| `operations` | Timed observations, objective minutes, weekly schedule, dependencies, designated accounts, manual steps, registry and worker times, queues, lease expiry and replica verification. |

Calculate a digest with `hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()).hexdigest()`. Keep authenticated pins and the original inputs separately. Anyone able to change a panel can replace a co-located digest. The rehearsal checks consistency. The operator independently verifies publisher identity, authorization, complete histories, timestamps, retention, access, consent, trial results and receipt authenticity. Only include opaque account and key labels. Exclude credentials, addresses, signed URLs, personal information and restricted originals.

### Check evidence and deliveries

* Supply one tender lot stream. The scratch database receives the original requests. SQLite copies that ledger into a new database before applying `tail.wal` in order. This field contains logical revision requests. Exact duplicates reuse their event. A conflicting replay, missing predecessor or changed scope stops evaluation. The [schema reader](../schemas/README.md) verifies the resulting events and outbox. The original table counts and digest must stay unchanged.
* Provide the original attachment versions in `backup.files` and later arrivals in `tail.newer`. Each undergoes [stream admission](../blobs/README.md), private installation and readback. Recheck current terms independently before supplying any originals. Each `tail.links` row binds a request ID and digest to the observed local deadline, file reference and BOQ digest. All restored revisions must match the tender, source, lot, file role, URL, bytes and reviewed evidence. Unknown or missing files prevent signoff. All versions remain separate in the report. No input is deleted. The empty SQLite search index is rebuilt and queried by reference, lot and revision. Its private rows remain available for diagnosis even on a held run. Original official-link restrictions remain in force.
* Supply the complete [notification recorder](../dispatch/README.md) intent as `tail.dispatch`. Use one email cohort with at least one pending outbox entry. A founding reminder or later deadline change must cite the deadline source ID, official path, lot, printed reference and current version. Use the revision's known time for the event. This handoff supports Indian issuer-local timestamps with confirmed Asia/Kolkata evidence and an offset of 330 minutes. It preserves earlier register warnings in `evidence.checked`. Every pending watcher and channel must match one recorder job. Recovery supplies the recorder with every verified lot revision at its known time, including changes without a matching watcher. A superseded reminder cannot enter the resume list. An acceptance before a change retains its receipt even if confirmation arrives later. Compare each decision’s `revision` with `dispatch.latest_revision`. Omit caller-supplied updates and temporary links.
* Include a `tail.transport_audit` row for every canonical alert key. Its `provider_ids` list records every accepted send through the cutoff. Use an empty list only when absence of acceptance has been verified. Missing reconciliation, repeated acceptances, shared receipts and unresolved timeouts stop the queue. Prior acceptances and deliveries suppress the key. Deletions remove routes from the candidate list and active count. Attempts after deletion stop signoff. Existing private history stays available for the audit. Independently enforce any disposal obligations.
* Only immediately queued, unattempted, undeleted keys with matching audit evidence can enter `resume_keys`. Retry schedules and consent checks still belong to the recorder. After any change, refresh the complete reviewed continuation and replay it. The report alone cannot coordinate multiple workers or deliver a message.

### Check continuity and limits

The metadata recovery point objective uses backup age at outage. Discovery time ends at the first parse and attachment time ends at retrieval. The full recovery clock runs from request through verification. Durations use the supplied observations with second precision. The schedule checks up to 52 weekly full backups ending at the checkpoint. The access review requires KMS and object storage before the database, an available designated operator and attribution of each manual key replacement.

A worker starting before the registry loads remains paused. Each source needs a matching unexpired approval in `tail.registry`, the same tenant and buyer, a committed cursor and a budget within its grant. Revisit the last verified page, then retry the next uncommitted page. At most two sources enter the first batch with one initial request each. A failed replica checksum retains an available verified original and holds the drill. An outstanding lease blocks resumption. Regions, clocks, grants, decryption trials and operator availability represent caller evidence. No failover, account change or decryption happens here.

Use a UTF-8 regular JSON file with unique fields. The file and sorted input serialization must each fit in 1 MiB. Maximum nesting is 32 levels. Supply up to 32 requests and 32 files in each cohort, 64 links and queues, 256 jobs, 16 key trials and 16 manual steps. Underlying modules also apply their own limits. Malformed, inconsistent or unsupported records can raise `ValueError` before a report is available. Treat that as a hold. The CLI installs one closed mode-0600 report exclusively and refuses symlink traversal or replacement. Preserve the timestamped receipt including its digest of the decision before adding the `archive` field.

```sh
python3 -B -m unittest discover -s recovery/tests
./tenderctl recovery restore --case C086.04 --out "$PRIVATE/pair"
./tenderctl recovery restore --case all --out "$PRIVATE/cases"
```

Each P086.01 through P086.26 example records its synthetic checkpoint, expected observation, decision, rejection of a targeted error and replay from sorted and reverse-key JSON. Select C086.01 through C086.25 by topic. C086.04 covers P086.04 and P086.05.
