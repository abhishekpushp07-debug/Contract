# Independent publisher-day sampling

Use `sampling.freeze(design, seed)` to register a plan before the window starts. An independent reviewer can then call `sampling.draw(frame, seed)` without receiving any product counts or records. Each unit is one named publisher route on one calendar day in India. Only the supplied roster enters the draw. The private result cannot establish publisher authenticity, coverage, permission, recall or reviewer independence.

## Run a blind draw

In a fresh directory under the repository, generate an example with a quiet publisher and a historically unavailable one. The helpers in [examples.py](examples.py) build synthetic plans on reserved hosts. The library uses Python 3.11 or later and the standard library.

```sh
umask 077
mkdir -p private/draw
python3 -B - <<'PY'
import json
from sampling import freeze
from sampling.examples import design, source

d = design(source(), source("board", monthly=0),
           source("works", monthly=1, prior="unavailable"), days=14, sample=4)
seed = 3152
with open("private/draw/roster.json", "x") as out:
    json.dump(dict(frame=freeze(d, seed), seed=seed), out, sort_keys=True)
PY
sha256sum private/draw/roster.json
```

Keep a separate approved copy of the roster digest. Ask both custodians to verify their copies and record their own sorted IDs and hashes before comparing results or examining any product information. Use different output locations.

```sh
./tenderctl sampling draw --input private/draw/roster.json --out private/draw/first
python3 -B - <<'PY'
import json
from hashlib import sha256
from sampling import assign, draw

with open("private/draw/roster.json") as f:
    request = json.load(f)
manifest = draw(**request)
with open("private/draw/first/sampling-decision.json") as f:
    assert manifest == json.load(f)
print(sha256(json.dumps(manifest["selected_ids"], ensure_ascii=False).encode()).hexdigest())
blind = assign(**request, reviewer="reader-7")
assert len(blind["tasks"]) == 12
PY
```

Give an enumerator only the output of `assign`. Keep the frame, seed and full report with the custodian. The CLI writes a new 0600 file using hard links and rejects symbolic links in file paths. The file and the sorted JSON encoding must each fit 1 MiB. Supply UTF-8 JSON with unique keys and bounded lists, strings and integers. Unknown fields fail validation. Use approved, non-sensitive labels, static source routes and opaque citations. No network requests or automatic access grants occur.

## Specify the directory and plan

- Use `kind="supplied"` for reviewed input and `origin="official_directory"`. Identify the tenant, directory edition and review reference. As in the [scope register](../registry/README.md), preserve the source ID, family, exact static HTTPS route, named buyers, level, state, district and scope citation. Reconcile any aliases first. The sampler requires one entry per ID and route, with a separate plan per tenant. Never derive eligibility, quotas or day types from collector results.
- Use `permission="reviewed"` only for a route approved for this manual audit throughout the window. Supply its review date and inclusive `since` and `until` dates, with null for an open end. Use `unknown`, `denied` or `out_of_scope` with null bounds and no allocation for exclusions. Keep references for all of them. A prior outage or zero volume does not exclude a publisher. The sampler checks consistency with these declarations. Verify authority, permitted retention and any changes separately.
- Use a language code, a format of `html`, `pdf`, `scan`, `mixed` or `unknown`, and a Boolean `archive` for scope including closed notices. Set prior monthly volume from independent evidence. Zero is quiet, one is low, larger values are regular and null is unknown. Use `prior_availability` of `available`, `unavailable` or `unknown`. These labels describe history only.
- Set UTC clocks to a whole second with a trailing Z. Supply `frozen_at` no later than `drawn_at` and draw before the window. Align start and exclusive end with IST midnight at 18:30 UTC the previous day. Use local ISO dates for holidays and anticipated corrigendum-heavy days. Include weekends. Use up to 512 sources, 366 days and 8,192 directory source-days. The dated scope register uses UTC days for measurements, so reconcile timestamps before comparing the two systems.
- List one allocation for every eligible source. Partition by `heavy_days` and its complement. Specify `sample` and `reserve` in each of `heavy` and `ordinary`. The reserve is part of the sample. Zero quotas preserve unsampled strata. Set a higher sampled fraction for expected amendment peaks when desired. The state summary covers state-level routes only. Counts of states drawn cannot establish verified states.

## Reproduce the draw and interpret weights

Use an independently chosen integer seed from 0 through 2⁶⁴−1. Keep it fixed. For all hashes encode with Python `json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode("utf-8")`. Preserve list order. The directory pin covers the directory object. The frame pin covers the object containing `design`, `seed` and `method="sha256-rank-v1"`. A party controlling both inputs and pins can replace them. Verify the separate preregistration.

Within each publisher and day type, rank days by ascending SHA-256 of `["sha256-rank-v1", seed, tenant, source_id, local_day]`, breaking ties by date. Take the first `sample` entries without replacement and reserve the first `reserve` of these. Sort returned development IDs as `source_id@YYYY-MM-DD`. The holdout commitment hashes `[frame_sha256, sorted_reserved_ids]`. To validate the sealed selection later, a custodian can run `open_holdout(frame, seed, commitment)`. This is a reproducibility check. Anyone with the roster and seed can reconstruct the reserve. Isolation and release timing require separate controls.

With a random seed and pseudorandom ranks, a stratum of N days and sample n has nominal inclusion probability n/N and design weight N/n. For analyses using only the released tasks use the separate development probability and weight based on n minus the reserve. Zero probabilities have null weights. Retain counts for exact fractions. Publication rows share publisher-day clusters and publishers can recur. Missing days, uneven probabilities and unsampled strata limit inference. No national estimate is produced.

Optional `precision` plans a large-population binary source-day proportion using the ceiling of z² p(1−p) times the design effect divided by the squared margin. Use `confidence` of 90, 95 or 99, `prevalence_bp` and `margin_bp` in basis points and `effect_percent` from 100 to 10,000. This is an approximation with assumed dependence. It cannot guarantee precision or change quotas.

## Record observations after selection

The CLI and `sampling.replay(request)` accept optional `reviewer`, `proposed_ids` and `observations` alongside frame and seed. These inputs cannot affect selection. Require `proposal_status="accepted"` before using any cross-check list. A rejected proposal leaves the original draw intact. The optional reviewer generates a blind assignment inside the private report.

Use `sampling.examples.fixture(19)` for a complete example of a disputed register, and `fixture(17)` for an outage. Bind observations to one selected development unit and frame digest. Capture permitted structured listing evidence after the IST day ends. Preserve its route, reference, clock, declared page count, numbered pages, invitation IDs, publication times and any archive closure times. Hash the object with exactly `frame_sha256`, `unit` and `snapshot` for `snapshot_sha256`. Keep the original bulletin securely under the reference. The hash verifies the supplied transcription only.

The [independent audit](../audit/README.md) checks publication dates and counts distinct invitation IDs. Each reviewer supplies a distinct alias and count. A missing page, a full-day cited outage, an unobserved task, an unresolved disagreement or an empty register without explicit zero confirmation leaves the count unknown. Only a separate adjudicator with a recorded rationale can resolve disagreement against the distinct IDs on a complete enumeration. Verify the adjudication and reviewer identities externally.

```sh
python3 -B -m unittest discover -s sampling/tests
./tenderctl sampling draw --case C092.18 --out private/draw/pair
./tenderctl sampling draw --case all --out private/draw/all
```

C092.18 runs P092.18 and P092.19. Each subsequent C selector shifts by one. Replay a saved synthetic report with `sampling.replay(report["fixture"])`.
