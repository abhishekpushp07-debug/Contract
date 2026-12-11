# Phase 1 · Public coverage policy

The target includes every publicly advertised Indian government opportunity. It spans central, state and union territory departments, councils, local bodies, PSUs and public institutions. All sectors are eligible, including public defence notices, rail, mining and infrastructure. The policy accepts new categories and languages. Disposal stays distinct from purchases and each policy revision can explicitly exclude categories.

This is an offline decision engine. It never visits a source, grants rights, sends alerts or publishes coverage. National coverage always remains unverified here.

## Run and inspect

Use Python 3.11 or later from the project root. The module uses only the standard library.

```sh
./tenderctl coverage evaluate --case P001.01
./tenderctl coverage evaluate --case C001.10
./tenderctl coverage evaluate --case all
python3 -B -m unittest discover -s policy/tests -v
```

Each case writes `evidence/coverage-evaluate/P001.nn/coverage-decision.json`. Use `--out DIRECTORY` to change the evidence root. C001.10 runs both P001.10 and P001.11. Every proof contains a synthetic input, digest, expected facts, computed decision, negative control and replay result. Retain review receipts separately. A case pass provides no live coverage measurement.

For a reusable input, save the `fixture` object from P001.25 as a JSON file. The CLI accepts an entire panel or Python callers can pass a dictionary to `policy.evaluate`.

```sh
./tenderctl coverage evaluate --input panel.json --out evidence/my-panel
```

The resulting `coverage-decision.json` contains a report for every revision. Writes replace a single report atomically. Give different runs distinct output directories when preserving history.

## Panel contract

- `authorities` lists verified public buyers with stable IDs, a kind and a jurisdiction such as `centre`, `state/Bihar` or `ut/Chandigarh`. Optional aliases, issuing offices and parent IDs retain the legal structure. Buyer and source verification must happen upstream.
- `sources` identifies each source route and buyer. Use a separate route ID for each tenant or buyer on a shared portal. A missing `checked_at` leaves the route unverified. Each route may supply its own `target_minutes`.
- `observations` contains preclassified invitation and amendment records. The buyer and pre-resolved `procurement` key identify a unique opportunity. Use a distinct key for a separate round or work even if the printed reference is reused. Only explicit public invitations count. Keep independent observation IDs for cross-posts. Lots, languages and roles remain visible. Supply offset-aware ISO times. `published_at` is the issuer’s first public release and `observed_at` records discovery. Delay remains unknown for conflicting clocks.
- File IDs identify references within an opportunity. A mirror requires accessible material, explicit mirror reuse, a grant reference and an acquisition receipt. A link-only record retains the issuer URL. Supply independently verified, effective rights decisions.
- `revisions` lists immutable IDs with an inclusive start, exclusive end and optional category exclusions. The window applies to publication time. For a historical replay, supply the observations and policy available at that cutoff.
- Optional `sample` contains independent evidence and reference members. The denominator counts distinct eligible buyer and procurement pairs. Missing or empty samples produce no percentage. An audited quiet route may appear in `sample.quiet` with `source`, matching `start` and `end`, and an independent `evidence` reference. It contributes zero opportunities. An eligible invitation observed on that route in the same window blocks approval and suppresses recall until the conflicting evidence is resolved.
- Sample approval requires a named owner, a distinct reviewer, population and review evidence references, a nonempty measured sample and an exact match between checked, sampled and reviewed source IDs. Evidence references are supplied by a trusted caller. This module checks presence and scope, leaving signature and identity verification to the review system.

## Roll back

Keep the prior panel, revision and evidence directory. Re-evaluate the same frozen inputs with the prior revision, compare its counts, exclusions, lots and sample to the retained report, then repoint downstream readers to that verified revision. Keep the failed run for investigation. P001.22 and the rollback test exercise the versioned read.
