# Review attachment links from saved tender pages

`locators.resolve(panel)` replays the history of one document in one lot. It
reads approved local extracts and reviewed file observations. It never contacts
a publisher, requests a new URL, starts a session or grants permission to
retrieve, download or publish anything. A refresh here means inspecting the
next saved public section at the same verified tender page.

## Reproduce an expiry and recovery

Use Python 3.11+ with a time-zone database and a fresh private directory.
This example creates synthetic local inputs. Both observations use the same
BOQ file ID, role and CSV bytes under different temporary links.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from locators import resolve
from locators.fixtures import materialize, renewal

panel = materialize(renewal())
expired = dict(panel, as_of="2026-04-06T12:30:00Z", history=panel["history"][:1])
assert resolve(expired)["access_state"] == "expired"
assert resolve(panel)["refreshes"][0]["recovered"]
with Path("private/renewal.json").open("x", encoding="utf-8") as out:
    json.dump(panel, out)
PY
./tenderctl locators resolve --input private/renewal.json --out private/recovered
```

Read `private/recovered/document-locators.json`. The cursor moves to page 2,
locator 2 has a verified copy and there is one file version. `landing.url`
points back to the stable official page. `refreshes` records the expired
locator, the new page evidence and the match. `health` includes the removed
historical locator. A later capture with different bytes starts a new version
and cannot establish recovery of the earlier bytes. `validate(panel, decision)`
compares a report with a fresh replay, including all source bindings.

## Supply a local panel

* `manifest` is a [document checklist input](../manifest/README.md). Specify
  the exact printed `lot`, `document_id` and `revision_id` from discovery.
  Use an active lot and a current, located document with a recognized role.
  In this layout the document URL is a stable record for that file. The
  checklist must have a detail reference for the document with exactly one
  distinct official detail URL. Give that URL as `entry`.
* `policy` uses the [network grant format](../network/README.md). Its
  `source` is the full checklist source key. Supply canonical HTTPS
  `public_paths` as a list of independently reviewed, safe-to-display
  absolute URLs without queries. Include the entry and any effective base.
  Every listed path requires a matching grant. An unknown path, signed
  query, session link or unverified access cannot expose a direct URL.
  Only the exact printed `lot` query value can be reproduced. Keep every
  other query value private. Review each redirect separately.
* `as_of` is the reporting clock. Supply `history` ordered by observed time.
  Each element contains a `detail` [adapter panel](../adapter/README.md)
  with a required SHA-256 and a `probes` array, which may be empty. Supply
  the same profile, tenant, selector, official ID, entry URL and official
  citation coverage on every observation. Use UTC timestamps to seconds
  with Z, except for the local expiry. Observation and fetch clocks must
  match. Each page must follow the previous page and its probes. The first
  page must cover the checklist evidence, review and prior attempts.

The supported `text/html` representation is a complete, well-formed UTF-8
attachment section in this restricted XML layout. The saved issuer extract
must contain exactly one section for the selected lot and document.

```xml
<section id="HAR-071" lot="1" role="boq"
         record="https://board.example/east/tenders/catalogue/boq"
         visibility="public" complete="yes">
  <base href="https://board.example/east/tenders/"/>
  <a file="B-22" label="BOQ" href="docs/boq.pdf?lot=1"
     expires="2026-04-06T18:00:00+05:30">View bill</a>
</section>
```

Use the exact `financial_year` and `round` attributes if present in the
checklist. Optional `amendment` identifies a published change. The optional
first `base` must resolve to a reviewed same-origin URL. Relative links
otherwise resolve against the entry. Preserve path case, XML-escape query
separators and supply a separate plain-text `label` and anchor text. Avoid
markup and query syntax in text. The first page establishes the issuer's
`file` identifier. Mirrors and subsequent observations must retain that
identifier and the same scoped role and record. Only a complete subsequent
section can show a removed anchor. Ambiguous sections, duplicate targets,
DTD declarations and nested markup fail closed.

Specify `session="yes"` or `once="yes"` where declared. A local expiry needs
an explicit numeric UTC offset. Expiry takes effect at the declared second.
An opaque query with no supported expiry gives unknown lifetime. A verified
one-time link is spent. The resolver never infers a validity period from a
signature or tests access. A live status describes a saved verification
within the supplied timeline. It cannot guarantee current availability.

## Bind an existing verification

Use at most one probe per anchor per page. Only a checklist entry reviewed
for a copy can accept a probe. Independently review the exact target and
every hop for this observation. A network grant alone establishes no rights.

* Include one-based `ordinal`, `page_sha256`, UTC `at`, and a plain
  `citation` for the reviewed observation. Provide `redirects` in order,
  each with integer `status` and the original `location`. Include
  `start_sha256` and `end_sha256` as lowercase SHA-256 digests of the
  UTF-8 absolute first and last addresses, including exact private queries.
  Use the C014 parsed origin plus resource. Omit default ports and retain
  original path case. Redirect loops, unapproved hops and stale checks fail.
* `outcome` is `failed`, `sign_in` or `file`. A sign-in screen gives a
  restricted result with no file. For a file only, supply `copy` containing
  `complete: true`, positive byte `length`, lowercase `sha256`, padded
  `body_b64` and `format` of `csv` or `pdf`. The reader checks length,
  digest and a minimal file envelope. CSV must be UTF-8 with a comma and
  no NUL or less-than sign. PDF requires a PDF header and EOF marker.
  Other formats, including Excel links, can be tracked without a file probe.
* `events` retains observation-specific verification, first sighting and
  last successful verification. A failed retry leaves the last success
  intact. Page references and anchor ordinals locate the original evidence.
  Locator numbers are local to the replay. A refresh can match only a new
  verified locator with the same file digest as a previously verified
  expired locator in the preceding section.

## Limits and checks

Independently verify publisher authenticity, public status, full section
coverage, clocks, file identity, access rights and safe metadata. Keep inputs
and reports private. Never supply credentials or sign-in data. Treat temporary
addresses as confidential even in base64. Use only authorized local evidence
or synthetic values. Only mark paths public if they are permanent and free
of private material. Keep IDs, citations, amendment names, labels and paths
free of secrets and personal data. The replay checks consistency of supplied
facts. It cannot independently authenticate a source or inspect arbitrary
file content.

Use unique-member UTF-8 JSON, at most 4 MiB on disk and after regular
sorted-key serialization. Limits include 32 pages, 32 mirrors per section,
512 history events including removals, 128 grants, 128
public paths, 16 fields per query, 256 distinct transient values including
decoded forms, and 512 KiB per capture or file. Upstream policy, adapter and
checklist limits also apply. Use a trusted private POSIX directory with hard
link support. Concurrent writers cannot replace an existing report.

```sh
python3 -B -m unittest discover -s locators/tests
./tenderctl locators resolve --case C043.02 --out private/pair
./tenderctl locators resolve --case P043.25 --out private/check
./tenderctl locators resolve --case all --out private/all
```

The default output root is `evidence/locators-resolve`. Each
`P043.nn/document-locators.json` contains a replayable synthetic fixture
specification, input digest, asserted facts, decision, targeted rejection
and replay result. Temporary query values are generated in memory by
`materialize` and excluded from the saved fixture. C043.02 runs P043.02 and
P043.03 together. C043.03 through C043.25 run P043.04 through P043.26.
