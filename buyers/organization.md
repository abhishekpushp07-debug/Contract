# Organization paths and roles

The [lookup](README.md) accepts these optional fields in one trusted registry edition. Cite the record that supports each classification, identifier and relationship in the row's `evidence`. IDs and classifications are nonempty trimmed strings. Keep registration numbers as strings so that leading zeros survive. Omit unknown fields.

| Row | Field | Meaning |
| --- | --- | --- |
| Legal buyer | `parent_id` | Controlling legal buyer, such as the parent of an incorporated subsidiary. |
| Legal buyer | `category`, `subtype`, `registration_id` | Cited classification, narrower type and registration number. The registry supplies these values. Display labels have no effect on them. |
| Office | `parent_id`, `category` | Supervising office and office type. Every office in this chain needs its own `buyer_id` for the same legal buyer. |
| Observation | `raw_unit`, `page` | Original nonblank unit text with spacing intact and a positive integer page number in the cited `source`. |
| Observation | `agent_id`, `beneficiary_id`, `owner_id`, `executor_id` | Legal buyers acting as purchasing agent, beneficiary, project owner or executing agency. Supply each role supported by the notice. |

## Read a result

Save this synthetic edition as `sample.json` and run `./tenderctl buyers lookup --input sample.json --out evidence/sample`.

```json
{
  "legal_buyers": [
    {"id":"board","name":"Example Water Board","evidence":"act/4"},
    {"id":"city","name":"Example Town","category":"local_body","subtype":"municipality","evidence":"act/5"}
  ],
  "offices": [
    {"id":"dept","name":"Engineering","buyer_id":"board","evidence":"order/7"},
    {"id":"east","name":"Works","buyer_id":"board","parent_id":"dept","evidence":"order/8"}
  ],
  "observations": [
    {"id":"N1","printed_name":"Works","source":"notice/1","page":3,"office_id":"east","owner_id":"city"},
    {"id":"N2","printed_name":"Works","source":"notice/2","office_id":"west"}
  ],
  "reports": ["coverage","reconciliation"]
}
```

In `evidence/sample/buyer-hierarchy.json`, the first result gives the path `["board","dept","east"]` and cites page 3 in `evidence`. The board issued the notice through its eastern office. The city appears separately as `roles.owner_id`. The second result retains the original observation and gives `unknown_office` with both assigned IDs null. An identical printed label cannot supply a missing link.

- A resolved link gives `buyer_id` and `office_id`. Classified or nested links also give `path` from root to issuing office. Look up supporting rows in `legal_buyers`, `offices`, `role_buyers` and `ancestors`. The last two appear only when needed.
- A supplied observation `buyer_id` checks the registered office owner. Missing, unknown or conflicting links leave the observation unresolved. An unknown participant gives `unknown_role`. [Closure dates](names.md) apply to every office, buyer, participant and parent in the link.
- Every observation retains its original fields in `results[].observation`. The optional `coverage` report lists unique `legal_buyer_ids` and `office_ids` in first-resolved order. Only issuing entities count.
- The optional `reconciliation` report groups unresolved notices by printed label, claimed office and reason. Supplied buyer, role, unit, title and scoped alias claims also distinguish groups. Use each group's `notice_ids` to inspect the original sources before changing an edition.

## Review changes

Supply an optional top-level `merge_proposals` array. Each proposal requires a unique `id`, two distinct existing legal buyers in `left_id` and `right_id`, and `evidence`. The separate `merge_review` lists both registrations and their citations. Different known numbers yield `rejected`. Equal or missing numbers yield `held` pending approval. Lookup has no approval operation and proposals never modify the registry.

A dangling `parent_id`, cross-buyer office chain or hierarchy cycle rejects the whole edition, even on an unobserved branch. The command exits with status 1 and leaves the previous output untouched. Correct the cited edition and replay the original observations to a new directory.
