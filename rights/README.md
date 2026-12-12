# Phase 5 · Source permissions

Use `rights.evaluate(panel)` to check one proposed action per request, with the evidence available at that instant. This offline Python 3.11+ module reads no clock, contacts no publisher and performs no collection, storage, publication or cache operations. The [portal review queue](../data/rights-review.md) identifies missing evidence. Discovery, public availability and a permissive robots file confer no rights.

## Run and inspect

From the project root, run the synthetic checks or supply a private JSON panel.

```sh
./tenderctl rights evaluate --case P005.24
./tenderctl rights evaluate --case C005.19
./tenderctl rights evaluate --case all
python3 -B -m unittest discover -s rights/tests -v
./tenderctl rights evaluate --input private/panel.json --out private/run-01
```

The cases write individual proofs to `evidence/rights-evaluate/P005.nn/permission-decision.json`. C005.19 covers both the start and end checks. A custom panel writes the evaluator result directly to `private/run-01/permission-decision.json` in the last example. Choose a fresh output directory to preserve each run.

**Require a successful exit and a fresh decision for the exact request.** An invalid panel raises `ValueError` in Python. The CLI fails without issuing a new approval. Existing files can remain after failure and serve only as historical audit records. Neither a successful command nor a passing fixture authorizes any use by itself.

## Example panel

The manifest offers the external link in both rows. The mirror request remains pending with no local route.

```json
{
  "snapshots": [{
    "id": "v1",
    "origin": "https://district.test",
    "url": "https://district.test/terms",
    "observed_at": "2026-08-15T09:00:00Z",
    "evidence": "Bulletin 83, section 2",
    "rules": [{
      "id": "r1", "action": "link", "path": "/bids/",
      "owner": "District", "class": "notice", "effect": "allow",
      "start": "2026-08-15T09:00:00Z", "end": "2027-01-01T00:00:00Z"
    }]
  }],
  "resources": [{
    "id": "n1", "url": "https://district.test/bids/17",
    "owner": "District", "class": "notice"
  }],
  "requests": [
    {"id": "q1", "at": "2026-09-01T12:00:00Z", "resource": "n1", "action": "link"},
    {"id": "q2", "at": "2026-09-01T12:00:00Z", "resource": "n1", "action": "mirror"}
  ]
}
```

## Evidence and scope

Use only verified, complete inputs. The caller authenticates policy citations, contracts, owners, custody receipts, rule interpretations and the clock. Keep only permitted audit references. The evaluator cannot detect an omitted external restriction or verify the authenticity of supplied material.

- Snapshots are complete replacements per HTTPS origin. Include the same-origin policy URL, printable evidence reference and UTC observation time. Name the immediately preceding snapshot in `previous` on every subsequent version for that origin. Order versions strictly by observation time. Keep earlier versions for dated reads. The latest version observed by `request.at` governs.
- Use UTC times with seconds and a final Z. Grants begin at `start` and stop before `end` or an earlier `withdrawn_at`. Set `effect` to `allow`, `deny` or, only for retrieval, `bidder_only`. Add a `contract` reference for licensed terms. Identify each rule within its snapshot. IDs and class names use ASCII letters, digits, hyphens and underscores.
- Assign each resource a unique URL and ID, owner and document class. The URL supplies the host. Match owner, class, action and origin exactly. A trailing slash in a rule path covers a subtree. All other paths are exact and case-sensitive. Public visibility may be recorded as `public` and never changes the decision.
- Supply static HTTPS URLs with a lowercase DNS host. Paths use ASCII letters, digits, slash, dot, tilde, hyphen and underscore. Keep unsupported routes for manual review. The validator rejects credentials, ports, encoded characters, dot segments, repeated slashes, queries and fragments. It cannot validate DNS, follow redirects or authorize a different destination.
- For automated actions include a dated snapshot field such as `"robots": {"url":"https://district.test/robots.txt","disallow":["/private"]}`. Supply resolved literal path prefixes for the intended agent. Omit robots when unresolved. An empty list means verified absence of exclusions. This module does not parse raw robots directives.

| Action | Required detail and effect |
| --- | --- |
| `metadata`, `link` | Independent permissions. Only a current link grant can populate `manifest.official_url`. |
| `listing` | Compare the proposed positive integer `request.interval_minutes` to the greatest applicable `rule.min_minutes`. A scheduler must also enforce elapsed time across actual requests. |
| `detail`, `retrieve` | Separate automated checks. A bidder restriction stops retrieval. Only approved automated requests set `schedule`. |
| `retain` | Add `resource.captured_at` and a positive integer `rule.days`. The earliest deadline applies, measured in 24-hour periods from capture and clipped to the grant. Renewal cannot restart the clock. |
| `extract`, `derivative` | Check internal extraction and derived publication separately. Neither authorizes a public text display. |
| `quote`, `display_title`, `display_text` | Supply `resource.text` or the corresponding `resource.title`. A quote returns the prefix bounded by the smallest positive `rule.max_chars` in Unicode code points. Authorized display includes source URL and owner for attribution. |
| `mirror` | Check the specific file. Only a validated historical copy can yield a local route. |

## Decisions and withdrawal

Read `decisions` in request order. Only `status: allow` clears the requested policy check. `deny` and `pending` both block use. Conflicts, missing grants, unknown actions and unresolved robots checks go to `reviews`. Consult the selected snapshot and the matching `rules` and `active` IDs against `matrix`, which includes historical scopes and limits. The report is private. Resource URLs and display attribution are audit information. Use only the approved manifest route for navigation.

A pre-existing copy needs a receipt on the resource, for example `"copy": {"id":"blob1","snapshot":"v1","rule":"mirror1","captured_at":"2026-09-01T12:00:00Z"}`. Its cited mirror grant must have been effective at capture. The example panel above has no such grant. A receipt attests custody separately and grants neither acquisition nor storage. Recheck each applicable action before use. The local route is a proposed path only. Explicit retention limits, a gap in applicable retention permission, or any lapse in mirror permission block reuse of the old copy.

On changed terms or withdrawal, add a dated replacement snapshot and re-evaluate affected actions including every controlled copy. Stop affected work, remove local routes and enqueue each required `purge` against the named copy. Track cache acknowledgments externally. A required purge remains outstanding until independently confirmed. Keep only permitted audit records. Recheck current evidence before restoring any route.
