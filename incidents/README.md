# Review a source incident offline

Call `incidents.handle(source_incident)` with the retained history of one
incident on one cited route and tenant. Inspect `public` for a contractor
view of the affected feeds, lots and documents. Check `status`, `blockers`
and the private evidence before using it. A listing can still be observed
while a bill of quantities (BOQ) remains unavailable. No operation in this
package collects a page, changes a projection, contacts anyone, grants
access, sends a correction or releases a feed.

## Try a failed BOQ

Run from the repository root with Python 3.11+ and a fresh private folder.
The clocks, host, review and check below are fictional.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from incidents import handle, validate
from sources.onboarding import evaluate

site = dict(buyer="harbour", source_id="piers", tenant="east", selector="works",
            url="https://harbour.example/works")
citation = dict(kind="official", source="Fictional board index", observed_at="2026-04-01T00:00:00Z")
identity = dict(candidates=[dict(site, display_name="Pier works")],
                links=[dict(site, evidence=citation)])
route = dict(source_key=evaluate(identity)["profiles"][0]["source_key"],
             selector=site["selector"], url=site["url"])
trace = "08" * 16
failure = dict(route, trace_id=trace, feed="documents", attempted_at="2026-04-10T07:00:00Z", status=503)
monitor = dict(identity=identity, jobs=[failure], now="2026-04-10T07:30:00Z",
               access=dict(route, reference="private-review", retention="summary"),
               adapter_version="works-2", normalization_version="cells-2")
review = dict(route, citation="access-review", retrieval="pending",
              since="2026-04-01T00:00:00Z", until="2026-05-01T00:00:00Z")
file = dict(route, trace_id=trace, notice="RW-01", lot="002", revision="V4",
            document="schedule", role="boq")
panel = dict(incident="I-8", owner="doc-team", monitor=monitor, review=review, checks=[file])
report = handle(panel)
assert validate(panel, report)
assert report["public"]["gap_visible"] and report["public"]["unresolved_files"] == 1
assert report["public"]["coverage"]["listing"]["state"] == "unknown"
assert report["next_step"] == "source_owner_review"
with Path("private/incident.json").open("x", encoding="utf-8") as output:
    json.dump(panel, output)
PY
./tenderctl incidents handle --input private/incident.json --out private/incident-run
```

Read `private/incident-run/incidents-decision.json` after a zero exit.
The phase remains open for the single reported file. Missing ownership
triggers escalation. `validate(panel, decision)` recomputes a decision and
raises `ValueError` on a mismatch. The CLI rejects malformed input and
occupied report names, including concurrent writes. Use trusted local
directories on a POSIX filesystem supporting hard links.

## Build a snapshot

Use a regular UTF-8 JSON file of at most 4 MiB with unique property names.
The same limit applies to compact JSON through the Python API. Use
whole-second UTC timestamps ending in Z. Use opaque internal identifiers
up to 80 ASCII characters. Exclude credentials, signed URLs, personal data
and restricted bytes. Keep all inputs and reports private and dispose of
them under the applicable retention review.

* `monitor` uses the [C084 jobs input](../telemetry/README.md) with one
  cited profile, a summary retention reference, adapter and normalization
  versions, `now` and 1–256 jobs. Supply the complete relevant history in
  each call. Jobs on a feed must finish before its next attempt. Observation
  cannot precede the attempt. Only a successful parse or confirmed empty
  result can give a feed check. A failed HTTP 200 parse degrades that feed.
  HTTP 304 is neutral. It cannot open a gap, establish a fresh check,
  supply a receipt or count towards a recovery trend. A batch containing
  only unchanged responses lacks the failure evidence required here.
  See `health` for the separate transport and parser evidence.
* Give one `incident`, an optional `owner` from [operations](../ops/README.md)
  and an optional `alert_at`. The first failure comes from observations,
  failed attempts or a missing manifest entry. Supply at least one failure.
  Omitted feeds and unknown timestamps stay unknown.
* Repeat `source_key`, `selector` and the exact static `url` on each scoped
  record, as in `route` above. The scoped `review` supplies a citation
  and a half-open interval from `since` through the instant before `until`.
  Retrieval may be `allowed`, `pending`, `unknown`, `blocked` or `withdrawn`.
  Only a current reviewed allowance can support recovery. A login page,
  consent boundary, 401 or 403 requires separate source owner review.
  Supply the cited superseding allowance with a start strictly after
  the latest denial finished processing. Only later replay and checks
  within the reviewed interval can qualify. The incident keeps its
  original access classification after the review clears and service recovers.
  No permission follows from a route citation or a successful check.

### Reconcile the files

Use the document identifiers and role evidence from the
[availability review](../availability/README.md). Scoped `checks` map each
document job trace to exactly one `notice`, `lot`, `revision`, `document` and
`role` (`boq`, `drawing`, `sbd`, `other` or `unknown`). Supply a `receipt`
with a unique opaque `citation` and the response `sha256` for a verified file.
The job must report a parsed single result. A page poll alone never verifies
a document. A 404 marks a missing file, while denied access stays gated.
A 410 needs an explicit `expired_link_review` reference to classify expiry.
A recorded access boundary can cite a `consent_gate_review`.

Each scoped `manifests` entry has `notice`, `lot`, `revision`, `citation`,
`observed_at`, a `published` list of document and role pairs, and a `held`
list of document IDs. Supply one dated inventory comparison per affected
lot revision. Each missing entry creates a gap. A prior verified receipt,
another revision, another notice with the same lot number or an unrelated
route check cannot clear it. Maximums are 128 manifests, 128 files per
manifest and 256 distinct files overall. An unscoped document failure leaves
its extent unknown and prevents closure.

### Record repair and verify recovery

A scoped `repair` supplies `triaged_at`, optional `edit_at`, `repaired_at`,
`replayed_at`, a `citation` to the replay of the affected feeds, and optional
`verified_trace`. The cited replay must cover the interval from the first
observed failure up to the repair, excluding the repair instant. If supplying
`replay_start` and `replay_end`, both must match. Verification uses a
successful check of an affected feed at or after replay. Duration uses its
completion time. A later failure reopens the incident and requires a new
repair record.

The optional `trend` defaults to `{"checks":2,"window_minutes":30,"ttl_minutes":60}`.
Require 2–256 successes per affected feed across at least the configured
window. A silence longer than the TTL breaks continuity. Both durations
are whole minutes from 1 to 10080. Every affected file needs its own
in-scope receipt after its last failure and at or after replay. Stale
receipts, missing manifests, unknown roles, unresolved access, unassigned
ownership and outstanding correction reviews keep the gap visible.
`public.recovered_at` records when verification, the trend and the last
required file check all qualified. Later continuous successes retain this
time. This is a record of the supplied evidence, with no claim of live
coverage. The public projection omits recipients, capture data and staff IDs.

### Review other evidence

See the editable synthetic inputs in `incidents.fixtures.fixture(n)` for
these optional scoped records.

| Input | Examples | Behavior |
| --- | --- | --- |
| `projection` | 11 | Preserve the previous count after a malformed listing. No automatic deletion. |
| `snapshots` | 6, 12, 13, 21 | Supply up to two single-row HTML samples in `body_b64` pinned to listing traces. Replay through the [flat register](../adapter/README.md) and test an attachment role column labelled File role or Document type, plus one usable file anchor. Keep only whitelisted column shapes, masks and references. |
| `canary` | 14 | Compare up to five distinct authorized notices with scoped checks of unique successful listing traces. Only offline observations count. |
| `amendments` | 17 | Retain the publication clock and the later observation from a parsed amendment trace. |
| `alerts`, `correction` | 18, 19 | Suppress historical closed-tender alerts. A changed deadline produces a private draft linked to the prior notice and its supplied recipient IDs. |
| `sample` | 22 | Count missed and evaluated notice-lot pairs. Null findings stay uncertain. No extrapolation. |
| `history` | 23, 26 | Match distinct earlier incidents by scoped feed and cause in the IST quarter of opening. Report ownership and mitigation proposals. |

A template change requires passing historical and changed captures. One
tested change covers repeated failures on that feed with the same exact
response SHA-256. Another feed or another untested digest keeps the
regression open. This reader supports one changed listing shape per batch.

The caller authenticates the publisher, reviews access and display rights,
verifies the document bytes and identity of each receipt, and checks the
completeness of the retained history, review citations and recipient lists.
The console tests internal consistency. It cannot discover omitted evidence,
prove a causal diagnosis or establish that a supplier's site is operational.
A new review is required before displaying even the reduced `public` view.

## Reproduce the checks

```sh
python3 -B -m unittest discover -s incidents/tests
./tenderctl incidents handle --case C088.07 --out private/paired
./tenderctl incidents handle --case all --out private/incidents-check
```

The default root is `evidence/incidents`. Each P088.01–26 gets one
`P088.nn/incidents-decision.json`. C088.07 runs P088.07 and P088.08.
Later C selectors shift by one. Each proof checks independent facts, alters
the decision to test its specific failure, and repeats the evaluation after
JSON serialization. Use `incidents.proofs.replay(record["fixture"])` to
recompute a stored decision. The synthetic cookie is recreated in memory.
