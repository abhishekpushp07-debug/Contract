# Public tender watches

## In Discover and Saved

Open **Watches** beside the results count. Choose **Current search** in Discover or a listed tender in either view. A search preserves every applied search term, location, department, amount, unknown-value choice, date, evidence filter and sort order. Reopen it from its title. A tender watch follows that exact archive ID across all lots. Saved bookmarks remain separate.

**Check archive** reruns the search against the site's archive. Search watches follow the displayed matching lot for each tender. The first check establishes a baseline. **Archive history** shows existing corrections and recorded withdrawals or cancellations. A subsequent check can add local alerts for a cited sequence of closing changes connecting the last and current deadlines, an explicit withdrawal or cancellation on a previously matched lot, or a new match issued after the previous archive day. Undated records, older additions and disappearing matches cannot establish those events. Deadline history must be in issuer order. After a reversal, the same movement counts again only with a higher issuer order number or a later full issue date. Recognized labels include “Amendment 3”, “Order No. 4”, “C5”, “26 May 2026 corrigendum” and “Issuer order dated 2026-05-27”. Unsupported or mixed references cannot establish a new occurrence. The panel flags unresolved repeats, including different documents with identical generic captions. It retains the last date supported by the correction history if the reported deadline disagrees. A mirror link alone cannot establish a fresh change. Earlier stored watches treat each saved movement as its first occurrence. A changed lot that falls outside the filters can go unseen. Check the issuer before acting.

The browser stores up to 12 watches under `contract.watches.v1`. Each check accepts at most 100 tenders, 250 tracked lots, 250 changes and 2 MiB of JSON across all result pages. Stored watches are limited to one million UTF-16 code units in total. A failed or incomplete check leaves the previous state intact. Pause suspends checks. Resume records a new baseline. Delete removes that search and its local history. Clearing browser data removes both watches and bookmarks.

Only an explicit check, creation or resume submits the relevant search or tender ID to this site's read-only archive API for the watch. Opening a saved result uses the usual site navigation. The panel never stores contact routes, requests notification permission, polls or sends messages. Search terms can be visible to anyone using the same browser. Use public terms only. This sample archive does not update in the background.

## Offline matcher

Use Python 3.11+ on POSIX. The independent library accepts public, pre-reviewed lot transitions and a pseudonymous subscriber. It checks evidence consistency. The caller verifies publisher authority, source access, lot identity, material changes, channel permission and timestamps. Supply no credentials, addresses, personal records or contact details. Keep reports private.

`evaluate(rule, public_event)` returns one event-time decision. `replay(panel)` selects the applicable dated revision of each watch, combines mirrors and matching rules, then checks current route and pause state again. Neither API sends, schedules a real job, nor modifies a database. Ready and pending describe local alert intents only. The browser uses the existing full catalogue search. The Python matcher supports the smaller event schema below.

From the repository root, use a fresh private directory.

```sh
umask 077
mkdir -p private/watch-example
python3 -B - <<'PY'
import json
from pathlib import Path
from watches import evaluate, replay

rule = dict(tenant="works", sources=["board", "index"], subscriber="R8",
            watch="W1", label="Village drainage", revision=1,
            since="2026-02-01T00:00:00Z", version=1, paused=False,
            filters=dict(keyword="drain", category="civil works", sites=["V4"], min_lakh=10),
            kinds=["submission"],
            route=dict(channel="local", consent_at="2026-02-01T00:00:00Z", offset=330))
lot = dict(title="Repair village drain", categories=["civil works"], sites=["V4"],
           estimate=1200000, submission="2026-05-03T09:30:00Z")
events = []
for number, (day, closing) in enumerate([("04-01", "05-10"), ("04-06", "05-13")], 1):
    revised = dict(lot, submission=f"2026-{closing}T09:30:00Z")
    for source in rule["sources"]:
        events.append(dict(tenant="works", source=source, evidence=f"{source}-C{number}",
                           tender="D44", lot="A", access="public", origin="publication",
                           at=f"2026-{day}T10:00:00Z", before=lot, after=revised))
    lot = revised

assert evaluate(rule, events[0])["matched"]
panel = dict(rules=[rule], events=events, as_of="2026-04-07T10:00:00Z")
report = replay(panel)
assert len(report["alerts"]) == 2 and report["outgoing"] == 0
for alert in report["alerts"]:
    print(alert["changes"], alert["matches"])
with Path("private/watch-example/input.json").open("x", encoding="utf-8") as out:
    json.dump(panel, out)
PY
./tenderctl watches evaluate --input private/watch-example/input.json \
  --out private/watch-example/decision
```

Read `decision/watches-decision.json`. Reports are installed atomically with mode 0600 and never replace earlier results. Unknown fields, ambiguous histories and unapproved scopes fail closed. JSON is limited to 1 MiB including the normalized representation. Each panel supports at most 64 rule revisions, 1,024 observations and 4,096 watch comparisons. All timestamps use UTC seconds ending in Z.

### Rule and event fields

* Use stable identifiers of up to 128 ASCII letters, digits, dots, underscores or hyphens, starting with a letter or digit. A panel has one tenant, subscriber, list of allowed sources and shared route policy. Keep separate policies in separate panels. Revisions of a watch increase with their `since` times. Use a new dated revision to pause, resume or adjust filters. Supply the latest route evidence at each check.
* The nonempty filter combines all supplied constraints. Choose exact `tender`, optional `lot` with its tender, `sites` matching any performance site, exact `category`, and/or `keyword` requiring all case-folded title words. Use integer `min_lakh` or `min_rupees` with optional `unknown` set to `include` or `exclude`. Version 1 excludes unknown estimates under a bound. Version 2 defaults to including them. The saved version stays attached to each rule and the report makes the choice explicit.
* Each event supplies a canonical effective instant `at`, one reviewed `source` and a local citation ID in `evidence`. Use the same tender, lot, effective instant and facts across mirrors. Different observation times do not change the effective instant. Only one transition per lot and instant is supported. Transitions form a continuous history within a panel. Conflicting observations or gaps require review. A null `before` means a verified first notice. Mark historical repairs with `origin="repair"` to suppress them.
* Each non-null snapshot requires `title`, `sites`, `categories` and `estimate` in whole rupees or null. Optional fields are `issuer_site`, `submission`, `opening`, and Boolean `boq` and `cancelled`. An issuer address never substitutes for a worksite. Choose any of `notice`, `revision`, `submission`, `opening`, `boq_available`, `cancelled` or `category`. A deadline change requires both instants. Document availability and cancellation require an explicit false-to-true transition. A revision can qualify for several kinds and still produce one alert.
* The route records `local`, `email` or `sms` as a label, an explicit consent timestamp and a fixed UTC offset in minutes. Optional `digest` is a local HH:MM and `quiet` is a pair of local HH:MM values with an exclusive end. Fixed offsets cannot model daylight saving. Use `revoked_at` or `invalid_at` to suppress an earlier match before release. The matcher never retries or contacts a provider.
* Set `preview=true` to count unique eligible matches without creating alerts. Set `delete` to a stable watch ID in a normal panel to remove only that watch from the returned state. Optional `metrics` takes `start`, `end`, a list of pseudonymous recipient IDs in the cohort and `opt_outs` entries with `recipient` and `at`. Unique opt-outs in the half-open period use that cohort as denominator. Retain rule histories and deduplicate stable alert IDs across separate calls in the caller.

Run `python3 -B -m unittest discover -s watches/tests`, `node --experimental-strip-types --test tests/watches.test.mts`, or `./tenderctl watches evaluate --case all --out private/watch-check` in a fresh directory. The case selector also accepts P078.01 through P078.26 or C078.01 through C078.25. C078.06 covers both normalization and query versions. With the local production sample running and Python Playwright available, run `PORT=3000 CHROMIUM_BIN=/usr/bin/chromium python3 -B tests/browser_watches.py`. The browser checks reconstruct an earlier baseline for the museum lot and read both recorded corrections through the local archive API.
