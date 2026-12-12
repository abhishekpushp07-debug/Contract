# Inspect district and municipal notices offline

Use this offline reader to find the Notices section, distinguish the tender
category from recruitment and inspect dated rows on the linked archive page.
For independently cited registers, use [board mode](#inspect-cited-boards)
to keep bilingual titles, separate municipalities, follow supplied detail
tables and audit the declarations against a manually verified sample.
Supply approved public HTML and independent official directory citations.
The command makes no requests. It grants no collection or publication rights.
It cannot establish live coverage, recover missing captures or determine a
legal submission deadline.

## Try a local example

Run from the repository root with Python 3.11+ on Linux. This example uses
invented district pages under a reserved domain. Use a fresh destination.

~~~sh
umask 077
mkdir -p private/district
python3 -B - <<'PY'
import json
from pathlib import Path
from district.fixtures import page

home = "https://board.example/north/"
menu = """<nav><ul><li><a href="#">Notices</a><ul>
  <li><a href="jobs/">Recruitment</a></li>
  <li><a href="tenders/">Tenders</a></li>
</ul></li></ul></nav>"""
current = '<h1>Tenders</h1><a href="/north/past-notices/tenders/">Archive</a>'
past = """<table><tr><th>Title</th><th>End Date</th></tr>
  <tr><td>विद्यालय की मरम्मत</td><td>15/04/2026</td></tr></table>"""
pages = [page(home, menu), page(home + "tenders/", current),
         page(home + "past-notices/tenders/", past)]
with Path("private/district/panel.json").open("x", encoding="utf-8") as output:
    json.dump(dict(pages=pages), output)
PY
./tenderctl district inspect --input private/district/panel.json --out private/district/result
~~~

Open `private/district/result/district-notice.json`. The Notices menu has a
null URL because `#` only groups links. Its third anchor selects Tenders.
The second page points to the third, whose first archive item preserves
“विद्यालय की मरम्मत” and the printed date. Its normalized end date is
2026-04-15, earlier than the synthetic observation on May 3. In Python,
`from district import inspect` and `inspect({"pages": pages})` give the same report.

## Supply navigation pages

Use a regular UTF-8 JSON file of at most 2 MiB with a single `pages` array.
Put the reviewed district home first and add up to 15 targets in any order.
Keep the input and results in a private directory on a local filesystem
supporting hard links. Each report is written once with owner-only access.
The CLI refuses symlink paths and duplicate JSON keys. A nonzero exit means
the inspection or write failed. After a partial batch, use a new destination.

* Each page is an [adapter listing capture](../adapter/README.md) with an
  additional `"access": "public"` declaration. Supply `identity`, `request` and
  `capture`, including the exact HTTPS URL, source key, `text/html` MIME, padded
  base64 bytes and separate observed, fetched and processed UTC clocks. The
  optional lower `max_bytes` and `budget_ms` apply per page. The defaults are
  512 KiB and 1000 ms. Parsing uses cooperative checks, up to 5000 ms.
* Use the same buyer, source ID, tenant, selector and origin throughout.
  Every page needs its own [official citation](../sources/onboarding.md).
  For an uncaptured target, add a matching official entry for its exact URL
  to the referring page's `identity.links`. A failed or restricted capture
  blocks that fallback. The example helper invents citations and clocks.
  Use it only to construct synthetic examples. Check real evidence and
  authorization independently. Exclude credentials, signed URLs, personal
  data and restricted content.
* Include explicit end tags around menu items, links and table cells.
  Navigation uses visible anchor text, including text in spans and nested
  list menus. The reader handles common English, Hindi and Marathi labels
  and same-role translations separated by a slash. It folds case and
  whitespace for matching while keeping the decoded source text.
  Duplicate class attributes combine for visibility checks. Explicit
  hiding, inert subtrees and common login challenges are screened.
  No stylesheets or scripts run. Check custom styles and dynamic menus
  independently. This static parser cannot certify browser visibility.
* Only canonical same-origin static HTTPS destinations can qualify. The
  [network parser](../network/README.md) checks each original locator
  before resolution. Base overrides, query strings, dot segments,
  protocol-relative URLs and off-site destinations cannot supply routes.
  An absent href or `#` on a parent Notices control can establish a menu.
  A child still needs its own citation. Conflicting destinations stay
  unresolved. Menu ancestry, explicit section and navigation labels,
  heading levels and destination path terms can rule out a competing
  category such as Recruitment. A peer heading or the end of its container
  closes a heading's scope. Unresolved ARIA label references hold the link.
  These checks cover recognized labels. Verify unfamiliar layouts manually.
* Supply one flat archive table with a header row of `th` cells and
  complete `td` rows. Include Title and End Date. Start Date, Description,
  File and Status are optional. File text is preserved. Attachment URLs
  and contents are handled separately in board mode. Limits per page include
  1024 anchors, 96 nested elements, 24000 tags and 4096 table cells.
  A dated table accepts up to 32 columns and 256 data rows.

## Read the navigation result

Check `status` and `warnings` after a successful command. A held report has
no resolved Notices section. Partial means the section was found but some
captures failed. Parsed describes the supplied pages only. Check each of
`notices`, `tender` and `archive` separately. Null routes and missing rows
cannot establish absence. An uncaptured archive has a warning and no items.

One-based page and anchor positions connect routes to `pages`, which keeps
the source scope, citation, capture digest, clocks and decoded anchor labels.
`target_page` identifies a supplied destination. Rejected link locators are
withheld. Unknown labels stay unresolved. Each `archive.items` record gives
its original table, row, column labels, values and observation reference.
The reader compares YYYY-MM-DD or DD/MM/YYYY dates with the archive
observation's UTC calendar day. `expired` is true only for an earlier printed
end date with no conflicting start date or status. A missing or invalid
date, same-day or future end, or unfamiliar status leaves it null with a
warning. A printed end date may refer to display on the board.

## Inspect cited boards

For saved register tables, use a separate `boards` input. Each channel
starts with an independently cited register. A board can contain current,
archive and detail pages. Keep the navigation report with the original
captures to document how the routes were found. The board reader accepts
the operator's route and channel labels and cannot verify their history.

This synthetic example has one Hindi invitation, its English title and a
file table on a second page. Run in the repository root.

~~~sh
umask 077
mkdir -p private/district
python3 -B - <<'PY'
import json
from pathlib import Path
from district.fixtures import page

listing = """<table>
<tr><th>Hindi Title</th><th>English Title</th><th>To</th><th>Details</th></tr>
<tr><td>अल्पकालीन निविदा आमंत्रण</td><td>Short-term tender for books</td>
<td>30 November</td><td><a href="/notice/88/">Details</a></td></tr>
</table>"""
detail = """<main><table><tr><th>Title</th><th>File</th></tr>
<tr><td>Annexure A</td><td><a href="list.pdf">View</a></td></tr></table></main>"""
pages = [dict(page("https://board.example/tenders/", listing), route="current"),
         dict(page("https://board.example/notice/88/", detail), route="detail")]
panel = dict(boards=[dict(channel="district", pages=pages)])
with Path("private/district/boards.json").open("x", encoding="utf-8") as output:
    json.dump(panel, output)
PY
./tenderctl district inspect --input private/district/boards.json --out private/district/boards-run
~~~

In `boards-run/district-notice.json`, the first board has one invitation.
Its single appearance preserves both titles, a null deadline and the
annexure URL resolved against page 2. `file_state` is `references_only`.
A title alone or unresolved link gives `pending`. The reader always leaves
`files_complete` false. In Python, `district.inspect(panel)` takes the same input.

### Board inputs and limits

* Supply 1–8 boards with `channel` set to `district` or `municipal`. Give
  each a distinct reviewed source key. In each board supply 1–16
  `pages` with a common buyer, source ID, selector, tenant and origin.
  Use the public adapter input described above, adding `route` equal to
  `current`, `archive` or `detail`. Supply the listing operation even for a
  detail table containing a list of files. Page URLs must be distinct
  within the board. The 2 MiB CLI limit applies to the entire input.
* Supply static, flat tables with explicit tags and one header row.
  Each listing row needs a nonblank Title, Hindi Title or English Title.
  The last two labels establish the language. A generic title keeps its
  original text and leaves its language unspecified. Start Date, End Date,
  From and To are display strings. A display date never establishes a
  submission deadline. The report retains unknown columns with warnings.
* Public same-origin PDF pointers can be recorded directly from their
  row. For S3WaaS, add an exact official citation in the listing or detail
  page's `identity.links` using the same buyer, source, selector and tenant
  as the referring page. The reader matches the original anchor digest
  against the cited URL. The only supported external pattern is
  `https://cdn.s3waas.gov.in/s3<32 lowercase hex digits>/uploads/...pdf`.
  This checks an association in the supplied evidence. It says nothing
  about current availability or rights to the document.
* For a secondary page, provide an exact directory citation or a supplied
  public detail capture. Link to a same-origin static route in a title or
  Details cell. File cells also support anchors labelled Details or View
  details. Include File, Document or Annexure columns in the linked table.
  One hop is supported. If multiple rows point to the same page, the
  report holds its attachments for review. Uncited, unsupported and
  restricted links stay unresolved without exporting their destinations.
* Optional `documents` hold up to 128 local PDFs per board. Each needs
  `page` (the one-based page containing the anchor), the exact resolved
  `url`, `access` equal to `public`, padded standard `body_b64` and a lowercase
  hex `sha256`. Each document must match a single reference on that page.
  The reader checks a PDF header and end marker, the 256 KiB limit and
  the full byte digest. It does no PDF rendering, OCR or validation of
  internal PDF structure.
* Supply optional `transcripts` on each document for reviewed page text.
  For example, `[{"kind":"scan","page":2,"text":"NIT 04/26"}]` cites PDF
  page 2. Use `kind` equal to `cover` for page 1 to extract a named office
  line ending in Cell, Office, Division or Department. Each input may
  have 32 distinct pages of at most 8192 characters each, up to 64 facts.
  Verify the page and reading against the original separately. The
  report cites the supplied page, PDF hash, transcript hash and printed
  match. Conflicting readings leave the corresponding field null.
* Optional `sample` takes up to 128 independently verified records per
  board. An example is
  `{"id":"row-9","route":"archive","title_fragment":"books","start":"01/03/2026","end":"20/03/2026","links":1}`.
  Use a unique ID, exact displayed dates and count of accepted file
  references. The title comparison folds whitespace and case. The audit
  requires a one-to-one correspondence. Results distinguish matched,
  missing, ambiguous and unassessed when the route did not parse.
  Missing means absent from the supplied parsed evidence only.

### Read board results

Inspect each board's status, warnings and nulls. Held means no listing rows
were recovered. Partial means some captures failed. Parsed covers only
supplied material. The one-based page, table, row, column and anchor
coordinates connect each appearance to the retained page metadata.
Invitation results are canonical IDs for recognized invitation wording.
Rules prioritize exclusions such as employment, auction, result and
revision terms over positive title matches. Hindi and English rules are
limited. Check unfamiliar wording and conflicting translations manually.
Confidence counts describe these rules, with pending rows kept visible.
They do not estimate accuracy, current bidding status or live coverage.

One canonical notice may retain two appearances on different pages
within a board. Linking requires a single matching PDF digest, equal
display dates including missing dates, no unresolved links and compatible
roles. Two language editions require explicit Hindi and English labels.
Current and archive entries with a shared language require the same
printed title in that language. Archive movement requires a later
observation. Review common forms and reused files independently.
Identical titles and dates alone leave separate records. IDs describe
this input panel and may change when evidence changes.

## Replay all 26 examples

~~~sh
./tenderctl district inspect --case all --out private/district/proofs
python3 -B -m unittest discover -s district/tests
~~~

Use P026.01 through P026.26 individually or C026.01 through C026.25.
C026.06 runs both title examples, P026.06 and P026.07. Subsequent C
selectors run the next numbered P example. Each proof checks independent
expected facts, replays a fresh input and rejects a specific altered
decision or loss of evidence. The default case destination is
`evidence/district-inspect/P026.nn/district-notice.json`. Synthetic examples
include a small two-page PDF with a raster NIT label and a supplied
transcription. They offer no evidence of field recovery.
