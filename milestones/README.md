# Reconstruct a lot's submission and opening dates

Run with Python 3.11+ and IANA time zone data. This offline projector reads
one founding invitation and the reviewed schedule rows linked to it.
It checks evidence for consistency. The caller independently verifies the
issuer, signatures, cited wording, permissions, assessments and commit receipts.
The projector sends no alerts, writes no database and makes no network requests.

## Replay two extensions

From the repository root, use a fresh private directory. This example wraps
the June dates in synthetic register captures on a reserved domain. The
archive regression in [the tests](tests/test_milestones.py) reads the two
Saharsa changes from `data/sample.json` and checks all of Darbhanga's
projected fields after each change.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from linking.fixtures import invitation, request
from milestones import apply_schedule_change, validate

notice = invitation("NIT-04/2026-27", ("01", "02"), buyer="bsbccl", tenant="bihar",
                    issued_on="2026-05-04", deadline="2026-06-10T15:00")
event = dict(invitation=notice, orders=[], as_of="2026-06-14T17:30", known_at="2026-06-14T12:00:00Z")
original = apply_schedule_change(event)["lots"]["01"]
for native, prior, day, old, new in [
        ("C1", "original", "2026-05-26", 10, 15), ("C2", "C1", "2026-06-13", 15, 22)]:
    rows = [dict(label="Last Date for Submission", replaces=prior, before=f"2026-06-{old}T15:00",
                 value=f"2026-06-{new}T15:00", citation="Page 1, item 1")]
    if native == "C2":
        rows.append(dict(label="Technical opening", value="2026-06-23T15:00", citation="Page 1, item 2"))
    at = day + "T12:00:00Z"
    panel = request(notice, ["02"], native=native, issued_on=day, observed_at=at,
                    payload=dict(changes=rows), citation="Schedule on page 1")
    order = panel["amendment"]
    review = dict(by="reader", citation="Order " + native, at=at,
                  body_sha256=order["body_sha256"], signed=False)
    event["orders"].append(dict(amendment=order, review=review))
report = apply_schedule_change(event)
assert validate(event, report)
assert report["lots"]["01"] == original
museum = report["lots"]["02"]
assert [r["reading"]["date"] for r in museum["submission_close"]["history"]] == [
    "2026-06-10", "2026-06-15", "2026-06-22"]
assert museum["technical_opening"]["effective"]["raw"] == "2026-06-23T15:00"
assert museum["technical_opening"]["effective"]["utc"] is None
with Path("private/schedule.json").open("x", encoding="utf-8") as output:
    json.dump(event, output, sort_keys=True)
PY
./tenderctl milestones apply-schedule-change --input private/schedule.json --out private/schedule-run
```

Inspect `private/schedule-run/milestones-decision.json`. Local times stay
partial in the example because there is no time zone citation. A successful
exit means the report was written. Check each field's `state`, `warnings`,
`pending`, `unresolved` and `effective` before relying on a date. The report
also retains the order review, source clocks, document review warnings,
register warnings, comparison sources, register digest and lot associations.

## Supply reviewed evidence

* Give one complete [C033 invitation](../lots/README.md) with its founding
  event, expected manifest and up to 16 active lots. The
  [C037 resolver](../conflicts/README.md) checks the register under v2.
  Founding deadlines use local ISO timestamps to minutes or seconds. An
  absent deadline is allowed. Omit generic opening fields since their cover
  cannot be inferred. Optional C037 `sources` and `claims` accept only
  same-buyer, same-tenant and same-selector `official_mirror` or
  `portal_listing` deadline comparisons. Their observations cannot supersede
  an issuer row. Disagreements stay visible. Identity, notice, comparison
  and amendment receipts sharing the same URL, tenant, selector and
  observation second must agree on the captured SHA-256.
* Set issuer-local `as_of` to YYYY-MM-DDTHH:MM or include seconds. Supply
  UTC `known_at` with seconds and trailing Z. The issue day determines
  applicability. The review clock determines availability. A future order
  contributes only to `deferred`. Use the C037 `timezone` format for a
  reviewed common issuer clock of Asia/Kolkata or UTC. For example,
  `{"name":"Asia/Kolkata","evidence":{"kind":"official","source":"Clock legend, p. 1","observed_at":"2026-04-04T12:00:00Z"}}`.
* Each of up to 32 orders carries the [C062 amendment](../linking/README.md)
  for the same founding notice. Include a single same-source parent claim
  naming every target lot. The reader reruns discovery and linking. Use
  the register's JSON Body `payload.changes` for the schedule rows. Omit
  the separate C062 `deadline` shortcut. Keep the original capture,
  documents and transcription checks separately. The example's captures,
  initial issue day, review and observation clocks are illustrative.
* Include a `review` as in the example, with reviewer ID, citation, exact
  Body digest, UTC approval time at or after association and Boolean
  `signed` describing an independently checked signature. Reviewed issuer
  notices retain rank 3 and signed changes rank 4. Replacing a field
  requires explicit evidence even with a signature. Optional `feed`
  records a distribution channel ID. Exact copies of the same reviewed
  event across feeds share one logical action. Reused native IDs with
  changed evidence require reconciliation before projection.
* Each order has one to twelve rows affecting all its targeted lots. The
  row count times target count must be at most 64. Use `label`, `value`
  and optional `citation`. [Supported labels](readings.py) distinguish
  submission, technical and financial opening, and pre-bid meetings.
  Values accept the [C038 clock grammar](../normalize/README.md), explicit
  `from … to …` ranges and `to be notified` or `to be announced`.
  Slash dates need separate review. Partial dates, wall clocks, precision
  and explicit zone conflicts are retained. Equivalent offsets such as
  Z and +00:00 for UTC or +05:30 for a modern Indian civil timestamp
  retain the printed token and the reviewed clock citation. A time-only IST conversion
  supplies a UTC wall clock and day shift while leaving the instant null.
* Each replacement names the prior event for that lot and field in
  `replaces`. Omit this for the first available reading. Optional `before`
  or the left side of a range must agree exactly with the previous raw
  value when available. Contradictory fields, missing links, branches and
  `undated: true` proposals inside dated registers withhold the effective
  field. Arrival order cannot repair a broken chain. An opening earlier
  than submission by verified UTC instants stays in history for review.
* Use `condition` of `subject to activation notice` for a proposal. A
  separate activation order names the proposal in `activates` and repeats
  its target, prior ID and value. For an explicit restoration set
  `revoke` to true, name the withdrawn projection in `replaces` and
  restate its direct predecessor's supported value. The correction retains
  both IDs and the withdrawn projection.

## Inspect local scheduling decisions

The lot status describes elapsed submission time at the issuer cutoff.
It does not establish eligibility or confirm that a portal accepts bids.
A definitive status needs a resolved deadline and a cited issuer clock.
An earlier deadline can be flagged using the issuer wall clock alone.
Late discovery compares first discovery with the preceding UTC cutoff.

For committed changes include `commit` with a distinct ledger `id`, UTC
`at` and `sha256` from `milestones.commit_digest(notice, order)`. This binds
the parent, amendment and review. The caller checks persistence externally.
Only the latest supported change in a committed submission chain can
produce a local intent, after the receipt and within both time cutoffs.
Pass `reminder_minutes` from 0 to 525600 to calculate reminder times.
Superseded reminders are invalidated. Reconcile intent IDs and scheduling
state in the caller's store. No worker or provider is contacted.

## Limits and verification

Use regular UTF-8 JSON with unique keys. The file and its sorted serialization
with standard spacing must each fit in 4 MiB. Keep trusted input and output
directories private. Use a POSIX filesystem supporting hard links. The CLI
rejects symlink input and refuses to replace a result. Exclude credentials,
personal information, signed links and restricted material. Handle all
returned text as untrusted. Access and publication require separate review.

```sh
python3 -B -m unittest discover -s milestones/tests
./tenderctl milestones apply-schedule-change --case P063.12 --out private/earlier
./tenderctl milestones apply-schedule-change --case C063.05 --out private/pair
./tenderctl milestones apply-schedule-change --case all --out private/examples
```

C063.05 includes both P063.05 and P063.06. Later C selectors advance by
one. Each original P063.01 through P063.26 writes a separate JSON decision
with expected facts, a targeted negative control and a second run from
serialized input. The default output root is `evidence/milestones`.
