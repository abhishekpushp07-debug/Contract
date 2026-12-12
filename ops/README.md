# Triage source incidents offline

Run `./tenderctl ops triage --input private/panel.json --out private/run` or pass the same JSON object to `ops.triage(panel)`. The command writes `private/run/source-incident.json`. Inspect both the channel states and the open or conditional incidents. A fresh poll can coexist with unfinished recovery work.

The report records proposed assignments and alerts. It never contacts a publisher, sends a page, retries a request, grants permission or changes a collector. Supply one local snapshot of active sources, including the retained history and recovery actions to review. Keep inputs and outputs private, use opaque IDs and exclude contact details, credentials, URLs, file contents and personal data.

## Try a document-only outage

Save the following JSON as `private/panel.json`. The bill of quantities (BOQ) host fails while a later listing poll succeeds. Expect one open document incident for `hill`, assigned to `files-team`, and a healthy discovery channel.

```json
{
  "as_of": "2026-05-02T11:55:00+05:30",
  "hosts": {"boq-store": "files-team"},
  "sources": [{
    "id": "hill",
    "revision": "A",
    "roles": {"steward": "desk", "maintainer": "team", "rights_reviewer": "review", "on_call": "rota"},
    "pager": {"recipient": "rota", "at": "2026-05-02T08:00:00+05:30", "reached": true},
    "retrieval": "pending",
    "channels": {
      "discovery": {"ttl_minutes": 15, "observations": [
        {"id": "listing", "at": "2026-05-02T11:54:00+05:30", "code": "ok"}
      ]},
      "amendment": {"ttl_minutes": 20, "observations": [
        {"id": "changes", "at": "2026-05-02T11:51:00+05:30", "code": "empty"}
      ]},
      "document": {"ttl_minutes": 30, "host": "boq-store", "observations": [
        {"id": "fetch", "at": "2026-05-02T11:48:00+05:30", "code": "timeout",
         "issue": "outage", "worker": "worker-1", "record": "lot-8", "revision": "A"}
      ]}
    }
  }],
  "issues": {"outage": {"urgent": true, "actions": {"acknowledged": "2026-05-02T11:49:00+05:30"}}}
}
```

## Supply a snapshot

- Use whole-second ISO timestamps with a numeric offset or `Z`. Polls, pager tests and completed actions must be no later than `as_of`. Calendar days use India time. IDs are 1–80 ASCII letters, digits, dots, underscores or hyphens, starting with a letter or digit. Duplicate properties, extra fields and ambiguous links fail validation.
- Include each source once with its current revision, roles and all three channels. Omitted or null roles remain unassigned and appear in `missing`. A source with a handover gap needs follow-up. A source's optional `transfer` with `maintainer` and `reachable` changes technical ownership only on a successful check. For `help` supply a contact-directory ID in `contact` and a `revised_on` date in YYYY-MM-DD.
- Supply a weekend `pager` test for the current on-call recipient. A failed or untested pager leaves handover unresolved. Set `leave` to true for planned steward absence and supply `backup` with a different `steward` and confirmed `reachable`. All flags are JSON booleans.
- Every channel requires a positive whole-number `ttl_minutes` and an array of `observations`. Assign globally unique observation IDs. Use `ok` for a successful poll or `empty` for a valid quiet poll. Both preserve success time. A technical failure wins a tie, and two failure runs separated by a success mark an intermittent trend.
- For each failure supply `issue`, `worker`, `record` and the exact affected `revision`. Use one issue ID per episode. Reports sharing that ID must agree on category, channel and source, except that one network episode may span sources using the same declared host. Supply one report per affected source to show the impact. The same record can have multiple distinct issues. A complaint is separate from poll health.
- For channel maintenance supply `maintenance` with `start` and `end`. Technical alerts are suppressed from start up to, and excluding, end. Incidents stay visible. The next snapshot at or after the end restores alert routing.
- Use `tracking_since` to mark the beginning of continuous poll history on a channel, especially when including older, isolated observations for recurrence. Otherwise continuous history starts at the first unambiguous success. A channel with no polls and no known start stays unknown and asks its maintainer to supply the start.

A channel becomes stale one second beyond its TTL. The monitor opens an incident at this boundary unless a worker incident already explains the lapse. Include the original poll history and TTL on subsequent runs. Use the exact returned `monitor:…` ID as the key in `issues` to acknowledge or resolve a lapse. Adding a fresh poll preserves the earlier episode. With a known monitoring start, the same rule tracks an initial period with no successful poll.

If a delayed worker report explains an already tracked lapse, find its ID, observations, acknowledgement and other notes in the worker incident’s `linked_monitors`. The most recently opened technical incident active on that source and channel at the lapse takes over routing and recovery. It retains the higher urgency. Prior monitor requests remain historical, so submit any outstanding retry to the worker incident.

## Route and resolve

| Failure | Owner | Required actions in order |
| --- | --- | --- |
| Network (`timeout`, `unavailable`) | Declared host owner or source maintainer | `repair_connection`, `replay_window`, `verify` |
| Parse (`mapping`) | Source maintainer | `repair_mapping`, `replay_window`, `verify` |
| Rights (`complaint`) | Source rights reviewer | `review_complaint`, `verify` |
| Freshness gap | Source maintainer | `check_schedule`, `replay_window`, `verify` |

Use the optional top-level `issues` map to record information about an existing episode.

- Set `urgent` for an urgent issue. A `due_at` on the processing day sets emergency priority. Alerts identify the source and its on-call recipient.
- For `actions`, enter an optional `acknowledged` timestamp followed by timestamps for completed actions in the table. Repair the affected component or check the poll schedule, replay the missed window under the applicable permission, then check a fresh result from every affected source on that channel. Success must follow the failure, come at or after replay and be observed by verification. For a complaint, the rights reviewer records the review and verifies its resolution separately.
- For document recovery, compare the expected BOQs and other files against the recovered inventory. Supply their outstanding IDs in `missing_files`, or an empty array after confirming completeness. Verification remains conditional while a file, assignment or poll check is outstanding.
- `retries` accepts a list of requests with unique `id` and `responder`. At most one assignment goes to the incident owner. A rights complaint or any affected source with `retrieval` pending, absent or blocked prevents an assignment. Only record `allowed` for an independently approved retrieval. A responder cannot override restrictions.
- Optional `evidence` requires a permitted summary code in `summary`, its `citation`, a separate detail `reference` and `expires_at`. The report clears the reference at expiry. Apply retention policy to the original inputs and old outputs separately. The tool cannot erase those copies or authenticate the supplied evidence.
- The timeline follows action timestamps. A recurrence review links earlier episodes within seven days of opening that share a source, channel and category.

## Replay and rollback

Run `./tenderctl ops triage --case all` for 26 synthetic decisions in `evidence/ops-triage/P009.nn/source-incident.json`. Select one original with `--case P009.09` or a pocket with `--case C009.11`. The paired pocket keeps idle polls and maintenance expiry separate. The document case includes an extra control that attempts to clear a host outage using listing success.

Run `python3 -B -m unittest discover -s ops/tests` for boundary and command checks. Keep each run in its own directory. To roll back, restore the previous routing rules and matching input snapshot, regenerate decisions separately and preserve permitted incident evidence for review.
