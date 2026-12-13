# Search a saved tender archive

`search.query(filters, cursor=None)` returns one page of historical observations.
The same function backs `./tenderctl search query --input FILE --out DIR`.
Use Python 3.11+ on POSIX with a trusted private directory. The reader makes
no requests. It checks the supplied bindings and dates. The caller verifies
the source, identity, transcription, permitted use and completeness of the
archive. Results cannot authenticate a publisher, establish live coverage
or authorize downloads or publication.

## Try the bundled public sample

Run from the repository root with a fresh output directory.

```sh
umask 077
mkdir -p private/search-example
python3 -B - <<'PY'
import json
from pathlib import Path
from search import query

archive = json.loads(Path("data/sample.json").read_bytes())
filters = dict(archive=archive, q="सहरसा", state="BR", limit=5)
first = query(filters)
print([(hit["reference"], hit["lot"], hit["deadline"]) for hit in first["items"]])
assert first["items"][0]["lot"] == "02"
with Path("private/search-example/input.json").open("x", encoding="utf-8") as out:
    json.dump(dict(filters=filters), out, ensure_ascii=False)
PY
./tenderctl search query --input private/search-example/input.json \
  --out private/search-example/results
```

Read `results/search-decision.json` under that directory. For another locally
approved [catalogue](../lib/catalogue.ts), load its JSON array instead. Supply
unique alphanumeric, underscore or hyphen IDs, printed references, checked
timestamps with offsets and public source URLs. Include the observed lots,
links, notes and ordered deadline corrections. An archive has one local edition
per lot. The local source key binds the buyer label and source URL. Each link
remains link-only. A cancellation or withdrawal stays labelled as such.
An unmarked entry has unknown lifecycle.

The [website](../lib/search.ts) runs a separate TypeScript search over this
same archive format. This Python reader uses the state and UT labels in
the bundled directory at its snapshot date. District and city names in
this input support text search only. Historical jurisdiction codes, reviewed
work classifications and document indexing permissions require the other
input format below.

## Search reviewed revisions

Use a batch of [index revisions](../indexing/README.md) with the exact
`source_key`, `tenant` and `selector`. The in-memory projection applies the
revision fence and withholds tombstones. Results are restricted to the requested
scope. The example uses synthetic observations. Keep all inputs and reports
private. Exclude credentials, restricted passages, personal data and signed URLs.

```python
from indexing.examples import row, find
from search import query

a = row(tender_id="TA", reference="Order/4", lifecycle="unknown",
        title="Drainage works", estimate_inr=4900000)
b = row(tender_id="TB", reference="Order/8", lifecycle="unknown",
        title="Drainage repairs", estimate_inr=None)
filters = find(a, revisions=[a, b], q="नाली", max_inr=5000000,
               include_unknown=True, limit=1)
first = query(filters)
assert first["total"] == 2
second = query(filters, first["next"])
assert second["items"][0]["estimate_inr"] is None
known = query(dict(filters, include_unknown=False))
assert known["total"] == known["omitted_unknown_lots"] == 1
```

* Set `min_inr` and `max_inr` in whole rupees, both inclusive. Missing values
  stay null. The default includes them for an unbounded search and excludes them
  when either bound applies. Set `include_unknown` explicitly to override this.
  `omitted_unknown_lots` counts otherwise matching lots removed by this choice.
* `close_from` includes the starting minute and `close_before` excludes the
  ending minute. Both use Indian civil time in YYYY-MM-DDTHH:MM format.
  An interval requires a printed time. Date-only and unstated times stay unknown.
* The default `view="archive"` excludes reviewed open lots. Use
  `view="observed_open"` on revisions to see only lots marked open at observation.
  Neither mode advances a lifecycle with the system clock.
* Use `state="BR"` or a typed state or UT key. A `district` such as
  `state:BR/district:D` matches an indexed work or delivery district and
  verified children. For `city` supply the exact typed city key and include
  `geography`, a list of [location evidence panels](../geocoder/README.md).
  The reader runs the geocoder and checks the invitation, reference, source,
  tenant, selector, current lot revision, evidence clock and any indexed
  districts. See [examples](examples.py) 5, 7 and 8. All place filters must
  match one site. An issuer office alone cannot meet them.
* Use a reviewed T3 `category` such as `electrical` or an ancestor such as
  `works`. Keep classifications and estimates attached to their own lot.
  Optional `role` and `access` apply to a single file. Supported access labels
  are `link_only`, `downloadable`, `index_text`, `restricted` and `unknown`.
  Only `index_text` permits page extracts. Preserve original evidence privately
  for review. A matched extract returns its text, document, page and citation.
* Supply `as_of` in UTC to seconds ending in Z to enable a three-point boost
  for a reviewed material amendment less than 24 hours old. Supply the UTC
  change time and citation as `extra.material_amended_at` and
  `extra.amendment_citation` on revision two or later. The change must fall
  between any known publication and the observation. A fetch never earns points.

## Read the ranking and continue a search

Omit `q` to browse. The `r3` profile requires every term on the same lot.
Double quotes require adjacent words in one field or passage. The search
preserves Hindi combining marks, folds Devanagari digits and applies a short
[alias list](rank.py). It has no general translation or stemming. Worksites
earn 12 points per term, lot titles seven, notice titles six, categories five,
passages four, aliases three, other notice metadata two and geocoded offices
one. Each distinct word or phrase scores once at its best match. See
`items[].evidence` and `items[].boost` for the explanations.

Numbered references use normalized group boundaries, including the N.I.T.
abbreviation. An ambiguous folded key requires matching printed separators.
An exact identifier earns 1,000 points. Set `approximate=True` to also see
supported procurement serials differing by one substituted digit. Such a
suggestion earns one point and carries `match="approximate"` and `exact=False`.
Always check the printed reference.

Ties use newest publication, tender ID and lot code. Each tender appears once
with its best lot and all matching lot codes. The `total` counts unique tenders
across the result. Facets count matching lots once per label. Their totals
can overlap. Missing labels contribute no inferred classifications.

Save the effective `filters` returned with a page, then reattach its original
`archive` or `revisions` and any `geography`. In CLI JSON supply the previous
`next` object as a sibling `cursor` of `filters`. Stop at null. The cursor
pins the selected lot keys, evidence digests, criteria and offset. Later
insertions wait for a fresh search. Changed or missing prior lots, filters or
offsets require a restart. This checksum checks consistency and supplies no
authentication. Keep cursors private.

## Limits and checks

Use a regular UTF-8 JSON file with distinct members. Both the file and the
canonical request including the cursor must fit 1 MiB. Allow room for about
68 bytes per lot in a cursor. Other limits include depth 18, 1,024 members
per collection, integer magnitudes below 10¹⁵, 1,024 catalogue lots, 64 lots
per catalogue tender, 256 input revisions, 16 location panels, 160 query
characters, 24 words and `limit` from 1 through 50 (default 12). The index
and geocoder limits also apply. Reports use private files and exclusive hard
links. Choose a new destination on every run.

`search.metrics.benchmark(filters, sample)` evaluates up to 32 supplied
queries, independently judged tender IDs or exact reference pairs. See
examples 21–23. The measures describe only that sample.

```sh
python3 -B -m unittest discover -s search/tests -v
./tenderctl search query --case C075.18 --out private/search-pair
./tenderctl search query --case all --out private/search-all
```

Each of P075.01–26 has its own receipt, expected facts, deliberate defect
and serialized replay. C075.18 includes both P075.18 and P075.19. Each later
C selector runs the next P number. Replay a saved receipt with
`search.proofs.replay(receipt["fixture"])` and compare with `receipt["decision"]`.
