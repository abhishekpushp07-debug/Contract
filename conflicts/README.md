# Compare official facts for one invitation

Use Python 3.11+ with SQLite, IANA time zone data and a local POSIX filesystem.
This offline reader checks an approved single-invitation register, signed
changes and competing transcriptions. It keeps the evidence for each value.
The reader makes no requests, sends no alerts and grants no publication,
download or access rights.

## Try a late listing

Run from the repository root in a fresh private directory. This fictional
example first applies a signed extension to group 2. It then adds a later
observation of the earlier deadline and checks both source links.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from conflicts import audit, resolve
from conflicts.fixtures import invitation, revise, observe

panel = invitation()
revise(panel)
before = resolve(panel)["lots"]["2"]["fields"]["deadline"]
observe(panel, "archive", "portal_listing", "deadline", "2026-06-22T14:00")
report = resolve(panel)
current = audit(panel, report, "2", "deadline")
assert current["value"] == "2026-06-30T15:30"
assert current["primary"] == before["primary"]
assert report["lots"]["1"]["fields"]["deadline"]["value"] == "2026-06-22T14:00"
print([(r["receipt"]["url"], r["value"]) for r in current["comparison"]])
with Path("private/claims.json").open("x", encoding="utf-8") as out:
    json.dump(panel, out)
PY
./tenderctl conflicts resolve --input private/claims.json --out private/result
```

Inspect `private/result/fact-resolution.json` after a zero exit. Each output
needs a fresh name. Use trusted directories with hard-link support. The CLI
rejects repeated JSON members and symlink inputs. Concurrent writers publish
at most one complete private report. Keep credentials, signed links,
restricted content and personal data out. The regular UTF-8 JSON file and
its serialization with standard spacing must each fit in 4 MiB.

## Supply a register

* Use one `invitation` from the [amendment reader](../amendment/README.md)
  with its [identity delivery](../identity/README.md) and one founding
  [lot event](../lots/README.md). Supply 1–16 active lots. The caller verifies
  the original's scope, citations, fields, buyer and authority. A register
  unavailable at the requested cutoffs fails the read.
* Use `orders` for up to 32 approved changes. Each uses the amendment format
  for `id`, `document` and `processed_at`. Add a `signature` object containing
  a `signer` ID, `citation`, the document's `sha256` and UTC `verified_at`
  between observation and processing. Use one signed order per file and one
  target per order. The amendment reader checks old values, references,
  predecessor chains, applicability and [submission schedules](../lifecycle/README.md).
  A broken or competing order chain requires review before comparison.
  Submit individual competing assertions through `claims` until supersession
  is confirmed.
* Set `as_of` to an issuer-local timestamp such as `2026-06-15T21:00` and
  `known_at` independently to UTC seconds such as `2026-06-15T16:00:00Z`.
  A correction enters the view when its effective day has arrived and
  processing is known. Supply `timezone` only for a reviewed common civil
  clock, for example
  `{"name":"Asia/Kolkata","evidence":{"kind":"official","source":"Office hours p. 2","observed_at":"2026-06-01T12:00:00Z"}}`.
  A partial time keeps the known local information. Unsupported UTC
  instants remain null. The reader never fills a missing hour from a
  lower-ranked page or processing clock.
* Use `policy` of `v2` for notice-level evidence on every field. Use `v1`
  to replay an earlier rule accepting competent issuer details for dates
  and wording. Both rules require notice-level evidence for money and BOQs.
  Each decision includes the policy, minimum rank, field, scope and reason.

## Add source observations

Use empty arrays when there are no other sources or claims. Assign a
separate local source ID to each reviewed URL, tenant and selector.
Different tenants or selectors may return different bytes at the same URL
and time. For one URL, tenant, selector and observation second, the
document digest must agree across lots, fields and issuer records.
Use ASCII letters, numbers, underscores and hyphens for IDs up to 128
characters. Preserve exact lot codes. The example below adds an alternative
deposit to the panel built above.

```python
from conflicts import claim_digest

source = dict(id="district", buyer="transport", tenant="north", selector="trams",
              url="https://district.example/notices/29", role="issuer_notice",
              citation="Transit directory p. 7", reviewed_at="2026-06-03T09:00:00Z",
              lots=["2"], mandate=["emd"])
claim = dict(id="amount", source="district", lot="2", field="emd", value="INR 9000.00",
             scope=panel["invitation"]["events"][0]["scope"], citation="p5 item 4",
             issued_on="2026-06-04", effective_on="2026-06-04", published_on="2026-06-05",
             receipt=dict(url=source["url"], access="official_link_only",
                          observed_at="2026-06-06T09:00:00Z", sha256=reviewed_file_digest),
             processed_at="2026-06-06T10:00:00Z")
claim["extract_sha256"] = claim_digest(claim, source)
panel["sources"].append(source)
panel["claims"].append(claim)
```

Set `reviewed_file_digest` to the lowercase SHA-256 of the approved file.
Use up to 64 `sources` and 128 `claims`. Each claim has a distinct ID
and the exact invitation scope. A source's lot list restricts its claims.
A nonempty mandate requires the invitation buyer. The caller verifies
issuer competence, links, tenant, mandate, signature, source bytes and
transcriptions independently. A digest binds the supplied data to the
reviewed assignment. It cannot authenticate the source or its contents.

| Evidence | Rank and treatment |
| --- | --- |
| Signed change from the approved order chain | 4, supersedes only cited fields on its lot |
| Founding register or `issuer_notice` | 3 |
| `issuer_detail` | 2 |
| `official_mirror` or `portal_listing` | 1, comparison only |
| `executing_agency` or `syndicated` | 0, empty mandate required |
| Any claim outside its field mandate | 0, retained with a warning |

Give a claim's issuer `issued_on` and `effective_on` in YYYY-MM-DD.
Optional `published_on` records the website date independently. Use UTC
seconds for reviews, observations and processing. Optional `extra` retains
up to 16 named plain text fields. Use static HTTPS URLs and the link-only
receipt format above. The access marker limits handling and confers no rights.

| Claim field | Accepted value |
| --- | --- |
| `deadline`, `opening` | Civil day or timestamp to minutes or seconds on the issuer clock |
| `emd`, `estimate` | Three uppercase currency letters, a space and up to 15 digits with optional one or two decimal places. INR, USD, GBP and EUR can resolve. Other codes need review. |
| `eligibility`, `specification` | One exact clause per field, up to 2,048 printable characters |
| `boq` | Static file URL with optional separate `file_sha256` on the claim. Distinct known file digests at one URL conflict. |

Equal top ranks with different values stay unresolved. When values agree,
the earliest effective date and then ID select a citation. Numeric comparison
uses exact decimal amounts within a currency. All submitted spellings remain
visible. The founding register and orders retain their original stricter
formats, including whole INR deposits and full local deadlines.

## Read or review the decision

Use `read(report, tender_id, lot, field)` for a detached comparison, including
superseded and out-of-mandate claims. Use `audit(panel, report, lot, field)`
to verify it against a fresh projection before relying on it. The
`issuer_schedule` shows arithmetic for the original and approved revisions
only. Use `fields.deadline` for the actual comparison. An unresolved or
partial cutoff is ineligible for a definitive alert. Confirm portal status,
withdrawals and cancellations independently. Inspect both `warnings` and
`register_warnings`, which include any original gaps in the lot schedule.

Optional `notes` accepts up to 64 entries with `id`, invitation `scope`,
`lot`, `field`, `author`, UTC `recorded_at`, plain `text`, primary `claim`
ID and matching file `sha256`. Add UTC `expires_at` for a temporary preference
between equally competent contenders. It appears separately while active.
The field remains disputed. Expiry uses the knowledge clock and clears the
preference while retaining the supplied author ID and source link.

Optional `disputes` accepts up to 32 workflow records with `id`, invitation
`scope`, `author`, `lot`, `field`, UTC `opened_at`, `resolved_at` and
`processed_at`, the ordered `contested` IDs from the opening reason and
the `winner` claim ID. At the chosen issuer projection the reader checks
the available claims at both workflow events. Duration uses resolution
minus opening in seconds. The caller verifies operator identity and clocks.

## Run synthetic checks

```sh
python3 -B -m unittest discover -s conflicts/tests
./tenderctl conflicts resolve --case P037.07 --out private/mirror
./tenderctl conflicts resolve --case C037.14 --out private/pair
./tenderctl conflicts resolve --case all --out private/examples
```

Each P037.01–26 case checks independent facts, one targeted error and a
second run. C037.14 selects P037.14 and P037.15. Later C selectors shift
by one. The default root is `evidence/conflicts-resolve`. Each case writes
one `fact-resolution.json` under the original P identifier.
