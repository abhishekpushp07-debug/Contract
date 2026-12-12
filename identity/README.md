# Keep a tender link through edits

Use Python 3.11+ with SQLite on a local POSIX filesystem. This resolver works
offline on approved, private extracts. Check publisher terms, source identity,
retention and publication rights separately. No call fetches a page, changes
the website or authorizes publication.

## Resolve two observations

Run this synthetic example from the repository root in a fresh private
directory. The caller supplies the source record and fetch envelope separately
from the issuer's printed identifier.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
from base64 import b64encode
import json
from pathlib import Path
from sources.onboarding import evaluate

scope = dict(buyer="water", source_id="board", tenant="west",
             selector="works", url="https://board.example/west/notice")
profile = dict(scope, evidence=dict(kind="official", source="Water directory p. 6",
                                    observed_at="2026-04-01T09:00:00Z"))
checked = evaluate(dict(candidates=[dict(scope, display_name="Water works")], links=[profile]))
source_key = checked["profiles"][0]["source_key"]
deliveries = []
for seq, title, date in [(1, "Pump, repairs", "2026-04-18"), (2, "Pump repairs", "2026-04-25")]:
    clock = f"2026-04-0{seq+1}T10:30:00Z"
    values = dict(title=title, reference="NIT-007/a", deadline=date+"T15:00Z")
    body = "\n".join(f"{name} = {raw}" for name, raw in values.items()).encode()
    fields = [dict(name=k, raw=v, kind="time" if k == "deadline" else "text")
              for k, v in values.items()]
    capture = dict(source_key=source_key, url=scope["url"], sequence=seq, fields=fields,
                   body_b64=b64encode(body).decode(), observed_at=clock, fetched_at=clock,
                   processed_at=clock, parser_version="reader-1", normalization_version="raw-1")
    deliveries.append(dict(kind="detail", profile=profile, observation=capture,
                           record="west-notice-7", envelope=f"read-{seq}"))
with Path("private/identity.json").open("x", encoding="utf-8") as output:
    json.dump(dict(deliveries=deliveries), output)
PY
./tenderctl identity resolve --input private/identity.json --out private/resolved
```

After exit zero, inspect `private/resolved/canonical-identity.json`. Expect one
`public_identity` entry, one source record, a buyer alias and two observations
with the same `tender_id`. The second observation's `predecessor` points to the
first. Both original deadlines and titles remain available. The CLI builds a
fresh ledger for each invocation. Use a new output directory each time.
Publication of a complete local report uses an exclusive hard link.

## Continue a durable ledger

```python
import json
from pathlib import Path
from identity import Ledger, history

first, edit = json.loads(Path("private/identity.json").read_text())["deliveries"]
path = Path("private/tenders.sqlite")
with Ledger(path) as ledger:
    receipt, = ledger.apply(dict(deliveries=[first]))
with Ledger(path) as reopened:
    reopened.apply(dict(deliveries=[edit]))
    retry, = reopened.apply(dict(deliveries=[first]))
    assert retry["result"] == "retry"
    assert retry["observation_id"] == receipt["observation_id"]
    events = history(reopened.snapshot(), receipt["tender_id"])
    assert len(events) == 2
    assert events[1]["predecessor"] == events[0]["observation_id"]
```

Keep each database in a trusted private directory. Use one connection per
writer. A batch uses a single immediate transaction. SQLite constraints
reject duplicate alias bindings and triggers block updates and deletes.
Keep the ledger and its backups protected from direct database writes.
These safeguards do not provide tamper-proof storage. A snapshot reads all
committed records into memory. This design targets bounded local archives.
For a single append and export, use `identity.resolve(panel, database=path)`.
Omitting the path uses a fresh in-memory database.

## Prepare a delivery

* Use one regular UTF-8 JSON file with unique keys. The file and serialized
  delivery list must each fit within 4 MiB. Send 1–256 deliveries per batch
  and 1–24 named fields per observation. Keep credentials, signed links,
  personal information and restricted data out of the file.
* Supply a [cited source profile](../sources/onboarding.md) for each captured
  URL. Use an exact static HTTPS URL matching the capture and an official
  citation. The resolver checks the onboarded key, buyer, source and tenant.
  The caller verifies the directory citation, tenant selector and authority.
  Use stable IDs of 1–128 ASCII letters, digits, underscores or hyphens for
  buyer, source, tenant, selector, record, envelope and operator.
* Use [field provenance](../provenance/README.md) observations as in the
  example, with optional `sha256` and `server_at`. Supply the complete original
  bytes in padded standard base64, UTC clocks to the second and release IDs.
  Unlocated values must occur literally in the bytes. For a decoded extract
  attach a one-based `page` or `cell` to the field. PDF URLs also require
  PDF header and end markers. The caller verifies the document, extraction
  and coordinates. This resolver cannot authenticate a file or read PDF text.
  The ledger retains hashes, URLs, clocks, raw fields and citations. Store
  approved source bytes separately for later verification.
* A `listing` or `detail` needs a title. Supply `deadline` as a time field
  and all other fields as text. Include source-specific fields with an
  `extra_` prefix. Raw text is limited to 2,048 characters, aliases, rounds
  and bulletin labels to 256. Omit unavailable IDs. Blank IDs and common
  placeholders such as N/A fail validation.
* Use `kind="removed"` only for explicit evidence. Include a field named
  `removed` with raw text `removed` and the same applicable year and round.
  This marks the last known source row as removed and keeps its history.
  A missing listing never establishes cancellation or deletion.

## Read the keys and evidence

| Field | Scope and behavior |
| --- | --- |
| `record` | Stable identifier for one source row within the onboarded profile, year and round. Include the list identity if row numbers are reused. Titles and deadlines never participate in a key. |
| `envelope` | Fetch identifier. Together with source key and record it identifies one observation. Reuse for an identical retry only. Issue a new envelope for a new extraction. Supply each record in nondecreasing observation time. |
| `reference` | Buyer's printed code within the issuing authority. Comparisons collapse whitespace and remove spaces adjacent to slashes. Raw spelling, case, punctuation, leading zeros, suffixes and call indicators survive. |
| `portal_id` | Exact official code within a source and tenant. |
| `publication_id` | Exact notice code within a source, tenant and `bulletin`. Supply both fields together. |
| `financial_year`, `round` | Additional qualifiers for every alias and record. Use consecutive years such as `2026-27` and an exact round label. Supply these consistently for identifiers that reset. The resolver cannot infer an omitted cycle. |

One founding key determines the internal ID. A matching record or alias keeps
that ID on later observations. For a new opportunity the preference order is
buyer, portal, publication, then source record. Keep the original ledger when
adding aliases. Rebuilding from a different first observation can choose a
different founding key. The alias export retains its first citation. Check
observations for every later appearance and spelling.

A shared buyer reference may join records across portals and tenants when
issuer and qualifiers agree. The caller must establish that the issuer uses
a unique reference in that scope. A publication code alone or a row without
official identifiers starts a provisional identity. `public_identity` shows
the proposed link and review flags. Inspect `warnings` and each observation's
`basis` and `confidence` before using the private export.

For a reviewed cross-post, attach an `approval` object with `operator`,
`approved_at` in UTC seconds, `target_observation` from a prior receipt and
`cited_alias` copied exactly from that observation. Supply a PDF `clause`
field with a positive page and the complete cited code. Separate the code
from surrounding text by whitespace. Balanced quotes or brackets and a
trailing sentence mark are allowed. A clause naming `R-22.7` cannot support
an approval citing only `R-22`. Approval must follow both processing times.
The authority, year and round must agree.

Before commit, the ledger checks each new approval against competing buyer,
portal and publication codes for the same authority, including the rest of
the batch. It rejects a short citation within a longer registered identifier.
This check ignores case, spacing and punctuation when detecting ambiguity.
Common English round indicators such as “Second Call” also need to be part
of the exact identifier or match the declared round. A loose match can only
block an approval. It cannot select a target. Supply all known competing
codes before or with an approval. Later discoveries cannot change a committed
decision. The caller verifies the reviewer, the meaning of the clause and
any qualifiers the register does not capture.

The ledger rejects
reassignment, conflicting aliases or multiple values in the same alias
namespace for one opportunity. Resolve such conflicts outside the ledger
before retrying. It does not merge or rewrite existing histories.

## Verify the cases

```sh
python3 -B -m unittest discover -s identity/tests
./tenderctl identity resolve --case C031.05 --out private/pair
./tenderctl identity resolve --case P031.24 --out private/edit
./tenderctl identity resolve --case all --out private/examples
```

Each original P031.01 through P031.26 writes a separate
`evidence/identity-resolve/P031.nn/canonical-identity.json` by default.
C031.05 contains P031.05 and P031.06. Later C selectors shift by one.
Each proof checks independent facts, an intentional defect and a fresh
second run. P031.15 races two SQLite writers. P031.16 attempts a conflicting
binding. P031.24 changes punctuation and extends the deadline, checks
immutability, reopens the database and reads the complete history.
