# Tender records

`sample.json` contains 18 historical public invitations and 23 searchable lots or notice-level entries. Each invitation links to its official source. File links point to the publisher. No issuer binaries are bundled. English and Hindi aliases help search the original lot names. These examples establish neither current availability nor national coverage.

## Reading a record

- `checked` records the historical observation with its offset. Submission times use the issuer’s local clock. A register end date, document sale cutoff or technical opening cannot establish a bid deadline.
- Estimates and earnest money deposits are in rupees. Missing amounts, dates and work locations remain unknown. The Bihar museum extensions apply only to work 02. Withdrawals retain their history and omit the actionable deadline.
- `source` opens the register or issuer publication. `evidence` lists known file links. An empty list means no file was confirmed. The Meghalaya boat disposal entry uses its portal number because its printed reference was unavailable.

## Optional local archive

From the project root, use Python 3.10 or newer with trusted normalized exports. The import reads local JSON only.

```sh
python3 scripts/import_archive.py /path/to/archive
CONTRACT_ARCHIVE=local npm run dev
python3 -B -m unittest discover -s scripts
```

The importer reads available `explorer.json` files under `india_v3`, `field_v4`, `bihar_backfill_v3` and `packs_v3`. It replaces the ignored `data/archive.local.json` after parsing. Keep private data and local-mode builds out of public deployments. The tests use synthetic rows and the public sample.

Curated lot records take priority over matching issuer references. Additional listings use a single notice entry, with categories estimated from the subject. The importer withholds indistinguishable duplicates, standalone amendments, unreferenced rows and records that fail source or privacy checks. It labels documented disposal invitations separately and excludes standalone auction or sale notices with no clear invitation. It does not infer a work location from an issuer’s address or verify the continued availability of files.
