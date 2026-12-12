# Inspect a public archive recording

Use this offline reader to check how far an approved listing can be read. It
accepts a restricted synthetic page format and a sequence of observations. It
cannot visit a publisher, fetch a file, submit a bid or grant access. Each job
gets a new process. The optional Chromium mode also creates a new browser,
context and temporary profile per authorized job.

## Try a sign-in boundary

Save this synthetic example as `private/wharf.json` in a private working directory.

```json
{
  "reviews": [{
    "source_key": "wharf-east", "revision": "review-1",
    "url": "https://wharf.example/public/archive",
    "listing": true, "extract": true, "retain": true,
    "limits": {"requests": 3, "timeout_ms": 3000, "memory_bytes": 8388608}
  }],
  "jobs": [{
    "id": "ropes", "source_key": "wharf-east",
    "url": "https://wharf.example/public/archive",
    "events": [
      {"at_ms": 5, "kind": "document", "html": "<main lang='en'><table aria-busy='true'/></main>"},
      {"at_ms": 60, "kind": "document", "html": "<main lang='en'><table aria-busy='false' data-complete='true'><tr><td>Ferry ropes</td></tr></table></main>"},
      {"at_ms": 80, "kind": "document", "html": "<main lang='en'><dialog open='' data-kind='sign-in'>Sign in for details</dialog></main>"},
      {"at_ms": 95, "kind": "click", "name": "view"}
    ]
  }]
}
```

Run from the project root on Linux with Python 3.11 or later.

```sh
./tenderctl render inspect --input private/wharf.json --out private/first
```

After exit code zero open `private/first/browser-observation.json`. The job has
`status` set to `paused`, reason `sign-in`, one public row and restricted details.
Only the first three events were processed. The admitted row remains visible in
the report. The paused job contributes zero completed runs to `success`. A null
count means that no populated, final listing was established. Never turn a
timeout, skeleton, missing control or partial table into a zero inventory.

To exercise the actual DOM with **already installed** Python Playwright and
Chromium, set `CHROMIUM_BIN` to the local executable if necessary.

```sh
CHROMIUM_BIN=/usr/bin/chromium ./tenderctl render inspect --browser --input private/wharf.json --out private/second
```

Chromium runs offline. A request handler supplies a fixed local shell at
`https://render.invalid/` from memory. The handler aborts other requests.
Service workers, browser permissions and downloads are disabled. Code creates
elements from validated data, reads rendered visibility and selections, and
closes only explicitly approved local notice or essential-consent dialogs.
No supplied markup is injected. Link targets stay outside the browser.
Challenge and sign-in frames stop the reader before rendering their content.
The reader does not run arbitrary pages, site scripts or user interactions.

Python callers can pass the same JSON object to `render.inspect(panel)` or
`render.inspect(panel, browser=True)`. Use a fresh output directory for every
input. Malformed recordings, conflicting grants and runtime failures can cause
a nonzero exit without a report. Treat all artifacts as private.

## Prepare the review

* Supply one trusted review per source key, including buyer and tenant in
  that identity. Use ASCII letters, digits, underscores and hyphens for IDs,
  up to 128 characters. Recheck the exact [source rights](../rights/README.md)
  for listing, internal extraction and retention at the time of use.
  Set the three flags from that review. All must be true. Set `url` to the
  exact static public HTTPS read route. Never configure a submission path.
  A different route or unreviewed source starts no worker.
* Optional `assets` and `links` are disjoint lists of exact, reviewed static
  HTTPS URLs on the listing origin. Include only allowed resource GETs and
  independently authorized public entry points. The reader strips the entire
  query from a detail href, then retains the base only on exact match.
  No link is opened. Use `"consent":"essential"` or `"dismiss_notice":true`
  only when explicitly reviewed for the source.
* Enter approved synthetic data only. The reader trusts the operator's route
  classifications and clock. It cannot authenticate a revision, discover
  omitted restrictions or sanitize secrets embedded in public cell text.
  Never supply credentials, signed URLs, real session material or restricted
  text. Trace header values and names are discarded. No raw DOM, headers or
  browser debugging output is written to the observation.
* This check records no live dispatch. A real collector would independently
  need the current [shared budget](../budget/README.md), [network
  policy](../network/README.md), source permissions and an isolated runtime.
  This command cannot supply those approvals.

## Record the page and actions

Every job has a unique `id`, the reviewed `source_key`, a static `url` and up
to 128 events with nondecreasing integer `at_ms` from zero through 86,400,000.
Use optional `controls` to require any of `year`, `date` and `locale`.

| Event kind | Additional fields and decision |
| --- | --- |
| `document` | `html` contains one XML-formatted `main` element. Each processed frame records its time, state and SHA-256 over its supplied UTF-8 markup. |
| `request` | `method` and `url`. Count the attempt, terminate on any method other than GET and block all unlisted assets. |
| `click`, `focus` | `name`. Allow only `view` as a recorded local read action. Stop before `submit`, `submit-bid` and every unsupported action. |
| `permission`, `download` | Supply `name` for a permission and `url` for a download. Withhold all permissions and block every unattended download. |
| `trace` | `headers` is a synthetic string map. Only the redaction event is retained. |
| `memory` | `bytes` is a recorded usage sample. Exceeding the page ceiling terminates the job. |

Use a `main` region with a two-letter `lang` or language and region such as
`hi-IN`. Supply one active `table` containing `tr` rows, optionally in `tbody`.
Use plain `td` cells or a single `a` child. Hidden, inert and
`aria-hidden="true"` elements are excluded. Use `aria-busy="false"` and
`data-complete="true"` together when final. Only one populated frame can be
admitted. A replacement listing marks the observation partial.

A `select` directly under `main` needs a supported `name` and one explicitly
selected `option` with a `value`. Use a four-digit year, a YYYY-MM-DD string or
the exact document locale. An open `dialog` with `data-kind` equal to
`challenge` or `sign-in` stops reading even when a table coexists in the
same frame. Unknown open dialogs also pause the job. For `notice` and
`consent`, the sole visible button must be `type="button"` with `value` equal
to `dismiss` and `essential`, respectively. The corresponding review must
allow it. Use explicit empty values on XML boolean attributes, such as
`open=""`. Scripts, CSS, arbitrary attributes and DTDs are unsupported.

## Interpret limits and release decisions

The input cap is 4 MiB with 1–64 jobs. Each document is limited to 256 KiB
and 4,096 elements. The optional review `limits` object accepts positive
integers. The request budget starts with the main read and includes blocked
resource attempts. It defaults to 16 with a maximum of 64. The deadline
defaults to 3,000 ms with a maximum of 10,000 ms. The session checks elapsed
recording time and a monotonic clock. A separate parent watchdog allows up
to two extra seconds for process startup and cleanup, or 15 with Chromium.

The default page ceiling is 8 MiB with a maximum of 64 MiB. It applies to
cumulative markup bytes, recorded memory samples and, in Chromium mode,
sampled JavaScript heap and backing storage. The standard reader also has a
192 MiB process address-space limit. Chromium sets a 64 MiB old-space limit.
These limits do not bound the entire browser's native resident memory.
Use OS-level isolation for any deployment requiring a total process-tree cap.

To compare a proposed replacement feed, add `release` with `source_key`,
`revision`, `url`, `feed`, `approved` and `samples`. Supply the reviewed feed
URL and a map from each in-scope job ID to its independently observed feed
rows. Each row has a `cells` array and a nullable `href`. Check
`retirement.eligible` for the matching revision and route. It requires
explicit feed approval and a nonempty, exact sample covering all jobs for
that source with every render complete. A decision changes no configuration.

## Run regressions

```sh
./tenderctl render inspect --case C017.10 --out private/pair
./tenderctl render inspect --case P017.11 --out private/one
./tenderctl render inspect --case all --out private/all
python3 -B -m unittest discover -s render/tests
RENDER_CHROMIUM_TEST=1 CHROMIUM_BIN=/usr/bin/chromium python3 -B -m unittest discover -s render/tests
```

C017.10 runs P017.10 and P017.11. Subsequent pocket numbers select the next
original case through P017.26. Each original recording produces one
`evidence/render-inspect/P017.nn/browser-observation.json` by default.
The proof checks fixed expected facts, a fresh replay and a deliberate
defect. The optional browser suite compares observed DOM results with
recording results. Neither test grants operational permission.
