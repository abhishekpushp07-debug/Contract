# Review a source’s public navigation offline

Save this synthetic example as `private/routes.json`. The [identity panel](onboarding.md) names the candidate and records the agency’s directory link. A separate observation records the public listing reached from that entry.

```json
{
  "identity": {
    "candidates": [
      {"buyer":"parks","source_id":"district","tenant":"east","selector":"tab-east","url":"https://parks.example/entry","display_name":"Contracts"}
    ],
    "links": [
      {"buyer":"parks","source_id":"district","tenant":"east","selector":"tab-east","url":"https://parks.example/entry",
       "evidence":{"kind":"official","source":"East district directory","observed_at":"2026-03-01T10:00:00Z"}}
    ]
  },
  "navigation": [
    {"buyer":"parks","source_id":"district","tenant":"east","selector":"tab-east","entry_url":"https://parks.example/entry",
     "role":"listing","from_url":"https://parks.example/entry","url":"https://parks.example/notices","public":true,
     "evidence":{"kind":"official","source":"East district public tenders link","observed_at":"2026-03-01T10:05:00Z"}}
  ]
}
```

Run the review from the project root. Use a fresh output folder and check for a successful exit before reading `onboarding-dossier.json`.

```sh
./tenderctl sources onboard --input private/routes.json --out private/routes-review-01
```

Check `profiles[0].navigation.public_path` for the entry and listing in that order. Each verified tenant needs one public listing. Omitted roles carry no claim. This example yields one cited route, a null archive limit and an empty document host list.

## Add observed routes

Copy the listing row’s buyer, source ID, tenant, selector and entry URL exactly. Give each row its own official citation, parent (`from_url`), destination (`url`) and role. Use static HTTPS URLs without credentials, queries or fragments. Record filters separately. The reviewer checks the authority, date and content of each observation against the approved capture.

| Role | Parent and destination | Additional fields |
| --- | --- | --- |
| `listing` | Entry to the public listing | `public` must be true |
| `filter` | Listing to itself | One `parameter` and explicit `default` per row, such as `category` and `works` |
| `detail` | Listing to the notice | `row_reference` from the listing must match `reference` on the detail page |
| `amendment` | Detail to the addenda page | Parent notice `reference` and observed `amendment_reference` |
| `award` | Entry to a separate results board | None |
| `archive` | Entry to the archive | `earliest` is the observed cutoff in `YYYY-MM-DD` |
| `document` | Detail to a linked file | Parent notice `reference` |

Record one results board and one archive at most per tenant. Every destination except a filter must be distinct within that tenant. A missing citation or broken link between observations fails the review. The order of rows does not affect the result.

The archive limit uses the citation’s UTC date. A cutoff of 2025-03-01 observed on 2026-03-01 gives one calendar year. A partial interval retains both dates with a null year count. Document hosts appear once each, even if several files share a host.

To inspect all seven roles together, run `./tenderctl sources onboard --case P006.10` and compare `fixture.navigation` with `decision.profiles[0].navigation` in the printed report path. Cases P006.04 through P006.10 each challenge a different claim. The C aliases select the same checks. All profiles stay inactive in shadow mode. These checks contact no publisher, download no files and grant no permissions.
