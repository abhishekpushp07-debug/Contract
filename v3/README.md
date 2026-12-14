# V3 pocket controls

Each remaining V3 phase has a package `v3/<phase>/` (for example `v3/r04/`).

* `*.py` hold the smallest offline controls each pocket needs. They import the
  existing modules where those already implement the idea and never fetch from
  the network, start schedules or write outside temporary directories.
* `tests/` hold one test case per pocket with three runs: the original input
  (A), one changed fact (B) and the untouched original replayed (A′). Group
  checks and the phase exit have their own tests.
* `pockets.json` records, per ID, the control, the test, the predicted and
  observed outcomes, the status and any evidence still needed.

Statuses: `offline-pass` (control and A/B/A′ test pass at this revision),
`field-pending` (the offline control passes but the pass condition needs real
official records, live windows, trials or owner decisions that are not here),
`blocked` (cannot be built here; the record names the missing input) and
`fail`.

The V3 Rules require separate builder and reviewer roles before anything is
counted. This branch has only a Claude builder and a separate Claude reviewer,
so every `offline-pass` remains private pending work.

Run everything with `python3 -B v3/run.py`, or `npm run test:v3`.
