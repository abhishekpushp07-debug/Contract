"""Produce an auditable CSV view of the same dated decisions as the JSON report."""

import csv
from io import StringIO
from unicodedata import normalize

from .sample import freeze


CSV = "source-priority.csv"
JSON = "source-priority.json"
FIRST = ["revision", "selected", "as_of", "rank", "previous_rank", "source", "region",
         "tier", "holds", "score", "potential_score", "new_count", "overlap_ids",
         "amendment_count", "credited_ids", "credited_amendments", "review_due"]


def records(decision):
    for snapshot in decision["history"]:
        for item in snapshot["priorities"]:
            yield dict(revision=snapshot["id"], as_of=snapshot["as_of"],
                       selected=snapshot["id"] == decision["read"], predecessor=snapshot["predecessor"],
                       baseline=snapshot["baseline"], buyer_gaps=snapshot["buyer_gaps"],
                       dependency_groups=snapshot["dependency_groups"], omitted_regions=snapshot["omitted_regions"],
                       coverage=decision["coverage"], activation_allowed=decision["activation_allowed"],
                       revision_sha256=snapshot["sha256"], **item)


def cell(value):
    if value is None:
        return ""
    if isinstance(value, str):
        # A CSV quote alone does not disable spreadsheet formulas.
        if normalize("NFKC", value).lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value
    return freeze(value)


def render(decision):
    output = StringIO(newline="")
    writer = None
    for row in records(decision):
        if writer is None:
            writer = csv.DictWriter(output, FIRST + sorted(row.keys() - set(FIRST)), lineterminator="\n")
            writer.writeheader()
        writer.writerow({name: cell(value) for name, value in row.items()})
    return output.getvalue().encode()
