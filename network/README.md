# Review and constrain outbound file requests

The website and queue never start a collector. The operator command exercises a
single source's network rules with local streams. Use Python 3.11 or newer.

## Rehearse a redirect

Save this **synthetic** exchange as `private/trial.json`. The IPs are data for
the in-memory connector. The command never resolves or contacts these hosts.

```json
{
  "policy": {
    "source": "ferry",
    "revision": "r1",
    "agent": "Tender/1 (ops@bids.example)",
    "grants": [
      {"id": "portal", "origin": "https://bids.example", "path": "/public/", "addresses": ["93.184.216.34"]},
      {"id": "files", "origin": "https://cdn.example", "path": "/files/", "addresses": ["2606:2800:220:1:248:1893:25c8:1946"]}
    ]
  },
  "url": "https://bids.example/public/a",
  "dns": {
    "bids.example": ["93.184.216.34"],
    "cdn.example": ["2606:2800:220:1:248:1893:25c8:1946"]
  },
  "steps": [
    {"status": 302, "location": "https://cdn.example/files/a"},
    {"status": 200, "chunks": [{"data": "BOQ", "ms": 50}]}
  ]
}
```

```sh
./tenderctl network decide --input private/trial.json --out private/trial-1
./tenderctl network decide --case C014.24 --out private/pair
./tenderctl network decide --case all
python3 -B -m unittest discover -s network/tests
```

Read `private/trial-1/egress-decision.json` after a zero exit. Use a fresh
directory for each input. Check `complete`, `reason`, `effective_url` and
`wire`. Change the location to `https://unlisted.example/files/a` and repeat
in a second directory. Only the first host should appear in `wire` and
`lookups`. The second host appears in `denied_host` with a policy review reason.

Supply a DNS answer list per host and a step per simulated connection, including
a failed handshake. A missing DNS entry simulates a resolution failure. Steps
support `connect_ms`, `tls_error`, `status` (default 200), `location` and printable
ASCII `chunks` with `data` and optional `ms`. Use `signed: true` on a trial or
redirect step to add a synthetic query marker. Use trial field
`credential_origin` to test a synthetic bearer token. Never supply credentials.
The local simulation tests network constraints independently of source rights.
No simulated result authorizes acquisition.

Original cases write `evidence/network-decide/P014.nn/egress-decision.json`.
C014.24 runs both P014.24 and P014.25. C014.25 runs P014.26. Each case checks
observations, repeats with a fresh script and detects an altered decision or
missing observation. Keep the reports private.

## Collector boundary

The separate asynchronous Python API
`await network.retrieve(url, policy, panel, credential=None)` can open direct
connections. Only invoke it inside an authorized collector with trusted,
current configuration. It returns a private audit and either complete bytes
or `None`. Invalid configuration raises an exception. Do not log caller data,
raw exceptions, headers, body bytes or resolver diagnostics.

* Load a verified policy per source and its own [permission evidence](../rights/README.md).
  Supply `panel` with `snapshots` and `resources`. Match every exact resource URL
  and evaluate `retrieve` at the current UTC second before resolving and again
  before writing. C005 covers static HTTPS only. An HTTP rule or query-bearing
  target can be rehearsed locally but cannot acquire live permission here.
  Schedule and retain files only under separate permissions and rate controls.
* Use unique ASCII identifiers, canonical origins and absolute paths. A trailing
  slash covers that directory. Other paths match exactly. The most specific grant
  wins. No wildcards, ambiguous paths, user information, fragments or nondefault
  ports. The network layer normalizes host case and default ports. After every
  redirect it repeats the checks and refuses HTTPS downgrades and loops.
* List each route's approved public IPs in sorted, unique canonical spelling.
  Every DNS answer must pass both the public-address and pin checks. A direct
  TCP connection uses one numeric peer, verifies the connected address and
  uses the original host for TLS verification and HTTP. Proxy variables have
  no effect. Maintain an independent, default-deny network firewall and a
  trusted resolver outside this library. The client cannot constrain unrelated
  processes. Custom resolvers and connectors are trusted test seams.
* Set a printable identifying agent with a contact email. An optional
  `network.Credential(origin, token)` attaches only to the exact initial HTTPS
  origin. The first change of origin discards it permanently. Entire queries
  are removed from the audit. Keep paths, labels and policy IDs free of secrets.
* The client accepts status 200 with positive Content-Length, identity encoding
  and a complete bounded body. It rejects chunked or compressed transfers and
  ambiguous framing. It follows only 301, 302, 303, 307 and 308. Each hop uses a
  new stream. Errors are terminal for this call. Timeouts cancel waiting, close
  opened streams and discard partial bytes. A system DNS lookup already running
  in an executor may finish in the background without opening a connection.

Set optional integer `policy.limits` fields as needed. All limits are positive
except `redirects`, which can be zero. The total budget includes all hops.

| Field | Default | Maximum |
| --- | ---: | ---: |
| url_bytes | 2048 | 8192 |
| redirects | 3 | 3 |
| connect_ms | 5000 | 30000 |
| read_ms | 5000 | 30000 |
| total_ms | 30000 | 120000 |
| body_bytes | 4194304 | 33554432 |

## Queue and withdraw reviewed file routes

Use `network.DispatchQueue` for queued file transfers. It stages a
[Frontier](../frontier/README.md) job between scheduling and retrieval. Keep
one private SQLite file per source on a trusted local disk. Set `policy.source`
to the job's complete `source_key`. Use the exact public job from the Frontier
receipt and every expected static redirect URL.

```python
from network import DispatchQueue

# Create once. After restart open with DispatchQueue(path).
staging = DispatchQueue(path, initial=policy)
staging.stage(job, redirects=["https://cdn.example/files/a"])
staging.stage(other_job)

# Withdraw the files grant before dispatch.
replacement = dict(policy, revision="r2",
                   grants=[g for g in policy["grants"] if g["id"] != "files"])
change = staging.replace("r1", replacement)
assert job["key"] in change["quarantine"]
assert DispatchQueue(path).snapshot()["jobs"][job["key"]] == "held"
```

The first argument to `replace` must name the current revision. Each new
revision is unique. Replacement stores the reviewed rules and holds pending
or running work that depends on changed or removed grants in one transaction.
An unrelated job keeps its place. A broader grant cannot silently take over
a withdrawn path. Use `network.rules.quarantine` only for a preview. The actual
hold is applied by `replace`.

Under a current Frontier lease, call
`audit, body = await staging.dispatch(job["key"], panel)` with the same
C005 panel described above. The dispatcher refuses held or completed jobs.
Each attempt checks its reservation before resolution, after resolution and
right before writing each HTTP request. A withdrawal cannot retract bytes
already sent. It fences subsequent writes and discards any late result.
Unknown redirect routes stop the attempt. The queue stores static URLs,
bindings and states, never credentials, response bytes or authorization headers.

Treat the staging database as the dispatch authority for these jobs.
A scheduler lease alone grants no outbound access. Use the same staging
database and job key across retries. Calling the separate one-off
`retrieve` function directly bypasses staging. The caller coordinates lease
renewal, result handling and Frontier completion separately. A staging
completion records successful transfer only. Reconcile a worker crash
against the private receipt before scheduling any fresh observation.

Stop affected workers and update external firewall rules when withdrawing a
destination. Restore reviewed routes with a fresh revision if appropriate.
Holds survive restart, rediscovery and restoration. To retry a held job or
recover an interrupted running attempt, verify that the old worker stopped,
recheck all original grants and call `staging.release(key, current_revision)`.
Release requires the same grant identities and never revives completed work.

Run `python3 -B -m unittest network.tests.test_staging -v` for local withdrawal,
restart, release, same-host scope and in-flight reservation checks.
