# Rehearse recovery after failed requests

This offline simulator evaluates a chronological list of proposed starts and
observed outcomes for **one host**. It makes no requests, changes no queues and
grants no permissions. Use Python 3.11 or newer and an owner-controlled directory
outside the website. Use synthetic bodies and opaque IDs. Never supply credentials
or signed URLs.

## Try a throttled notice

Save this example in `private/trial.json` and run the command from the repository root.

```json
{
  "host": "port.example",
  "seed": "run-2",
  "policy": {"minimum_seconds": 30, "jitter_seconds": 0},
  "jobs": {
    "J": {
      "source": {"buyer": "port", "source_id": "press", "tenant": "east"},
      "file": "notice-12", "mime": "text/plain", "last_good": "revision-1"
    }
  },
  "steps": [
    {"op":"start", "at":"2026-06-01T10:00:00Z", "job":"J"},
    {"op":"finish", "at":"2026-06-01T10:00:01Z", "job":"J", "attempt":1,
     "reply":{"status":429, "retry_after":"120"}},
    {"op":"restart", "at":"2026-06-01T10:01:00Z"},
    {"op":"start", "at":"2026-06-01T10:02:00Z", "job":"J"},
    {"op":"start", "at":"2026-06-01T10:02:01Z", "job":"J"},
    {"op":"finish", "at":"2026-06-01T10:02:02Z", "job":"J", "attempt":2,
     "reply":{"status":200, "size":6, "body":"Notice"}}
  ]
}
```

```sh
./tenderctl retry simulate --input private/trial.json --out private/recovery
```

Inspect `recovery-schedule.jsonl` and the matching `retry-decision.json`. At
10:02:00 the scheduler blocks a start one second before the wait expires.
The restart preserves the pause. Only the valid finish replaces
`revision-1` with the SHA-256 of the new body. Two admitted starts for one
job give an amplification of 2.0. A pending start, denied start or approval
adds no request.

Pass the same dictionary to `retry.simulate(panel)` in Python. For example,
`retry.history(result["jobs"]["J"])` checks predecessor links and returns
the ordered attempts. The simulator retains references to prior records.
Keep approved bytes in the [validator store](../validators/README.md) and
read them there. A retained reference during a failure carries no new
freshness or visibility evidence.

## Describe the scenario

Use UTC seconds ending in `Z`. Equal clocks execute in list order. IDs accept
1–128 ASCII letters, digits, underscores, periods and hyphens, starting with a
letter or digit. Use a lowercase host and a seed ID. Choose distinct seeds across
independent simulations to vary jitter. The input file must be a regular UTF-8
JSON file up to 8 MiB.

Supply all competing jobs in `jobs` under distinct IDs, with the exact approved
[onboarding identity](../sources/onboarding.md), an opaque file reference,
and the expected MIME type. Optional `last_good` identifies a usable record.
The optional retry `owner` defaults to `scheduler`. An expired signed locator
can lead to manual inspection of a trusted `stable_entry` only with explicit
`entry_permitted: true`. Supply those two fields together. Use a static HTTPS
entry on this host, without query, fragment or credentials.

Each step requires `op` and `at`. All except restart also need a job ID.

| Operation | Meaning |
| --- | --- |
| `start` | Propose one request. Only `admitted: true` creates an attempt. Check the reason on a refusal. |
| `finish` | Supply the active `attempt` number and a `reply`. Optional later `processed_at` never sets the delay. Optional reporting worker IDs in `handlers` must include the retry owner for scheduled follow-ups. |
| `restart` | Write the model state to a temporary file and reload it, including pending work, reservations for probes and charged starts. Replay the full input to reproduce a run after exit. |
| `resubmit` | Request one manual attempt after a count or elapsed limit. Supply `previous` equal to the latest exhausted attempt number, `author` and a fresh `approval` ID. The next admitted start links all three. The caller authenticates approvals. Existing pauses, circuits and rate limits still apply. |

A reply carries either a transport `error` (`connect_timeout`, `read_timeout`
or `interrupted`) or a numeric HTTP `status`. Supply any simulated `body` as
UTF-8 text. For status 200, also supply the declared byte `size`. A mismatch
withholds the transfer. Complete responses must match the expected
[content class](../validators/README.md) before they can close a circuit or
change a current reference. These checks recognize the supported file types.
They cannot verify the identity or terms of a tender.

* 429, 500, 502, 503 and 504 can retry. Use `retry_after` with decimal seconds
  as a string or a canonical GMT HTTP date. Invalid values reject the scenario.
  Supply a trusted diagnosis in `scope` when only one tenant is affected. Use
  `tenant` for that onboarding identity. The default is `host`.
* For 404, set `removed` to true only after confirmation. A confirmed removal
  or 410 retains an unavailable state. An independently verified expired
  locator takes `expired: true` on 401, 403, 404 or 410. Access denials prevent
  automatic retry. Unexpected statuses and malformed content require review.
* Error samples retain only a byte count, a session-field flag and a
  redaction marker. Private outputs omit the input and all body text.
  The receipt binds the canonical input and exact trace bytes by SHA-256.
  Protect the original input separately. A repeat checks both output files
  byte for byte. Choose a fresh directory for a different scenario.

## Limits and circuit behavior

The optional `policy` object takes positive whole numbers. Only jitter may
also be zero.

| Field | Default | Effect |
| --- | ---: | --- |
| `attempts` | 3 | Maximum automatic starts per job including the first |
| `elapsed_seconds` | 3600 | Exclusive deadline from first admission |
| `minimum_seconds` | 30 | Minimum wait after failure |
| `base_seconds` | 5 | Initial backoff, doubled at each failure |
| `jitter_seconds` | 15 | Maximum additional whole seconds derived from seed, job and attempt |
| `threshold` | 3 | Transient failures in a scope before opening its circuit |
| `open_seconds` | 60 | Minimum open period before allowing one probe |
| `per_minute` | 30 | Shared starts allowed in any rolling 60 seconds |

The job's `due` time is the latest of the backoff, local minimum, server
deadline and observed maintenance end, plus jitter. Dispatch can still be
held by a shared pause. A 429, 503 or Retry-After pauses the diagnosed scope.
An open circuit admits a single probe after cooling. A failed probe opens it
again. A valid probe closes only its recovered scopes. A newer failure takes
precedence over a late success. Waiting jobs require another explicit start.

Optional `previous_starts` lists earlier charged host starts in order.
A start exactly 60 seconds old frees its slot. Optional `maintenance` lists
windows with inclusive `start`, exclusive `end` and an `evidence` ID. A 503
during an in-flight transfer links all active windows. Include all competing
traffic in one scenario. Separate runs share no state. Keep enforcing
[leases](../frontier/README.md), [live budget checks](../budget/README.md),
rights, network and retention rules independently.

## Replay controlled checks

```sh
./tenderctl retry simulate --case C016.05 --out private/pair
./tenderctl retry simulate --case P016.24 --out private/outage
./tenderctl retry simulate --case all --out private/all
python3 -B -m unittest discover -s retry/tests
```

Selectors cover P016.01–26 and C016.01–25. C016.05 runs P016.05 and
P016.06 separately. Each original case writes one pair of files under its
own ID, by default inside `evidence/retry-simulate`. The synthetic receipts
carry a compact [sample recipe](fixtures.py), independent expectations by
field path, a fresh replay and a targeted fault check. P016.24 exercises
a 600-second throttle, a 120-second service outage and recovery under a
two-start rolling limit. Its admitted starts give the full list of requests
through both pauses and the backlog. These checks confer no release approval.
