# Search by the place of work or delivery

`geocoder.assign_locations(tender_evidence)` reads one local invitation and a dated reference directory. It returns a detached private decision for the current lots. Python 3.11+, the standard library and IANA time zone data are sufficient. The CLI uses POSIX directory descriptors and hard links.

The caller verifies the authority, access, release completeness, extractions, names, page references and review decisions. The function checks supplied evidence for consistency. It cannot authenticate the issuer, establish live coverage, issue alerts or grant download or publication rights. Keep the extracts and results private. Exclude credentials, personal information and restricted material.

## Try a district and city search

Run from the repository root with a fresh private destination. This example uses a synthetic invitation and illustrative keys. The regression test also reads the two NIT-04 lot districts and citations from the local catalogue in `data/sample.json`.

```sh
umask 077
mkdir -p evidence/geocoder-demo
python3 -B - <<'PY'
import json
from pathlib import Path
from geocoder import assign_locations
from geocoder.examples import panel, page, query, unit

request = panel(unit("01", work_district="Darbhanga", buyer_office="City Patna"),
                unit("02", work_district="Saharsa"), reference="NIT-04/2026-27")
request["pages"] = [page("work_district", "Darbhanga", 1, "01"),
                    page("work_district", "Saharsa", 1, "02")]
request["queries"] = [query("state:BR/district:DB"), query("state:BR/city:DB"),
                      query("state:BR/district:SH"), query("state:BR/city:PT", "issuer")]
decision = assign_locations(request)
assert [x["lots"] for x in decision["results"]] == [["01"], [], ["02"], ["01"]]
with Path("evidence/geocoder-demo/input.json").open("x", encoding="utf-8") as stream:
    json.dump(request, stream, ensure_ascii=False, sort_keys=True)
PY
./tenderctl geocoder assign-locations --input evidence/geocoder-demo/input.json --out evidence/geocoder-demo
```

Open `evidence/geocoder-demo/geocoder-decision.json`. The `results` list follows the supplied query order. Each result carries distinct printed lot codes and the IDs of matching `locations`. For each location, follow the assertion IDs into `assertions` to read the raw text, page when supplied, citation, revision and event. The event keys index the issuer receipts in `evidence`. The original field history remains in `lots`, including replaced values and withdrawn lots.

## Prepare another invitation

* Provide `invitation` with a [lot delivery and events](../lots/README.md). Keep printed codes including leading zeroes. Events must identify the same invitation, tenant, source and selector. A corrigendum replaces just the fields listed in its paired before and after values. To add a site to a list, supply the complete updated list. The current list cites the revising event. The older list and citation remain in history. Date lookups use the original issue day of each lot.
* Provide `atlas` with the same tenant and a [reference snapshot](../gazetteer/README.md) containing its own reference source, releases and optional edition pin. Omit snapshot queries. Use typed keys and keep distinct levels even for identical names. The importer checks the release, dates, aliases, parent paths, verification and boundary reviews. The [lot location reader](../site_roles/README.md) uses a projection of that edition containing states, UTs, districts and their direct cities, municipalities and towns. The full dated lookup must also support each match. An explicitly named village, subdivision, subdistrict or block may resolve in the full edition when absent from the projection. A block needs district context. Unsupported layouts remain on review.
* Supply optional `features` in the lot reader's format, with dated verified targets in the projected directory. A building such as `Darbhanga House in New Delhi` requires its own register entry and compatible context. Unknown buildings never match from a word in their name.
* Optional `pages` rows contain `lot`, `event`, `field`, `raw` and a positive integer `page` up to 100000. Use `worksites` for a list element, `title` for a title, or the exact key in `extra` for other fields. The event and full raw field must agree with the current citation. Supply one pointer per cited value. This reader does no document parsing.

### Source fields and roles

Use reviewed location values such as `City Patna`, `District Darbhanga` or `Village Rampur, District Gaya`. Whole names and dated aliases are compared with case and whitespace folding. The original text is preserved. The table describes the most common fields. Except for the title and the worksites list, these are keys in the lot's `extra` object.

| Source | Meaning |
| --- | --- |
| `worksites` | Explicit list of one or more work areas. The same typed place can have several citations. |
| `work_location`, `work_district`, `nit_clause`, `boq_site` | Direct site, district name alone, reviewed clause such as `Clause 1: Worksite: City Gaya`, or BOQ geography. |
| `road_corridor` | Two distinct cited endpoints separated by ` -> `. The full dated lookup checks each end, including district-qualified villages. Both must resolve and remain consistent with other hints before either matches. |
| `consignee_address`, `delivery_states` | Delivery point or semicolon-separated states. |
| `buyer_office`, `meeting_venue`, `payment_office`, `submission_address`, `contact_address` | Issuer, meeting, payment, submission and contact roles. |
| `bidder_scope` | The reviewed phrase `All India` records national eligibility separately. Other scopes remain on review. |
| `work_guess`, title ending in ` at <place>` | Low-confidence hints only. An incompatible title and BOQ keep both readings in review. |
| `work_key`, `work_pin` | Corroboration for one direct work claim. A verified typed key must agree with the resolved name. A PIN cannot create a location. |

For postal checks supply `pins` with a six-digit string `pin`, typed `target`, boolean `verified`, inclusive `start`, optional inclusive `end` and text `evidence`. Only a single verified link to the same dated unit corroborates the claim. A conflicting, expired or ambiguous link withholds the site. Local supplemental tables and citations inherit the scope of this call.

Inspect `readings` for the dated lookup, candidates, confidence and reason for withholding. The source reader's narrower status remains on each assertion. Only `locations` supplies active matches. The confidence categories are `exact_code`, `direct` and `low`. The last category never produces a match. Inspect `review`, `warnings` and `atlas.warnings` before using any decision. A missing site, unsupported field or unresolved name cannot be replaced by the office. No city polygon, coordinate or matching district below a state is inferred.

## Filters and recall

Supply optional `queries` containing `role`, `place` and optionally an exact `lot`. The place must be a key in the pinned edition. The role `site` combines `worksite` and `delivery`. Other supported roles are `issuer`, `meeting`, `payment_office`, `submission` and `contact`. A place matches its own key or a verified ancestor. A district match never establishes a city within it.

Optional `truth` contains independently adjudicated positive pairs of `lot` and `district` with a text `citation`. Use each pair once, an active lot and a verified dated district key. The audit measures work or delivery recall over these supplied pairs and per district, independently of the queries. A sampled lot without a verified site still contributes to the denominator. Recall is null without a sample. The result makes no claim about other districts or overall coverage.

## Limits and regression checks

Use unique JSON members and a regular UTF-8 file. The file and sorted input serialization each fit in 1 MiB. Other limits include depth 18, 64 claims, 64 combined lookup requests including route endpoints and audit rows, 64 filters, 128 page pointers and 128 postal rows. Keep event IDs used for lookups within the gazetteer's 48-character identifier format. Projected directory names and aliases fit in 128 characters. The lot reader and reference importer also apply their individual limits. Store each output in a trusted private directory with a new filename. Linked paths and replacement writes fail.

```sh
python3 -B -m unittest discover -s geocoder/tests -v
./tenderctl geocoder assign-locations --case C072.01 --out evidence/geocoder-pair
./tenderctl geocoder assign-locations --case all --out evidence/geocoder-all
```

The first pocket runs P072.01 and P072.02. Each later pocket runs the next original case, ending with P072.26. Each receipt compares independent expected facts, rejects its specific deliberate defect and repeats the public API call on serialized input.
