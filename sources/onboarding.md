# Review a source identity offline

Run a single identity proof with `./tenderctl sources onboard --case P006.01`, `P006.02` or `P006.03`. The C aliases select the same checks. A proof includes the original fixture, the expected and actual results, a replay and a negative control. The default output is under `evidence/sources-onboard`. These three checks cover a rename, two tenants on a shared page and a copycat site.

To inspect your own proposals, place a panel like this in an ignored private directory.

```json
{
  "candidates": [
    {"buyer":"harbour","source_id":"exchange","tenant":"north","selector":"quay-a","display_name":"Works","url":"https://harbour.example/notices"}
  ],
  "links": [
    {"buyer":"harbour","source_id":"exchange","tenant":"north","selector":"quay-a","url":"https://harbour.example/notices","evidence":{"kind":"official","source":"Harbour directory, section 1","observed_at":"2026-01-01T00:00:00Z"}}
  ]
}
```

```sh
./tenderctl sources onboard --input private/proposals.json --out private/review-01
```

Check the exit code and read the new `onboarding-dossier.json`. Use a fresh output folder for each review. A failed command can leave a previous file untouched.

Maintain stable buyer, source and tenant identifiers across editions. The key hashes those three exact values in order. The display name, URL and selector can change without changing the key. A moved entry requires a new matching citation. The caller verifies the authority, classification and currency of each link. The tool requires a matching official citation for the exact buyer, source, tenant, selector and static HTTPS destination. Competing verified pages for one tenant, or conflicting selectors on one page, fail the review.

Profiles stay inactive in shadow mode. The checks never authorize a network request. Publication rights, adapter version, navigation, sample verification, discrepancy review and approval remain separate requirements for activation.

## Continue the review

Add [cited navigation](navigation.md), then [sample observations](samples.md) and a [shadow import](rehearsal.md). Keep the identity panel intact and supply each new section at the top level. Use a new output folder for every review. Keep raw captures and operator files private. The synthetic examples exercise redaction of a designated capture field. Do not supply real credentials.
