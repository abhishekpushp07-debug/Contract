# Review archived buyer labels

Run offline from the project root. Python 3.11 or later is sufficient. The default input is the public sample. Use a new directory for each run. Keep editions, queues and lookup results in ignored `evidence/` or `private/` directories, or outside the checkout in private storage.

```sh
python3 -B scripts/buyer_review.py --out evidence/buyer-review
./tenderctl buyers lookup --input evidence/buyer-review/panel.json --out evidence/buyer-review
```

For an [approved local archive](README.md), add `--archive data/archive.local.json` to the first command and choose a separate output directory for both commands. The review script never writes to either input or changes the website.

## Inspect the queue

- `queue.json` groups the exact archived `buyer` string and source hostname. Each entry keeps the notice ID, full source URL, reference, issue date when available, capture timestamp, lot IDs and their evidence lists. The queue records SHA-256 digests of the input files. Its group count measures review work. Several distinct issuers can share a group.
- `panel.json` contains one observation per notice in archive order. The registry field `printed_name` preserves the archived label, including whitespace. Some labels come from import rules or curated descriptions. Check the issuer document for the actual wording before relying on a label. Only `issued` supplies `notice_date`. A capture timestamp cannot establish an issue date.
- The second command produces `buyer-hierarchy.json` with [lookup results](../buyers/README.md) and reasons for unresolved notices. The `coverage` section lists each resolved buyer and office ID once. With no edition, all observations stay unresolved.

## Supply reviewed links

Create `private/edition.json` only after independently verifying the notices, issuing offices and legal registrations. This synthetic example shows the shape. Use IDs and exact assertions from your own queue.

```json
{
  "legal_buyers": [
    {"id": "B1", "name": "Example Board", "evidence": "register/section/12"}
  ],
  "offices": [
    {"id": "O1", "buyer_id": "B1", "name": "Works Division", "evidence": "order/44"}
  ],
  "links": {
    "example-notice-1": {
      "source": "https://portal.invalid/register",
      "printed_name": "Works Division",
      "reference": "ABC-1",
      "issued": "2025-03-04",
      "office_id": "O1",
      "buyer_id": "B1",
      "evidence": "issuer/notice/ABC-1/page/2"
    }
  }
}
```

Key each link by a single archive notice ID. Copy the group’s exact `printed_name` and the entry’s `source`, `reference` and `issued`. For a missing issue date, omit `issued` or use JSON `null`. Cite the office assignment in `evidence`. The optional `buyer_id` cross-checks the office’s legal parent. The edition can also include the registry’s `official_names` and `successors` tables.

```sh
python3 -B scripts/buyer_review.py --archive data/archive.local.json --edition private/edition.json --out evidence/buyer-reviewed
./tenderctl buyers lookup --input evidence/buyer-reviewed/panel.json --out evidence/buyer-reviewed
```

Leave unverified notices out of `links`. They stay in both files. A conflicting parent or an unknown office also stays unresolved. Duplicate keys, unknown notice IDs and changed source, label, reference or issue date reject the run before output. Retain the queue beside its panel to preserve each submitted link and citation. The lookup checks consistency offline. The reviewer must authenticate citations.
