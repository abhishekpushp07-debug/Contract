# Classify procurement work from saved details

Use Python 3.11+ from the repository root. Each input record carries an
approved offline [detail panel](../detail/README.md). The classifier calls
`detail.inspect` on each capture. The reader checks consistency with the
supplied directory citation, selector, tenant, tender ID and response digest.
You must verify the publisher, the accuracy of the capture, access rights
and review citations separately. This command makes no network requests,
changes no index and grants no right to collect or publish.

## Try the caller interface

This example creates two synthetic HTML detail captures on a reserved domain.
Both titles mention construction. Only the second order procures it.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from taxonomy import classify_work
from taxonomy.fixtures import example_detail

design = example_detail("Architectural design services for construction of a sports centre",
                        ("Procurement Category", "Services"), identifier="D9")
build = example_detail("Construction of buildings", identifier="W4")
evidence = dict(records=[dict(detail=design), dict(detail=build)], query=["construction"])
report = classify_work(evidence)
assert report["tenders"][0]["current"]["primary"] == "architectural_services"
assert [r["official_id"] for r in report["query"]["matches"]] == ["W4"]
with Path("private/orders.json").open("x", encoding="utf-8") as handle:
    json.dump(evidence, handle)
PY
./tenderctl taxonomy classify-work --input private/orders.json --out private/orders-run
```

Open `private/orders-run/taxonomy-decision.json`. Use an owner-controlled
directory and a fresh output name on a local filesystem with hard links. A
competing writer cannot replace an existing report. Keep captures and
reports private. They include untrusted source text and may include sensitive
data. Exclude credentials, signed links, personal data and restricted content.

## Prepare the evidence

Supply a regular UTF-8 JSON file up to 1 MiB with unique keys. The Python
API `classify_work(evidence)` accepts the same JSON structure. It limits
compact input to 1 MiB, 30,000 nodes including keys, nesting depth 16 and
256 entries per collection. Integers must fit in 64 bits of magnitude.
Floats are unsupported. Invalid evidence raises `ValueError` and fails the
entire batch. A successful run can include unclassified records.

* `records` contains 1–64 objects. Each `detail` is a full static HTML
  panel for one tender without the optional NIT. Detail parser size, time,
  ID, clock and content checks apply. A rejected or unreadable panel cannot
  supply labels. The exact source key, selector and printed ID must be
  unique together. The source key binds buyer, source and tenant. Select
  one known procurement per such key before running this report.
* Optional `previous` within a record holds an earlier full detail for
  the same identity. The current snapshot needs a changed digest, a later
  observation and a recognized additive `Amendment` clause. Include all
  still-applicable work in the new snapshot. `scope_change` compares the
  directly assigned labels. Each assignment cites its own capture. The
  caller establishes the amendment's authority and sequence.
* Optional `review` within a record gives a plain `citation` and `labels`,
  the complete reviewed set of categories for that tender. Only these rows
  enter the sample. Precision divides correct predictions by predictions.
  Recall divides correct predictions by reviewed positives. Both include
  ancestors and return null for a zero denominator. No population estimate
  follows from this sample.
* `query` is an optional array of distinct category IDs from
  [the taxonomy](rules.py). All requested categories must match. For
  example, `["road", "drainage"]` requires both, including secondary labels.
  An empty query includes every tender. Facets count each matching identity
  once per category, including ancestors. The total counts distinct matches.
* `version` defaults to `T3`. `T2` groups potable water and sewer work
  under `water`. With `compare_t2: true` on T3, both readings are preserved.
  Plain water work stays at the parent. A review can be recorded as
  `"split_review": {"parent":"water","children":["potable","sewer"],"citation":"Minutes 3"}`.
  Without this supplied citation, the split is marked pending review.
* Optional `aliases` gives caller-reviewed local interpretations of
  unfamiliar publisher categories. Each row needs the panel's `source_key`,
  exact `selector`, original `label`, target `category` and a plain `review`
  citation. Match uses NFC, case folding and whitespace normalization.
  Add `revoked_by` with a correction citation to disable the rule. `reindex`
  identifies matching source rows for offline follow-up. Original labels
  survive. Use separate runs for release comparisons and local aliases.
  Unknown publisher wording without a rule yields a pending proposal only.

## Read the decision

Each tender contains the original `detail` report and its warnings, plus a
`current` reading. Each assignment gives its category, root-to-leaf path,
primary or secondary role and the original excerpt, evidence locator and
matching rule. `mixed` indicates multiple roots. A single works root can
still have multiple categories. Unclassified tenders stay in the unfiltered
results. Publisher categories remain verbatim, with conflicts flagged when
they disagree with the service or work actually described.

Use one affirmative scope per field. `Principal Scope` takes priority,
followed by `Scope of Work` or `Work Description`. Either form of explicit
scope replaces the title as input to the rules. Next come `Schedule`,
`Item list p9` (or another positive page number up to 9999), `Amendment`
and `Secondary Scope`. An item page is a reference printed in the table.
No document is fetched. The first recognized non-secondary category is
primary unless an explicit principal remains unresolved. A known publisher
category can supply a fallback. Buyer names never supply work evidence.

A project name can precede the service being procured. “Road construction
supervision services” supplies a services label, while “road construction
under the supervision of a consultant” remains road work. An explicit
coordinated order such as “road construction plus supervision services”
supports both roots. Use separate rows for distinct obligations whenever
possible. The reader treats phrases such as “under”, “as per” and “for” as
context when checking for professional services after a project name.

The building rules recognize school, office and hospital buildings, including
articles and selected modifiers such as “new” and “primary school”. They
require an activity such as construction or repair. “Architectural design
services and construction of a school building” supports both categories
in either order, including after “procurement of”. The first named obligation
is primary. “Procurement of laptops” still denotes goods. “Architectural
design services for construction of a school building” supports only the
design service. Use a separate clause for each additional obligation beyond
the two recognized by these paired phrases. Shared wording such as “design
and construction of a school building” can remain unclassified. The word
“design” alone does not establish an architectural service.

Rules cover selected English orders, coordinated civil works, SITC and the
Hindi phrase “नाली निर्माण”. They are conservative phrase rules for reviewed
inputs. Give separate rows for unrelated obligations. Check warnings for
unknown or negated text. The classifier cannot interpret arbitrary prose,
weigh contract values, resolve cancelled or superseded obligations, or
infer hidden work. Review mixed, conflicting and unsupported scopes before
using these private results.

## Replay synthetic cases

```sh
python3 -B -m unittest discover -s taxonomy/tests
./tenderctl taxonomy classify-work --case P073.05 --out private/design
./tenderctl taxonomy classify-work --case C073.12 --out private/ranking
./tenderctl taxonomy classify-work --case all --out private/taxonomy
```

Each original P073.01–26 writes its own `P073.nn/taxonomy-decision.json`
with input, digest, independent expected facts, decision, targeted defect
check and second execution. C073.12 includes P073.12 and P073.13. Subsequent
C selectors advance one original case. The default output is `evidence/taxonomy`.
