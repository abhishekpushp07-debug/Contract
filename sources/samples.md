# Review a tenant’s reference samples

Run the [navigation review](navigation.md) first. Copy the selected profile’s `source_key`, `selector` and final `navigation.public_path` URL into the sample set. Check the reviewed capture against that tenant’s official page. A second person must verify the notices and citations independently of the operator. The tool checks the supplied names and evidence but cannot authenticate people or verify the content of a remote page.

Save this complete synthetic example as `private/samples.json`. All addresses are fictional. Keep private data and credentials out of the panel.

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
  ],
  "samples": [
    {
      "source_key":"src-7116552d3bc213c9adbf3c7e95d905130ab85828054eee9bfe074fb6eeb10021",
      "selector":"tab-east","listing_url":"https://parks.example/notices",
      "sample_set":"east-march","adapter_version":"district-v2",
      "operator":"field-team","reviewer":"review-team","approved":true,
      "evidence":{"kind":"official","source":"East reference pages","observed_at":"2026-03-01T10:15:00Z"},
      "notices":[{"reference":"EP-2","language":"Hindi"},{"reference":"EP-3","language":"English"}],
      "closing":"2026-03-30","display_total":"about 100",
      "default_status":"open","separate_statuses":["canceled"],"login_required":["drawings"],
      "cadence":{"minutes":30,
        "evidence":{"kind":"official","source":"East update bulletin","observed_at":"2026-03-01T10:00:00Z"}},
      "budget":{"per_minute":6,
        "evidence":{"kind":"official","source":"East access policy","observed_at":"2026-03-01T10:00:00Z"},
        "requests":[
          {"publisher_at":"2026-03-01T10:11:00Z","processed_at":"2026-03-01T10:11:05Z"},
          {"publisher_at":"2026-03-01T10:11:10Z","processed_at":"2026-03-01T10:11:11Z"}
        ]},
      "pages":[{"id":"blank","success":true,"count":0},{"id":"timeout","success":false,"count":null}],
      "contact":{"url":"https://parks.example/help",
        "evidence":{"kind":"official","source":"East support directory","observed_at":"2026-03-01T10:05:00Z"}},
      "capture":{}
    }
  ]
}
```

```sh
./tenderctl sources onboard --input private/samples.json --out private/sample-review-01
```

Open the printed `onboarding-dossier.json` after a successful exit. Each verified profile has one `sample_review` or `null` if omitted. The sample ID belongs to one tenant in this panel. In the example, the review is ready for a shadow rehearsal. All profiles stay inactive and no requests are sent.

## Interpret the observations

- **Scope.** The independent approval covers this source, adapter version and sample set. Use distinct notice references. Each language comes from the supplied observation. The set’s official timestamp dates the reference pages, including the successful zero-result page. A failure requires a null count.
- **Closing.** Use a date or a local time such as `2026-03-30T17:30` with optional seconds. Dates retain day precision. The display time zone remains null unless `timezone` supplies an IANA `name` and separate official `evidence`. A missing earnest money deposit (`emd`) remains null with reason `unavailable`. Supply an integer in the source’s units only when observed, including an explicit zero.
- **Listing.** A number or an estimate such as `about 100` describes the displayed total. Neither establishes exact coverage. The default status and each separate view become distinct partitions. The public flow stops at each login requirement. For documents, identify the restricted resource by its file name or stem.
- **Timing.** The publisher’s update interval and request limit each need a citation. Supply seconds, up to six fractional digits, and `Z` or an offset such as `+05:30`. The peak counts all proposed requests in a rolling 60 seconds using `publisher_at`. Requests exactly a minute apart fall in separate windows. Processing time serves only as audit evidence. An excessive schedule or declined approval makes `ready` false.
- **Contact and redaction.** Cite the agency’s public help page with a static HTTPS URL. Leave `capture` empty. Case P006.23 generates a disposable session marker in memory and replaces the entire capture with a boolean receipt before recording the replay fixture. The sanitizer handles this structured slot only. Never paste raw pages, cookies or secrets into free text.
