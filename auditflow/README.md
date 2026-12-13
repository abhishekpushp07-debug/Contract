# Replay a frozen lifecycle history

Use Python 3.11+ with SQLite, IANA time zone data and a private POSIX directory
supporting hard links. The runner reconstructs a reviewed history, checks a
saved checkpoint and lists local watch matches. It has no dispatch, download
or publisher interface. Keep the evidence and reports private. The caller
verifies publisher identity, authority, lot associations, access, source
positions, completeness, transcription and clocks separately.

## Resume a two-event history

From the repository root, use a fresh private directory. This example records
a change in a fictional notice and restarts from a saved decision.

```sh
umask 077
mkdir private
python3 -B - <<'PY'
import json
from hashlib import sha256
from pathlib import Path
from auditflow import replay

def change(i, old, new):
    text = f"Notice N6, lot 02, drawing edition {new}"
    at = f"2027-08-0{i}T10:00:00Z"
    return dict(id=f"d{i}", position=i, notice="N6", lot="02", field="drawing",
                before=old, after=new, effective_at=at, observed_at=at, body=text,
                evidence_sha256=sha256(text.encode()).hexdigest())

first = change(1, None, "r1")
next_one = dict(change(2, "r1", "r2"), previous="d1")
stream = dict(tenant="north", source="parks", events=[next_one, first, first],
              watches=[dict(id="reviewer", notice="N6", lot="02")])
partial = replay(stream, {"through": 1})
assert len(partial["new_matches"]) == 1
with Path("private/resume.json").open("x") as out:
    json.dump(dict(stream=stream, checkpoint=partial["checkpoint"]), out, sort_keys=True)
PY
./tenderctl auditflow replay --input private/resume.json --out private/restart
python3 -B - <<'PY'
import json
from pathlib import Path
from auditflow import replay, validate

request = json.loads(Path("private/resume.json").read_bytes())
result = json.loads(Path("private/restart/auditflow-decision.json").read_bytes())
assert validate(**request, decision=result)
assert len(result["new_events"]) == len(result["new_matches"]) == 1
assert result["state"]["N6"]["02"]["drawing"] == "r2"
assert result["duplicates"] == 1 and result["external_sends"] == 0
again = replay(request["stream"], result["checkpoint"])
assert again["new_events"] == again["new_matches"] == []
PY
```

## Supply a field history

Use a regular UTF-8 JSON file with unique keys. The input and the sorted
serialization of `stream` must each fit in 4 MiB. Supply `stream` and an
optional `checkpoint` in the outer object. Use a new output path per run.
The writer refuses to replace an existing file. Keep secrets, personal
information, signed URLs and restricted material out of inputs.

* Scope each stream to one `source` and `tenant`. Give 1–2048 `events`.
  Identify a field by the exact `notice`, `lot` and `field` strings. Preserve
  leading zeros. Identifiers use up to 160 ASCII characters, starting with a
  letter or digit and optionally including dots, hyphens, underscores, colons
  and slashes. Use stable, opaque keys.
* Set distinct `id` and `position` values across the whole stream. A position
  is an original 1-based index up to 2147483647. It stays fixed when arrivals
  shuffle. Exact retries coalesce. Conflicting IDs or positions fail.
  Missing position ranges appear in `gaps` and require review. A contiguous
  stream alone cannot establish the completeness of a collection.
* Use `before` and `after` for distinct readings. These accept null,
  printable trimmed text up to 2048 characters, or a flat object containing
  1–16 named readings. A first non-null prior value is a caller assertion.
  Later changes must match the latest reading. An optional `previous` is the
  preceding ID for that exact field. Use `linked: false` to retain unlinked
  amendments in the review queue without applying them.
* Use UTC with seconds and trailing Z for `observed_at` and `effective_at`.
  A stream can instead use ISO dates for every effect. Optional `as_of` has
  the same precision as effect. Optional `known_at` uses UTC seconds and
  defaults to a supplied UTC `as_of`. Provide it explicitly for a date-only
  cutoff. Both limits are inclusive. Omitting both includes all supplied
  records. `discovery_days` counts calendar day boundaries. A negative number
  indicates observation before effect.
* Supply lowercase `evidence_sha256` for each record. Optional nonempty
  `body` is checked against the digest as UTF-8, up to 65536 bytes. Preserve
  originals separately. Without a body the digest is a caller assertion.
  Even with a matching body the runner cannot verify the meaning of text.
* A `deadline` can be a date or an ISO date with hours and minutes, optional
  seconds and optional Z. Use the exact field key `status`. Its supported
  readings are `active`, `open`, `cancelled`, `canceled`, `closed`, `awarded`,
  `withdrawn` and `reopened`. Decisions ignore case in these labels. History
  and prior-value checks retain the exact text. An initial notice or invitation
  description followed by a withdrawal naming an actor can also be retained
  as a terminal observation.
* Only `reopened` with an explicit `previous` pointing to the latest
  cancellation or closure on that same notice and lot can restore activity.
  A closure can lead to an award. Other changes after a terminal state,
  unrecognized labels and aliases of the field key require review and
  contribute no watch match. Other fields carry reviewed observations as
  supplied. The runner cannot establish legal effect.
* Give up to 128 `watches` with `id`, exact `notice` and optional `lot` and
  `field`. Repeated identical watches coalesce. Up to 4096 matches are
  supported. IDs bind the watch and the scoped event. All matches are
  suppressed, including the ones in `new_matches`.

Events sort by effect then source position. Equally timed changes to the
same field require review, even across a checkpoint boundary. A broken
chain withholds that field and later dependent changes. Check `unresolved`,
`review_required`, `deferred`, `remaining` and upstream warnings. The
full `timeline` includes unresolved records. A watch match is an offline
comparison only.

## Persist the checkpoint

Start with null or omit `checkpoint`. To simulate interruption, use
`{"through": 12}` to process the first twelve visible distinct events.
Save the returned checkpoint intact alongside the immutable stream and
the IDs already consumed. For restart, supply that checkpoint and the
whole stream. The runner verifies the prefix by rebuilding it and reports
only the suffix in `new_events` and `new_matches`. Save the next checkpoint
before rerunning. A checkpoint carries the frozen corpus hash, cursor,
event and match digests, and its own SHA-256. New or altered records,
watch scope or cutoffs require a fresh run. Generic stream retries and
arrival permutations preserve the corpus identity. `input_sha256` separately
captures the ordered input representation.

Protect checkpoints against replacement and rollback. Digests detect
inconsistency with trusted records. They provide no signature, transaction
with another store or protection from a caller deliberately starting again.
The runner stores no history between calls and cannot authorize live access.

## Rebuild from upstream evidence

An alternative `stream` is an object containing only `reader` and `panel`.
Each reader reruns its own validation and supplies a private summary under
`upstream`. The whole original panel is bound by digest, including list order.
These are derived histories, so use each reader's own clocks and scope rules.
The upstream summary covers the full supplied panel even for a prefix run.

| Reader | Panel and interpretation |
| --- | --- |
| [revisions](../revisions/README.md) | 1–64 publication requests for one scope in publication order. An in-memory ledger rebuilds the chain and verifies pending watches. Day-level ties need separate review. |
| [diffing](../diffing/README.md) | Give `comparison`, `before_deadline` and `after_deadline`. The comparison checks original file evidence. The two equal deadline readings are caller claims. The observation clock is the comparison cutoff. |
| [retenders](../retenders/README.md) | A successor panel with verified edges within one source and tenant. Edges use availability time and preserve separate tender IDs. |
| [clarifications](../clarifications/README.md) | A minutes packet with document hashes. Keep each meeting observation at register scope. No term is amended. |
| [timeline](../timeline/README.md) | An object with `events` and `as_of`. Read lot status transitions at the projection's knowledge cutoff, with the upstream policy and conflict queue. |

## Run the synthetic checks

```sh
python3 -B -m unittest discover -s auditflow/tests
./tenderctl auditflow replay --case P070.18 --out private/interruption
./tenderctl auditflow replay --case C070.14 --out private/alerts
./tenderctl auditflow replay --case all --out private/checks
```

P070.01–26 each produce `P070.nn/auditflow-decision.json`. C070.14 selects
P070.14 and P070.15. Later pocket numbers select the next P number. Use
`auditflow.proofs.evaluate(report["fixture"])` to reproduce a saved decision.
Every probe checks independently specified facts, rejects a particular
incorrect decision and reruns from sorted JSON. The duration probe uses
supplied clocks for a sample of 1000 records. The monthly checks use supplied
dates and preserve both receipts. They start no scheduler. Release hashes
link tests to a candidate without approving or signing it.
