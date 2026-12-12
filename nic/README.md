# Inspect saved NIC tender listings

Use Python 3.11+ to read approved static HTML offline. Each tenant gets a
separate report of the active listing, highlights, archive, corrigenda and
search samples supplied by the caller. A highlights panel alone cannot
establish the active set. No action in this package contacts a publisher,
authorizes a fetch, publishes a listing or infers a withdrawal.

## Try a saved listing

From the repository root, make a synthetic snapshot on a reserved domain.
Five highlights appear out of order. The active listing contains twelve
distinct IDs. Each route has a dated citation in the same format as
[source onboarding](../sources/onboarding.md).

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
from sources.onboarding import evaluate

scope = dict(buyer="rivers", source_id="nic", tenant="delta", selector="delta-public")
routes = {}
for name in ("home", "latest", "active", "search"):
    citation = dict(kind="official", source=f"Delta directory, {name} entry",
                    observed_at="2026-08-01T10:00:00Z")
    routes[name] = dict(url="https://delta.example/public/" + name, evidence=citation)
home = routes["home"]
identity = dict(candidates=[dict(scope, url=home["url"], display_name="Delta works")],
                links=[dict(scope, **home)])
key = evaluate(identity)["profiles"][0]["source_key"]

def saved(route, indices):
    headings = "<tr><th>Title</th><th>Tender ID</th><th>Reference</th></tr>"
    rows = "".join(f"<tr><td>Dock {i}</td><td>D/{i:03}-b</td><td>26/27/{i}</td></tr>"
                   for i in indices)
    body = ("<table>" + headings + rows + "</table>").encode()
    capture = dict(source_key=key, url=routes[route]["url"], mime="text/html",
                   body_b64=b64encode(body).decode(), sha256=sha256(body).hexdigest(),
                   observed_at="2026-08-02T11:00:00Z", fetched_at="2026-08-02T11:00:01Z",
                   processed_at="2026-08-02T11:01:00Z")
    return dict(route=route, capture=capture, http_status=200)

pages = [saved("latest", [9, 1, 6, 4, 11]), saved("active", range(1, 13))]
panel = dict(tenants=[dict(scope, routes=routes, pages=pages)])
with Path("private/nic.json").open("x", encoding="utf-8") as output:
    json.dump(panel, output)
PY
./tenderctl nic inspect --input private/nic.json --out private/nic-results
python3 -B - <<'PY'
import json
from pathlib import Path
report = json.loads(Path("private/nic-results/nic-tenant-observation.json").read_text())
profile = report["profiles"][0]
latest, active = profile["pages"]
assert profile["selected_route"] == "active" and profile["ticker_truncated"] is True
assert len(latest["observations"]) == 5
expected = [(f"D/{i:03}-b", "delta") for i in range(1, 13)]
assert [(r["raw_id"], r["tenant"]) for r in active["observations"]] == expected
print(profile["tenant"], profile["active_ids"])
PY
```

The Python entry point is `from nic import inspect` followed by
`report = inspect(panel)`. For your own saved pages, replace the example
material with reviewed inputs, including original bytes and accurate clocks.
Keep captures, reports and source text private. Omit credentials, personal
data, restricted material and sensitive links. The reader cannot authenticate
a citation or tell whether a saved body really belonged to the declared route.

## Supply a snapshot

* Use one to eight tenants. Give each a buyer, source ID, tenant and selector.
  The `home` citation and a citation for each supplied route must match the
  tenant exactly. Use distinct canonical HTTPS paths on the homepage origin.
  Each route and selector pair must be unique. Reviews of shared portals
  must establish the selector separately.
* Include one saved sample per inspected route. Supported names are `active`,
  `latest`, `archive`, `corrigendum` and `search`. Supply at least one. A search
  entry may be cited for navigation even when no search page is supplied.
  The only listing selected for active discovery is a parsed or explicitly
  empty active page.
* Use the actual `http_status` and [adapter capture fields](../adapter/README.md).
  A caller may pin the digest using `capture.sha256`. Include the original
  observed, fetched and processed UTC clocks. The URL and source key must
  match the exact cited route.
* Record any closing filter on the sample as `closing_filter` and a reviewed
  default window on `routes.active.default_window`. These are caller annotations.
  The reader never computes the meaning of “Today” using a processing clock.
  Optional positive integer `page` and `page_cap` describe the inspected page
  and the last permitted page. Page one is the default. At the cap, the
  partition is marked capped and no continuation is returned. A navigation
  hint on another page never implies permission.
* The CLI accepts a UTF-8 JSON regular file up to 2 MiB without duplicate
  keys. Each HTML page is limited to 512 KiB. Top-level `max_bytes` can lower
  that ceiling. Top-level `budget_ms` sets a cooperative parsing deadline per
  page, from 1 to 5000 ms with a default of 1000. Use process isolation if
  hard execution limits are needed. Use a fresh private destination on a
  local filesystem supporting hard links. Existing reports cannot be replaced.

## Interpret the results

Check the individual page statuses even after a successful command.
`support` records each route's inspection outcome. An uncaptured route and the
unsupported award capability remain `unverified`. `active_ids` preserves the
order and multiplicity of displayed IDs. `ticker_truncated` is true only for
a strict subset of active IDs at the same observation time with matching
window and filter. Otherwise it remains null. Coverage describes only the
supplied sample.

| Status | Meaning |
| --- | --- |
| `parsed` | Observations passed source and table checks. |
| `empty` | A visible “No results” or “No tenders found” paragraph with no conflicting table or continuation. Applies only to that query. |
| `parser_review` | Missing required headings, conflicting aliases, ambiguous structure or unreadable HTML. Rows are withheld. |
| `access_limited`, `stale_session` | The saved response reported an access challenge or expired session. No retry or alternative access is attempted. |
| `http_error`, `unexpected_content`, `missing_provenance`, `input_limit`, `timeout` | The sample could not establish a listing. Consult warnings and source evidence. |

The [shared adapter](../adapter/README.md) binds each capture to the official
route, parses one UTF-8 table with a header of `th` cells and complete `td`
rows, and supplies digest, coordinates and observation references. Use
separate columns for tender ID, title, reference, organisation chain,
opening and closing dates. See [the heading vocabulary](reader.py) for exact
aliases. Whitespace and case are folded only when matching headings.
The decoded labels, values and cell locations remain in `fields`. Unfamiliar
supplementary columns keep a null name and an `unknown_column` warning at
each original coordinate. Repeated unfamiliar labels retain separate cells.
The `Tender Details` heading can supply the detail anchor independently of
the title and identifier columns.

Each row needs a title and either a displayed tender ID or a reference.
A reference can anchor an adapter observation. Only an explicit tender ID
can populate NIC `raw_id` and the stable `[source_key, raw_id]` identity.
A blank or placeholder ID stays pending with null identity. The adapter's
`reference` identifies one observed row. `tender_reference` holds the literal
issuer reference. Date strings retain their displayed form. A dedicated
corrigendum requires a populated amendment column. Only recognized extension
wording is flagged. No closing date is rewritten.

A unique static detail link must stay under the tenant homepage directory.
The [network URL parser](../network/policy.py) checks each route and each
candidate link offline. Dot segments and repeated slashes are rejected before
joining relative paths. This syntactic check never grants network access.
Overlapping tenant directories suppress ambiguous links. Query-bearing or
unsupported destinations yield a digest and warning. A cited search URL
remains available independently. Never trust or automatically follow links.
Composite headings, multiple tables, line breaks within cells, spanned cells,
HTML base overrides and dynamic layouts require review. The reader recognizes
common English boundary notices, hidden markup and access controls. A prompt
inside a layout table can establish an expired session or an access challenge.
Text inside a valid listing row is treated as listing data. The reader cannot
interpret arbitrary styling, scripts or every language.

## Repeat the checks

```sh
python3 -B -m unittest discover -s nic/tests
./tenderctl nic inspect --case P022.24 --out private/nic-sample
./tenderctl nic inspect --case C022.09 --out private/nic-identifiers
./tenderctl nic inspect --case all --out private/nic-replay
```

Each P022.01 through P022.26 produces one `nic-tenant-observation.json` in
its original case directory under the output root, defaulting to
`evidence/nic-inspect`. C022.09 runs P022.09 and P022.10. Later C selectors
advance by one. Each case checks independent facts, replays a fresh input
and verifies that the targeted change fails the corresponding assertion.
