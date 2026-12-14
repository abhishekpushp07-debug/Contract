# V3 receiving workspace status

| Field | Value |
|---|---|
| Coordinator | Claude Code cloud session `claude/contract-v3-pockets` |
| Designation | Direct owner instruction in chat, 14 Dec 2026: complete all pockets of all phases |
| Release referenced | CTV3-20261214-122746Z |
| Base SHA | 33ad4877fcb2cba8307b20a25be12f9f6637d490 (tree 69a33943…, verified clean) |
| Claim start (UTC) | 2026-12-14T19:15Z |
| Claim expiry (UTC) | 2026-12-16T19:15Z unless renewed here |
| Scope | Offline controls and tests for R04–R06, B01–B30, R26–R40 under `v3/`, plus the R04 command-safety fixes |
| Not authorised | Deployment, spending, live collection, schedules, external messages, tracker edits, evidence transfer, pushes to `main` |
| Other writers checked | Outgoing coordinator released; no V3 process found in this container |
| Wave 14 | Not recovered. B01.05, B01.08, B01.11, B01.13 originals remain inaccessible |
| Next handoff | `v3/LEDGER.md` and `v3/ledger.csv` at the last commit on this branch |

Baseline reproduced at the base SHA in this container: `npm ci`, `npm test`
(91 Node tests and every Python suite), `scripts/check_replays.py` and
`npm run typecheck` all exited 0.
