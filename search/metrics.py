"""Measure first-page search quality against a separate, bounded sample."""
from geocoder.source import freeze
from indexing.model import string
from policy.model import fields, require, rows
from .query import query


def benchmark(filters, sample):
    """Only the search request goes to the ranker. Judge results afterwards."""
    sample = freeze(sample)
    fields(sample, "", "queries identifiers relevant")
    require(len(sample) == 1, "One benchmark at a time")
    task, values = next(iter(sample.items()))
    require(0 < len(rows(values, "sample")) <= 32, "Sample size")
    require(type(filters) is dict, "Expected search filters")
    results = []
    if task == "relevant":
        require(filters.get("q"), "Query needed for precision")
        judged = {string(v) for v in values}
        require(len(judged) == len(values), "Duplicate judgement")
        page = query(dict(filters, limit=5))
        for hit in page["items"]:
            ident = hit["tender_id"]
            results.append(dict(tender_id=ident, relevant=ident in judged))
        return dict(metric="precision_at_five", sample=results, denominator=5,
                    value=sum(h["relevant"] for h in results)/5)
    require("q" not in filters, "Supply queries separately")
    if task == "queries":
        for q in values:
            page = query(dict(filters, q=string(q, 160)))
            results.append(dict(q=q, total=page["total"]))
        hits = sum(row["total"] == 0 for row in results)
        name = "zero_result_rate"
    else:
        ids, refs = set(), set()
        for item in values:
            fields(item, "tender_id reference")
            key, ref = string(item["tender_id"]), string(item["reference"], 160)
            require(key not in ids and ref not in refs, "Repeated identifier")
            ids.add(key)
            refs.add(ref)
            page = query(dict(filters, q=ref))
            found = any(h["tender_id"] == key and h["reference"] == ref and h["exact"]
                        for h in page["items"])
            results.append(dict(item, found=found))
        hits = sum(row["found"] for row in results)
        name = "first_page_exact_recall"
    return dict(metric=name, sample=results, numerator=hits, denominator=len(results),
                value=hits/len(results))
