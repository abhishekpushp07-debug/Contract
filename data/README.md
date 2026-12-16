# Tender records

`sample.json` contains 18 historical public invitations and 23 searchable lots or notice-level entries. Each invitation links to its official source. File links point to the publisher. No issuer binaries are bundled. English and Hindi aliases help search the original lot names. These examples establish neither current availability nor national coverage.

## Reading a record

- `checked` records the historical observation with its offset. Submission times use the issuer’s local clock. A register end date, document sale cutoff or technical opening cannot establish a bid deadline.
- Estimates and earnest money deposits are in rupees. Missing amounts, dates and work locations remain unknown. The Bihar museum extensions apply only to work 02. Withdrawals retain their history and omit the actionable deadline.
- `source` opens the register or issuer publication. `evidence` lists known file links. An empty list means no file was confirmed. The Meghalaya boat disposal entry uses its portal number because its printed reference was unavailable.

## Optional local archive

From the project root, use Python 3.11 or newer with trusted normalized exports. The import reads local JSON only.

```sh
python3 scripts/import_archive.py /path/to/archive
CONTRACT_ARCHIVE=local npm run dev
python3 -B -m unittest discover -s scripts
```

The importer reads available `explorer.json` files under `india_v3`, `field_v4`, `bihar_backfill_v3` and `packs_v3`. It replaces the ignored `data/archive.local.json` after parsing. Keep private data and local-mode builds out of public deployments. The tests use synthetic rows and the public sample.

Curated lot records take priority over matching issuer references. Additional listings use a single notice entry, with categories estimated from the subject. The importer withholds indistinguishable duplicates, standalone amendments, unreferenced rows and records that fail source or privacy checks. It labels documented disposal invitations separately and excludes standalone auction or sale notices with no clear invitation. It does not infer a work location from an issuer’s address or verify the continued availability of files.

## Live editions

`CONTRACT_ARCHIVE=live` lets a running server switch to a new edition without a rebuild. It never fetches tender sources. Set it for both the build and the server.

```sh
CONTRACT_ARCHIVE=live npm run build
CONTRACT_ARCHIVE=live CONTRACT_EDITIONS_DIR=/srv/contract-editions npm start -- -H 127.0.0.1
```

Set `CONTRACT_EDITIONS_DIR` to an absolute path outside the repository, or to the ignored `editions/` folder. Never commit an edition. Each edition file holds records in the same shape as `sample.json`. The manifest `current.json` names the active file:

```json
{"edition": "<SHA-256 of the edition file>", "file": "2026-12-14.json", "generated_at": "2026-12-14T06:00:00Z", "count": 18, "stale_after": "2026-12-14T12:00:00Z"}
```

An edition may be empty (`[]` with count 0). In live mode a lot is served only with a `deadline` such as `2026-12-21T17:30` and `"timeZone": "IST"`, and only until that instant; a tender with no lot left is not served. Search, filters, counts, buyers and tender pages all use this view, and a search cursor from before a lot closed returns HTTP 400. `stale_after` is optional. From that instant on the server serves no live records from the edition, never the sample, and reports `X-Edition-Refresh: stale` until a manifest with a later `stale_after` or a new edition arrives. `python3 -m live.gepnic_export` sets `generated_at` to the newest fetch, the newest `last_seen` in its store (never later than the export time; an empty store gives the export time), and `stale_after` to six hours after that, so neither a stopped exporter nor a stopped fetcher leaves an edition up for longer. A portal whose newest `last_seen` is more than 24 hours before the export (exactly 24 hours is kept) has all its tenders left out as `portal-not-recent`. If `stale_after` has already passed, the export still writes the edition and `current.json` with the old dates, never moved forward, reports status `stale` and exits 0; the site then serves no live records until a fetch advances them. `current.json` is rewritten only when the edition, `generated_at` or `stale_after` changes.

Several sources can feed one served edition. Each source exporter writes into its own folder under the editions directory `E`, and only `python3 -m live.editions` writes `E/current.json`:

```sh
mkdir -p E/gepnic E/bihar    # gepnic_export refuses a missing editions directory
python3 -m live.gepnic_export --state-dir S/gepnic --editions-dir E/gepnic
python3 -m live.eproc2_export --state-dir S/bihar --editions-dir E        # writes E/bihar/
python3 -m live.editions --editions-dir E --sources gepnic bihar
```

The merge reads `E/<source>/current.json`, verifies the file digest, the count and every record, and writes `E/edition-<hash>.json` plus `E/current.json`. It drops a source whose manifest is missing or corrupt, is dated after the merge, claims more than 6 hours, or has less than 45 minutes left before its `stale_after`, and it serves the others. Run it at least every 30 minutes; the remaining 15 minutes cover a late run and the 30 seconds in which the site re-reads the manifest. A duplicate tender id across sources refuses the whole merge. The merged `stale_after` is the earliest of the sources' and `generated_at` is the earliest `generated_at`, so it never overstates freshness.

Write the edition file first, then replace `current.json` with an atomic rename. The server reads the manifest at most every 30 seconds. It accepts only a regular edition file of at most 128 MiB, and checks the digest, the count and every record before it switches. A failed check keeps the last good edition. An edition refused for its content is read again only after `current.json` or the edition file changes. A read or file system error is retried every 30 seconds. Until the first edition passes, the server uses the pinned sample. API responses name the edition in `X-Edition`, its origin in `X-Edition-Source` (`live` or `archive`) and the last refresh in `X-Edition-Refresh` (`ok`, `failed` or `stale`). Search responses carry `"mode": "live"` while a live edition is served and `"mode": "archive"` for the pinned sample, so a live run that has not loaded an edition still says archive. Once the edition is past `stale_after`, the live body is empty and also carries `"stale": true` (the key is absent otherwise), so a client can tell withheld listings from no matches. The Discover banner names the edition's `generated_at` in India time, and says "Live listings unavailable · the last edition has expired" when the edition is stale. A `generated_at` more than five minutes ahead of the server clock, or an impossible date, is shown without a time. Tender detail and coverage responses keep `"mode": "archive"`. A search cursor from an earlier edition returns HTTP 400. The home and worksite pages render on each request. The coverage register still describes the reviewed public sample, and live coverage remains unverified.


## Worksite evidence

For additional listings the importer checks the source, observation, reference and evidence before resolving locations against the [dated directory](../geo/README.md). The register observation uses India time. A district assertion can be more specific than the evidence supports. When the district conflicts with the work description, the importer can preserve the supported state and withhold the district. A partial set of explicit districts can be listed in `workDistricts`. Keep the original wording for audit.

Run `python3 -B scripts/location_review.py` after a local import for a private list of lots without a work state. The ignored report at `evidence/geography-review/review.json` may contain raw titles and references. Treat candidate names as leads for human review. The report never updates the source archive.
