# V3 progress report (F61 shape)

Revision reported: `791103562fcb9f74e15a841246a2412ca4632e7b` on branch `claude/contract-v3-pockets` (includes `main` at b2ca7be).

## 01 Ownership and scope

See `v3/STATUS.md` for the coordinator, claim window and scope. Work is under `v3/`,
`safeio/` and the R04 command-safety changes. `app/` and `lib/` are unchanged.

## 02 Proof and tests

Each recorded ID names its test in `v3/ledger.csv`. Tests run original A, one changed
fact B and untouched A again. `python3 -B v3/run.py`, `npm test` and
`scripts/check_replays.py` were run on this revision before it was pushed.

## 03 Review and rollback

Builder and reviewer were separate Claude agents. The reviewer re-ran each test in a
scratch copy and tried a mutation to show the test can fail. The V3 Rules ask for
other reviewer roles; they have not reviewed this work, so every `offline-pass` is
private pending, not a verified decision.
Reviewed rows: pockets 1200, checks 239, exits 48.

Rollback: the base `main` commit 33ad4877 is untouched. Reverting this branch's
commits restores it.

## 04 Progress and next step

| Kind | offline-pass | field-pending | blocked | fail | verified-prior | not-started |
|---|---|---|---|---|---|---|
| pocket | 675 | 523 | 1 | 1 | 50 | 0 |
| check | 69 | 170 | 1 | 0 | 10 | 0 |
| exit | 0 | 48 | 0 | 0 | 2 | 0 |

| Phase | offline-pass | field-pending | blocked | fail | verified-prior | not-started |
|---|---|---|---|---|---|---|
| R02 | 0 | 0 | 0 | 0 | 25 | 0 |
| R03 | 0 | 0 | 0 | 0 | 25 | 0 |
| R04 | 7 | 17 | 1 | 0 | 0 | 0 |
| R05 | 19 | 6 | 0 | 0 | 0 | 0 |
| R06 | 19 | 6 | 0 | 0 | 0 | 0 |
| B01 | 15 | 10 | 0 | 0 | 0 | 0 |
| B02 | 20 | 5 | 0 | 0 | 0 | 0 |
| B03 | 21 | 4 | 0 | 0 | 0 | 0 |
| B04 | 18 | 7 | 0 | 0 | 0 | 0 |
| B05 | 18 | 7 | 0 | 0 | 0 | 0 |
| B06 | 15 | 10 | 0 | 0 | 0 | 0 |
| B07 | 16 | 9 | 0 | 0 | 0 | 0 |
| B08 | 16 | 9 | 0 | 0 | 0 | 0 |
| B09 | 16 | 9 | 0 | 0 | 0 | 0 |
| B10 | 17 | 8 | 0 | 0 | 0 | 0 |
| B11 | 13 | 12 | 0 | 0 | 0 | 0 |
| B12 | 14 | 11 | 0 | 0 | 0 | 0 |
| B13 | 15 | 10 | 0 | 0 | 0 | 0 |
| B14 | 10 | 15 | 0 | 0 | 0 | 0 |
| B15 | 11 | 14 | 0 | 0 | 0 | 0 |
| B16 | 4 | 21 | 0 | 0 | 0 | 0 |
| B17 | 7 | 18 | 0 | 0 | 0 | 0 |
| B18 | 1 | 24 | 0 | 0 | 0 | 0 |
| B19 | 6 | 19 | 0 | 0 | 0 | 0 |
| B20 | 3 | 22 | 0 | 0 | 0 | 0 |
| B21 | 2 | 23 | 0 | 0 | 0 | 0 |
| B22 | 5 | 20 | 0 | 0 | 0 | 0 |
| B23 | 3 | 22 | 0 | 0 | 0 | 0 |
| B24 | 5 | 20 | 0 | 0 | 0 | 0 |
| B25 | 4 | 21 | 0 | 0 | 0 | 0 |
| B26 | 5 | 20 | 0 | 0 | 0 | 0 |
| B27 | 5 | 20 | 0 | 0 | 0 | 0 |
| B28 | 3 | 22 | 0 | 0 | 0 | 0 |
| B29 | 24 | 1 | 0 | 0 | 0 | 0 |
| B30 | 18 | 7 | 0 | 0 | 0 | 0 |
| R26 | 20 | 5 | 0 | 0 | 0 | 0 |
| R27 | 11 | 14 | 0 | 0 | 0 | 0 |
| R28 | 17 | 8 | 0 | 0 | 0 | 0 |
| R29 | 5 | 20 | 0 | 0 | 0 | 0 |
| R30 | 15 | 9 | 0 | 1 | 0 | 0 |
| R31 | 25 | 0 | 0 | 0 | 0 | 0 |
| R32 | 25 | 0 | 0 | 0 | 0 | 0 |
| R33 | 24 | 1 | 0 | 0 | 0 | 0 |
| R34 | 24 | 1 | 0 | 0 | 0 | 0 |
| R35 | 23 | 2 | 0 | 0 | 0 | 0 |
| R36 | 24 | 1 | 0 | 0 | 0 | 0 |
| R37 | 23 | 2 | 0 | 0 | 0 | 0 |
| R38 | 20 | 5 | 0 | 0 | 0 | 0 |
| R39 | 23 | 2 | 0 | 0 | 0 | 0 |
| R40 | 21 | 4 | 0 | 0 | 0 | 0 |

`field-pending` means the code is ready but the Pass line needs official evidence,
a live window, a trial or an owner decision that this offline work cannot supply.
Each such row's `evidence_need` says exactly what is missing.
