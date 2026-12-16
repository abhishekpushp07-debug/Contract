# Reusing these tenders from another website

This is for sites that keep their own records (projects, towers, flats) and want to point at a tender here instead of copying it. Use whatever host this site runs on. Never write the domain into your data: keep it in one setting, because it may change.

## Stable ids

Every tender has an `id`. It is the only thing you need to store.

- GePNIC portals: `gepnic-<portal code>-<tenderId>`, for example `gepnic-demo-2026_DEMO_100002_1`. The portal code and the portal's own tender id are both part of it.
- Bihar: `bihar-<current tender id>`.
- Reviewed sample tenders: the printed slug, for example `bsbccl-nit04-2026`.
- An id uses only letters, digits, `.`, `_` and `-`, at most 128 characters.

An id does not change while the tender is listed. The `aliases` of a tender (the portal's own id, the printed reference) are only extra search words. You cannot read a tender by alias, so store the `id`, never an alias.

A tender has one or more lots. A lot id is unique inside its tender only, so a lot is named by the pair (tender id, lot id). A notice-level tender has one lot, usually `notice`. Read one lot with `GET /api/v1/tenders/{id}?lot=<lot id>`.

## Attach by reference

Store the reference, not the record: the tender id, the lot id if you mean one lot, and the date you attached it. One tender can be attached to as many of your own projects, towers or flats as you like. Each attachment is your own row.

```json
{
  "projects": [
    {
      "name": "Tower A",
      "tenders": [
        {"tender": "gepnic-demo-2026_DEMO_100002_1", "lot": "notice", "attached": "2026-12-15"},
        {"tender": "bsbccl-nit04-2026", "lot": "02", "attached": "2026-12-15"}
      ]
    }
  ],
  "flats": [
    {"name": "A-101", "tenders": [{"tender": "bsbccl-nit04-2026", "lot": "02", "attached": "2026-12-16"}]}
  ]
}
```

Never treat a copy of the tender as the truth. Deadlines, amendments and values change. Show what you last read, say when you read it, and re-read by id when it matters.

## Refresh

Read one tender: `GET /api/v1/tenders/{id}`. Send the `ETag` you got last time as `If-None-Match`; an unchanged tender answers `304` with no body. This read is public and has CORS, so a web page may call it directly.

Read many at once: `GET /api/v1/tenders?ids=a,b,c`. The parameter is `ids`, a comma-separated list of tender ids. At most 100 ids, each matching the id rules above, and the whole value at most 13000 characters; otherwise the answer is `400`. Answers come 12 tenders per page with a `total` and a `next` cursor; send `next` back as `cursor` with the same `ids` to read on. Each item is the whole tender, with `matchedLotId` set to the lot that matched. Because it names saved selections, this read is private: it is sent `Cache-Control: private, no-store` and never answers `304`. It carries the same CORS headers as every read, so a web page or your server may call it.

When a tender is no longer listed, it has closed or was withdrawn. The API says so by absence, with no reason attached:

- `GET /api/v1/tenders/{id}` answers `404` (`Unknown tender in this archive`). A `404` for `?lot=` with a known tender (`Unknown lot in this invitation`) means that lot is gone.
- In `?ids=` the id is left out of `items` and `total`. Compare what you asked for with what came back.

In live mode a lot is served only until its deadline, and a withdrawn or cancelled lot has no deadline, so a closed tender disappears at once. In the reviewed sample, closed and withdrawn tenders stay readable and show `status` on the lot. Treat a `404` or a missing id as "closed or withdrawn": keep your own attachment, mark it closed with the date you noticed, and stop refreshing it. The API cannot tell you which of the two it was, or exactly when.

## Bulk

`GET /api/v1/export?format=csv` or `format=ndjson` downloads the open tenders that match the same filters as the search (`state`, `district`, `buyer` and others), one row per lot. `q`, `ids` and paging are refused. See the README for the columns.

## Subscribe

`GET /api/v1/feed?format=atom` (plus the export's filters, for example `state=Bihar` or `buyer=...`) is an Atom feed of the 50 newest tenders for that selection. Poll it with `If-None-Match` and the last `ETag`; a `304` means nothing changed. An entry's `<id>` is `urn:contract:tender:{id}` and equals the stable tender id: attach by that id (see above), not by the entry link. The feed's own id carries no host, so it survives a domain move.

## Show a tender on your page

Attach the tender by id (see above), then either render the card yourself from `GET /api/v1/tenders/{id}/card` (JSON: `title`, `buyer`, `closes`, `estimate`, `permalink`, `checked` and more; a `null` field means not published, show nothing or your own wording; an estimate the portal printed as less than ₹100, such as the ₹1 placeholder of an RFP or an empanelment, is `null` too, and the lot's notes say what the portal showed), or fetch `GET /api/v1/tenders/{id}/card?format=html` on your server and insert the fragment. The fragment is static, escaped and script-free, with inline styles only; still serve it inside your own page's Content-Security-Policy. `?lot=<lot id>` picks a lot (default: the first). Where `attribution` is not `null`, keep the GeoNames credit visible (the HTML card includes it).

Example: one tender, `gepnic-xyz-123`, attached to a project, a tower and a flat of yours. Store `{tender id, lot id, date attached}` on each of the three records. Each page asks `/api/v1/tenders/gepnic-xyz-123/card?format=html` and shows the same card, with the same permalink back to this site; when the tender is later refreshed, all three show the new deadline. A `404` means the tender is closed or withdrawn: hide the card.

## Schema and manifest

- `/schema/tender-v1.json` is a JSON Schema (draft 2020-12) of one tender as `GET /api/v1/tenders/{id}` returns it. It is closed: an unknown property is a change of version, and the file name carries the version.
- `GET /api/v1/manifest` says what the current data is: the schema location, `schemaVersion`, `site` (`{ name, url }`: the site's name and its canonical URL, `null` when none is configured), `asOf`, the `edition` (digest, source, `generatedAt` when known, and `refresh`: `ok`, `stale` or `failed`; `null` for the pinned archive), the counts of tenders, lots and states, the endpoints, the id rules and the attribution. It takes no parameters and supports `ETag`, so poll it cheaply and refresh your attachments when `edition.digest` changes. The manifest names the site and its canonical URL; never store the host, store the id: the address may change, tender and lot ids do not.
- `GET /api/v1/completeness` counts the open lots that carry a district, an estimate, an EMD and published documents, per state and for the top 30 central buyers (buyers published on etenders.gov.in, eprocure.gov.in or coalindiatenders.nic.in, other than the Municipal Corporation of Delhi, and the reviewed national departments), plus totals; it takes no parameters and supports `ETag`. Percentages are yours to compute from the counts.

## Attribution and licence

Where a district was worked out from a PIN code, the area names come from [GeoNames](https://www.geonames.org/) postal codes, licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit them wherever you show or pass on such a district: "District areas from PIN codes: GeoNames (CC BY 4.0)". The tender's `notes` say when a state or district has this basis. Exports repeat the credit in `X-Attribution`, and the manifest lists it under `attribution`. Tender text and documents belong to their issuers; follow the links to the source for the documents themselves.

Where a Bihar district was worked out from the issuing urban local body (a nagar nigam, nagar parishad or nagar panchayat), the body-to-district list comes from the English Wikipedia page [List of urban local bodies in Bihar](https://en.wikipedia.org/wiki/List_of_urban_local_bodies_in_Bihar), licensed [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/); the list was adapted (names normalised, districts mapped to this site's labels). The tender's note says when a district has this basis.

A few Bihar institutions have a single campus (the Indira Gandhi Institute of Medical Sciences and Chanakya National Law University, both in Patna). When neither the title nor the issuing office names a district, their tenders take the campus's district, and the note says so ("the issuing body … has one campus, in Patna district"). A body with premises in more than one district is never given one this way.

Where a district was worked out from the issuing local body in West Bengal (a municipality or municipal corporation), or from a municipal corporation of Maharashtra, West Bengal or elsewhere whose name holds no district, the lists come from the English Wikipedia pages [List of cities and towns in West Bengal](https://en.wikipedia.org/wiki/List_of_cities_and_towns_in_West_Bengal) (revision 1384032007) and [List of municipal corporations in India](https://en.wikipedia.org/wiki/List_of_municipal_corporations_in_India) (revision 1391624147), licensed [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/); the lists were adapted (names normalised, districts mapped to this site's labels). The tender's note says when a district has this basis.
