# safeio

Shared command safety for the offline `tenderctl` commands (Contract V3, phase R04).
Standard library only. Every command now reads its caller input and publishes its
receipts through this package.

## Reading caller input

`read_input(path, limit=DEFAULT_LIMIT)` opens the parent directories one by one by
descriptor with `O_NOFOLLOW`, so a link anywhere in the path is refused, and then
opens the file itself with `O_NOFOLLOW | O_NONBLOCK`. Only a regular file is read.
The limit counts bytes, not characters: a final ASCII letter replaced by a
Devanagari letter adds two bytes and can cross the limit. `DEFAULT_LIMIT` is
4 MiB and applies to commands that had no documented input limit; commands with a
documented limit pass their own.

## Publishing receipts

`Plan(root)` is an explicit result set. Each `add(relative, data)` names one file
below the approved root (`--out`). Names are single safe components; a leading dot
is reserved for staging. `publish()`:

1. checks every destination before anything is created, and refuses an occupied one;
2. creates missing directories (mode 0700) through descriptors that refuse links;
3. stages every file as an exclusive 0600 temporary, fsyncs it and reads the bytes
   back before any publication;
4. links each staged file to its final name without replacement, in plan order;
5. on any failure removes only the files this run published or staged (checked by
   device and inode) and the case folders it created, then raises.

`publish_reports(root, name, reports)` is the case-mode shortcut: one JSON receipt
per report at `root/<case>/<name>`. `publish_file` and `publish_json` publish one file.

Two options keep each command family's earlier replay contract without ever
rewriting a file:

* `identical="accept"`: a destination that is already a regular file with exactly
  the planned bytes counts as published and is left untouched (an idempotent
  replay). Different bytes, an empty file or a link are refused. The 21 commands
  that tolerated an identical replay at the base revision use this mode.
* `unit="directory"`: an existing non-empty case folder must hold exactly the
  planned files, so a half pair is never completed by a later run (cadence, retry,
  migration and rollout case folders).

`Reservation(path)` creates an empty destination exclusively before work that must
not be lost (frontier leases) and later fills it only if the name still refers to it.
`fresh_directory(path)` creates one new folder below a link-free parent.

## Errors

`SafeIOError` is both an `OSError` and a `ValueError`; its text is a stable code such
as `linked-path`, `destination-occupied`, `input-too-large`, `input-not-regular`,
`missing-path`, `invalid-name` or `io-error:<ERRNO>`, never a local path.
`DestinationOccupied` is also a `FileExistsError`. `describe(error)` turns any error
into printable text without local paths.

## Known limit

A pair of receipts at two fixed paths (for example `P001.10` and `P001.11` from
`C001.10`) is published by two separate link operations. A reader that looks between
them, or a crash between them, can see the first file without the second. Rollback
removes this run's first file after a failed second link, but there is no reader-side
protocol that makes the two-file pair visible atomically. The R04.14 record lists
the commands this affects.

Tests: `python3 -B -m unittest discover -s v3/r04/tests -t . -p "test_r04_cmd_*.py"`.
