# Inspect a saved district notice board

Use this offline reader to find the Notices section, distinguish the tender
category from recruitment and inspect dated rows on the linked archive page.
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

## Supply your own saved pages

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
  and contents are outside this inspection. Limits per page include
  1024 anchors, 96 nested elements, 24000 tags and 4096 table cells.
  A dated table accepts up to 32 columns and 256 data rows.

## Read the result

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

## Replay the three examples

~~~sh
./tenderctl district inspect --case all --out private/district/proofs
python3 -B -m unittest discover -s district/tests
~~~

`all` covers only P026.01 through P026.03. C026.01 through C026.03 select
the same cases individually. The default case destination is
`evidence/district-inspect/P026.nn/district-notice.json`. Each example checks
fixed expected facts, repeats from the same input and detects removal of its
section, tender route or archive items while retaining the source fixture.
