# Explain unavailable tender documents

`availability.diagnose(panel)` produces a private, dated report from saved
issuer extracts, reviews and file receipts. It checks consistency and
reconstructs each document from the original inputs. The caller verifies the
publisher, the evidence, the correspondence of file bytes to the named
documents, the policy interpretation and the completeness of each extract.
This operation never contacts a publisher, schedules work, grants permission
or publishes a report.

## Try an office sale

Use Python 3.11+ with a time-zone database. Run from the repository root in
a private directory. This synthetic example uses the local checklist helpers
to put the instruction in the notice bytes.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from availability import diagnose, validate
from manifest.fixtures import invitation, notice

instruction = ("Paper sale ₹750 at the district office on working days "
               "from 2026-04-15 to 2026-04-18")
extract = notice("Group 1 | Clause 6 | Drawing B :: Mandatory :: " + instruction,
                 "Group 1 | Clause 7 | Brochure :: Optional")
manifest = dict(invitation=invitation(), select="1", notices=[extract])
panel = dict(start="2026-04-06T08:00:00Z", end="2026-04-13T08:00:00Z",
             attempt_cap=3, open_bonus=8, tenders=[dict(manifest=manifest)])
report = diagnose(panel)
assert validate(panel, report)
assert report["documents"][0]["route"]["sale"]["fee_inr"] == 750
assert report["summary"]["mandatory"] == 1
with Path("private/availability.json").open("x", encoding="utf-8") as out:
    json.dump(panel, out, ensure_ascii=False)
PY
./tenderctl availability diagnose --input private/availability.json --out private/availability-run
```

After exit zero read `private/availability-run/unavailable-documents.json`.
The drawing remains unresolved. The optional brochure stays in the source
inventory and leaves the mandatory count. Use `validate(panel, decision)` to
check a proposed report by replaying its evidence. It raises `ValueError`
for an invalid panel or a mismatch, including changed types or missing fields.

## Set the scope and clock

Supply `start` and `end` in UTC with seconds and a final Z. The snapshot includes
evidence up to and including `end`. The `recoveries` array includes closures
between both endpoints, inclusive. Earlier failures and successes still
affect current status. Later file attempts in the checklist are validated
and left out of the snapshot. Supply all other source captures, policy
snapshots and reviews as known by the end of the window. Each lot event in
a primary or alternate invitation must have been observed by the cutoff.
Its Indian calendar date of issue must be on or before the local date of
its own receipt in `Asia/Kolkata`. A contradiction rejects the entire panel.
Future deadlines, sale dates and forecasts can be recorded in an earlier
notice.

Give each member of `tenders` a [C041 manifest input](../manifest/README.md)
in `manifest` with an explicit printed lot code in `select`. The founding
delivery, lot events, source captures and any reviews must agree. Each lot
can appear once. Attach optional `locators`, `terms` and `alternates` within
that member. Each document carries its own lot ID, revision ID and reference
coordinates. Join the lot ID to the returned tender, and each reference's
`evidence.source_id` to `sources` for the issuer URL, digest and observation
clock. A route cites a reference ID or a saved locator page ID. A route
supplied by a reviewer also relies on the document's dated `review.citation`.

* Set `attempt_cap` to an integer from 1 to 64. Consecutive failed checks at
  or above the cap require manual review. Every retry decision has
  `queued=false` and a null dispatch time, including below the cap.
* Set `open_bonus` to an integer from 1 to 100. The current
  [lot deadline](../lots/README.md) controls priority. An active lot
  strictly before an unambiguous deadline gets the configured bonus on
  outstanding, non-withdrawn documents. A missing time or zone leaves
  deadline status unknown. This ranking never establishes that bids are
  being accepted.

## Read the issuer instructions

In C041 text notices, append any supported annotations to the printed
document label using the exact separator ` :: `. Keep the usual lot, clause,
filename and URL fields. The annotations are part of the saved source.
Only this controlled layout is parsed. Do not infer tags from arbitrary prose.

| Annotation | Interpretation |
| --- | --- |
| `Mandatory`, `Optional`, `Unrelated footnote` | Only explicit mandatory items enter the mandatory count. Omitted requirements remain unknown and unresolved when unverified. |
| `Office inspection at Division Office`, `Collect at Counter 4` | Preserve the inspection or pickup location and instruction. |
| `Access after fee of ₹500`, `Bidder sign-in required` | Retain the stated restriction and withhold the direct route. |
| `Paper sale ₹750 at Room 8 on working days from 2026-04-15 to 2026-04-18` | Preserve the text, INR amount, location, day rule and inclusive calendar dates. The parser also accepts `all days`. It cannot infer holidays or opening hours. |
| `Expected available 2026-04-20` | Keep the dated forecast with its evidence. Only file verification can confirm recovery. |
| `Withdrawn by issuer` | Requires a C041 Corrigendum. Give the same known role, lot and stable URL to associate the order with an earlier reference. |

A C041 restricted review can also supply the instruction in `route`. Other
review instructions remain verbatim with the general reason `restricted`.
Conflicting directives or contradictory access evidence fail closed.
Withdrawal of a whole lot remains distinct from a document withdrawal.
Superseded rows remain visible for audit. Their route cites the replacing
amendment's reference ID on the successor. A lot withdrawal cites the
revision ID in the tender's `withdrawal` record, which includes the event
ID, citation and receipt. Both kinds of change contribute their observation
time to the affected file's last check.

An unlocated reference means the file is missing from the supplied extracts.
A literal hash placeholder and an unsupported address have separate reasons.
Use exact failed-attempt reasons `HTTP 404` and `HTTP 503` for absence and a
temporary outage. Other failures remain unclassified. The last check is the
latest applicable source observation, review or file check. The last verified
time comes from a successful file receipt and survives subsequent failures.
Missing age counts elapsed 24-hour periods since the first unlocated
observation or the first unresolved 404. A later verified receipt closes
that gap. The unresolved list includes earlier gaps still open at window end.
The missing counts by role cover just the missing subset. Check office,
restricted, withdrawn and other unresolved entries as well.

## Inspect additional evidence

* Each `locators` row is a [C043 input](../locators/README.md) with
  `manifest` and `as_of` omitted. The evaluator supplies the same lot
  checklist and window end. A fresh anchor on a reviewed parent page
  remains unverified until a file check succeeds. Conflicting current
  digests leave the file unresolved. The nested C043 report preserves
  page and anchor evidence and redacts transient addresses.
* `terms` contains the exact checklist `source_key` and a complete array
  of [C005 snapshots](../rights/README.md) for the applicable origin.
  The resource owner is the checklist buyer and its class is the known
  document role. The evaluator checks link, automated retrieval and
  mirroring independently at the reporting clock. Unlocated, external
  and unknown-role files have no policy resource. C005 statuses describe
  supplied policy only. A direct official link requires a matching grant
  and compatible checklist access. Other source URLs are private citations.
* Optional `terms.copies` attests existing mirror custody. Each row cites
  `document_id`, `revision_id`, `sha256`, `snapshot` and `rule`. The last
  applicable C041 attempt must be a verified copy with that digest. C005
  checks the cited grant at capture and its continuity through window end.
  A separate C043 history requires fresh mirror review. Compare
  `summary.referenced` with `mirror_verified` and `mirror_unavailable`.
  The last count includes missing or uncertain rights. These totals
  cover inventory rows, including optional and historical items.
* Each `alternates` row needs the primary `document_id` and `revision_id`,
  an independently reviewed cross-listing `citation`, a second `manifest`
  with one selected document, its `alternate_revision`, and any independent
  `terms`. Require a different source, the exact tender reference, year and
  round qualifiers, printed lot and matching issuer label and role. The
  candidate keeps its own rights. Only current verified matching digests
  establish identical bytes. Missing or conflicting digests leave
  `equivalent` null. An alternate never closes the primary gap.

## Limits and checks

Use regular UTF-8 JSON with unique members, up to 4 MiB on disk and after
standard sorted-key serialization. Supply 1–8 lots and up to 128 primary
documents total. Each lot accepts up to eight locator histories and eight
alternate associations. Each terms object accepts 256 KiB, eight snapshots,
64 rules and 128 robot exclusions per snapshot, and 128 custody records.
The underlying checklist, locator, rights and adapter limits apply. Use
fresh, trusted private destinations on POSIX filesystems with hard links.
Publication to an occupied filename fails, including concurrent attempts.
Exclude credentials, personal data and restricted contents. Keep any
approved temporary addresses inside C043 inputs. Treat all text as untrusted.

```sh
python3 -B -m unittest discover -s availability/tests
./tenderctl availability diagnose --case P048.26 --out private/week
./tenderctl availability diagnose --case C048.16 --out private/pair
./tenderctl availability diagnose --case all --out private/availability-check
```

The default root is `evidence/availability-diagnose`. Each
`P048.nn/unavailable-documents.json` stores a synthetic caller input, its
digest, expected facts, the reconstructed report, a targeted rejection and
a second run after JSON serialization. C048.16 runs P048.16 and P048.17.
C048.17 through C048.25 select P048.18 through P048.26.
