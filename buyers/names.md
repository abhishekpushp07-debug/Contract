# Looking up a buyer across accounts and dates

Start with the [registry input](README.md). Use a trusted edition that cites each relationship. The resolver checks the structure and references locally. The publisher needs to verify what each cited document proves.

## Optional tables

Each table is an array. The report includes a copy of every supplied table, including evidence for candidates that remain unresolved. Each row requires a nonblank `evidence` reference in addition to the fields below.

| Table | Fields | Meaning |
| --- | --- | --- |
| `portal_accounts` | `tenant`, `code`, `office_id` | One office served by this account. Repeat the account for each additional office. |
| `abbreviations` | `state`, `abbreviation`, `office_id` | A cited short form within one state. |
| `official_names` | `buyer_id`, `name`, `language`, optional `valid_from` and `valid_to` | One verified title for a legal buyer. Record each language or historical title separately. |
| `successors` | `buyer_id`, `successor_id`, `effective_on` | A dated link from the former legal buyer to a succeeding legal buyer. A split has one row per successor. Cycles are invalid. |

IDs must exist in their respective tables. Use trimmed strings for the fields above except `official_names.name`, which preserves its original spacing. All dates use `YYYY-MM-DD`.

## What the notice establishes

* Supply `portal_tenant` and `portal_code` together. Both are exact strings. Code `"03"` differs from `"3"`. The lookup never borrows an account from another tenant.
* Supply `abbreviation` with an exact `state` key. Without a state, the lookup can show possible offices for review but withholds assignment.
* The result lists distinct `candidate_office_ids` in registry order. If both scoped claims appear, the candidates must satisfy both. An explicit `office_id` supported by the notice's `source` can select one candidate. A conflict with either claim leaves both IDs unresolved. Without an office ID, only a single scoped candidate can proceed to the parent checks. A `buyer_id` alone cannot select a division.
* The lookup keeps `printed_name` exactly as received. To corroborate a full title, add `official_name` to the observation. It must match a cited title of the issuing office’s legal buyer for the notice date. A title alone cannot select an office. The lookup compares titles and abbreviations using Unicode NFC, case folding and collapsed whitespace. It performs no translation or fuzzy matching.

## Reading a historical result

Supply `notice_date` when the buyer has dated titles or a relevant office or buyer has `deactivated_on`. Otherwise the observation stays unresolved with `missing_notice_date`. The first valid day is `valid_from`. The first day a title no longer applies is `valid_to`. For a buyer with registered titles, the result’s `official_names` contains the applicable rows in registry order. The top-level table retains the complete history.

A deactivated office or buyer remains available for earlier notices. Record `deactivated_on` on its registry row and cite the closure in that row’s evidence. On and after that day the resolver withholds the link. Successor records preserve the history without ever redirecting a notice. Record a predecessor’s closure separately when supported by evidence.

## Withdrawing a bad alias

Keep the historical edition and its report together. Create a separate trusted edition, remove the unsupported mapping by its full scope and office ID, then replay the original observations into a fresh output directory. For example, if one tenant’s code was incorrectly linked to office `z`, a replay in Python can use the following steps.

```python
from copy import deepcopy
from buyers import evaluate

historical = evaluate(panel)
revised = deepcopy(panel)
revised["portal_accounts"] = [
    row for row in revised["portal_accounts"]
    if (row["tenant"], row["code"], row["office_id"]) != ("two", "03", "z")
]
replay = evaluate(revised)
```

Compare results by observation ID. If that tenant and code have no remaining mapping, the affected notice returns `unknown_alias` with no candidates. Another tenant’s use of the same code cannot restore the link. The original edition still reproduces its historical decision. Run `python3 -B -m unittest discover -s buyers/tests -p test_names.py -v` for a self-contained replay and boundary checks.
