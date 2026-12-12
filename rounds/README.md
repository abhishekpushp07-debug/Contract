# Trace cancellation, withdrawal and replacement invitations

This offline reader checks explicit issuer orders against complete
[lot registers](../lots/README.md) and evaluates each original
[submission window](../lifecycle/README.md). It keeps withdrawal separate
from cancellation. Neither action creates a new invitation.

## Try a package cancellation

Use Python 3.11+ with SQLite, an IANA time-zone database and a trusted private
directory on a POSIX filesystem that supports hard links. Run the following
from the repository root. The synthetic schedule contains both 2 and 02.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from rounds import trace
from rounds.fixtures import invitation, order

notice = invitation()
stop = order(notice, "Cancel only Package 2")
panel = dict(invitations=[notice], orders=[stop], as_of="2026-04-12T09:00",
             known_at="2026-04-12T10:00:00Z")
lots = trace(panel)["rounds"][0]["lots"]
assert lots["2"]["status"] == "cancelled" and lots["02"]["active"]
with Path("private/orders.json").open("x", encoding="utf-8") as stream:
    json.dump(panel, stream)
PY
./tenderctl rounds trace --input private/orders.json --out private/trace
```

Read `private/trace/retender-lineage.json` after exit zero. Use fresh
destinations. Duplicate JSON keys, symlink inputs, unsafe output paths
and attempts to overwrite existing files fail. Keep credentials, signed
links and restricted or personal data out. The report retains issuer text.
The reader neither contacts the issuer nor grants access or publication rights.

## Prepare a register

Use a regular UTF-8 JSON file. The file and its serialization with sorted
keys and normal JSON spacing must each fit in 4 MiB.

* Supply 1–16 distinct `invitations`. Each is a C033 panel with `delivery`
  and one original event in `events`. Include a complete `expected`
  manifest and all units, including any already withdrawn. Omit view
  selectors. Use issuer-local deadlines. A receipt, official profile and
  processed founding observation must all be available by `known_at`.
* Supply up to 128 `orders`. Each has `scope` matching the independently
  checked original, `processed_at`, `receipt` and `text`. A receipt has
  `url` on the same HTTPS origin as the original, `access` equal to
  `official_link_only`, UTC `observed_at` and the lowercase `sha256` of
  the exact UTF-8 order text. Use static URLs without queries or fragments.
  Verify issuer authority, source bytes, scope, citations and interpretation
  independently. The tool checks local consistency and cannot authenticate
  a receipt or interpret a PDF.
* Use one reviewed statement per order. The example below shows the exact
  header format. Supply one LF between lines, no trailing LF and up to 4096
  characters. Include Year and Round precisely when the invitation has them.
  Order IDs are unique within an invitation, up to 128 ASCII letters, digits,
  underscores or hyphens. Keep the issuer's exact reference and buyer ID.

```text
Order: C-4
Buyer: parks
Reference: FP-16
Year: 2026-27
Round: I
Issued: 2026-04-07
Effective: 2026-04-08T10:00
Action: Cancel only Package 2
```

Use `Cancel entire NIT`, `Administrative withdrawal of entire NIT` or
`Cancel only` followed by one exact unit type and code. Supported types
are Package, Lot, Group, Schedule, Work and Work serial. The code is
case-sensitive. Whole-invitation actions cover the original active units.
A direct order against a previously withdrawn register entry fails.
Ambiguous wording, unknown targets or detached bindings fail the read.

Optional `Reason` retains the exact text of the stated grounds. Optional
`Published` supplies a UTC publication timestamp and enables a separate
`first_seen_at` from the earliest available receipt. Each event keeps its
effective time and every eligible observation. For a formal rescission
use an independent order with `Action: Revoke cancellation C-4`, replacing
C-4 with the earlier cancellation ID. This reverses only that order on
its original lots. An absent, withdrawn, future or already reversed order
cannot be revoked. The reader then considers any remaining orders and the
original deadline.

Use issuer-local YYYY-MM-DD for Issued and YYYY-MM-DDTHH:MM with optional
seconds for Effective and `as_of`. Effective also accepts YYYY-MM-DD when
day-level applicability is confirmed. An order must follow or coincide with
the original issue and cannot take effect before its own issue date. Use UTC
seconds with a trailing Z for observation, processing and `known_at`.
Only processed orders enter validation. Their effects start when the local
cutoff reaches Effective. A visible order requires a visible invitation.

## Read the report

Each row of `rounds` contains the historical `register`, a `timeline`
and current `lots` keyed by exact code. Join lot timeline IDs to events
within that round. The publication points to the founding observation.
Orders retain the exact text and receipts. Identical retries have one effect.
Later captures of the same order at the same URL remain separate observations.
Rewriting an order or a capture at the same URL and UTC instant fails.
Opposing orders retain both records and hold the affected lot in
`conflict` for review.

Use `lots[code].status` and `active` for the result. The historical
`schedule` shows deadline arithmetic alone. A cancelled or withdrawn
lot stays inactive while that order stands, even if time remains on its original schedule.
At the exact deadline an otherwise open lot becomes `elapsed`. Without
a deadline an otherwise listed lot is `published` and needs review.
Inspect warnings on the report and register. Confirm actual availability
with the issuer before acting.

## Trace a second call

This example cancels only package 2 and invites bids again for that package.
The original closing time is still in the future. Package 1 remains open.

```sh
python3 -B - <<'PY'
from rounds import history, search_open, trace
from rounds.fixtures import road, resolution

first = road("north", "Harbor-03", "First call", ["1", "2"],
             deadline="2026-10-29T10:00", original=True)
stop = resolution(first, action="Cancel only Package 2")
second = road("opening", "Harbor-03", "Second call", ["2"],
              issued="2026-10-09", deadline="2026-11-26T11:00",
              clause="Replaces Harbor-03 | First call | 2026-27 | Package 2")
panel = dict(invitations=[first, second], orders=[stop], as_of="2026-10-15T10:30",
             known_at="2026-10-16T11:00:00Z")
report = trace(panel)
fresh, = search_open(report, buyer="roads", code="2")
chain = history(report, fresh["tender_id"], "2")
assert [step["status"] for step in chain] == ["cancelled", "open"]
assert search_open(report, code="1")[0]["round"] == "First call"
PY
```

### Qualify a replacement

Create a fresh C033 invitation per call. Include the exact printed `round`
and `financial_year` as separate fields in the [founding delivery](../identity/README.md).
The financial year, buyer, reference and round identify the opportunity.
Reusing a reference with a new round preserves the old ID. The reader
recognizes Second call, Third round, Second Re-Tender and similar short
markers in the round field. It leaves the original spelling intact.

Supply a text field named `extra_predecessor` in the fresh delivery for
an explicit link. It must carry a supported literal or a reviewed citation
using C031 field provenance. Use the following syntax.

```text
Replaces NIT-07 | First call | 2026-27 | Package 2, Package 4
```

The first three cells must name a single earlier invitation with that
exact reference, round and year. The fourth names every lot in the new
register using its complete printed label. Each must exist under the same
label in the earlier register. The two calls must have distinct round names
and agree on buyer, source ID, tenant, selector and origin. Supply one
direct predecessor per reissue and one successor per replaced lot. Disjoint
lots may lead to different calls. A closed window, cancellation or withdrawal
must establish the prior lot's terminal state before the new issue day.
A subsequent order can change the old lot's current status while the
earlier deadline still supports the link. An order after reissue cannot
by itself establish that the lot was closed when reissued.
Intraday precedence, changed codes, competing claims, unqualified links
and unresolved citations need manual review outside this reader.

A recognized call without a predecessor clause appears as `uncertain` in
the candidate record. Earlier invitations on that channel with overlapping
lot codes and similar titles enter `review_queue`. These suggestions never
create links. A similar title or closing date on its own has no effect.

### Read a chain

When a reissue is present each row includes the original authority, cited
reference, predecessor or null, forward `replacements` and a `manifest`
built from its own register. Link records contain both tender IDs,
the exact lot codes and the supporting source. Use `history` to follow
ancestors of a lot. Its rows retain the original deadline and round-specific
file labels. The old BOQ stays in history. Only documents for active lots
can be current. An optional C033 per-lot `extra.current_boq` must name a
BOQ from that lot's own register. A reused ancestor URL is held out of
current documents and flagged. The caller must independently verify
file identity and any permissions. Terms, links, file rights and amounts
never propagate to a new round.

Use `search_open` to filter by exact buyer and code. In a lineage report
the `open` index lists each open lot once per tender. A formal revocation
that would leave an earlier lot open at reissue fails the read. Reports
are detached local JSON. Retain the source panels to verify provenance and
replay them after any edits.

Optional `sightings` accepts up to 128 C031 listing or detail deliveries
from independently reviewed profiles. Include only title, reference,
financial year, round and the identical `extra_predecessor` field.
Each available sighting must match one confirmed visible replacement from
the same buyer. Multiple sites corroborate the same `watch_events` entry.
The reader records logical events only. It sends no notifications.

## Check offline examples

```sh
python3 -B -m unittest discover -s rounds/tests
./tenderctl rounds trace --case P036.01 --out private/whole
./tenderctl rounds trace --case C036.09 --out private/links
./tenderctl rounds trace --case all --out private/examples
```

P036.01 through P036.26 select individual cases. C036.09 runs P036.09 and
P036.10 for the two directions of navigation. Subsequent C selectors
advance by one, ending at C036.25 for P036.26.
Each case checks the original facts, an intentional defect and an independent
replay. The default root is `evidence/rounds-trace`. Each case writes its
own `P036.nn/retender-lineage.json`.
