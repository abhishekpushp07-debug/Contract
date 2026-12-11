# District register replay

This private preview covers parts of C026 and C028. It reads local captures, extracts listing appearances and ranks links declared by the publisher. It makes no network requests, opens no attachments and writes no application data. Use a separate trusted process to establish the publisher, access rights and observation time. A successful replay provides no evidence of current availability, field recovery, coverage or permission to redistribute.

## Run from the repository root

Python 3.11 or later is sufficient. The tests generate their own examples. No captured pages ship with this module.

```sh
python3 -B -m unittest discover -s collector/tests -v
python3 -B -m collector --help
```

With a privately held capture, supply its actual publisher URL and local file. The following example uses a reserved domain. Keep the full JSON private because it can contain publisher text and document pointers.

```sh
python3 -B -m collector --capture private/register.html \
  --url https://district.example/notice_category/tenders/ --summary
python3 -B -m collector --manifest private/batch/manifest.json --summary
```

Omit `--summary` to include pages, row coordinates, flags and suggested navigation in the JSON on stdout. A single capture may include `--sha256` for verification and `--observed-at` for an offset-aware ISO timestamp. The timestamp defaults to null. Each file must be regular and no larger than 4 MiB after decompression. HTML must be UTF-8.

The CLI returns 0 for a completed parse, 1 for a layout or structural warning or no supported manifest entries, and 2 for invalid input or failed integrity checks. Inspect row flags even on success. Malformed row shapes generate a warning and are skipped. An explicit no-notices message and an unrecognized layout have distinct statuses.

## Replay manifest

Supply a JSON array of records with the corresponding files beside the manifest. All digests use lowercase hexadecimal SHA-256 of uncompressed bytes. The manifest itself requires separate authentication.

| Record | Required fields | File |
| --- | --- | --- |
| Projected table | `url`, `observed_at`, `projected_sha256`, `raw_sha256`, `view` | `view` must equal the projected digest followed by `.html` |
| Raw listing | `listing` object with `url`, `at`, `sha256`, `bytes` and HTTP `status` 200 | Listing digest followed by `.html.gz` |

Projected tables can omit navigation or descriptions. Only the projected bytes can be verified there. The original digest is reported separately. A raw record may carry a sibling `later_attempt` with the same `url`, a subsequent `at` and HTTP `status`. The original capture and its timestamp survive a later failure. Unsupported raw routes are counted and skipped. Use the single-file mode to examine navigation on a homepage.

## Interpretation

- Each appearance is located by the page URL, observation time, page digest and one-based table and row numbers, including the header. Identical titles, repeated dates and multiple file anchors remain separate. No procurement identity, bid status or cancellation is inferred.
- The parser recognizes flat English headers for title, file and start/end dates. A General Projects table can use a single Date column. Notices under Announcements or General Projects need a procurement-related word in the title. This heuristic can miss relevant items and admit unrelated ones. Review those channels separately.
- Printed day/month/year values remain visible alongside their ISO interpretation. Malformed values and reversed ranges are flagged. Every bid deadline remains null pending independent evidence.
- Only HTTPS file pointers on the supplied publisher host or `cdn.s3waas.gov.in` survive as URLs. Other declarations keep their label, status and a digest of the decoded href. Files, roles and reuse rights remain unverified.
- The candidate queue accepts exact-host HTTPS links for supported categories, archive and page paths, plus declared English head alternates. The tender archive precedes optional pagination. No links are synthesized. Following candidates, checking robots and backoff, detecting pagination exhaustion and publishing records are outside this module.
