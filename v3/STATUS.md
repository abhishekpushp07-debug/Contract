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
| Authorisation | The owner later widened it in chat (14 Dec 2026): do whatever is right for the project, including spending up to $500 and deploying on AWS. Nothing has been spent. Nothing is deployed: the AWS kit in `deploy/aws/` waits for the owner to create the server. |
| Still not done, by the guide's own rules | Live collection without a recorded per-source rights decision (F20), schedules, external messages, tracker edits, evidence transfer, pushes to `main`, product edits in `app/` and `lib/` (R06 hold) |
| Other writers checked | Outgoing coordinator released; no V3 process in this container. Later found: another Claude writer pushed three product commits to `main` (be9b5db, 419e11a, b2ca7be; live editions, 18:46–19:11Z on 14 Dec) touching `app/` and `lib/`. This branch merged them at 5a5ed9f with no conflicts and re-ran every check. |
| Wave 14 | Not recovered. B01.05, B01.08, B01.11, B01.13 originals remain inaccessible |
| Next handoff | `v3/LEDGER.md`, `v3/ledger.csv`, `v3/REPORT.md` and `v3/FIELD-PACK.md` at the last commit on this branch |

Baseline reproduced at the base SHA in this container: `npm ci`, `npm test`
(91 Node tests and every Python suite), `scripts/check_replays.py` and
`npm run typecheck` all exited 0.

## How the work was checked

Each of the 48 phases went through three separate Claude agents: a builder, a
reviewer and a fixer. The reviewer re-ran the suite in a scratch copy and used
mutations to test that each test can fail. 323 review findings were fixed and
none were disputed. A second-layer audit then re-checked all 48 phases
independently: 380 mutations tried, 331 killed. Its 48 findings were fixed with
none left open; each surviving mutant that mattered now fails a strengthened
test.

One rule now covers all 250 group checks: a check is decided only after its
five pockets are decided (guide, "only after five decisions") and its group
replay passes. `v3/run.py` fails if any check or exit is recorded as decided
before its members.

None of this replaces the V3 Rules' mandated reviewer roles, which have not
reviewed this work. Every `offline-pass` is therefore private pending work.

Final checks on this branch after merging `main` at b2ca7be: `python3 -B v3/run.py`
(also with `RUN_BROWSER=1` for the 11 phases that have website tests), `npm test`
(109 Node tests and every Python suite), `npm run typecheck`,
`TENDER_TEST_JOBS=1 scripts/check_replays.py` (2,392 cases) and `npm run build` all
exited 0. This branch makes no change to `app/` or `lib/`: they are identical to
`main` at b2ca7be.
