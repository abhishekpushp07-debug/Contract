# Archived tender details

The [website dialog](../app/records.tsx) and [lot API](../app/api/v1/tenders/%5Bid%5D/route.ts)
use the same [public projection](../lib/notices.ts). Start the local website
using the repository instructions and open these paths.

* `/?tender=bsbccl-nit04-2026&lot=02` opens the museum lot. Its cited
  submission date changed from 10 to 15 June and then to 22 June 2026 at
  15:00 IST. Switching to work 01 retains its original 10 June deadline.
* `/api/v1/tenders/bsbccl-nit04-2026?lot=02` returns that one lot.
  Read `lots[0].changes` for old and new dates with their citations.
  `lots[0].detail` includes the linked files, permalink, deadline status,
  time zone, BOQ gap and route. An unknown lot returns 404. A blank or
  repeated selector returns 400.
* Omit `lot` from the API to obtain the original complete invitation.
  An invitation's `/sources` endpoint retains the archived instructions
  and corrections for all lots when a matching trace exists.

The [issuer trace](../sources/trace.md) identifies Bihar eProc2 on page 2.
The route leads to the [directory](../public/portals.json) entry `state-br`.
It opens a public listing. The BOQ, invitation-specific transaction link
and current bidding status remain unverified. The document links point to
publishers. The website serves no mirrored binaries or combined package.

## Local caller

Use Python 3.11+ from the repository root. The private renderer returns a
structured decision and escaped HTML fragment. It defaults to the 18
historical invitations. Its optional review inputs support additional
evidence that is absent from the website sample.

```sh
umask 077
mkdir -p private/detail-example
python3 -B - <<'PY'
import json
from pathlib import Path
from notices import render_detail

request = dict(canonical_id="bsbccl-nit04-2026", lot="02")
view = render_detail(**request)
work, = view["lots"]
print(work["deadline"], work["missing"], work["bidding_route"])
with Path("private/detail-example/request.json").open("x", encoding="utf-8") as file:
    json.dump(request, file)
PY
./tenderctl notices render-detail --input private/detail-example/request.json \
  --out private/detail-example/result
```

Read `result/notices-decision.json`. Keep private output in a new directory.
The CLI rejects duplicate JSON members, links, nonregular files and inputs
over 1 MiB. It creates the report with mode 0600 and publishes it exclusively.
A concurrent writer cannot replace an existing receipt.

## Supplying another projection

Pass `archive` as a list of up to 64 [catalogue invitations](../data/README.md)
with unique canonical IDs. The selected record uses the [card validator](../cards/model.py),
including the local archive tenant, issuer-specific source key, lot identities,
checked timestamp and continuous correction chain. Omit the lot selector for
one section per package. Supply whole rupee amounts and whole percentages.
A lot's `emdPercent` is displayed as a percentage of tender value. It never
creates a fixed rupee amount or resolves a disagreement. Unknown fields remain
unconfirmed. Use only reviewed public HTTPS citations. Never include private
notes, credentials or expiring links.

For additional checked facts, supply a `review` object containing
`tender_sha256`, computed by `indexing.model.digest(selected_tender)`.
The digest binds the annotated edition. It cannot authenticate a publisher,
a signature, permissions or the truth of an assertion.

* Optional `portal_id`, `published_ist` (local minute), `first_seen` (instant
  with offset), `revision` and `cached_revision` preserve distinct roles.
  The actual selected projection supplies the facts. A stale cache can only
  trigger a warning. A ticket expiry never enters the permalink.
* `predecessor` and `successor` use an independent same-issuer archive
  `id` and a `citation` matching the selected listing. A successor requires
  `retired: true`. Archived links retain the original invitation.
* Under `review.lots`, use the exact lot `id`. Optional `active` describes
  the observed state only. `missing` names cited attachments. Conflicting
  `deposit_sources` preserve each amount with the lot document URL.
  `files_unavailable` requires the listing URL, document URL and checked
  instant for the observation. It applies only to document access.
* Within that lot, each `documents` entry must match a supplied citation
  by `url`. A `restricted` reason suppresses the file link. An explicit
  `version` and `supersedes` chain preserves earlier versions. A
  `locator` uses a label plus physical PDF page or workbook sheet and cell.
  The workbook opens at the publisher with the cell address shown beside
  the link. A `reply` is anchored to the cited minutes.
* A retained PDF uses `body_b64` (up to 8,192 base64 characters),
  `kind` and the SHA-256 of its original bytes. A private download link
  additionally requires an explicit mirrored citation and a matching
  grant for the archive tenant, issuer, source, canonical ID, lot, URL,
  digest and download purpose. These are consistency checks only. The
  caller must separately authenticate the file, rights and any signature.
  No files are fetched. The test bytes are synthetic.

See [the example requests](proofs.py) for exact field names and independent
negative controls. The private Python output does not extend the public
catalogue or expose an upload or mirror endpoint.

## Reproducible checks

```sh
python3 -B -m unittest discover -s notices/tests -v
node --experimental-strip-types --test tests/notices.test.mts
./tenderctl notices render-detail --case C077.07 --out private/detail-pair
./tenderctl notices render-detail --case all --out private/detail-cases
python3 -B tests/browser_notices.py
```

P077.01 through P077.26 each have a separate receipt. C077.07 covers
both a granted original and a source-only BOQ. Reload a saved JSON receipt
and compare `notices.proofs.replay(receipt["fixture"])` with its `decision`.
The optional browser test uses a local production sample, Python Playwright
and Chromium. Set `PORT` and `CHROMIUM_BIN` if needed. It blocks publisher
traffic and uses an intercepted synthetic destination for Android emulation.
The test checks evidence visibility, lot switching, keyboard access, heading
order, file handoff and the corresponding API. It cannot establish live
file availability or behavior on a physical device.
