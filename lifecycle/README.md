# Replay an invitation at a chosen time

Use Python 3.11+ with SQLite and a local POSIX filesystem. The lifecycle
reader evaluates approved offline extracts. It never contacts a publisher,
authenticates a signature, grants access or authorizes publication. Check the
issuer and portal before acting on any reconstructed bidding window.

## Try a scoped extension

Run from the repository root in a fresh private directory. This synthetic
register has two lots, a deadline on 6 May and a revision for the east lot.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
from base64 import b64encode
from pathlib import Path
import json
from lifecycle import project
from sources.onboarding import evaluate

issuer = dict(buyer="water", source_id="board", tenant="west", selector="canals")

def capture(key, seen, facts):
    url = "https://water.example/canals/" + key
    scope = dict(issuer, url=url)
    profile = dict(scope, evidence=dict(kind="official", source="Water directory p. 7",
                                        observed_at="2026-03-01T12:00:00Z"))
    result = evaluate(dict(candidates=[dict(scope, display_name="Canals")], links=[profile]))
    values = dict(title="Canal repairs", reference="R-002", extra_id=key, **facts)
    fields = [dict(name=k, kind="time" if k=="deadline" else "text", raw=v)
              for k, v in values.items()]
    body = "\n".join(f"{k} = {v}" for k, v in values.items()).encode()
    observation = dict(sequence=1, source_key=result["profiles"][0]["source_key"], url=url,
                       observed_at=seen, fetched_at=seen, processed_at=seen, fields=fields,
                       body_b64=b64encode(body).decode(), parser_version="read-1",
                       normalization_version="raw-1")
    return dict(profile=profile, record=key, envelope="copy-"+key,
                kind="detail", observation=observation)

notice = capture("initial", "2026-04-01T10:00:00Z", dict(
    extra_kind="published", extra_effective_at="2026-04-01T08:00:00Z", extra_scope="package",
    extra_assertion="Invitation for bids", deadline="2026-05-06T09:00:00Z"))
revision = capture("extension", "2026-05-08T12:00:00Z", dict(
    extra_kind="extension", extra_effective_at="2026-05-04T09:00:00Z", extra_scope="east",
    extra_assertion="More time for the east lot", extra_predecessor="initial",
    extra_previous_deadline="2026-05-06T09:00:00Z", deadline="2026-05-13T09:00:00Z"))
panel = dict(issuer=issuer, lots=["east", "west"], deliveries=[revision, notice],
             clock="utc", as_of="2026-05-08T14:00:00Z", known_at="2026-05-08T14:00:00Z")
earlier = project(dict(panel, known_at="2026-05-08T11:59:59Z"))["rounds"][0]["lots"]
current = project(panel)["rounds"][0]["lots"]
assert earlier["east"]["status"] == "elapsed"
assert current["east"]["status"] == "open" and current["east"]["reopened"]
assert current["west"] == earlier["west"]
with Path("private/schedule.json").open("x", encoding="utf-8") as out:
    json.dump(panel, out)
PY
./tenderctl lifecycle replay --input private/schedule.json --out private/windows
```

Read `private/windows/status-timeline.json` after a zero exit. Each invocation
rebuilds a fresh private identity ledger. Use a new destination each time.
The CLI publishes a complete private file via an exclusive hard link. It
rejects duplicate JSON members, symlink inputs and existing outputs.

## Prepare records

Use one regular UTF-8 JSON file up to 4 MiB. The serialized panel also needs
to fit in 4 MiB. Keep credentials, signed links, personal details and
restricted material out of both input and output. Reports retain original
field values and citation metadata. They omit response bodies. Keep the
approved source bytes separately for verification.

* Declare an exact `issuer` and optionally up to eight distinct `mirrors`
  with the same buyer. Each names the buyer, source ID, tenant and selector.
  A mirror can supply only a status or an unverified award claim. The caller
  verifies these roles, the scope of each citation and the issuer's use of
  unique reference codes. Use 1–64 distinct `lots` with exact case-sensitive
  labels. Use letters A–Z or a–z, digits, underscores and hyphens for IDs,
  up to 128 characters. Leading zeros matter.
* Send 1–256 [identity deliveries](../identity/README.md) with `kind="detail"`
  and no cross-post approval. Each delivery records one event, with up to 24
  fields. Include `title` and the buyer's printed `reference`. Every visible
  event must belong to one scoped reference and financial year. Use a
  consistent `round` when applicable. A new round has its own tender ID.
  The ledger checks the profile citation, source key, static HTTPS URL,
  clocks, bytes, optional SHA-256 and field provenance.
* Supply `extra_id` unique to a logical event in this panel, `extra_kind`,
  `extra_effective_at`, `extra_assertion` with the supporting statement and
  `extra_scope`. Use the reserved word `package` for all supplied lots or
  list the exact lot IDs separated by commas without spaces. The caller
  verifies the scope against the notice. A generic amendment alone cannot
  establish a deadline change.
* Use text fields except for `deadline`, which uses `kind="time"`. Values
  without locators must occur in the original bytes. For decoded extracts,
  supply a one-based page or cell citation as described in
  [field provenance](../provenance/README.md). Review each interpretation
  and citation independently. This module cannot read a PDF, verify its
  text or decide whether a statement amounts to legal cancellation.
  Additional source columns may use other `extra_` names.

| `extra_kind` | Additional facts and effect |
| --- | --- |
| `published` | An invitation, with optional `deadline`. No deadline means no inferred window. |
| `extension` | Give `extra_predecessor`, the matching `extra_previous_deadline` and a later `deadline`. The predecessor must supply that lot's current deadline. |
| `clarification` | A statement without a deadline change. Optional `extra_predecessor` cites the clarification it supersedes. |
| `closing`, `bid_opening` | Two distinct actions. Only an explicit closing declares the receipt period closed. |
| `cancelled`, `withdrawn` | An explicit issuer statement applying to the named scope. Elapsed time never creates one. |
| `retender` | Give a new `round`, optional `deadline` and `extra_predecessor` pointing to the prior round's closing, cancellation or withdrawal. |
| `award` | Give a reviewed `extra_signed_award` citation and literal `extra_amount`. No amount or currency conversion is performed. |
| `award_correction` | Include the revised signed award fields, `extra_predecessor` and exact `extra_previous_amount`. |
| `award_claim` | Preserve unsupported reports for review. These cannot confirm an award. |
| `status` | Give `extra_native_state`. Open, Closed, Cancelled, Withdrawn and Tender under review are recognized case-insensitively with collapsed spaces. Awarded alone is a claim. Preserve an unfamiliar label with an unknown mapping. |

## Read the history

`as_of` selects issuer actions and evaluates expiry. `known_at` independently
limits the available evidence. Use UTC with seconds and a trailing Z for all
observation, fetch, processing, profile and knowledge timestamps. Both
processing and the profile citation must be available by `known_at`. Only
effective and available events enter identity resolution and projection.
No eligible evidence yields empty rounds and a warning.

For `clock="utc"` use UTC seconds for `as_of`, effective times and deadlines.
For `clock="issuer_local"` use one consistent issuer-local civil clock in
`YYYY-MM-DDTHH:MM` or `YYYY-MM-DDTHH:MM:SS` form. There is no conversion to
UTC. The issuer-local mode also accepts a reviewed effective *date* in
`YYYY-MM-DD` form. A date applies on that day and sorts before timed actions
on the day. Use this convention only when day-level applicability is known.
An ambiguous zone, date or intraday order needs external review. A local
time given to the minute compares equally with the same time ending in
`:00` seconds, including when matching a prior deadline. The original
precision and spelling remain in the evidence.

`observations` records the underlying identity bindings and raw evidence.
`timeline` orders logical events by effective time, respecting explicit
dependencies at a tie and using kind order and ID for remaining ties. A
retry reuses its envelope. Repeated observations with fresh envelopes
can share a logical ID only for the same record and identical cited fields.
The earliest eligible observation remains `observed_at`. Changed content
needs a fresh event ID. Missing predecessors, conflicting IDs or competing
revisions fail the read.

Each entry under `rounds[].lots` contains its timeline IDs, current deadline,
deadline chain, status, origin and cited explanation. A window becomes
`elapsed` at the exact cutoff. `reopened` means a prior deadline would have
elapsed by `as_of` and the effective revision leaves time to bid. This
describes a changed projection. The issuer may have extended the deadline
before the original close. Explicit terminal actions take precedence over
time-based inference. The latest effective issuer label can replace an
earlier Open or Closed label for its lot. Conflicting labels at the same
effective time require review. A later Open label cannot override an
explicit closing action, withdrawal or cancellation.
Contradictory award and cancellation claims are held
for review with both records. Inspect warnings, discrepancies and
`review_required` before relying on any status.

## Use a reviewed deadline chain directly

`lifecycle.project_window(events, *, as_of, known_at, clock)` accepts up to
256 already verified events for **one tender, round, source and lot**. Each
has `id`, `effective_at`, `observed_at`, `processed_at`, `deadline` and
`evidence` with `source_key`, static HTTPS `url`, lowercase hex `sha256`
and optional `page` or `cell`. Each revision also needs `predecessor` and
`previous_deadline`. The result includes `status`, `deadline`, `reopened`,
`event_id` and the ordered `chain`. This lower-level function checks clock,
citation shape and chain consistency. The caller must first verify source
bytes, scope and identity. The result covers schedule arithmetic alone.
Use `project` to account for issuer actions and disputed claims.

## Run the offline checks

```sh
python3 -B -m unittest discover -s lifecycle/tests
./tenderctl lifecycle replay --case P034.18 --out private/reopening
./tenderctl lifecycle replay --case C034.11 --out private/times
./tenderctl lifecycle replay --case all --out private/examples
```

Each original P034.01 through P034.26 produces a separate
`P034.nn/status-timeline.json` under the chosen directory. The default
parent is `evidence/lifecycle-replay`. C034.11 contains P034.11 and P034.12.
Later C selectors shift by one. Each case checks independent facts,
a targeted defect and a fresh replay.
