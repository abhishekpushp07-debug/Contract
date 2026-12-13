# Dated source coverage

Use `registry.publish_scope(version)` for one tenant and one completed review window. The result is a private JSON statement for website or API review. Show its edition, effective date, observation window, event dates, exclusions, definitions and caveats alongside any figures. Keep synthetic outputs out of public reports. The function never grants access or publication, enables collection, authenticates an issuer or asserts live coverage.

## Try the two inputs

From the repository root, use Python 3.11+ with a new private directory.

```sh
umask 077
mkdir -p private/coverage
python3 -B - <<'PY'
import json
from pathlib import Path
from registry import publish_scope
from registry.inventory import repository_version
from registry.examples import panel, source

# Reconcile the approved archive and the separate directory review.
inventory = publish_scope(repository_version())
print(inventory["directory_review"], inventory["monitored_routes"])

# Generate an illustrative caller input using reserved hosts.
portal = source("Portal", buyers=["WRD", "Roads"])
town = source("Town", channel="candidate", level="municipal", buyers=["Town Council"])
edition = panel(portal, town)
result = publish_scope(edition)
assert result["direct_routes"] == ["Portal"]
assert result["population"]["municipal_rate"] is None
with Path("private/coverage/panel.json").open("x", encoding="utf-8") as f:
    json.dump(edition, f, indent=2)
PY
./tenderctl registry publish-scope --input private/coverage/panel.json --out private/coverage/result
```

Read `result/registry-decision.json`. Retain the input in restricted storage for replay. File input is UTF-8 JSON up to 1 MiB. The sorted JSON encoding must also fit 1 MiB. Unknown fields, duplicate JSON keys, unsafe URLs, links in file paths and existing report names fail closed. Use a local filesystem with hard links. The CLI installs a complete file with mode 0600.

The [earlier register](../register/README.md) is the website's archived sample. The inventory mode rebuilds that pinned projection and checks it against the reviewed publication. It retains each office's original check scope, archive dates, failures and measured status. It separately runs [permission review](../data/rights-review.md) on the pinned portal directory. Use the endpoint ID and URL digest to look up the exact directory entry. The archive and directory have different populations. Their counts cannot be added. There is no measured window for inventory. A retained listing count cannot supply a reference denominator.

## Prepare a review

The helpers in [examples.py](examples.py) show the complete input shape. For supplied evidence use `kind="supplied"`, a stable `tenant` and a new `edition`. Use plain non-sensitive labels and opaque review references. Keep originals, verification decisions, owners and complete editions separately under access control. No network or credentials are needed.

- Give `window.start` and `window.end` as inclusive UTC days in YYYY-MM-DD, at most 366 days. Supply a later `effective_on`. The sampling `frame` needs a prior `selected_on` and review `reference`. Verify preselection independently. Store previous `definitions` in date order with unique IDs. Each has `since` and a `unit` of `tender` or `package`. Use separate windows across definition changes. The latest supplied version applies throughout the window. The library has no persistent history and cannot detect missing earlier releases.
- List up to 512 named instances in `sources`. Preserve each family and exact static HTTPS route, buyer list, publisher state, level, district when applicable, proposal date, source reference and owner alias. Use one route per edition for a tenant. Translate a shared route into one reviewed buyer list. A different publisher, remit, permission or selection needs its own review. A publisher jurisdiction makes no claim about worksites.
- Use channel `candidate`, `excluded` or `offline` for an unverified discovery, out-of-scope site or physical board. These have no audit, selected days, event classes, file roles or effective range. Only offline boards omit the URL. A state entry never enrolls a municipality. A district caveat names local exclusions. Unknown rural, municipal and national populations and rates stay null.
- A `direct` source needs an `official` review. A `licensed` source needs a `licence` review. Each audit needs a `reference` and `reviewed_on` day no later than the source's inclusive `since`. Use `until` for an inclusive end or null for no declared end. Only sorted, preselected days inside both the window and that range can be checked. A new reviewed addition without a check remains unmeasured. Monthly review separates proposals, effective inclusions and first checks in the window. A missing owner withholds monitoring.
- Enter one successful `audit.checks` row per checked day with a citation ID in `reference` and the event classes actually checked for the named buyers. A partial buyer check needs a narrower source scope. Omitted selected days remain missed. Record sorted, disjoint `downtime` intervals with UTC start and exclusive end to the second and a reference. Outages stay in the denominator. A successful check cannot fall on a full-day outage.
- For each completed audit set `source["audit"]["scope_sha256"] = evidence_key(version, source)` using `from registry import evidence_key`. This binds the complete row to its scope and review panel. Recompute only after reviewing changes. Anyone who controls the inputs can compute a digest. Keep the approved value independently.

## Reconstruct the sample and licensed identities

Schema 2 retains every selected day under each row's `measurement.source_days`. Count a source and UTC day once. The `source_day_totals` partition the selection into accepted checks, missed days with no supplied check, and uncertain checks that lack an accountable owner. A source can have both missed and uncertain days. Its downtime remains visible. Only accepted checks can support monitoring. No recall or population rate follows from this partition.

The `buyers` list identifies labels on one route. When an independent review establishes a buyer identity, add a binding to the source's `authorities` array before sealing its audit. For example, a row with `"buyers": ["Town Council"]` can include this member.

```json
{
  "authorities": [
    {"id": "BR-TC-15", "buyer": "Town Council", "state": "Bihar", "district": "Patna", "reference": "office-review-15"}
  ]
}
```

Use a stable ID across feeds within the tenant and a reviewed location for that authority. Use null for an unknown district. A publisher can have a different location. A conflicting label or location for the same ID fails the edition. Each label on an individual route must be distinct. If one feed uses identical labels for multiple offices, resolve and qualify them before supplying that feed.

The `licensed_authorities` entries identify every contributing publisher and its jurisdiction. Only the same reviewed ID can group entries across routes. A missing authority binding leaves the ID and authority location null and preserves that label under its own route. `licensed_authority_count` is null when any identity is unresolved or no licensed route was monitored. These fields concern only the checked sample.

## Read the counts

A checked event class means a documented check on its listed days. It need not yield records. The optional claims list tests a specified source ID, channel, buyer, event and geographic scope. Only an exact `route` claim can be supported and only for the returned dates. Wider claims always fail. No record count here estimates recall.

Supply distinct record IDs within each route. A public, approved `works` record counts as an eligible notice. A memo never counts. A public, approved `corrigendum` needs a deadline, value or scope change. Footer and layout changes are excluded. Awards and cancellations each require their own checked event. Eligible records and distinct notice units are separate counts. A unit uses buyer and tender, plus package under that definition. Optional `match` is a previously reviewed crosswalk ID for one unit across routes of the same buyer. With no authority IDs on either route, an explicit notice crosswalk requires the same buyer label and publisher jurisdiction. It cannot establish the legal authority. Conflicting ID bindings fail the crosswalk. Matching titles, templates and local references alone create no overlap. Overlaps are disclosed separately. No combined opportunity total is inferred.

Each attachment sample needs a unique file ID, buyer, role, access and boolean capture result. Its access must agree with the declared role. Supply separate editions when role capabilities change. Only `open` files can count as captured. The denominator per role is the number of distinct open files supplied for the checked notice days. A role with zero open samples has a null capture rate. Gated, restricted and unknown files have separate counts. No blended document rate or download permission is produced.

## Replay checks

```sh
python3 -B -m unittest discover -s registry/tests
./tenderctl registry publish-scope --case C091.09 --out private/coverage/pair
./tenderctl registry publish-scope --case all --out private/coverage/all
```

C091.09 runs P091.09 and P091.10 in order. Each later C selector shifts by one. Every P folder contains one decision, its synthetic input, expected facts and the rejected change. To replay a saved receipt use `registry.proofs.replay(receipt["fixture"])`. It calls the same function as caller mode. Results are deterministic and no earlier report is replaced.
