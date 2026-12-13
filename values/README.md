# Review financial terms and milestones

Use Python 3.11+ on Linux with a trusted local filesystem supporting hard
links. Keep every input and report private. Verify the publisher, source,
tenant, current permission to read and retain each capture, version history
and clock independently. These offline checks establish consistency within
supplied evidence. They grant no fetching, sharing, alert or publication rights.
Exclude credentials, sensitive data and signed URLs.

## Try the caller

From the repository root, use new paths. These helpers construct fictional
review evidence, an HTML detail table and PDF bytes.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
from pathlib import Path
import json
from values import normalize
from values.fixtures import web, document, table

amount = normalize("₹१,२५,०००.५०", "emd", "hi-IN")
assert amount["amount"] == "125000.50" and amount["scale"] == 2
capture = web(("Estimate", "₹1.35 crore excluding GST"),
              ("Purchase End", "14 August 2028"), ("Submission End", "15:00"),
              ("Technical Opening", "15:40"), ("Price Opening", "tentative 16:00"),
              ("Tender Fee", "₹650"), ("EMD", "₹5500"))
notice = document("Submission End: 14:55", "Signed", page=3)
schedule = table("₹5500*", "₹650", below=["* Exempt for eligible MSMEs"])
with Path("private/terms.json").open("x", encoding="utf8") as handle:
    json.dump(dict(sources=[capture, notice, schedule]), handle, sort_keys=True)
PY
./tenderctl values normalize --input private/terms.json --out private/financial
python3 -B - <<'PY'
import json
from pathlib import Path
from values import validate
data = json.loads(Path("private/terms.json").read_bytes())
report = json.loads(Path("private/financial/values-decision.json").read_bytes())
assert validate(data, report)
fields = report["fields"]
assert fields["fee"]["status"] == "consistent"
assert fields["emd"]["status"] == "conflict"
assert fields["price_opening"]["observations"][0]["tentative"]
for item in fields["submission_end"]["observations"]:
    source = report["sources"][item["source"]-1]
    print(source["kind"], item["time"], item["evidence"])
PY
```

Here the two closing times disagree. The fee agrees and the schedule adds
a condition to the EMD. The price opening stays tentative. No observation
selects, extends or replaces a deadline.

## Single fields

`values.normalize(raw, role, locale)` reads one labelled field without
verifying provenance. Supply at most 512 printable characters, allowing
tabs, line breaks and nonbreaking spaces. Use one of these role names.

* Monetary terms include `estimate`, `award`, `amount`, `rate`, `fee`,
  `processing_fee`, `emd`, `security`, `deposit`, `emd_exemption` and
  `security_exemption`.
* Milestones include `issue_date`, `pre_bid`, `purchase`, `purchase_start`,
  `purchase_end`, `submission`, `submission_start`, `submission_end`,
  `receipt`, `opening`, `technical_opening`, `price_opening`, `inspection`,
  `delivery` and `order_date`.

Use `"unknown"` when conventions are absent. `"DMY"` and `"MDY"` set only
the order for slash dates. `"hi-IN"` and `"en-IN"` supply DMY and a default
currency of INR. Alternatively pass a dictionary with any of `date_order`
(DMY or MDY), `language` (hi or en), `currency` (INR, USD, GBP or EUR)
and `portal_zone` (IST or UTC). Hindi mode also accepts Devanagari digits
with an explicit conversion trace. Mixed ASCII and Devanagari numerals
stay unresolved. Every observation retains the original wording.

* Inspect `amount` as a decimal string in base units. The [amount
  grammar](../normalize/README.md) supports lakh and crore, ranges,
  approximation, comparison words and selected GST phrases. Grouped INR
  figures must have three final digits and any intervening groups of two.
  Point figures retain the printed `original_decimal` and fractional
  `scale`. `tax_basis` is net, gross or null. Currency assumptions have
  their own warning. No exchange rates or tax amounts are computed.
  Percentage rules retain the base when stated. Exemptions and linked
  footnotes need separate eligibility review.
* Dates accept ISO days, full English and common Hindi month names, or
  slash dates with declared order and four-digit years. A missing year
  stays absent as `--MM-DD`. Day precision has no generated clock. Use
  24-hour times or AM and PM with minutes. A tentative qualifier may
  precede the time or follow it in parentheses. A clock alone may have
  `utc_time` and `utc_day_shift`, while `utc` needs a complete date.
  IST means contemporary Indian standard time, a fixed UTC offset of
  +05:30. A portal default is marked assumed. Conflicting zone evidence
  withholds UTC. Other zones and historical offsets require review.
* Inspection accepts inclusive same-month windows such as “9–11 May”.
  Relative delivery terms such as “within 7 working days from agreement”
  preserve the anchor and unit. No business calendar or start-day rule
  is inferred. Unqualified midnight and two-digit years stay unresolved.

## Evidence and history

`values.replay(data)` accepts the same input as the CLI. Use a regular
UTF-8 JSON file with unique keys, at most 4 MiB on disk and in sorted JSON.
The top-level `sources` array contains one to eight ordered snapshots for
one source identity, tenant, tender and lot. Each snapshot has `kind`,
`input`, `locale` and a caller-supplied `version` identifier unique within
its kind, such as `v2`. Retain all versions and the underlying bytes.
The reader accepts up to 32 different field roles per snapshot.

* For `listing`, supply a [detail table](../normalize/README.md) as
  `input`. Use the labels above with spaces, or the alternatives in
  [report.py](report.py). Include an explicit Lot row to compare with
  a lot-specific PDF. Optional Date Format and Portal Time Zone rows
  supply cited conventions. Disagreement with the caller's conventions
  rejects that input. Original reader warnings and chronology holds
  remain in the source record.
* For `document`, pass a [PDF request](../pdftext/README.md) containing
  `source`, `hash` and a one-based physical `page`. Use one complete
  printed “Label: value” per body line. Each line needs an unambiguous,
  exact quotation. The optional printed word “Signed” is a marker only.
  The reader checks no signature. Retain the page locator for
  `pdftext.Reader(source).reopen(locator)`.
* For `table`, provide a [schedule selection](../tables/README.md) with
  `source`, `hash`, `regions` and optional `ocr`. Use a clean ruled
  table with one item row, one flat header and a lot matching the
  document route. Select money columns only alongside the lot. Verify
  each linked note in the original. `tables.reopen(input, locator)`
  reopens the cited cell.

Inspect `fields[role].observations` and `warnings`. Each observation's
one-based `source` selects the capture. A status of `single` counts one
reading. `consistent` indicates agreement of comparable terms. Complete
instants compare in UTC. A clock without a full date keeps any offset
into the preceding day. Tentative status, date precision, tax scope, bounds,
eligibility and linked conditions remain relevant to comparison. Different
forms of the same comparison operator agree. Each observation retains
its own printed words, zone and currency assumptions. Different
terms across kinds give `conflict`, while differences within versions of
one kind give `changed`. Unsupported or uncertain terms give `unresolved`
unless other readings already disagree. No status guarantees completeness
or current validity. Unknown labels, mixed scopes, duplicate roles,
inaccessible sources and disputed tables require separate review.

## Reproduce the checks

```sh
python3 -B -m unittest discover -s values/tests -v
./tenderctl values normalize --case P058.25 --out private/quote
./tenderctl values normalize --case C058.19 --out private/durations
./tenderctl values normalize --case all --out private/examples
```

Each case writes one `P058.nn/values-decision.json` under the chosen root,
defaulting to `evidence/values-normalize`. C058.19 selects P058.19 and
P058.20 together. Later C numbers select the next P number. Pass a saved
`fixture` to `values.replay` to reproduce its `decision`. Existing reports
are never replaced.
