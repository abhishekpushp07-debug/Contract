# Read dates, amounts and bidding terms from a saved detail table

Use Python 3.11+ with IANA time-zone data. This reader works offline on one
approved, static HTML capture. Verify the source citation, access rights,
tenant and completeness of the capture separately. A report grants no
fetching or publication rights.

## Try a local capture

From the repository root, prepare a synthetic [detail panel](../detail/README.md).
The example helper builds the identity, exact official ID, HTML table,
source key and capture clocks on a reserved domain. Substitute your own
reviewed panel when reading real data.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
from pathlib import Path
import json
from normalize.fixtures import sample

panel = sample([
    ("Estimate", "₹1.5 crore"),
    ("EMD", "₹40,000"),
    ("EMD Exemption", "Only for eligible bidders"),
    ("Date Format", "DD/MM/YYYY"),
    ("Submission End", "08/04/2027 17:00 IST"),
    ("Tender Fee", "INR 1.005"),
])
panel["rounding"] = {"mode": "half_up", "places": 2}
with Path("private/terms.json").open("x", encoding="utf-8") as handle:
    json.dump(panel, handle)
PY
./tenderctl normalize field --input private/terms.json --out private/terms-run
```

Read `private/terms-run/normalized-field.json`. Check `status` first. A zero
exit means the report was written, including when the page was rejected.
In this example `fields.estimate.amount` is `"15000000"` in INR. The EMD
remains `"40000"` and `zero_deposit` is false. The submission instant is
`2027-04-08T11:30:00Z`. The tender fee stays `"1.005"` with a separate
rounded value of `"1.01"`. The Python API is `from normalize import normalize`
followed by `normalize(panel)`.

Supply regular local UTF-8 JSON up to 2 MiB with unique members. Keep input
and output private and free of credentials, signed links and personal data.
Each destination requires an unused filename on a filesystem with hard
links. Competing writers cannot replace each other's decision. The
[adapter](../adapter/README.md) binds the request and citation to the
capture, checks a supplied SHA-256 and applies the byte and cooperative
reader time limits. The detail reader permits up to 512 KiB of decoded
HTML and 128 explicit two-cell rows. Use one tender ID and title. Duplicate
roles and invalid scope can raise an error. Additional notices, PDF files,
live requests, scripts and authenticated flows are outside this reader.

## Interpret the report

Each field retains its original decoded `raw` text, label, source key,
URL, digest and table coordinates. `source` retains the tenant, selector,
citation and clocks. Review `warnings`, unfamiliar rows in `unmapped`
and conflicting dates in `held_for_review`. Treat all text as untrusted.
Dictionary `v3` is the sole available mapping. Changing the name in a
report does not select a different interpretation.

* Estimates, accepted prices, tender fees, processing fees, EMD and bid
  security are distinct roles. A Turnover Threshold such as “Not less than
  2 crore” keeps its inclusive comparison and raw wording. A percentage
  security rule keeps its rate and basis with no cash amount.
* Amounts are decimal strings in base units. A lakh multiplies by 100000
  and a crore by 10000000. A prefix of ₹, INR, USD, GBP or EUR identifies
  currency. An absent currency remains unknown. A blank, a referral and
  an unrecognized value all have null amounts and separate states.
  An explicit Nil or zero has state `zero`. Only an explicit EMD zero
  without an exemption, separate bid security or unmapped row passes
  `zero_deposit`. This conservative field filter never determines bidder
  eligibility. Check the complete notice separately for additional conditions.
* Monetary cells accept up to 512 characters, nonnegative numbers with
  up to 18 integer and 9 fractional digits and consistent Indian or western
  grouping. Ranges such as “8–12 lakh” share a unit. English words use
  descending crore, lakh and thousand groups up to 99 each, followed by
  up to 999. Parenthesized words must agree with figures. A mismatch
  retains both readings and withholds the amount. Only listed tax,
  approximation, comparison and exemption phrases are recognized. See
  [money.py](money.py) and [report.py](report.py) for the grammar.
* Optional `rounding` requires mode `half_up` and 0 through 9 places.
  For numeric point values, the rounding record cites the original cell.
  The unrounded amount remains authoritative. No conversion uses floats.
* Numeric slash dates require a Date Format row stating DD/MM/YYYY.
  A missing year or ambiguous order stays unresolved. ISO dates, English
  month names and explicit times use the [issuer clock parser](../provenance/README.md).
  Portal Time Zone may declare IST or UTC on the same page. Different
  explicit and portal zone tokens withhold the instant. Day precision
  supplies no time. Calendar days, working days and months remain distinct.
  The report offers individual readings and chronology checks. It does
  not select an operative deadline or apply amendments.

## Verify the checks

```sh
python3 -B -m unittest discover -s normalize/tests
./tenderctl normalize field --case P038.26 --out private/audit
./tenderctl normalize field --case C038.02 --out private/units
./tenderctl normalize field --case all --out private/normalization
```

Each P038.01 through P038.26 writes its own `P038.nn/normalized-field.json`
under the output directory. C038.02 checks P038.02 and P038.03 together.
Subsequent C numbers select the next P number. Each synthetic case
checks independent expected facts, reruns a fresh panel and requires a
specific negative control to fail for the expected reason.
