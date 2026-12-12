# Review portal permissions offline

From the project root, use Python 3.11+ and a fresh private folder for each edition.

```sh
python3 -B scripts/rights_review.py --directory public/portals.json --out private/rights-review-01
```

The command prints counts and writes one `queue.json`. Keep it in ignored `private/` or `evidence/` storage, or outside the checkout. A repeated output path fails. Replaying the same input in a new folder produces identical bytes. Check `directory_sha256` against the original file. The `as_of` date describes the directory. Terms need their own observation time.

The 2026-12-12 [directory](../public/portals.json) has **127 endpoints on 125 hosts**. All 127 need review. The queue records zero grants, schedules or mirrors. No publisher is contacted. These counts measure gaps in the supplied evidence. Actual permissions remain unknown.

## Inspect each endpoint

- Each group retains distinct portal IDs, exact URLs, origins and directory references. A reference supports discovery only. For example, the two applications on eprocure.gov.in require separate checks, as do Darbhanga’s current notices and archive.
- For `scope: path`, the path preserves case, trailing slash and even an empty string for a bare origin. Never copy a directory path into a rule without evidence. A rule ending in a slash covers a subtree.
- Ludhiana’s `/Home/Tenders?lng=en&mcid=1010` has `scope: unsupported_query` and a null path. Keep the entire URL for manual review. Removing parameters could change which listing opens. Other unsupported paths also retain the original URL with a null path.

## Before evaluating a use

The `missing_evidence` checklist applies to every entry. Record dated terms and prior versions for the origin. Verify who controls each specific notice or attachment and identify its content class. Check robots restrictions separately for automated actions. Document the exact activity, applicable paths, dates, limits and withdrawals for each grant or prohibition. Permission to list notices cannot establish permission to copy a file.

Prepare a separate [rights panel](../rights/README.md) from independently verified evidence. The queue supplies no decisions to the evaluator. Keep unresolved URLs pending, including query routes the evaluator cannot represent.
