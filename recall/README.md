# Notice recall and precision

Use Python 3.11 or later to compare an audited publisher sample with an independent product export. The unit is a tender. The scorer makes no requests, issues no access grants and publishes nothing. It cannot authenticate a publisher, signature, reviewer, permission, export, sampling process or holdout isolation. Verify those independently. Use approved, non-sensitive material only. Keep all inputs and outputs private.

## Run an example

This fictional publisher has ten eligible tenders. The export contains eight genuine tenders and two reviewed news items. It also repeats one result of each kind.

```sh
umask 077
mkdir -p private/recall
python3 -B - <<'PY'
import json
from sampling.examples import design, source
from recall.examples import reference, export

truth = reference(design(source("water")), [10])
observed = export(truth, [8], false=2)
observed["rows"].extend([dict(observed["rows"][i], via="mirror") for i in (0, 9)])
with open("private/recall/request.json", "x", encoding="utf-8") as out:
    json.dump(dict(truth=truth, observed=observed), out, sort_keys=True)
PY
./tenderctl recall score-matches --input private/recall/request.json --out private/recall/result
python3 -B - <<'PY'
from recall import score_matches
import json

with open("private/recall/request.json") as inp:
    result = score_matches(**json.load(inp))
with open("private/recall/result/recall-decision.json") as saved:
    assert result == json.load(saved)
for name in ("recall", "precision"):
    metric = result["overall"][name]
    assert (metric["numerator"], metric["denominator"], metric["percent"]) == (8, 10, 80)
assert result["repeated_rows"] == 2
PY
```

Use a fresh output directory on a local POSIX filesystem with hard links. The CLI rejects links in file paths, duplicate JSON keys and non-regular inputs. A completed private file has mode 0600 and cannot replace a previous result. Both the UTF-8 file and its sorted JSON serialization must fit 1 MiB. Use JSON strings, integers, Booleans, null, arrays and objects with the exact fields below. Dates in a unit are local to India. Use UTC to whole seconds ending in Z for clocks.

## Assemble independent truth

1. Reuse a reviewed [publisher-day draw](../sampling/README.md). Supply its frozen `frame` and integer `seed` in `truth`, with `origin="official_register"` and `unit="tender"`. The scorer replays the draw and requires one complete register per selected development day, from 1 through 512 days. A missing day, outage, unapproved source, unresolved page gap or unknown population cannot be counted as zero. Resolve such a gap before scoring. Only supply a confirmed empty day with a verified count of zero.
2. Each member of `registers` contains the selected `unit` (source ID, @ and local ISO day), `frame_sha256`, exact approved `route`, official `reference`, `saved_at` after that day, `reviewer`, `complete=true`, `confirmed_count` before cross-portal matching, up to 2,048 `notices` and `sha256`. Verify [page completeness](../pages/README.md), scope and independent enumeration before making these declarations. Reconcile UTC listing dates to IST first. The scorer checks the supplied register, count and digest. It does not reconstruct page journals.
3. Each notice needs `identity`, `issued_at`, `title`, distinct `lots` (up to 128), `status`, `proof` and a `citation`. A known `closing_at` is optional. Use one notice per scoped tender. Aggregate lots and reconcile repeated rows before freezing the register. Use `eligible` for verified public invitations. Supply a `reason` code with `ambiguous` or `excluded`. For an ordinary `listing` retain the official evidence separately. For a `signed_notice` supply `signature` with externally checked `signed_sha256`, `reviewer` and `checked_at`. No signed bytes or cryptographic verification enter this scorer.
4. Each identity contains the exact `unit`, an `office` named among the approved route's buyers, `year`, `round` and literal printed `id`. Preserve spaces, suffixes and leading zeros. Within a tenant, repeating an office, year, round and ID for the same source on different issue days requires reconciliation first. Printable titles and IDs can have up to 128 characters. Use short opaque ASCII tokens for citations, reviewer aliases, versions, years, rounds and reason codes. Omit credentials, personal data, signed links and restricted content.
5. Optional `links` are disjoint, directly reviewed [cross-post decisions](../dedup/README.md). Supply the two register identities as `primary` and `alternate`, with `decision="link"`, `reviewer` and `citation`. Independently establish the same issuing office, year, round, ordered lots and authority on two different sources. A primary receives the sole count and source-day attribution. The scorer checks scope consistency and relies on the cited adjudication. Resolve chains and larger alias groups separately. An unlinked title similarity cannot authorize a match.
6. List absent sources under `omissions` with `source`, `state`, `level` and `citation`. Record access exclusions such as paywalls under `exclusions` with selected `unit`, `resource="document"`, `reason` and `citation`. File exclusions leave notice counts unchanged. Directory exclusions and zero-probability strata remain visible separately.

Compute each register digest over the object without its own `sha256`. The corpus digest covers the complete truth object, including proofs and design. Use `sampling.design.digest(value)` or SHA-256 of `json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode("utf-8")`. Preserve list order. Check independently retained copies of the hashes. A party controlling the data and hashes can replace both.

## Supply the product side

- Set `observed.tenant` to the reviewed tenant, `corpus_sha256` to the exact truth digest, `version` to the product build, `as_of` to the export clock after the window, `reference` to its distinct citation and `complete=true` only after verifying all sampled results. Supply up to 4,096 `rows`. Every row has an `identity`, a `via` label for the feed or mirror, a `citation` and a `judgment`. Use the originating publisher identity across mirrors. A reviewed product snapshot can predate the independent register transcription.
- Use `notice` for a proposed exact match. Use `news` or `not_notice` only for an independently established false positive. Use `uncertain` for unresolved candidates. The last three require a `reviewer`. Unmatched proposals remain unresolved. An uncertain row can list same-scope identities under `candidates`. Optional `title` and `closing_at` retain context. Conflicting closing times require review. Repeated outcomes count once. Contradictory labels fail validation.
- Optional `traces` identify confirmed misses with `identity`, `reference`, a `failed` stage and the exact ordered prefix of `completed` stages. The sequence is acquisition, parsing, classification, indexing, display. Without evidence the stage is unknown. An independent retry reference in `reproduced` proposes a source-day backfill. No job is issued and the miss remains open.
- Optional `previous` is a second complete export using the same required fields and corpus, with its own version and reference. Inspect per-version numerators and denominators, gained and lost identities and the net change in confirmed matches.
- For an isolated blind evaluation, add `truth.holdout` containing the sampler's `commitment`, a `custodian` and `opened_at` after the window. Supply only the released reserve registers. Add `observed.blind` with the version's `locked_at` before release, `used_to_tune=false`, `training_complete=true`, an independent `reference` and up to 2,048 development `prior_identities`. Previously seen scoped tenders are rejected. Blind misses are relative to these declarations only. Do not include `previous`. See `recall.examples.fixture(25)`.

## Read the scorecard

Recall divides confirmed matches by eligible tenders. Precision divides confirmed matches by distinct in-scope displayed results, including false positives. A confirmed ineligible register entry such as a private tender stays outside recall. If shown as a public invitation it counts as a false positive, including when a reviewer explicitly marks it as `not_notice`. An uncertain judgment remains pending. Reserve `status="excluded", reason="out_of_scope"` for documented boundaries that also remove a display from the precision audit. Those displays remain visible in `excluded_displays`. Inspect unresolved displays, pending truth, ambiguous statuses and exclusions separately. Percentages are null on empty denominators or pending judgments for that metric. Samples below five have a small-count warning. Rates are rounded to six decimal places. Separate source-day, portal family, state and jurisdiction groups retain counts. The macro average gives each represented state equal weight and requires a defined rate in every represented state.

Weighted results divide weighted confirmed counts by weighted eligible or displayed counts. A publisher-day in a stratum of N days with n selected in this partition receives weight N/n. The development quota excludes reserved days. Holdout analyses use only the reserve quota. Exact expansion totals appear as fraction strings. Zero inclusion, ambiguous cases and unknown joint inclusion across linked portals withhold weighted results. The descriptive scorecard covers the specified frame only. Repeated publishers and clustered observations preclude a routine independent-row confidence interval. This implementation reports intervals as unavailable. No national rate, future guarantee, live coverage or right to publish follows from this report.

```sh
python3 -B -m unittest discover -s recall/tests
./tenderctl recall score-matches --case C093.08 --out private/recall/pair
./tenderctl recall score-matches --case all --out private/recall/examples
```

C093.08 runs P093.08 and P093.09. Later C selectors shift by one. For each saved example, `recall.replay(report["fixture"])` reconstructs the full decision. The acceptance checks also require the specified deliberate error to be rejected.
