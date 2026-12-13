# Inspect publisher health offline

Use Python 3.11+ to inspect one cited route and tenant at a time. The report
separates transport, parser, access, attachment and activity problems. A
successful request cannot establish a successful listing check. The command
does no collection, scheduling, publication, alert delivery or persistent
monitoring. The feed stays held even after an accepted sample.

## Try a changed table

From the repository root, run this local example in a fresh directory. Both
HTTP statuses and the UTC clocks in the example are synthetic. The
[drift reader](../drift/README.md) parses both original byte sequences.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from base64 import b64encode
from pathlib import Path
from sources.onboarding import evaluate
from telemetry import observe_source_run

route = dict(buyer="harbour", source_id="piers", tenant="east", selector="works",
             url="https://harbour.example/works")
citation = dict(kind="official", source="Fictional board directory", observed_at="2026-02-10T08:00:00Z")
identity = dict(candidates=[dict(route, display_name="Pier notices")],
                links=[dict(route, evidence=citation)])
key = evaluate(identity)["profiles"][0]["source_key"]
access = dict(source_key=key, selector="works", url=route["url"],
              reference="local-review", retention="summary")

def page(markup, minute):
    stamp = f"2026-04-09T11:{minute}:"
    return dict(source_key=key, url=route["url"], http_status=200, mime="text/html",
                body_b64=b64encode(markup.encode()).decode(), observed_at=stamp+"00Z",
                fetched_at=stamp+"02Z", processed_at=stamp+"03Z")

old = """<main id="tenders"><table>
<tr><th>Reference</th><th>Title</th><th>Deadline</th></tr>
<tr><td>083</td><td>Warehouse</td><td>2026-05-12 13:00 IST</td></tr>
</table></main>"""
pair = dict(revision="R4", baseline=page(old, "00"),
            current=page(old.replace("Reference", "Local code"), "30"))
metrics = dict(identity=identity, access=access, comparison=pair, now="2026-04-09T12:00:00Z",
               adapter_version="drift-register-1", normalization_version="cells-2")
report = observe_source_run(metrics)
assert report["last_successful_listing_at"] == "2026-04-09T11:00:00Z"
assert report["incidents"][0]["kind"] == "parser"
assert report["events"][-1]["rows"] is None
with Path("private/health.json").open("x", encoding="utf-8") as output:
    json.dump(metrics, output)
PY
./tenderctl telemetry observe-source-run --input private/health.json --out private/health-run
```

Inspect `private/health-run/telemetry-decision.json`. A zero exit means the
file was written. The changed column causes quarantine. The listing ratio is
one success in two HTTP 200 responses. The prior digest and observation time
remain on `feeds.listing.last_success`. No withdrawals follow from an empty
page, failed request or missing file.

## Supply a batch

Use a regular UTF-8 JSON file up to 4 MiB with unique keys. Supply exactly
one candidate and its matching official citation, as in the example. The
[identity check](../sources/onboarding.md) verifies internal consistency.
The operator must authenticate the publisher, source scope, access and
summary retention independently. Use short internal codes for labels,
routes, releases, review references and mailbox names. Keep credentials,
signed links, personal data and restricted material out of input and output.
Keep both private and apply the permitted expiry. Reports require a fresh
name on a local filesystem supporting hard links.

Choose exactly one observation mode.

* `comparison` takes a populated HTML baseline and a newer capture in the
  [drift format](../drift/README.md). Supply the releases shown above.
  Byte digests are recomputed and optional SHA-256 pins are checked. This
  mode inherits the static register grammar, 512 KiB per capture limit and
  cooperative parser timeout. Acquisition time serves as the request
  marker here. See `events[].issues` and `disposition`.
* `jobs` accepts up to 256 reported attempts using a single adapter and
  normalization release. These are caller assertions. Require upstream
  evidence for the outcomes, digests, timestamps and classifications.
  Preserve the original observations separately according to
  [field provenance](../provenance/README.md). Keep attempts strictly
  chronological per feed and use distinct observation times per feed.
  Submit the relevant history again to carry successes or outages forward.

For a jobs example, replace the comparison in the Python sample above.

```python
del metrics["comparison"]
binding = {k: access[k] for k in ("source_key", "selector", "url")}
metrics["jobs"] = [dict(binding, feed="listing", trace_id="8f" * 16,
                        attempted_at="2026-04-09T11:45:00Z", status=429)]
metrics["operations"] = dict(binding, eligible_rows=None, cards=["fresh", "stale", "unknown"])
assert observe_source_run(metrics)["incidents"][0]["reason"] == "rate_limited"
```

Each job repeats the binding. Use `listing`, `amendments` or `documents`,
a unique nonzero 32-character lowercase hex trace ID, UTC timestamps to the
second and an integer HTTP status or `timeout` or `unreachable`. Only HTTP
200 requires and permits a `response` object with `observed_at`, `fetched_at`,
`processed_at`, a lowercase 64-hex `sha256` and `result`.

* `parsed` requires a positive `rows` count. `confirmed_empty` requires
  zero. Every other result omits the count. Use `exception`, `unreadable`,
  `template_changed`, `empty_render`, `incomplete`, `login_page`,
  `access_boundary` or `maintenance`. A 304 supplies no fresh parse.
* Optional job fields `indexed_at` and the amendment pair `visible_at`,
  `delivered_at` measure separate lags in seconds for parsed responses.
  Age uses the newest successful observation. Reachability outages start
  on timeout, unreachable or 5xx and end at the next other response.
  Recovery leaves prior incidents and outage intervals in the batch.
* Denials include HTTP 401 and 403, login pages and access boundaries.
  The denominator includes every attempt on this route. Parse rates use
  HTTP 200 responses per feed. An unavailable percentage stays null.
  Partition reports by scope before using the source and adapter labels.
* The optional top-level `fetch_log` array accepts up to 100,000 short
  synthetic or approved opaque IDs. Only its size survives. Optional job
  `headers` are stripped. Diagnostics retain a count and fixed masks for
  Cookie and Authorization. Stage trace IDs remain correlated. A SHA-256
  bucket selects about 1% for timing details. Failures always keep details.
  Neither sample includes a response body.

## Review operations

The optional `operations` object repeats the same binding. An otherwise
empty jobs array is allowed for an operations-only review. Inspect
`telemetry.fixtures.fixture(n)` for editable examples of the following
inputs. The numbers refer to the synthetic examples.

| Inputs | Measurement |
| --- | --- |
| `baseline_rows` (3) | Flag a listing count at least 50% above or below the positive reference. Failed parses leave the comparison unknown. |
| `activity` (5, 22) | Compare reported notices against the IST weekday count, preferring an exact holiday date. A shortfall is a review signal only. |
| `documents` (9) | Count unique referenced BOQ and other files separately by missing, gated, present, failed and unknown. Unreported files are outside the sample. |
| `route` (19, 20) | A silence strictly over the limit writes to a local test mailbox. Measure from monitoring start or a later successful observation. Only the approved interval from start inclusive to end exclusive suppresses that mailbox. |
| `heartbeat` (21) | A missing or overdue beat raises an incident regardless of task count. |
| `cards`, `eligible_rows` (24, 25) | Supply one state per visible card. Null eligibility means unknown. Zero requires an actual count. |
| `incident` (26) | Escalate urgent unacknowledged cases past the threshold. Sending an alert does not acknowledge it. |

## Reproduce checks

```sh
python3 -B -m unittest discover -s telemetry/tests
./tenderctl telemetry observe-source-run --case C084.03 --out private/volume
./tenderctl telemetry observe-source-run --case all --out private/health-examples
```

Each P084.01 through P084.26 gets one `P084.nn/telemetry-decision.json`.
C084.03 groups P084.03 and P084.04. Later C selectors shift by one.
Each proof checks independent expected facts, a specific defective result
and a second evaluation after JSON serialization. Use
`telemetry.proofs.replay(record["fixture"])` on a saved example. The large
synthetic ID list and dummy header values are regenerated in memory.
