# Offline administrative access and privacy

`authorize(actor, action, target)` checks one assignment against a trusted
snapshot. `replay(panel)` makes ordered, independent checks. Use the WSGI
adapter to test the HTML and JSON routes locally. No listener, credential,
real subscriber, storage mutation or external call is needed.

## Try an assigned source operator

Run from the repository root on Python 3.11+ and POSIX in a new private
directory. This example checks a proposed change to a collection interval.
Its second request simulates calling the export endpoint directly.

```sh
umask 077
mkdir -p private/access
python3 -B - <<'PY'
from access import authorize, replay
from pathlib import Path
import json

scope = dict(tenant="Gulf", source="Canal")
operator = dict(scope, id="Tech", role="source-maintainer", active=True,
                start="2026-04-01T00:00:00Z", end="2026-05-01T00:00:00Z")
at = "2026-04-12T11:00:00Z"
target = dict(scope, id="Feed", kind="source", at=at, details=dict(before=30, after=60))
decision = authorize(operator, "source.schedule", target)
assert decision["allowed"] and decision["audit"]["before"] == 30
panel = dict(requests=[
    dict(actor=operator, action="source.schedule", target=target),
    dict(actor=operator, action="contact.export", preview=True,
         target=dict(scope, id="CSV", kind="contacts", at=at),
         route=dict(method="GET", path="/api/Gulf/Canal/contacts/CSV/contact.export"))])
blocked = replay(panel)["decisions"][1]
assert blocked["route"]["status"] == 403 and not blocked["controls"] and not blocked["reads"]
with Path("private/access/panel.json").open("x") as output:
    json.dump(panel, output)
PY
./tenderctl access authorize --input private/access/panel.json --out private/access/run
```

Inspect `private/access/run/access-decision.json`. The CLI creates a closed
0600 file with a no-replace hard link. Use trusted directories and a fresh
destination. Duplicate JSON keys, oversized inputs, non-regular inputs and
symlink paths fail. The command's success means the report was written.
An individual check requires `allowed: true`. For a route, also require
status 200. For deletion verification, also require `effect.propagated`.
A malformed panel raises an error. Discard failures and stale reports.

## Trust boundaries and input

* Never bind a request body or URL directly to the identity or policy.
  A trusted host supplies fresh assignments, source metadata, complete
  permissions, inventory, approved evidence and UTC time on each request.
  The module checks consistency. It cannot authenticate an issuer, a role,
  consent, a deletion order, custody or the clock. The host owns session
  security, CSRF checks, durable auditing, safe storage and atomic changes.
* Use synthetic opaque references only. Exclude names, real addresses,
  keys, private bytes and signed URLs. IDs are case-sensitive ASCII letters,
  digits, hyphens or underscores, start with a letter, contain at most 48
  characters and exclude runs of seven digits. Timestamps use UTC seconds
  ending in Z. Start is inclusive. Expiry and revocation are exclusive.
* Each assignment has the fields above. A null end denotes a standing
  role. A target carries an exact tenant, source, object ID, kind, time and
  optional action-specific `details`. See the [complete role map](policy.py)
  and [example panels](fixtures.py). No role can read a credential, retrieve
  another subscriber's preferences or export a contact list. Parser and
  schedule changes are separate from emergency pauses, extraction review,
  reset and billing. Unknown operations and wrong scopes fail closed.
* Both UTF-8 input and sorted serialization fit in 1 MiB. Use at most 64
  requests, 16 synthetic copies, 20 levels of nesting, 128 keys per object,
  1,024 elements per array and 262,144 characters per string. Supply only
  JSON with signed 63-bit magnitude integers and no floats. Never trust
  client assertions of a successful decision.
* Optional `route` runs the handler. Optional `preview: true` checks which
  controls the page could show. Server permission is evaluated again
  regardless of visibility. `copies` contains synthetic rows with tenant,
  source, kind, id, copy and UTF-8 body. File content stays out of the
  decision trace. Case receipts include their original synthetic inputs.
  Keep every report private, including pseudonymous inventory references.

## Website and API

Use `/website/{tenant}/{source}/{kind}/{id}/{action}` for HTML and
`/api/{tenant}/{source}/{kind}/{id}/{action}` for JSON. Use GET for reads,
exports and action inventory. Use POST for other checks. Unknown paths,
queries and method mismatches fail. A permitted attachment uses binary
content, a forced download, a byte cap of 256 KiB and a SHA-256 check.
Every response disables caching and type sniffing.

The following local request uses fictional rights and a time-limited
review assignment. No network or web framework is involved.

```python
from access import application
from access.fixtures import BODY, document

request = document()
book, lookups = [], []
def resolve(environ):
    return request["actor"], request["target"]

def read(key, limit):
    lookups.append(key)
    return BODY.encode()[:limit]

app = application(resolve, read, book.append)
env = dict(PATH_INFO=request["route"]["path"], REQUEST_METHOD="GET")
def status(line, headers):
    print(line)

assert b"".join(app(env, status)) == BODY.encode()
request["actor"]["grant"]["revoked_at"] = request["target"]["at"]
assert BODY.encode() not in b"".join(app(env, status))
assert len(lookups) == 1 and book[-1]["reason"] == "revoked"
```

Resolve a fresh identity and a metadata-only target from a trusted catalog
for every request. The reader receives the exact tuple
`(tenant, source, kind, id, copy)` and a limit including one overflow byte.
Supply a local bounded reader. Use a separate private recorder for the
trace. Raise an error on failed recording. Never expose the trace, raw
exceptions or data stores to clients. `handle` provides the underlying
request function for direct use.

A visible notice ID requires explicit public metadata permission.
A document requires a distinct reviewer, an approver, an exact copy
and digest, a purpose and a current grant lasting at most a day.
`override.issue` checks those assignment facts separately. Every read
rechecks current retention and mirror permissions through the
[rights evaluator](../rights/README.md), including copy history.
Supply `details.terms` with tenant, source, origin, one resource and up to
16 snapshots of 64 rules each. The resource class equals the target kind.
For a document also supply `details.sha256` and the capture receipt.
Check the original acquisition and any other required permissions
separately. An internal grant cannot create publisher rights.

## Privacy and review

* Connector config accepts vault slot and version references only.
  Rotation records a bounded cutover window and the previous version's
  retirement. The caller performs any actual key-manager work. Diagnostic
  contact fields are fully masked.
* Deletion and expiry use a verified subject, an opaque email reference
  and a scoped inventory of primary, queue, history, digest, preferences,
  evidence and digest email index memberships. Use
  `dispatch_stores(intent, tenant=..., source=..., at=...)` for the first
  four from an [offline dispatch cohort](../dispatch/README.md). Check
  every channel and supplement the other stores before claiming coverage.
  `effect.after` is replacement membership for the named stores. Apply
  changes externally and check an independently observed inventory with
  `deletion.verify`. Include orphan lookups with a null subscriber.
  A current approved hold exempts only that subject's evidence until
  review or expiry. Resolve stale orders before retrying.
* Aggregate exports count distinct members per supplied calendar month
  and suppress groups below the configured threshold of 2–1,024. Limit
  samples and groups to 256. This check cannot prevent inference across
  overlapping queries or validate completeness.
* Account and monthly role reviews require an explicit `expires` field.
  Use null for standing assignments or a UTC timestamp for a dated role.
  A monthly review counts standing and active roles in the sample and
  records each expired assignment against the supplied owner, including
  roles that expire at the review instant. The audit actor identifies who
  ran the review. Malformed dates fail the review. A dormant account can
  still be recommended for suspension with a standing role. An authorized
  person must decide how to act on these findings.
* These handlers exercise an offline boundary. They do not establish
  protection of a deployed application, modify an assignment, pause a
  real feed, send mail, delete production data or certify legal compliance.

## Verify

```sh
python3 -B -m unittest discover -s access/tests -v
./tenderctl access authorize --case all --out private/access/examples
```

P087.01–26 each write one `access-decision.json` under the case ID.
C087.01–25 select topics. C087.16 runs P087.16 and P087.17 together.
Each proof checks expected facts, a targeted defective result and replay
from sorted JSON with both original and reversed object key order.
