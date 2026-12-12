# Build a private contractor document index

Run from the repository root with Python 3.11+, SQLite, a time-zone database
and a trusted local POSIX filesystem with hard links. This offline tool
checks the consistency of submitted evidence. The caller authenticates the
publisher, tenant, reviews, terms and clocks, and verifies that the supplied
publication history covers the request and delivery. Nothing is fetched,
published, scheduled or served.

## Reproduce a replacement during generation

Choose a new private destination. The helper builds synthetic transfers,
checklists and a separate issuer order for lot 3. The contractor starts at
revision 6. A correction takes effect at 13:25 UTC, five minutes before the
index is generated.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from packs.fixtures import replacement
source = replacement(lot="3", before=35, after=81)
with Path("private/cutover.json").open("x", encoding="utf-8") as f:
    json.dump(source, f, sort_keys=True)
PY
./tenderctl packs build --input private/cutover.json --out private/contractor
python3 -B - <<'PY'
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile
from packs import build, validate

source = json.loads(Path("private/cutover.json").read_bytes())
report = json.loads(Path("private/contractor/tender-pack-index.json").read_bytes())
assert validate(source, report)
archives = {}
assert build(source, deliver=lambda key, data: archives.update({key: data})) == report
pack, = report["packs"]
bill, change = pack["current"]
assert report["header"]["restarted"]
assert bill["publication_revision"] == change["publication_revision"] == 7
assert bill["correction"]["document_id"] == change["document_id"]
assert bill["version"] == bill["correction"]["after"] == "R2"
with ZipFile(BytesIO(archives[pack["pack_id"]])) as archive:
    assert archive.namelist() == [bill["member"]]
    assert sha256(archive.read(bill["member"])).hexdigest() == bill["sha256"]
print(bill["source_name"], change["title"], change["access"])
PY
```

The CLI writes only the private JSON index. The Python callback receives
`(pack_id, zip_bytes)` once per nonempty permitted bundle, after all selected
lots pass validation. It has no access to excluded bodies. Keep even this
output private. Never reuse an old archive or index as a delivery decision.
Rebuild against up-to-date terms and publication evidence before each use.

## Supply your own panel

Use UTC with seconds and a final Z for `started_at`, `generated_at` and
`delivery_at`, in that order. The input has three other required fields.

* `request` needs the exact C041 `source_key`, printed `round` and
  `financial_year` (explicit null when absent), `lots` containing distinct
  printed codes such as `["03", "04"]`, and `aliases`. Give one to three
  exact C031 aliases as objects with `kind` and `raw`. Use `buyer`, `portal`
  or `publication`. A publication alias also needs its `bulletin`. All
  must identify one invitation in every supplied snapshot of its chain.
  Each requested lot gets one index, regardless of alias count. An optional
  positive integer `revision` pins an already effective historical view.
* `publications` holds one to eight full snapshots from the requested
  source. Each has a positive integer `revision`, a plain `citation`,
  `published_at`, `effective_at`, `previous`, `manifest`, `timelines` and
  `sha256`. Begin each invitation with null `previous` and any supported
  revision number. Then increase the number by one and both clocks strictly,
  citing the preceding `sha256` in `previous`. A publication may take effect
  later. Bind each reviewed snapshot with
  `pub["sha256"] = packs.publication_digest(pub)` before submitting the
  panel. This digest checks accidental changes. A caller who rewrites
  the whole history can also recompute it.
* `terms` needs the same `source_key` and a complete dated array of
  [C005 snapshots](../rights/README.md) for the publisher origin. Record
  the buyer as owner, the C041 role as class and scope the path to the
  resource. When no file URL exists, the reference source URL governs
  the checklist title. Include all applicable terms through delivery.

### Attach document evidence

Supply the [C041 manifest input](../manifest/README.md) with all invitation
lots and no `select`. Each reference needs an explicit lot assignment or
a supported shared C033 document. Supply approved reviews for links,
restrictions and verified copies. The [C048 diagnosis](../availability/README.md)
keeps office access, failures, withdrawals and unlocated references
separate. `missing` lists unresolved absent or failed items by lot and role,
including optional ones. Review each requirement. The result makes no
completeness guarantee.

For any verified file to enter a bundle, give one
[C047 document timeline](../versions/README.md) with `observations` and
optional `orders` in `timelines`. Omit `as_of` and all read requests.
The tool selects at publication time. All observations in a timeline must
share the identity and revision of that exact C041 document, including the
lot, role, native file and tenant. The locator's C041 checklist precedes
retrieval. Its reviews can omit attempts. The full publication must include
the verified receipt at the exact transfer completion second, with the same
URL and SHA-256 as the selected file. Use whole-second completion times.
A receipt alone can establish retrieval while current version stays unknown.
Every successful receipt and timeline observation at the same scoped URL
and capture instant must agree on the file digest. This check spans all
submitted publications, including those without timelines. Separate
tenants, invitations, lots and roles keep independent receipt histories.

A BOQ together with a corrigendum in one lot requires one current BOQ and
one order reference in this profile. Bind the C047 assertion to its applied
C035 order. Supply a C041 official-link-only reference labelled
`Corrigendum Add02`, using the actual order ID in place of `Add02` and its
exact receipt URL. The order must be effective, cite the correct predecessor
and select the new BOQ. When the URL changes, supply the earlier occurrence
in the new logical timeline as well. Multiple or unrelated orders alongside
a BOQ need separate review. Other amendment references retain their
explicit lot assignments. Automated interpretation of arbitrary clauses
and cross-publisher aliases is outside this profile.

### Interpret the index

* The header identifies the selected publication. `restarted` indicates
  a change of effective revision between the opening and generation
  clocks on a latest request. The complete newly effective snapshot wins.
  `current` lists the selected snapshot's checklist. `history` holds
  superseded or withdrawn entries and dated earlier revisions separately.
* `verified_retrieved` records a prior successful receipt.
  `verified_in_snapshot` additionally requires a selected version,
  supported [C042 role](../documents/README.md), eligible
  [C046 inspection](../inspection/README.md) and current availability in
  that snapshot. `verified_at_generation` and `verified_current` further
  require that snapshot to be effective at generation and delivery,
  respectively. They do not imply permission. If a newer publication
  takes effect after generation, the header is historical, the delivery
  eligibility flag is false, and the old links and archive are withheld.
* Both the pack terms and the original file's policies must allow metadata
  and title display for a named copy. Missing grants leave restricted rows.
  A correction with no display permission retains its opaque document
  and revision IDs and the publication number on a visible BOQ. The index
  withholds the correction name, citation and link. Its independently
  verified relationship to the BOQ still applies. The BOQ requires its own
  permissions for display and bundling.
  A link also needs link permission and an eligible issuer route.
  A ZIP member needs independent continuous mirror rights from capture,
  applicable retention rights, an unexpired transfer and affirmative
  generation and delivery checks. `delivery.eligible` concerns the archive
  only. Read `official_url` for the actual link. Treat the audit evidence
  as private. `expires_at` is a conservative upper bound using known
  policy and publication changes. The archive has no automatic deletion
  or enforcement mechanism.
* Only supported flat PDFs and simple spreadsheets are eligible. Formula,
  macro, external connection, unresolved role, unsafe inspection and
  conflict cases stay out. Readers do not certify file safety. The member
  names have independent ordinal prefixes and restricted characters.
  Handle issuer names and labels as untrusted text.

## Limits and regression checks

Use regular, unique-key UTF-8 JSON up to 4 MiB on disk and after standard
sorted-key serialization. Supply up to eight selected lots, revision
numbers through 100000, 128 checklist documents per publication, 24
timelines per publication and eight observations per timeline. The
upstream limits apply, including 512 KiB per copy, eight policy snapshots
and 64 rules per pack snapshot. Keep personal data, credentials, signed
URLs and unapproved material out of inputs. Only process independently
authorized offline copies. Never use production contents as synthetic
test evidence.

```sh
python3 -B -m unittest discover -s packs/tests -v
./tenderctl packs build --case P049.24 --out private/replacement
./tenderctl packs build --case C049.14 --out private/grants
./tenderctl packs build --case all --out private/replay
```

The default output root is `evidence/packs-build`. Individual cases
write `P049.nn/tender-pack-index.json` containing the synthetic input,
expected facts, decision, targeted rejection and serialized replay.
C049.14 selects both P049.14 and P049.15. Later pocket numbers select
the following P number. Existing reports cannot be overwritten.
