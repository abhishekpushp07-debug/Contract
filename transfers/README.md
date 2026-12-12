# Verify an offline document transfer

`transfers.verify(panel)` replays saved responses for one reviewed attachment.
It reads no remote resource, initiates no session and grants no collection,
download or publication rights. Keep the evidence and reports in a private,
owner-controlled directory outside the website. Only supply authorized
offline material without credentials, secrets or personal data.

## Reproduce a replacement

From the repository root, use Python 3.11+ on Linux with SQLite 3.30+.
This synthetic caller interrupts a drawing at 50%. The next saved range
has a different strong ETag. The final observation starts at byte zero.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from hashlib import sha256
from transfers import verify
from transfers.fixtures import panel, response, add, drawing

data = panel(lot="2")
old, replacement = drawing(b"r", 1200), drawing(b"s", 1340)
add(data, response(old, cut=600))
add(data, response(replacement, offset=600, tag="edition-2"))
add(data, response(replacement, tag="edition-2"))
report = verify(data)
assert report["attempts"][1]["reason"] == "validator_changed"
assert report["attempts"][1]["read_bytes"] == 0
assert report["objects"] == [dict(bytes=1340, sha256=sha256(replacement).hexdigest())]
with Path("private/sheet.json").open("x", encoding="utf-8") as stream:
    json.dump(data, stream)
PY
./tenderctl transfers verify --input private/sheet.json --out private/first-run
```

Read `private/first-run/transfer-receipt.json`. A zero exit means that
the evidence was processed. Inspect the individual attempts for failures,
interruptions and deferrals. `validate(panel, report)` repeats the replay
and rejects any difference. Use `history_before(report, 2)` to follow the
predecessor links as they stood before the second attempt.

## Supply evidence

* Provide a full [locator input](../locators/README.md) as `locator`. Choose
  a one-based `anchor` on its last page. Only reviewed-copy, direct, static,
  public HTTPS paths without queries can be checked. The page may have an
  unprobed anchor or a prior verified observation. The locator establishes
  the page coordinate and scope. Neither state authorizes collection.
* Use `transfers.binding(locator, anchor)` to compute the exact scope,
  page, policy, path and observation binding for independent review.
  The `grant` object and every step must carry that `binding`. Also give
  the grant's opaque `review` reference, booleans `collection` and
  `metadata`, inclusive `valid_from` and exclusive `expires`. Use UTC
  timestamps to seconds with Z. The supplied approval must apply to this
  tenant and document. The replay cannot authenticate it or the publisher.
* Supply a [budget plan](../budget/README.md) in `plan`. The official
  buyer, source and tenant must match, and the plan's tenant evidence must
  equal `review`. Set positive integer `max_bytes` and `total_ms` within
  the locator policy. These cap the complete representation and the
  transfer, including interruptions, retries and waiting for budget.
  Each worker reserves the maximum, checks eligibility again and accounts
  for bytes consumed. The replay starts with a fresh private SQLite ledger.
  Set initial limits to reflect the reviewed available allowance.
* Supply 1–16 ordered `steps`. Each has `binding`, start time `at` and
  a `workers` array of opaque IDs. Start at or after the locator's `as_of`
  and the prior response end. Use one worker for sequential transfers.
  For a final fresh observation, 2–4 distinct workers can process the
  same response concurrently. Optional `advertised_bytes` records an
  advance size claim. Optional `restored_b64` supplies the actual saved
  temporary object for comparison with a preceding interrupted transfer.
  Supply `response` only for attempts reaching the saved response reader.
  A blocked grant ends the series. To retry a pending job include a
  later step in the same series. Each new run replays the whole series.

## Response format and limits

Each response has integer HTTP `status`, a `headers` object of strings,
`chunks`, boolean `eof` for clean completion and integer `end_ms`.
For 200 and 206, supply `expected_sha256` as the independently reviewed
lowercase hexadecimal digest of the **entire** representation. Each
chunk has standard padded `data_b64` and nondecreasing integer `ms`.
Times are elapsed milliseconds from this attempt's start through the
end of the response, at most 3,600,000. For synthetic runs, optional
positive integer `repeat` repeats the decoded block within one chunk.
Allow up to 1,024 chunks of 1–65,536 bytes after repetition. The
complete object can be at most 4 MiB. Input must be unique-member
UTF-8 JSON up to 4 MiB both on disk and after sorted-key serialization.
Locator and budget limits apply too.

* Record Content-Type and Content-Length. Only identity Content-Encoding
  is supported. For a partial to remain eligible, supply Accept-Ranges
  of bytes and a strong, quoted ASCII ETag. A 206 needs the same strong
  tag, MIME, reviewed hash and total length. Content-Range must start at
  the exact staged length and cover the remainder. A 200 on resume
  discards the prefix. An incompatible 206 requires a fresh full response.
* Other statuses take an empty chunk list and no checksum. 429 and 503
  can carry integer seconds as a Retry-After string. Authentication
  failures stop the series. Unsupported or ambiguous headers fail closed.
* Minimal content checks cover PDF with a header and end marker, ZIP
  and XLSX with a ZIP signature, and independently reviewed opaque
  `.bin` data with application/octet-stream. Use the standard MIME for
  each extension. The reader checks for HTML at the start of the file.
  Perform separate format, malware, archive and content inspection.
  Clocks, completeness, expected hashes, membership and rights are supplied
  evidence. Deadlines check elapsed time on that timeline.

The reader hashes chunks as they enter a private staging file. Only after
full-length, EOF, digest and envelope checks does a hard link install a
read-only object. A lock coordinates the history references. This requires
a trusted local POSIX filesystem supporting hard links. All staged files,
objects and accounting state are temporary and removed after replay.
`resumable` describes eligibility to extend the saved sequence. The private
receipt retains transfer evidence and history even when `manifest` is
withheld. Only permitted metadata appears in that projection. The last
worker's disposition is `state`. Check every worker in `attempts` for
mixed outcomes. `dispatched` means the offline reader started.

## Check the synthetic observations

```sh
python3 -B -m unittest discover -s transfers/tests
./tenderctl transfers verify --case P044.25 --out private/replacement
./tenderctl transfers verify --case C044.11 --out private/offsets
./tenderctl transfers verify --case all --out private/replay
```

The default output root is `evidence/transfers-verify`. Each original
P case writes its own `transfer-receipt.json` with the replayable input,
input digest, independent expected facts, decision, targeted mutation
rejection and sorted-key replay result. C044.11 runs P044.11 and
P044.12 together. Later C selectors map to the next P number. Use a
fresh destination. Competing writers cannot overwrite existing receipts.
