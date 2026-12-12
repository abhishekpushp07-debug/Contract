# Inspect the bid units under one invitation

Use Python 3.11+ with an IANA time-zone database. This offline tool reads one
identified invitation and reviewed issuer extracts. It returns separate lots,
their revisions and references to applicable files. Collection, publication,
downloads and bidding remain outside the tool.

## Try two groups and one extension

Run from the repository root in a fresh private directory. The example uses
a fictional C031 delivery and illustrative document receipts. Group 01 keeps
its original deadline. Group 02 moves to 18 May and retains its own deposit.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
from hashlib import sha256
import json
from pathlib import Path
from identity.fixtures import delivery
from lots import inspect, scope, history

notice = delivery(title="Depot lighting", reference="LT-07/2026")
binding = scope(notice)

def receipt(name):
    return dict(access="official_link_only", url=f"https://board.example/east/{name}.txt",
                observed_at="2026-04-11T10:30:00Z", sha256=sha256(name.encode()).hexdigest())

issue = dict(id="original", predecessor=None, scope=binding, issued_on="2026-04-01",
    evidence=receipt("invitation"), expected=["01", "02"], add=[
        dict(label="Group 01", citation="Table A, row 1", title="Yard", emd=2300,
             estimate=115000, deadline="2026-05-12T15:00"),
        dict(label="Group 02", citation="Table A, row 2", title="Gates", emd=5100,
             estimate=255000, deadline="2026-05-12T15:00")],
    documents=[dict(id="notice", role="nit", shared=True, citation="Register, row 7",
        url="https://board.example/east/invitation.txt", access="official_link_only"),
        dict(id="gates", role="boq", lot="02", citation="Table B, row 2",
        url="https://board.example/east/gates.xlsx", access="official_link_only")])
order = dict(id="extension", predecessor="original", scope=binding, issued_on="2026-04-10",
    evidence=receipt("extension"), targets=["02"], revise=[
        dict(lot="02", predecessor="original", citation="Clause 3",
             before=dict(deadline="2026-05-12T15:00"), after=dict(deadline="2026-05-18T15:00"))])
panel = dict(delivery=notice, events=[issue, order])
with Path("private/invitation.json").open("x", encoding="utf-8") as out:
    json.dump(panel, out)
report = inspect(panel)
assert report["totals"]["estimate"] == 370000
assert len(history(report, "01")) == 1
assert history(report, "02")[1]["before"]["deadline"] == "2026-05-12T15:00"
assert inspect(panel, through="original", select="02")["lots"][0]["emd"] == 5100
PY
./tenderctl lots inspect --input private/invitation.json --out private/tree
```

After exit zero, read `private/tree/lot-tree.json`. Join a row's `history`
entry to `evidence` by its `event` key for the original URL, digest and clocks.
Use the latest entry containing the desired field in `after` to trace its
current value. The full event order follows the predecessor chain. Array
order preserves the published bid units, with additions appended in order.

## Prepare a real panel

* Supply a [C031 delivery](../identity/README.md) in `delivery`. Use a listing
  or detail with a buyer reference, a cited source profile and approved
  evidence. This operation starts a fresh in-memory identity ledger. For
  continuity, give it the same founding delivery and qualifiers each time.
  The identity resolver checks the invitation bytes. The caller verifies
  the issuer, tenant, selector, official profile and reference uniqueness.
* Use `scope(delivery)` to inspect the binding. Each event must independently
  match its tender ID, exact printed reference, source key and selector.
  Verify this match on the issuer document before including the event.
  The event's `evidence` is a reviewed receipt. Supply its static same-origin
  HTTPS URL, lowercase SHA-256, UTC observation time to the second and
  `access="official_link_only"`. The caller verifies the document bytes,
  authority, extraction and citations separately. This tool neither retrieves
  files nor authenticates receipts.
* List 1–128 issuer events in nondecreasing `issued_on` calendar-date order.
  Give each a distinct `id` and the immediately preceding event ID in
  `predecessor`. Use null on the first event. Observation time can differ
  from issuer order. Always replay the complete sequence to extend it.
* The first event introduces one or more units with `add`. Each later event
  needs a nonempty `targets` list of exact codes. A newly introduced lot
  starts at revision 1. A `revise` row must name the last event for **that
  lot**, even if several unrelated events intervened. Supply one row per
  changed lot per event with matching `before` and `after` keys. A previously
  absent value has a null `before`. Unchanged fields stay in force.
  Record a withdrawal with `status` changing from `active` to `withdrawn`.
  Withdrawn lots remain visible for historical review and cannot be revised.
  Active means listed without an explicit withdrawal in these extracts.
  Check actual bid availability separately.
* Use one of `Work serial 03`, `Work 03`, `Lot 3`, `Group 03`, `Package BR-07-19`,
  `Schedule III`, or a reviewed description with one unambiguous `GR-04`
  token. The parser extracts a string code and retains the complete label.
  Codes are case-sensitive and unique across the invitation. Use up to
  96 ASCII letters or digits with single internal dots, slashes, hyphens
  or underscores. Exact codes like `03` and `3` remain distinct. Ambiguous
  labels require upstream review. Optional `sublots` is a list of up to
  64 child codes attached at creation. Children keep a stable lot parent.
* Each row requires a plain-text `citation`. Optional fields include `title`,
  a `worksites` list, `estimate`, `emd`, `deadline`, `opening`, `eligibility`,
  `specification` and an `extra` object of up to 32 named text values.
  Amend lists and extra fields as a whole. Use nonnegative whole INR up to
  15 digits and [supported issuer dates](../provenance/README.md) with
  a full calendar year. Missing times and zones yield warnings. No implicit
  timezone, price or deposit is supplied. Omit unavailable facts. Invalid
  or stale changes reject the panel.
* Attach up to 512 unique document IDs and URLs across all events. Include
  a `citation` and the same static URL and access restrictions as for evidence.
  `nit` and `sbd` can use `shared=true` on the invitation. An amendment
  declaring a shared document must target all lots present when issued.
  Its document stays bound to those targets even if more lots arrive later.
  Check each lot’s `available_documents` for the applicable references, including
  invitation-wide files. These IDs confer no access rights. Otherwise declare one
  `lot` for a `nit`, `sbd`, `boq`, `form` or `corrigendum`. A BOQ filename
  matching `BOQ-Lot-3.xlsx` can resolve a missing lot if the code is exact.
  Supported extensions are xls, xlsx, csv and pdf. A conflicting assignment
  fails. Each BOQ can contain up to 4,096 `items`, each with a unique text
  `number` in that file and a `description`. They count as lines only. Supply
  distinct applicable files. Replacement version selection requires separate
  review. A `combined` entry needs an explicit `citation` and a `lots` array of
  at least two codes. The option retains those codes after a withdrawal and
  marks `all_active` false.
* Optional invitation `estimate` and `emd` stay on the original event. The
  estimate total uses one basis. An unchanged parent amount takes priority
  unless a complete child sum disagrees, which requires review. Otherwise
  summation requires estimates for every active lot and a matching explicit
  `expected` manifest. A changed scope or revised estimate retires the old
  parent amount from the calculation. Supply a refreshed full manifest when
  adding lots. A scoped order can repeat the full register or extend it with
  its newly added codes. It cannot drop existing or missing codes, create a
  new register by itself or change the expected list for siblings.
  The completeness audit covers all received codes, including
  withdrawn ones. Missing codes create no placeholder lots.

## Select a lot or a historical view

Use the Python keywords from the example or top-level JSON keys `select`
and `through`. Use the exact printed code and inclusive issuer event ID.
The full chain is validated even for an earlier cutoff. This shows the
issuer's order of changes, with no inference about what a bidder knew then.
A selected view keeps that lot, its documents, parent resources and relevant
evidence. Invitation totals, manifest audits and combined options are
suppressed. Review the full tree for these. `history(report, code)` checks
the lot scope, predecessor chain and revision IDs before returning detached
entries. Each revision ID hashes the invitation scope, exact change, citation
and event receipt, allowing same-day actions to be distinguished. This is a
consistency check on the report. Retain the source panels
for independent replays. Reports are ordinary editable private files.

The limits are 256 lots, a regular UTF-8 JSON file of at most 4 MiB, and
4 MiB for the decoded panel serialized with sorted keys and normal JSON
spacing. Keep credentials, signed links, personal and restricted data out
of inputs. Use trusted private directories and a fresh destination on a
POSIX filesystem supporting hard links. The CLI refuses duplicate JSON
keys, symlink inputs and overwriting existing reports.

## Check examples

```sh
python3 -B -m unittest discover -s lots/tests
./tenderctl lots inspect --case C033.14 --out private/pair
./tenderctl lots inspect --case P033.25 --out private/change
./tenderctl lots inspect --case all --out private/examples
```

Each P033.01 through P033.26 gets an independent `lot-tree.json` under its
own case directory. C033.14 runs both P033.14 and P033.15. Later C selectors
advance by one. Each proof checks independent expected facts, the specific
failure caused by a deliberate defect and a fresh second run. The default
output root is `evidence/lots-inspect`.
