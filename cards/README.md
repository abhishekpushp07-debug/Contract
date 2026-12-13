# Archived tender cards

The [results page](../app/discovery.tsx) uses [React cards](../app/records.tsx)
and the existing searchable public archive. The Python function
`cards.render_card(projection)` prepares an escaped card fragment and a private
JSON report from a checked lot in the same catalogue format. Neither renderer
contacts an issuer. The caller must verify the publisher, transcription,
observation time, document rights and worksite evidence before use.

## Try a reviewed archive entry

From the repository root, use Python 3.11+ on POSIX with local time zone data.
Choose an empty private output directory.

```sh
umask 077
mkdir -p private/card-example
python3 -B - <<'PY'
import json
from pathlib import Path
from cards import render_card

sample = json.loads(Path("data/sample.json").read_bytes())
tender = next(t for t in sample if t["id"] == "bsbccl-nit04-2026")
request = dict(tender=tender, lot="02", filters=dict(state="Bihar", district="Saharsa"))
card = render_card(request)
print(card["lot_label"], card["close"], card["change"], card["source"])
with Path("private/card-example/request.json").open("x", encoding="utf-8") as out:
    json.dump(request, out, ensure_ascii=False)
PY
./tenderctl cards render-card --input private/card-example/request.json \
  --out private/card-example/result
```

Read `result/cards-decision.json`. The `html` field contains escaped text and
links. Keep reports private. They may include filter values and supporting
URLs. The input must contain public, approved material only. Never include
credentials, signed links, internal notes or personal data.

## Supply the evidence

* Pass one [archive tender](../data/README.md) and the exact lot ID. The
  [search reader](../search/snapshot.py) validates the catalogue, scopes the
  source to its buyer and URL under the archive tenant, and checks the chain
  of corrections. The report retains this scope and the input tender digest.
  A cancellation suppresses the deadline on the affected lot. Optional
  `cached_close` compares a prior local timestamp with the projected deadline.
* Keep the original department in `buyer` and any separately supplied office
  in `division`. The lot may specify an integer `emdPercent` of tender value
  when the deposit amount is absent. Python accepts whole rupee amounts and
  whole percentages. Omit unknown estimates or set them to null. Zero is a
  recorded amount. The browser also supports fractional rupees.
* Keep issue day, cited submission start and closing date separate. A day
  has no implied hour. Supply local minutes as YYYY-MM-DDTHH:MM. Set the
  lot's `timeZone` to `IST` only when verified. Otherwise the display says
  issuer local. On the website a matched original submission trace can
  establish IST for the closing time. The original `checked` instant needs
  an explicit offset. Cards translate that instant to Asia/Kolkata and keep
  the exact original value in the time element.
* To assess age, supply `as_of` with an offset and `max_age_minutes`. For a
  later failed listing check add `failed_refresh` with matching `source`,
  `buyer`, `checked` and a later `attempt` no newer than `as_of`. The
  website derives this warning from the pinned public register. A later
  failed attempt cannot replace the earlier successful observation.
  The failure label says “Last known record” unless a verified age limit
  has been exceeded. A check at the threshold remains within the limit.
  On the website the optional reviewed `checkPolicy` carries `buyer`, `source`,
  `checked`, `asOf` and a positive integer `maxAgeMinutes`. Its first three
  fields must match the observation. The public sample has no age limit.
* Give the matched lot's most relevant official citation first in `evidence`.
  Its exact URL is the direct link. A missing file leaves only the issuer
  page. File counts group URLs by document, ignoring page fragments.
  Each citation defaults to `source-only`. A recorded `access` value of
  `mirrored` is descriptive only and requires independent verification.
  No file is served or downloaded. All bundled links are source-only.
* Optional `filters` holds the browser's applied URL fields as strings.
  Pass its snapshot-bound `cursor` separately. They supply return navigation
  only. Filtering and cursor validation run in the website search service.
  A copied lot link uses the immutable tender and lot IDs alone.
* The private CLI accepts one regular UTF-8 JSON file with distinct members
  up to 1 MiB. The bounded reader also limits nesting and catalogue size,
  including at most 64 lots. Use a new destination on each run. Exclusive
  hard links publish completed files with mode 0600.

## Check the website

Start the public sample in production mode using the repository instructions.
Open `/worksites/in-br`, `/worksites/in-br/district/Saharsa` or
`/worksites/in-ka/city/Bengaluru`. The routes use directory state IDs and
evidenced worksite labels. A district alone cannot support a city page.
Empty routes return 404. All public archive pages retain the no-index policy.
Search accepts an exact `city` with its `state`. Detail navigation retains
the current query and page cursor. Reloading that URL restores the selected
page, while returning directly from the dialog retains appended cards.
Saved cursors also depend on the ordered list of saved IDs. Changing that
list restarts the Saved view at page one and keeps the other filters.
A rejected Saved cursor from history or a bookmark is retried once without
the cursor. Filter validation remains in force.

```sh
python3 -B -m unittest discover -s cards/tests -v
node --experimental-strip-types --test tests/cards.test.mts
./tenderctl cards render-card --case C076.07 --out private/card-pair
./tenderctl cards render-card --case all --out private/card-cases
python3 -B tests/browser_cards.py
```

The optional browser script needs Playwright and Chromium. Set `PORT` and
`CHROMIUM_BIN` for the local server and browser. It blocks external requests
and injects a synthetic API response in memory at 320 and 360 CSS pixels.
It checks full accessible names, visible truncation, wrapping, failed
refreshes, unknowns, filters, keyboard order, back navigation, the reviewed
sample and no-script location pages. Set `CAPTURE_DIR` to an existing private
directory for screenshots.

The cold navigation check uses 150 ms latency, 1.6 Mbit/s down and 750 kbit/s
up. It measures elapsed time from navigation request start through the first
card in view, fonts ready and two animation frames. This is a browser
readiness estimate. It includes test overhead and cannot establish production
latency. The measured outcome is reported against a 1,000 ms test budget,
including when the page is faster than the limit. Separate labelled controls
use elapsed times of exactly 1,000 and 1,001 ms to test both outcomes.
The same evaluator accepts the script's `sample` as
optional `measurement` input. The deterministic timing fixture uses synthetic
event offsets. Treat the separate browser run as the actual measurement.

P076.01–26 each have a specific negative control and serialized replay.
C076.07 covers both closing-day precision and source time zone. To verify a
saved receipt, compare `cards.proofs.replay(receipt["fixture"])` to
`receipt["decision"]` after loading the JSON.
