# Inspect a channel register

Use this offline check to answer three questions. Where did a buyer publish a notice? Which instructions govern submission? Where would a reader check for corrections?

A buyer can publish through several organizations. Give each observed role a separate channel ID, even when two roles share a URL. Keep a district bulletin, a state submission service and an amendment board distinct. A shared site design, domain or buyer name supplies no evidence for another role.

## Trace a notice and roll back a channel

Save this invented example as `channels.json`. A reviewer has withdrawn verification of the corrections board in edition `r2`.

```json
{
  "buyers": ["water"],
  "editions": [
    {
      "id": "r1",
      "edges": [
        {
          "id": "board", "buyer": "water", "publisher": "district",
          "role": "notice", "url": "https://district.example/notices",
          "evidence": {"kind": "official", "source": "District index 7", "observed_at": "2026-08-06T06:00:00Z"}
        },
        {
          "id": "bids", "buyer": "water", "publisher": "state",
          "role": "submission", "url": "https://state.example/bids",
          "relation": "instructions_for", "related_to": "board",
          "evidence": {"kind": "official", "source": "W-7 invitation", "page": 3, "observed_at": "2026-08-06T06:10:00Z"}
        },
        {
          "id": "changes", "buyer": "water", "publisher": "water",
          "role": "amendment", "url": "https://water.example/corrections",
          "evidence": {"kind": "official", "source": "Register W-7", "observed_at": "2026-08-06T06:20:00Z"}
        }
      ]
    },
    {"id": "r2", "previous": "r1", "demote": ["changes"]}
  ],
  "notices": [
    {"id": "W-7", "buyer": "water", "notice": "board", "submission": "bids", "amendment": "changes"}
  ]
}
```

From the repository root, run `./tenderctl sources discover --input channels.json --out evidence/example`. Inspect `evidence/example/channel-graph.json`. The current trace retains the notice and the cited bidding instructions. Its `missing` list contains `amendment`. Find the withdrawn channel under `candidates` and inspect its original evidence in `edges`.

For the earlier report, run `./tenderctl sources discover --input channels.json --revision r1 --out evidence/example-r1`. You can also compare the two editions in Python.

```python
import json
from pathlib import Path
from sources import evaluate

panel = json.loads(Path("channels.json").read_text(encoding="utf-8"))
before = evaluate(panel, revision="r1")
after = evaluate(panel)
assert before["traces"][0]["complete"]
assert after["traces"][0]["missing"] == ["amendment"]
assert after["history"][-1]["demoted"] == ["changes"]
```

## Prepare an edition

- Supply unique buyer IDs in `buyers`. Each `editions` entry has a unique `id`, optional new `edges` and optional `demote` list. After the first entry, set `previous` to the immediately preceding ID. The entire chain is validated on every read. Preserve each input file independently for audit.
- Reuse an existing channel by its ID. A fresh observation needs a fresh ID. To withdraw verification, append an edition with that older ID in `demote`. The old read remains available. To verify again, append a new cited observation and use its ID in new traces.
- Every edge requires `id`, `buyer`, `publisher`, `role`, `url` and `evidence`. The publisher is the organization operating that channel. Supply a stable public HTTPS host and path for `url` and optional `landing`. Omit credentials, query parameters, ports and fragments. Never enter secrets. The result gives the parsed `host`.
- Supply a plain-text citation in `evidence.source`, UTC `observed_at` with seconds and trailing `Z`, and a `kind`. An optional `page` is a positive integer. The observer supplies the citation and its classification. The tool cannot authenticate a publisher or a licence offline.
- Optional `scope` and `sector` describe the observed remit. Use `tenant` to distinguish accounts on a shared site. Matching `adapter` names form one family in `adapters`, with all channel IDs preserved. Use nonempty trimmed text for labels, IDs and citations.

## Connect observations

Use `relation` with `related_to` to cite another channel ID. Ordinary links target a verified notice of the same buyer. Give each fact its own evidence.

| Role | Additional evidence or link |
| --- | --- |
| `notice` | Public invitation index or original posting. Use `invitation` to restrict the edge to a specific notice ID. |
| `submission`, `amendment` | Use `instructions_for` and a page number for a route printed in the invitation. A separate corrections board can stand alone. |
| `award` | Record results separately from active invitations. |
| `archive` | Use `archive_of` to connect an older list to its active view. |
| `attachment` | Use `hosted_for` to connect the document host to its source. |
| `referral` | Use `refers_to` and supply the original `issuer` verbatim, including spacing. |
| `mirror` | Use `mirror_of` and the same `invitation` on both records. |
| `export` | Include `cadence`, such as `monthly`. |
| `syndication` | Include `contract_id` and licensed evidence. |

For a verified redirect or migration, put `redirects_from` or `migrates_from` on the successor and cite the predecessor in `related_to`. The predecessor must be verified in an earlier edition for the same buyer. Both records remain in `edges`. A prior archive can coexist with a new notice index.

## Read a report

Only `official` evidence yields a verified channel. A `licensed` feed gets `approved_syndication`. A `third_party` sighting stays in discovery with low confidence. Inspect `orphans` for buyers with no verified notice channel. Inspect `candidates` for outstanding checks, grouped by buyer, tenant, exact URL and role. Each group retains all sighting IDs. A verified observation of that scope clears the pending item. A third-party sighting with a `review_on` date in `YYYY-MM-DD` marks its group due if observed on or after that date in UTC. This is a replay of supplied observations. It schedules no jobs.

Optional `notices` address three explicit channel IDs as in the example. Each trace lists supported steps in reading order. An absent, unverified or misassigned channel leaves its role in `missing`. Submission also requires a page. The report's `complete` flag covers only requested traces. With no traces it is true even when `orphans` exist. It makes no claim about live bidding or national coverage.

Unknown fields, broken channel relationships and malformed evidence reject the input. The report never grants permission to collect, publish or onboard. Both `fetch_allowed` and `onboarded` stay false.
