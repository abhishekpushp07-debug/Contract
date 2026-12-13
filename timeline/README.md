# Reconstruct a lot's status at a chosen time

Use Python 3.11+ with IANA time zone data. This private reducer checks
reviewed offline evidence for one invitation. It orders events by issuer
effect and keeps observation and publication clocks separate. The caller
independently verifies publisher authority, signatures, scope, tenant
paths, transcription, source hashes, clock citations and access rights.

## Try an older listing observed after cancellation

Run at the repository root with a fresh private output directory. These
helpers create synthetic register captures on reserved domains. The two
lot codes differ by a leading zero.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from cancellations.fixtures import order
from timeline import project
from timeline.fixtures import panel, statement

events = panel("NIT-46", ("02", "2"))
as_of = "2026-05-20T12:00:00Z"
original = project(events, as_of)
stop = order(events["invitation"], ["02"], "Cancel only Lot 02",
             effective="2026-05-18T14:30", citation="Signed order, page 3")
events["records"].append(dict(type="cancellation", order=stop))
statement(events, "index", "active", "02", "2026-05-10T10:00:00Z",
          "2026-05-19T10:00:00Z", "Submission is open", role="portal_listing")
first = project(events, as_of)
events["records"].reverse()
assert first == project(events, as_of)
assert first["lots"]["02"]["status"] == "cancelled"
assert first["lots"]["2"] == original["lots"]["2"]
assert first["timeline"][-1]["assertion"] == "Cancel only Lot 02"
with Path("private/timeline.json").open("x", encoding="utf-8") as output:
    json.dump(dict(events=events, as_of=as_of), output, sort_keys=True)
PY
./tenderctl timeline project --input private/timeline.json --out private/view
```

Inspect `private/view/timeline-decision.json`. Each lot has a chronological
history, original deadline, status, supporting event IDs, exclusions,
warnings and any disputed declarations. Use these IDs in `timeline` to read
the words, receipt and clocks. Check `source_warnings`, `review_required`
and `conflict_queue` before relying on a result. No bids, alerts,
publication or downloads are performed or authorized.

## Supply reviewed events

* Use UTC seconds with a trailing Z for `as_of` and optional
  `events.known_at`. Both are inclusive. The knowledge cutoff defaults
  to `as_of`. To correct a historical view with late evidence, keep
  `as_of` fixed and set `known_at` to the later review time. Unavailable
  records and future results contribute only to `deferred`. Known orders
  and declarations with future effect appear as pending and cannot
  change current status.
* Supply `events.invitation` with a single complete [C033](../lots/README.md)
  founding event for 1–16 active lots. Use a [C068](../awards/README.md)
  published detail with UTC effective time, a package scope and no
  delivery-level deadline. Give the deadlines on the lots in Indian
  civil time. Preserve exact codes. Supply `events.timezone` in the
  [C063 format](../milestones/README.md) with `name` of `Asia/Kolkata`
  and official clock evidence. This reader assumes modern Indian
  civil time, UTC+05:30. The register must already be available.
* Give up to 128 entries in `events.records`. Exact retries coalesce.
  Different logical events need distinct IDs. Each capture at one URL
  and observation instant in the same register must agree on its bytes.
  Keep the approved originals separately.
* The default `events.policy` is `V4`. It requires notice-level status
  evidence. `V3` also admits an issuer detail when no stronger status
  supports the lot. A later competent detail can update an earlier
  detail of equal rank. The [C037 ranks](../conflicts/README.md) remain
  visible. Mirrors and portal listings provide comparisons only.

| Record type | Required input and supported effect |
| --- | --- |
| `cancellation` | Give one [C065](../cancellations/README.md) amendment as `order`, with the default association. Use an explicit lot cancellation, whole invitation cancellation or administrative withdrawal. Preserve the exact action, reason and civil clock. Day-only orders apply from the start of the cited day and retain day precision. |
| `schedule` | Give a [C063](../milestones/README.md) `order` with its amendment and review. Use one unconditional, resolved submission extension per order, with an explicit predecessor. Add a reviewed UTC `effective_at` and `citation` to the record for the exact activation time. The register checks the deadline chain through C037 v2. |
| `result` | Give a [C068](../awards/README.md) `capture` for an initial result. Only a formal award or acceptance letter can establish an award. Rankings, pending and unclassified notices remain visible. Supply complete initial result histories without later changes to awards. |
| `statement` | Give a `capture` in the same envelope as a result, using the row format below. |

The C063 and C065 readers check links against this same founding
invitation. Their respective limits of 32 and 16 orders apply. Use
one discovery and a matching body hash per amendment. Supply the
independently checked activation citation for schedules. A malformed
chain, mixed issuer or unsupported reversal fails the read.

### Statement rows

Set `capture.scope` to the exact founding scope. Give a static HTTPS
`url`, UTC `observed_at`, `fetched_at`, `processed_at`, original JSON text
in `body` and lowercase `sha256` of the UTF-8 body. Limit each body to
65,536 bytes. The row includes `id`, `scope`, `buyer`, `tenant`,
`source_id`, `lot`, `kind`, `role`, `effective_at`, verbatim `assertion`
and `citation`. Optional `published_at` must precede or equal observation
and fetch. Optional `extra` retains up to 16 named text columns.

Use `issuer_notice` on the same issuer origin. An `active` statement
can also come from an `issuer_detail` or `portal_listing` on that
origin. An `official_mirror` must have a different source ID and
origin and can provide only `active` or `award_copy`.

* An elapsed deadline yields `estimated_closed`. An official `close`
  confirms closure. A `reopen` needs the ID of the preceding closure
  in `predecessor` and a new UTC `deadline` later than the reopening.
* An `opening` keeps its own meaning. An optional `proposed_status`
  of `awarded` records a rejected transition. `incomplete` and
  `revised` cannot establish a status. A revision awaits classification.
* Conflicting coequal declarations and incompatible terminal events
  leave status unknown and enter the critical review queue. A later
  active listing cannot revoke a cancellation. A formal award during
  an open submission window requires adjudication.
* For a conflict between competent `active` and `cancelled` declarations,
  a later `adjudicate` row can document a reviewed scope decision. Give
  `operator`, signed `page` number, every `contested` ID, `winner` ID
  and the explanation in `assertion`. The row must follow observation
  of the contested evidence. Original conflicts stay in history.
  An active ruling requires a still-current submission deadline to
  restore an open view. After expiry the dispute can be resolved while
  the lot remains unknown pending independent evidence of a new window.
  A later applicable C063 extension supplies that window on its own
  effective date. An unresolved dispute or a ruling in favor of
  cancellation continues to withhold the submission deadline.

## Compare and verify

Use `validate(events, as_of, report)` to check a saved private decision
against a fresh projection. With trusted outputs, `compare(old, new)`
returns the status delta for a common roster. `refresh(index, events, as_of)`
returns a replacement for the matching parent key in a caller-owned
index plus the changed lots. It leaves the index untouched.
`audit(views)` counts each distinct lot with contradictory evidence once,
including adjudicated conflicts. Repeated lot IDs reject the audit.

Use a regular UTF-8 JSON file. Both the CLI file and the reserialized
events object with sorted keys and standard spacing must fit in 4 MiB.
Duplicate members and symlink inputs fail. Use fresh, trusted directories
on a POSIX filesystem supporting hard links. Concurrent writers cannot
overwrite a decision. Keep private data, credentials and restricted
content out of the register. Treat all text as untrusted.

```sh
python3 -B -m unittest discover -s timeline/tests
./tenderctl timeline project --case P069.19 --out private/permutations
./tenderctl timeline project --case C069.03 --out private/clocks
./tenderctl timeline project --case all --out private/checks
```

The default output root is `evidence/timeline-project`. Each synthetic
case checks independent expected facts, a specific wrong decision and
a second run from serialized data. C069.03 selects P069.03 and P069.04.
Later C selectors advance by one. Each case writes one
`P069.nn/timeline-decision.json`. Use `timeline.proofs.replay` on its
saved fixture to rerun all views in that example.
