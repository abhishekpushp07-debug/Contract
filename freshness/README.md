# Measure notice and amendment delays offline

`freshness.measure(visibility, stage_timestamps)` measures the time from independent public visibility to product publication. Each amendment alert has separate times for provider acceptance and confirmed delivery. No service is contacted and nothing is sent, collected or published. Check the source, permission, notice identity, observer independence, timing evidence and receipts separately. A matching hash checks consistency only.

## Reproduce the timing calculation

From the repository root with Python 3.11+, prepare a new private directory. This example uses a fictional source and an offline recorder. The 10:00 check found the amendment absent. The 10:15 check found it present. Publication at 10:20 took **5–20 minutes**. The delay is at least five minutes and strictly less than twenty. Email arrived nine minutes after publication and six minutes after acceptance. SMS delivery remains unknown.

```sh
umask 077
mkdir -p private/freshness
python3 -B - <<'PY'
import json
from freshness import measure
from freshness.examples import at, event, intent, log, panel

change = event(42)
worker = log(change, at("10:20"), fetched_at=at("10:16"), indexed_at=at("10:18"))
email = intent(change, at("10:20"), at("10:23"), at("10:29"))
sms = intent(change, at("10:20"), at("10:24"), channel="sms")
request = panel([change], [worker], dispatch=[email, sms])
row = measure(**request)["events"][0]
assert row["visibility_to_publication"] == dict(minimum_seconds=300, maximum_seconds=1200,
                                                maximum_exclusive=True)
assert row["channels"]["email"]["publication_to_delivery_seconds"] == 540
assert row["channels"]["email"]["acceptance_to_delivery_seconds"] == 360
assert row["channels"]["sms"]["delivered_at"] is None
with open("private/freshness/sample.json", "x", encoding="utf-8") as out:
    json.dump(request, out, sort_keys=True)
PY
./tenderctl freshness measure --input private/freshness/sample.json --out private/freshness/result
```

Read `result/freshness-decision.json`. The CLI installs a complete 0600 file without replacing earlier output. Use trusted private POSIX directories on a filesystem with hard links. The input must be a regular UTF-8 JSON file with unique keys and no symbolic links along the path. Both the file and its standard sorted JSON encoding must fit 1 MiB. Use only approved public facts, reviewed citations and short pseudonyms. Keep original evidence and hashes separately under access controls. Omit credentials, addresses, personal information, temporary links and restricted content.

## Prepare the evidence

Use [examples.py](examples.py) for the exact input structure. Identifiers are up to 80 ASCII letters, digits, underscores, dots and hyphens, beginning with a letter or digit. Use timestamps with whole seconds and Z or a numeric offset. The scorer normalizes instants to UTC. The sampling calendar and weekend boundaries use India Standard Time. The [recorder](../dispatch/README.md) and [health histories](../telemetry/README.md) require UTC with Z.

1. Supply a frozen [publisher-day sample](../sampling/README.md) in `visibility.frame` and its `seed`. Use the selected development days only. Identify an independent `reviewer` and give an `as_of` cutoff at or after the end of the window. The checker repeats the draw and enforces the declared tenant, selected days and reviewed buyer lists. Preserve the original independent commitment offline.

   Every public probe, including an unavailable check, must fall on a selected development day for that source. The same check applies to issuer timestamps or dates, refresh observations, source-health attempts and observed or fetched response times, and standalone revision updates. Convert each instant to IST before checking the calendar. An adjacent date may contribute evidence only if independently selected too. A held-out absence cannot bound an otherwise eligible event. Worker traces, processing, indexing, product publication, notification queues and receipts can follow an eligible event across midnight up to the review cutoff.
2. List up to 512 `events`. The identity is source, tender, lot and integer version within this tenant. Use a unique tender identifier across the buyers on one source. Cite the specific revision under `evidence`. Give the exact buyer, IST day, kind (`notice` or `amendment`) and priority (`ordinary` or `critical`). Assign the event to the day first seen independently, falling back to the publisher day and finally the cited register day when observation is missing. The output identifies this basis. Resolve aliases and cross-posts beforehand.
3. For each event provide up to 128 chronological, independently cited `probes`. A successful complete check may establish `absent` or `present`. Use `unavailable` for a failed check. Reserve `transition` for an independently recorded instant of actual public display. A positive poll alone cannot establish that instant. Each event covers one continuously visible episode. Store the optional issuer record under `publisher` with a separate `reference` and either `at` or an IST `date`. A date never supplies a time of day.
4. In `stage_timestamps` repeat the tenant, give a distinct `recorder` and set `visibility_sha256` to `sampling.design.digest(visibility)`. Under `logs`, supply at most one trace per event with matching identity and evidence, a separate trace reference and the available `fetched_at`, `indexed_at` and `published_at` clocks. Publication means display on the product. Supply `worker_offset_seconds` from an external clock check. Zero declares alignment. Nonzero or null withholds worker measurements. This code never synchronizes clocks. Reversed trusted clocks and observations beyond the cutoff fail validation.
5. For receipt measurements provide one `subscriber` alias and up to 128 complete C079 `dispatch` intents, one per source and channel. Only deadline amendments and corrections are supported. The recorder replays each intent, checking the subscriber, key, consent, attempts and receipts. Bind its source, tenant, official host, cutoff and revision to this panel. Include retries in the same job. Report additional attempts separately from logical events. A timeout may later receive a delivery receipt without a known acceptance time. A bounce counts separately. No receipt proves that a person read a message.
6. Optional `health` holds up to 128 C084 job histories, one per source, at the same cutoff. Match the approved route and buyer. Omit headers, operations and bodies. Transport outage overlaps are reported on the corresponding listing or amendment feed through the independent observation and first available worker step. Missing observations use the selected day for context. No history leaves outage evidence unknown. An overlap alone cannot establish a cause. Optional `visibility.refresh` records stated cadence and up to 1,024 consecutive, cited source refresh times per source on selected days. Check for missing ticks independently. A refresh statement offers no assurance about delivery.

## Interpret the report

A last absence and first positive give an open lower and closed upper bound on emergence. Subtract the later observation from publication to find the shortest delay, and the earlier observation to bound the longest. Publication inside the interval gives a conservative minimum of zero. A positive without a prior absence leaves the maximum unknown. Missing positive evidence leaves the whole delay unknown. Issuer-to-display estimates stay separate. The same interval calculation is repeated independently for acceptance and delivery.

Only independently timed transitions with a known endpoint enter exact publication or visibility-to-alert percentiles. Censored and missing events remain counted. The nearest-rank method uses rank `ceil(n × percentile / 100)`. This implementation requires at least 1, 20 and 100 exact observations for P50, P95 and P99 respectively. Descriptive statistics for publication are grouped by source, kind, priority and weekday or weekend. Channel statistics use only the jobs supplied for each channel.

Set `policy.objective_seconds` to the publication target and `policy.allowed_breach_bp` to the allowed share in basis points. Strictly greater exact delays count as breaches. Budget consumption divides the observed breach share by the allowance. A zero allowance or empty denominator leaves that ratio undefined. The report retains missing selected days and excluded sources. The examples contain synthetic observations. Repeated publishers and incomplete or clustered observations preclude a national rate, platform compliance assertion or future guarantee.

```sh
python3 -B -m unittest discover -s freshness/tests
./tenderctl freshness measure --case C095.07 --out private/freshness/pair
./tenderctl freshness measure --case all --out private/freshness/examples
```

C095.07 runs P095.07 and P095.08. Later C selectors shift by one. On each saved example, `freshness.proofs.replay(record["fixture"])` reconstructs the decision. Tests also reverse object keys while preserving the order of arrays and reject each specific erroneous result.
