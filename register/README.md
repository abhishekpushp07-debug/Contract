# Read the offline coverage register

Open [Coverage](http://localhost:3000/coverage) to compare publishing channels. Each row describes one publishing source, jurisdiction and issuing office. An office label lets you filter the archive. It does not establish a legal relationship. The sample contains 18 public examples, eight sources and ten buyer labels. Legal authority count and notice recall are unknown.

## Rebuild the public sample

```sh
./tenderctl coverage publish --demo --out private/check
cmp register/data/public.json private/check/public.json
```

The publisher reads two pinned public inputs, `data/sample.json` and `geo/data/directory.json`. It uses the publishing channel’s jurisdiction, which can differ from a worksite. The offline website always imports `register/data/public.json`, even when the discovery index uses a private archive. Rebuilding the public register requires a separate review of IDs, references, office and source labels, exact issuer destinations, scope and input digests in `demo.py`. No command fetches an issuer page, deploys a release, enables polling or grants permission.

**Read the check scope first.** For a `sample` row, the latest successful check concerns an archived example in that row. The absence of a recorded failure says nothing about later availability. On a `listing` row the clock, result, status and retained count apply to the publisher’s whole listing, including offices outside the buyer filter. A historical Dumka check recorded seven invitations. A later HTTP 503 left that inventory unchanged. One example is in this public archive. Its own check date remains on the example. The aggregate does not supply six more public records or a recall denominator.

The JSON endpoint accepts [a state](http://localhost:3000/api/v1/coverage/register?state=Bihar) or [an exact office ID and revision](http://localhost:3000/api/v1/coverage/register?buyer=dumka-education&revision=r1). State names are case-insensitive. Buyer IDs and printed labels match exactly. Selecting a buyer suppresses whole-region summaries. A missing revision returns HTTP 404. The website serves a single pinned edition.

## Review a new website edition

After a separate reviewer has checked the regenerated public projection and its provenance, place the reviewed bytes in `register/data/public.json`. From the repository root, print its candidate digest.

```sh
node --experimental-strip-types --input-type=module -e "import { publicationDigest } from './lib/register-pin.ts'; console.log(publicationDigest())"
```

The digest uses SHA-256 over compact UTF-8 JSON with recursively sorted object keys and unchanged array order. Compare the lowercase hexadecimal value with the reviewer’s calculation. Update `reviewedDigest` in `lib/register-pin.ts` and the matching public data together in the reviewed change. Never update that pin automatically in a build or trust a digest supplied by the publication itself. Run `npm test`, `npm run build` and both local browser checks before release. Keep the previous pin and publication together for rollback.

## Produce a separate offline report

Use this example in a local, private directory. The input is a panel for a reviewed directory, never a source of public labels or destinations.

```sh
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from register.demo import example
directory, panel = example()
Path("private/panel.json").write_text(json.dumps(panel), encoding="utf-8")
PY
./tenderctl coverage publish --input private/panel.json --out private/run
```

Inspect `private/run/public-coverage.json`. Reviewers supply the following observations before a separate publication decision.

- Give the panel a `revision` such as `r2` and an `asOf` timestamp with an explicit zone. The region list selects verified states and union territories in the trusted directory.
- Each dossier binds an approved scope ID to a verification flag, stage, permission, channel roles, attempts and records. Only verified scopes enter the report. Use a candidate for a discovery without a test run. An active source requires a recorded successful check. Index-only permission appears as link-only. These fields describe the input review and cannot authorize a request.
- Give each attempt an `at` timestamp, `success` or `failed` result and optional HTTP status. A successful listing observation can include an aggregate `retainedCount`. Keep invitation IDs and `checked` timestamps separate. Use only the reviewed public record IDs belonging to this office.
- List one claim for each approved dossier ID and role. Repeated sector classifications do not increase counts. `register.engine.reconcile(panel)` compares the exact ID and role pairs and counts missing and excess claims. Either prevents publication.
- Add an `audit` only for independently sampled notices. Supply `from`, `to`, `sampled`, `expires`, distinct `reference` and `observed` invitation ID lists. Optional `files` maps reference IDs to `accessible` or `restricted`. Optional `notice` and `amendment` each carry their own `visible` and `observed` timestamps. See the synthetic example in `fixtures.audit()`.

The matched count is the size of the intersection of the two invitation sets. Recall uses the entire reference set. Restricted files do not enter the accessible denominator. Zero reference invitations or a missing audit leaves recall unmeasured. At the expiry instant the audit becomes stale and keeps its original sample date. The notice sample never measures award recall. An audit gap records the number of unmatched reference invitations without exposing identifiers.

For each region the publisher compares the available, unavailable and unverified channels. A current measured office alongside an unavailable or unaudited office yields mixed status. An archived failure appears in that row’s gaps and cannot establish current regional availability. An empty region means the selected register contains no verified row there. No region status establishes completeness for every local body.

## Access and version history

`register.engine.publish(directory, panel, state=None, buyer=None)` returns a fresh public projection. The directory is a trusted code-side input binding scopes to official links, proof keys and approved record labels. The command reads it only from the pinned public sample. Unknown operator fields and supplied URLs are never copied. Removing the issuer proof removes the link.

Private applications can call `operator_contacts(panel, dossier_id, authorize=check)` with an access decision from their trusted host. The callback must return exactly true for that ID. There is no default access, operator command-line switch or HTTP route. The library does not authenticate people. Keep the original dossiers and all local reports in restricted storage.

After external approval, call `history = register.history.approve(history, directory, panel)` with an empty tuple for the first publication. Archive each returned chain in trusted storage if it must outlive the process. `read(history, as_of=timestamp)` resolves the latest effective edition at that instant. `read(history, revision="r1")` retrieves a specific edition. Immutable publication bytes and linked SHA-256 digests protect against accidental edits and detached predecessors. The in-memory chain provides neither durable storage nor reviewer authentication.

## Replay a captured failure

```sh
./tenderctl coverage publish --refresh private/capture --source dumka \
  --listing https://dumka.nic.in/notice_category/tenders/ --out private/replay
```

Supply local `explorer.json` with a `notices` array and `frozen/http.json` with the captured request array. The approved listing URL is an exact lookup key. The last two listing observations must be a successful HTTP 200 followed by a failure. Invitation records must match the collector, exact listing and earlier response digest. The private `retention.json` contains original invitation IDs and dates before and after the failure. The check deliberately clears records, changes one check date and hides the failure to verify all three faults are detected. Never publish that private file.

For regression checks run `./tenderctl coverage publish --case all`. Each original P010 selector writes a private synthetic evidence file. C010.01 runs P010.01 and P010.02 in order. Cases include synthetic operator contacts and deliberately corrupted results. Only the reviewed demo projection belongs on the website.
