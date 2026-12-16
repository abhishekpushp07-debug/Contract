# contract

A website for discovering Indian public tenders, comparing lots and checking the issuer’s evidence. This edition runs on a **dated archive**. Confirm current deadlines and bidding instructions with the issuing authority.

## Try it locally

Use Node.js 22.18+ and Python 3.11+. The browser application uses Next.js, React and TypeScript. The policy, district parser and importer use the Python standard library.

```sh
npm ci
npm test
npm run build
npm start -- -H 127.0.0.1
```

Open [localhost:3000](http://localhost:3000). Development mode is `npm run dev`. The default catalogue contains 18 archived invitations and 23 lots or notice entries. No credentials or paid services are needed.

1. Search for `NIT-04/2026-27` or `सहरसा संग्रहालय`. Open the authority’s notice, select Saharsa and check the two corrections. Switching to Darbhanga must restore the unchanged date.
2. Search for `38/Civil/D3/2026-27` and inspect the single-job workbook and the detailed estimate in the annex. They concern the same work.
3. Save a tender, reload and open Saved. Saved references stay in browser storage. A saved-list lookup sends their IDs to the same website and uses private, non-cacheable responses. No messages are sent.
4. Filter Bihar by worksite district. The same museum invitation opens on different lots in Saharsa and Darbhanga. You can also try [a direct district link](http://localhost:3000/?district=Saharsa&tender=bsbccl-nit04-2026).
5. In the Department filter, search for `law school`. Both archived university notices share the same department name. Open either notice and use its department link to return to all notices under that name.
6. Open About data to inspect all 28 states and 8 union territories. The breakdown counts known worksites. Unverified live coverage remains visible.

Enter a complete reference such as `NIT-04/2026-27` by itself for an exact lookup. Common NIT, RFP and EOI references with a serial and fiscal year return no results if absent. The lookup accepts different separators, letter case and Devanagari digits while keeping leading zeros. Include the separators between numbers when possible. A compact query like `NIT1720202021` returns no results if the catalogue contains both `NIT-17/2020-2021` and `NIT-1720/2020-21`. Add a subject or place to search by keywords.

## Run one part at a time

| Area | Entry point | Boundary |
| --- | --- | --- |
| [Scope and approval](policy/README.md) | `./tenderctl coverage evaluate --case C001.10` | Paired checks produce separate decisions for P001.10 and P001.11. |
| [Jurisdiction directory](geo/README.md) | `./tenderctl geo resolve --case C002.09` | Check both endpoints of a dated jurisdiction. |
| [Publication channels](sources/graph.md) | `./tenderctl sources discover --case C004.17` | Keep distinct portal tenants on shared infrastructure. |
| [Archive traces](sources/trace.md) | `./tenderctl sources discover --trace` | Check a notice, bidding instructions and amendments. |
| [Buyers and issuing offices](buyers/README.md) | `./tenderctl buyers lookup --case C003.01` | Reconcile an office with its legal buyer by evidenced ID. |
| [Permission decisions](rights/README.md) | `./tenderctl rights evaluate --case C005.19` | Check both time boundaries for an action. |
| [Permission review queue](data/rights-review.md) | `python3 -B scripts/rights_review.py --directory public/portals.json --out private/review-01` | Inventory missing evidence without contacting publishers. |
| [Source identities](sources/onboarding.md) | `./tenderctl sources onboard --case C006.02` | Preserve two independent tenants sharing one homepage. |
| [Listing and document routes](sources/navigation.md) | `./tenderctl sources onboard --case C006.10` | Inspect observed filters, details, amendments, awards, archives and file hosts for one tenant. |
| [Source samples](sources/samples.md) | `./tenderctl sources onboard --case C006.12` | Keep date precision separate from evidence for a time zone. |
| [Import rehearsal](sources/rehearsal.md) | `./tenderctl sources onboard --case P006.26` | Check a notice and its amendment without enabling collection. |
| [Audit samples](audit/README.md) | `./tenderctl audit baseline --case C007.03` | Check a busy week and a confirmed empty month separately. |
| [Source priorities](rollout/README.md) | `./tenderctl rollout rank --case P008.26` | Compare district discoveries with duplicate rows and review earlier priorities after access changes. |
| [Incident triage](ops/README.md) | `./tenderctl ops triage --case P009.09` | Route a document outage to its host owner while listing polls remain healthy. |
| [Coverage register](register/README.md) | `./tenderctl coverage publish --case C010.01` | Check public fields and operator access separately. |
| [Local crawl frontier](frontier/README.md) | `./tenderctl frontier claim --case C011.11` | Race duplicate submissions and check rediscovery independently. The local queue never contacts publishers. |
| [District registers](collector/README.md) | `python3 -B -m collector --help` | Parse captured district HTML offline. Archive navigation is proposed only. |
| [Archive import](data/README.md) | `python3 scripts/import_archive.py /path/to/approved-export` | Validate local extracts and replace an ignored local snapshot. |
| [Website API](public/openapi.yaml) | `GET /api/v1/tenders` | Page through one snapshot. Use returned IDs to inspect lot-level records. |
| Browser checks | `python3 tests/browser_smoke.py` | Run against a local production server. External publisher requests are blocked. |

For the optional browser tests, install Playwright in an isolated Python environment and use its Chromium browser or set `CHROMIUM_BIN` to a local Chromium executable. Use `python3 -B tests/browser_register.py` to check the register on the same server. Both scripts use port 3000 by default. Set `PORT` for another local server. For the policy suite run `./tenderctl coverage evaluate --case all`. Keep the generated evidence private.

### Portal directory and archived instructions

[Browse the portal directory](http://localhost:3000/portals) by jurisdiction, sector or group. Try [Railways](http://localhost:3000/portals?sector=Railways) or [Mining](http://localhost:3000/portals?sector=Mining). The local edition lists 127 routes across India, including all states and union territories. The directory does not measure reachability or tender coverage. A source link can lead to an issuer page or to a supporting government record.

`GET /api/v1/portals?area=India&sector=Railways` uses the directory filters. Only the website's local snapshot is queried. No request to a publisher occurs during a search.

For a tender with `hasSourceTrace`, open **Bidding instructions and corrections**. The website requests `GET /api/v1/tenders/{id}/sources` on demand. The three [archived examples](sources/trace.md) include the Bihar museum and two university projects. The Bihar issuer kept corrections on a separate board. Only lot 02 received the two deadline extensions. Confirm all current deadlines and submission routes on the official publication.

### Reuse from another website

Public reads send `Access-Control-Allow-Origin: *` and expose `ETag`, `X-Edition`, `X-Edition-Source` and `X-Edition-Refresh`, so a page on another site can `fetch` them directly. This covers `200`, `304` and error replies. Queries with `ids` or `q` carry the same CORS headers but stay private (`no-store`), so another site can refresh the tenders it attached with one batch read. No credentials are allowed and no preflight is served. `GET /api/v1/states` lists each state with at least one tender and its count, for example `{"asOf":"2026-12-11","states":[{"state":"Bihar","open":4}]}`, ordered by count and then name. `GET /api/v1/districts?state=Bihar` lists that state's districts the same way. Both counts equal `total` from `GET /api/v1/tenders` with the same `state` and `district`. An unknown state gives an empty list. A missing or repeated `state` is refused.

`GET /api/v1/export?format=csv` (or `format=ndjson`) downloads the open tenders that match the same `state`, `district`, `city`, `category`, `buyer` and other non-personal filters, one row per lot, for spreadsheets and programs. CSV opens in Excel with a byte order mark; a text cell starting with `=`, `+`, `-` or `@` gets a leading apostrophe. NDJSON has one object per line with `null` for absent values. `q`, `ids` and paging are refused (400), as is more than 50,000 rows (413). Rows carry GeoNames-derived district notes (CC BY 4.0), repeated in `X-Attribution`.

```
curl -OJ 'https://example.org/api/v1/export?format=csv&state=Bihar&district=Patna'
```

`GET /api/v1/feed?format=atom` is an Atom 1.0 feed of the 50 newest tenders (one entry per tender, newest `issued` first) for the same filters as the export, for example `?format=atom&state=Bihar`. Same refusals as the export (`q`, `ids`, paging, unknown or repeated parameters; 400). Entry ids are `urn:contract:tender:{id}`; the feed id carries no host. ETag and 304 apply; the GeoNames credit is in `<rights>` and `X-Attribution`.

`GET /api/v1/tenders/{id}/card` is a ready card for one tender: `?lot=` picks a lot (default the first), `?format=json` (default) gives the plain fields (a `null` means not published) and `?format=html` a self-contained, escaped `<article>` with inline styles only, no script and no external resource. One `format` at most; unknown tender or lot: 404. ETag and 304 apply; HTML carries a restrictive `Content-Security-Policy`.

`GET /api/v1/completeness` counts open lots by state, and for central buyers, that carry a district, estimate, EMD and published documents (no parameters; ETag and 304 apply). The live `/coverage` page shows the same numbers as percentages.

Stable ids, attach-by-reference, refresh and the tender JSON Schema (`/schema/tender-v1.json`, `GET /api/v1/manifest`) are written up in [docs/REUSE.md](docs/REUSE.md).

### Collection and reuse

Every endpoint in this edition requires a terms review. The [offline permissions module](rights/README.md) evaluates one action at a time against dated rules for the owner, origin, path and document class. A link grant cannot authorize retrieval, retention or local delivery. A missing grant leaves the action blocked. The website continues to use archived records. Neither this check nor a directory entry activates a collector.

### Check a source before collection

Run `./tenderctl sources onboard --case all` to replay the 26 synthetic checks. The two checks in C006.12 prevent an assumed time or zone from changing a contractor’s deadline. Other checks keep an unavailable earnest money deposit separate from zero, distinguish an empty page from a failed request, and identify a missing bill of quantities by notice, lot and source path.

The last case includes a separate rehearsal on a shared homepage. Inspect `phase_check` for the outcome with a complete sample, a missing attachment and a missing amendment. The second tenant has no review and remains disabled. A clean rehearsal makes the sample ready for further review. No decision starts a collector or authorizes publication.

### Count invitations in an independent audit

An invitation with three lots contributes one opportunity to its source and period. Retain the lot IDs so a later check can trace a missing file to the right lot. Compare a separately transcribed register with the collector’s results for the same period. A confirmed empty register counts as zero. Missing evidence leaves the count unknown.

For a weekend or month-end sample, supply publication timestamps with explicit offsets. The audit groups each register and collector record by its date in India and retains the original timestamp. Use a lifecycle sample to compare open invitations, cancellations, BOQ revisions and awards.

A collector can capture an invitation and miss a linked annexure. Use a [document sample](audit/README.md#compare-linked-documents) to check each reference against the same invitation and lot. The audit records bidder-only status without retrieving files or granting access.

A [reference snapshot](audit/README.md#record-a-reference-snapshot) keeps the issuer’s active notice total, observation time and bulletin page alongside the IDs each side recorded.

When [two transcribers read the same row](audit/README.md#double-enter-invitation-ids), a final-digit discrepancy requires independent review. Keep both readings and the adjudicator’s decision. Confirmed invitations can still reveal omissions while the sample total remains unknown.

Use [diagnostics](audit/README.md#diagnose-missing-invitations-and-unavailable-files) to distinguish a failed ID parse from a discovery miss and keep public files that returned HTTP 404 separate from missing attachments. [Measure sample recall](audit/README.md#measure-recall-and-attachment-completeness) for notices, amendments and confirmed accessible files. Export matched and missing IDs, retain gaps and [read earlier reviewed revisions](audit/README.md#read-a-reviewed-baseline-revision). Run `./tenderctl audit baseline --case all` for 26 synthetic checks. National coverage remains unknown.

### Department and issuing authority

`GET /api/v1/buyers?q=law` lists matching buyer names and archive-wide counts. Add `&state=Bihar` to list only buyers with a tender in that worksite state, with counts within it. Use each returned `name` without changing its spelling in the `buyer` filter on `GET /api/v1/tenders`. The selector works in Discover and Saved. Different offices can share a label. An archive filter is a way to find records, and legal relationships require separate evidence.

[National](http://localhost:3000/?scope=national) limits results to selected Union departments, institutions and public enterprises. It uses [reviewed exact labels](lib/national.ts) independently of worksite location. The sample has four IIT Kanpur invitations. The Meghalaya Central Road Branch and National Law School do not qualify. `GET /api/v1/buyers?scope=national` includes zero-count choices such as CPWD and Indian Railways. Selecting one shows a link from the [portal directory](public/portals.json). Zero refers only to the archive. Portal availability and nationwide coverage remain unknown.

[Prepare a buyer review](data/buyer-review.md) to make unlinked notices visible to analysts. The [offline register](buyers/README.md) keeps cited offices separate from legal buyers and checks authority relationships independently of the web selector.

### Value, dates and evidence

Open **Value, dates & more** in Discover or Saved. Use the arrow keys, Home or End to move between tabs. Apply filters updates the URL. Reset more filters clears the draft for all three tabs. The main Reset keeps your search words. A tender can include several lots. All lot-level conditions apply to the same matched lot, while details still show the other lots for comparison.

Try [the museum lot](http://localhost:3000/?estimateMin=100000000&emdMin=2000000&closingFrom=2026-06-22&closingTo=2026-06-22). Its final deadline was 22 June 2026. The 10 June deadline on lot 01 cannot satisfy this query. The [API](public/openapi.yaml) accepts the same criteria at `GET /api/v1/tenders`. Change any filter and start again without the old cursor.

| Criteria | Parameters and meaning |
| --- | --- |
| Estimated value and EMD | `estimateMin`, `estimateMax`, `emdMin`, `emdMax` are inclusive INR limits. The form accepts ₹1,25,000. Use 125000 in the URL. |
| Missing amounts | `estimateUnknown` and `emdUnknown` accept `include`, `exclude` or `only`. By default a range excludes unknown amounts. Use `only` without bounds. Zero is a known amount. |
| Notice publication | `issuedFrom` and `issuedTo` use the notice issue day or a matched source trace. The sample has three documented issue days. |
| Bid submission start | `startFrom` and `startTo` require a lot’s explicit `submissionStart` and `submissionStartEvidence` citation. The sample has none. Its controls are disabled and a start range returns no hits. Publication, bid opening and source checks cannot supply this date. |
| Closing date | `closingFrom` and `closingTo` use the effective lot deadline after corrections. All date ranges include both issuer-local days, use YYYY-MM-DD and skip unknown dates. |
| Missing dates | `publication` and `deadline` accept `known` or `unknown`. Clear the corresponding range before choosing unknown. |
| Lots and status | `lots` accepts `single` or `multiple`. `lotStatus` accepts `withdrawn`, `cancelled` or `unmarked`. Unmarked means no withdrawal or cancellation was recorded. Always check current terms. |
| Evidence | `documents` accepts `linked` or `missing` for the lot. `trace` accepts `available` or `missing` for archived instructions. `amended=1` requires a recorded change to the lot deadline. |

To check the local production sample with Python Playwright, run `python3 tests/browser_discovery.py`, `python3 tests/browser_smoke.py` and `python3 tests/browser_register.py`. Set `PORT` and `CHROMIUM_BIN` if needed. These checks block publisher requests.

### District search

`GET /api/v1/tenders?state=Bihar&district=Saharsa` selects tenders with a matching worksite. Each result points to its matching lot. Hindi spellings and listed alternate names resolve to the same district. Preserve the state when querying a shared district name. Use the returned `districts` to build a selector. A missing district means that no worksite evidence has been indexed there in this archive.

Live GePNIC lots take their state, when the portal names none, and their district from the PIN code of the tender's work item. The PIN table `live/pin_areas.py` is generated by `scripts/pin_areas.py` from [GeoNames](https://www.geonames.org/) postal codes for India, licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): PIN areas © GeoNames, with GeoNames' state and district names mapped to this site's labels. Each such state or district carries a note that names its basis.

`GET /api/v1/coverage` separates directory coverage from tender counts. The first edition includes India, 28 states, 8 union territories and 54 districts, including all 38 in Bihar. Earlier boundary and name changes require dated records from earlier editions. Coverage and alias tests include synthetic cases.

### Compare publishing sources

Open [Coverage](http://localhost:3000/coverage) for the last recorded attempt, last successful check and known gaps by source and issuing office. The sample contains 18 archived invitations across eight sources. Recall remains unmeasured. A Dumka listing refresh returned HTTP 503 after an earlier check recorded seven invitations across offices. One example is public. Its check date remains unchanged.

[Download the register](http://localhost:3000/api/v1/coverage/register) or query `GET /api/v1/coverage/register?state=Bihar&revision=r1`. Use the optional `buyer` parameter for an exact office ID or printed label. Listing-wide observations still describe the full listing under an office filter. The [offline publisher](register/README.md) uses the same reviewed public sample even in private archive mode.

### Private archive mode

After an approved import, use `CONTRACT_ARCHIVE=local npm run build` and `CONTRACT_ARCHIVE=local npm start -- -H 127.0.0.1` in a separate checkout. The build pins a digest of the selected archive. Rebuild on a new snapshot and restart with the matching data. The local server has no user authentication. Keep the local build on loopback and out of any public hosting pipeline.

To replay a labelled set of known searches with expected official file URLs, run `CONTRACT_ARCHIVE=local node --experimental-strip-types scripts/check-search.mjs /path/to/references.json`. An expected parent and its linked files must occur within the first five results. The checker does not fetch issuer documents.

## Running on another address

The same code and data run under another name or address. Three settings, read on the live server for every request (a sample or local build reads them at build):

| Setting | Default | Meaning |
| --- | --- | --- |
| `CONTRACT_SITE_NAME` | `contract` | Name in the page title, 1 to 40 characters, no control characters. An invalid value falls back to the default. |
| `CONTRACT_SITE_URL` | unset | Canonical origin, `https://host[:port]` (`http://` only for localhost or another loopback host), with no path, query, fragment or credentials. When set, it is the base for permalinks, `metadataBase`, the sitemap and the manifest. An invalid value is treated as unset. |
| `CONTRACT_INDEXABLE` | off | Exactly `1` lets search engines index the site. |

By default the site is noindex: pages say `noindex`, `/robots.txt` disallows everything and `/sitemap.xml` is empty. With `CONTRACT_INDEXABLE=1`, `/robots.txt` allows `/` and disallows `/api/`, and names the sitemap when `CONTRACT_SITE_URL` is set. The sitemap lists the home page, state pages and district pages, not individual tenders. Every response also carries `X-Robots-Tag: noindex, nofollow` unless `CONTRACT_INDEXABLE=1`; response headers are fixed when the site is built, so set it for the build as well as for the server (the deploy job builds with the server's settings).

## Replay reviewed examples

With Node 24 and Python 3.11 or later, run the following commands in a clean checkout. Neither command needs a package install or a private archive.

```sh
npm test
python3 -B scripts/check_replays.py
```

The replay command checks original case numbers, paired pockets, negative controls, input integrity and the exact output digest for each reviewed group. A changed output requires investigation. Update the affected count and digest only after the independent comparison below and an approved review. A matching baseline cannot approve new behavior.

## Compare independent runs

The builder and reviewer each run `./tenderctl geo resolve --case all --out PATH` in their own checkout. Supply different private output directories. Once both are available, check case IDs, their pocket mapping, input digests, negative controls and replay results.

```sh
python3 -B scripts/compare_runs.py C002 --paired 9 --builder PATH_A --reviewer PATH_B
```

C002.09 contains two original cases. Agreement alone cannot approve a release. Independently check the original expected behavior, the phase exit and the application on both the public sample and any authorized private archive.

For a smaller change, select work pocket numbers. A paired pocket includes both original checks automatically. The resulting manifest is explicitly partial. Omitting `--pockets` still requires all 26 decisions.

```sh
python3 -B scripts/compare_runs.py C003 --paired 21 --pockets 1 2 --builder PATH_A --reviewer PATH_B
```

## Release boundaries

Phase C001 covers public notice scope, lots, authority relationships, sampled recall and release approval. C002 covers dated geography, worksite resolution and district filtering. C003 covers legal buyers, offices, historical names and buyer searches. C004 adds offline source discovery, the portal directory and three archived publication traces. C005 adds offline permission decisions and a review queue. C006 checks source identities, routes, samples and import discrepancies. C007 compares independent samples with local collector snapshots and retains reviewed corrections. Operators must verify the provenance of the samples and the identity of each reviewer. Each phase uses controlled acceptance examples. The remaining modules are an early integrated preview. National collection across Union, state, UT and local bodies, including defence, railways, infrastructure and mining, remains a coverage target. Every source needs independent permission, revision and completeness checks.

The current read model is an in-memory snapshot for evaluation. The production design separates collection, durable observations, file access and search publication. The million-session target requires an isolated load test, a cost ceiling and a recovery rehearsal. No production capacity is claimed.

To roll back, redeploy the prior application revision with its matching immutable snapshot and scope rules. Recompute derived counts and replay the affected cases. Retain the failed edition and its evidence for review.
