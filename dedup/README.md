# Adjudicate cross-posted tenders

Use Python 3.11+ with SQLite and a trusted local POSIX directory. The
adjudicator works offline on approved private extracts. It never follows
links, sends notifications, changes the identity ledger or grants collection
or publication rights.

## Compare two notices

Run this example from the repository root. The synthetic extract helper
builds ordinary [identity deliveries](../identity/README.md) with reserved
domains, source citations, original bytes and UTC clocks.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
from dedup.fixtures import delivery
import json
from pathlib import Path

scope = dict(title="Repair two pumps", financial_year="2026-27",
             round="First", extra_package="all", extra_lot="all")
buyer = dict(scope, extra_target_source="gem", extra_target_tenant="public",
             extra_target_bid="GEM / 2026 / B / 00420")
portal = dict(scope, portal_id="GEM/2026/B/00420")
notices = dict(site=[delivery("notice11", "board", buyer)],
               market=[delivery("bid420", "gem", portal)])
panel = dict(notices=notices, watches=dict(reader1="site", reader2="market"))
with Path("private/posts.json").open("x", encoding="utf-8") as stream:
    json.dump(panel, stream)
PY
./tenderctl dedup adjudicate --input private/posts.json --out private/posts-run
```

Open `private/posts-run/crosspost-decision.json`. Expect a single group
containing `market` and `site`. Both watches resolve to that group. In
`comparisons` the named bid edge cites both observations. Its lookup key
retains the two leading zeros. The buyer's original spacing survives in
`sources.site.observations`. Keep the input separately for verification.
Every CLI decision uses an exclusive hard link to publish a complete file.
Use a fresh output path for each run.

## Supply your own evidence

The input is a regular UTF-8 JSON file with unique keys. Both the file and
the JSON serialization must fit within 4 MiB. Keep personal information,
credentials, signed URLs and restricted material out of the panel.

* `notices` maps 1–256 stable local names to arrays of C031 deliveries.
  Use 1–256 deliveries per name and at most 512 in total. Each name
  denotes a single independent source record. Supply its complete history,
  including edits, in observation order. Use distinct records for sibling
  lots. The caller verifies the exact official directory link, authority,
  tenant, selector, document, extraction, scope and right to use each.
* Supply the C031 profile, capture and field evidence on every delivery.
  Use the existing `reference`, `portal_id`, `financial_year` and `round`
  fields. For unlocated identifiers, scope qualifiers and cross-references
  provide a complete line containing the value alone or `name = value`.
  For decoded text supply a verified one-based page or table cell. The
  resolver cannot authenticate a publisher or inspect a PDF's meaning.
* Use `extra_package` and `extra_lot` for exact printed qualifiers. The
  example's fictional publisher explicitly uses `all` for whole tenders.
  Preserve leading zeros and suffixes. Omit unknowns. An absent year,
  round, lot or package prevents automatic linking.
* A direct citation needs `extra_target_bid`, `extra_target_source` and
  `extra_target_tenant` together. An exact official hyperlink uses
  `extra_official_url`. Supply a static HTTPS path. Include all competing
  targets. Only a unique matching detail among the supplied active notices
  can support these edges. With externally verified signatures, supply
  `attestations` keyed by notice, each with `operator`, UTC `at` and
  `signed_sha256` of the response naming the bid. This records a review
  and checks its digest and time. Cryptographic verification, trust and
  reviewer authentication remain with the caller.
* Optional comparison fields are `extra_city`, `extra_category`,
  `extra_issued` (YYYY-MM-DD), `extra_amount` (nonnegative, ungrouped
  decimal up to 15 integer and two fractional digits) and `extra_currency`
  (uppercase three-letter code, verified by the caller). There is no
  exchange-rate conversion. Set `tolerance_days` between 0 and 365 to
  change the inclusive issue-date tolerance from three days.
* For a file comparison supply `extra_file_sha256` in lowercase hex and
  `files` mapping the notice name to the document's padded standard base64
  bytes. File equality alone cannot join two opportunities.
* Use ASCII letters, digits, underscores or hyphens for local names, watch
  IDs and operators, up to 128 characters. Use UTC timestamps with seconds
  and a trailing Z. Unrecognized top-level fields fail validation.

## Read the decision

The index uses the latest active observation. `candidates` contains exact
matches within the same authority, year, round, package and lot. Issuer
references use C031 spacing normalization. Portal numbers additionally
require a common source and tenant. Complete GeM numbers allow spacing
around slashes for lookup and named citations. Two different official
portal aliases in the same C031 namespace still conflict. Each stored
alias is checked against the entire opposing history, including earlier
editions. Distinct `publication_id` values in the same source, tenant,
`bulletin`, year and round prevent linking even with an identical buyer
reference. A shared publication code alone cannot authorize a join.
Provide an
optional `pairs` array such as `[["site","market"]]` to inspect candidates
outside the index, including near matches and explicit conflicts. The
combined limit is 1,024 pairs. This tool does no unrestricted fuzzy search.

| Result | Meaning |
| --- | --- |
| `link` | Scoped evidence agrees and no known blocker remains. A group of three or more requires direct support for every pair. |
| `reject` | A hard conflict or recorded rejection keeps the pair apart. Check issuer, year, round, package, lot, issuer reference and same-namespace portal number. |
| `review` | The pair remains separate in the review queue. Possible reasons include incomplete scope, uncertain targets, missing prior identifiers or inconsistent context. |

Read `effective` for the current disposition and `outcome` for the initial
decision. The confidence label is qualitative. Weak evidence includes
case-folded title token Jaccard similarity, issue dates, worksite, category,
amount and file fingerprint. Unavailable measurements remain null.
A disagreement in city, category, time or money can hold an otherwise
supported link for review. A shared title can never authorize a join.
Consult `warnings` for unresolved source facts and removed rows. Removed
rows keep their histories and leave the candidate index.

Each `sources` entry is an independently resolved C031 history. Two lots
can share a parent tender ID. Use `groups` of local record names for the
current lot-level alias projection. No source row is rewritten.

## Reverse a decision and check the watches

Run this after the example above. A watch is anchored to one source name.
On reversal it follows the corrected group containing that name.

```python
from dedup import adjudicate, decision_history, verify_projection
from pathlib import Path
import json

panel = json.loads(Path("private/posts.json").read_bytes())
prior = json.loads(Path("private/posts-run/crosspost-decision.json").read_bytes())
verify_projection(panel, prior)
match, = prior["comparisons"]
panel["actions"] = [dict(kind="reverse", pair=match["pair"], predecessor=match["latest"],
                         operator="reviewer7", at="2026-05-02T08:00:00Z",
                         reason="Board corrected a mistaken bid citation")]
result = adjudicate(panel)
assert result["watch_records"] == {"reader1": ["site"], "reader2": ["market"]}
assert len(decision_history(result, ["market", "site"])) == 2
```

Retain the original panel plus its complete ordered `actions` log. Replaying
that input reconstructs the current decision. Up to 128 actions and 256
watches are supported. Use `reject` on a review, `reverse` on a link and
`repeat` to retain a prior rejection. Bind each step to the preceding
decision ID for that pair. When reversing one edge breaks a larger group,
a `split` decision for each remaining affected pair records the reversal ID
as its `trigger`. Use the new `latest` ID to reject that pair. Other pairs
remain under review and each watch stays anchored to its own record.
No action can force a link. For new evidence,
perform a fresh adjudication and review prior decisions separately.
The local hashes help detect stale inputs and broken histories. Trusted
storage and change control are still required.

To measure an externally reviewed sample of current links, provide
`sample` with up to 1,024 distinct rows containing `pair`, boolean
`correct`, `operator`, `at` and a plain-text `citation`. Each pair must
currently link. The audit returns the observed percentage of false links,
rounded to six decimal places, or null for an empty sample. Audit labels
do not change a decision. Use a reversal to correct a reviewed error.

## Verify the examples

```sh
python3 -B -m unittest discover -s dedup/tests
./tenderctl dedup adjudicate --case C032.19 --out private/gate
./tenderctl dedup adjudicate --case all --out private/replays
```

Each P032.01 through P032.26 writes its own
`evidence/dedup-adjudicate/P032.nn/crosspost-decision.json` by default.
C032.19 covers P032.19 and P032.20. Later C selectors shift by one.
Each proof checks expected facts, a targeted negative control and a fresh
replay. The final synthetic sample has one false link in 100 adjudicated
links. It makes no estimate of production performance.
