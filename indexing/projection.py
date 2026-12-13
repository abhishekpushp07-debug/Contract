"""Validate write batches and audit the resulting local search view."""
import json

from identity.model import encode
from policy.model import fields, require, rows
from validators.metadata import utc

from .model import SHARDS, bounded, digest, integer, project, query, string
from .store import drain, open_store, rebuild, snapshot, submit, swap


def _measure(sample):
    fields(sample, "before_bytes after_bytes added_records")
    before = integer(sample["before_bytes"], 0)
    after = integer(sample["after_bytes"], 0)
    added = integer(sample["added_records"])
    return dict(sample, growth_bytes=after-before, growth_gb=(after-before)/1_000_000_000,
                bytes_per_added_record=(after-before)/added)


def _counts(sample):
    fields(sample, "database index")
    def distinct(key):
        values = [string(v) for v in rows(sample[key], key)]
        require(len(set(values)) == len(values), "Duplicate key")
        return set(values)
    database = distinct("database")
    index = distinct("index")
    return dict(database=len(database), index=len(index), gap=len(database)-len(index),
                missing=sorted(database-index), orphans=sorted(index-database))


def _validate_hit(hit):
    fields(hit, "scope revision", "document page text")
    fields(hit["scope"], "source_key tenant selector lot", "tender_id")
    for value in hit["scope"].values():
        string(value)
    integer(hit["revision"])
    if "tender_id" not in hit["scope"] and set(hit) == {"scope", "revision"}:
        return
    fields(hit, "scope revision document page text")
    string(hit["document"])
    integer(hit["page"], 1, 100000)
    string(hit["text"], 8192)


def _hit(hit, current):
    match = current.get(digest(hit["scope"]))
    if not match:
        return "orphan"
    if match["revision"] != hit["revision"]:
        return "stale_revision"
    for p in match["passages"]:
        if (p["document"] == hit["document"] and p["page"] == hit["page"]
                and hit["text"] in p["text"]):
            return "verified"
    return "stale_pointer"


def index_projection(revision, *, database=None):
    """Index one lot or execute an ordered batch. Use a trusted private file for persistence."""
    bounded(revision)
    panel = json.loads(encode(revision))
    require(type(panel) is dict, "Expected revision or panel")
    if "revisions" not in panel:
        panel = dict(revisions=[panel])
    fields(panel, "revisions",
           "faults drain as_of queries repair replacement highlights key_sample storage_sample")
    inputs = rows(panel["revisions"], "revisions")
    require(len(inputs) <= 256, "Revision limit")
    docs = [project(item) for item in inputs]
    faults = {}
    for f in rows(panel.get("faults", []), "faults"):
        fields(f, "position fail")
        pos = integer(f["position"], 1, len(docs))
        require(pos not in faults and f["fail"] in ("before_outbox", "temporary", "defer"),
                "Invalid fault")
        faults[pos] = f["fail"]
    require(type(panel.get("drain", False)) is bool, "Expected drain boolean")
    as_of = panel.get("as_of")
    if "as_of" in panel:
        now = utc(as_of)
        require(all(utc(d["observed_at"]) <= now for d in docs), "Future observation")
    if "repair" in panel:
        integer(panel["repair"], 0, SHARDS-1)
    if "replacement" in panel:
        candidate = panel["replacement"]
        fields(candidate, "alias revisions")
        name = string(candidate["alias"], 64)
        batch = [project(item) for item in rows(candidate["revisions"], "replacement")]
        require(len(batch) == len({doc["key"] for doc in batch}), "Duplicate replacement key")
    queries = rows(panel.get("queries", []), "queries")
    require(len(queries) <= 16, "Query limit")
    for request in queries:
        query([], request)
    highlights = rows(panel.get("highlights", []), "highlights")
    require(len(highlights) <= 128, "Highlight limit")
    for hit in highlights:
        _validate_hit(hit)
    report = dict(mode="offline", live=False, publication_allowed=False, download_allowed=False)
    if "key_sample" in panel:
        report["comparison"] = _counts(panel["key_sample"])
    if "storage_sample" in panel:
        report["storage"] = _measure(panel["storage_sample"])
    with open_store(database) as db:
        report["writes"] = [submit(db, d, faults.get(i)) for i, d in enumerate(docs, 1)]
        if panel.get("drain"):
            report["retried"] = drain(db)
        if "repair" in panel:
            report["repair"] = rebuild(db, panel["repair"])
        if "replacement" in panel:
            report["replacement"] = swap(db, name, batch)
        report.update(snapshot(db, as_of))
    documents = report["documents"]
    report["results"] = [query(documents, request) for request in queries]
    current = {d["key"]: d for d in documents}
    report["audit"] = [_hit(hit, current) for hit in highlights]
    return report
