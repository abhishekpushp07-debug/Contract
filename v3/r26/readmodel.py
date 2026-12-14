"""R26 group 1: read-model controls that decide what the search index may show."""
from copy import deepcopy

from v3.r26.core import Rejected, digest, words

# Synthetic source type codes and canonical type IDs used by the offline fixtures.
TYPE_MAP = {
    "OT": "open_tender", "LT": "limited_tender", "EOI": "expression_of_interest",
    "RFP": "request_for_proposal", "AUC": "auction_disposal", "BID": "gem_bid",
    "RA": "reverse_auction",
}
SUPPORTED_MAJORS = (2,)


def current_projection(revisions):
    """R26.01 Filter to verified published revisions, then keep the highest source sequence per notice."""
    current = {}
    for rev in revisions:
        if (rev.get("verification"), rev.get("publication")) != ("verified", "published"):
            continue
        held = current.get(rev["notice_id"])
        if held is not None and held["seq"] == rev["seq"] and held != rev:
            raise Rejected("conflicting_revision", notice_id=rev["notice_id"], seq=rev["seq"])
        if held is None or rev["seq"] > held["seq"]:
            current[rev["notice_id"]] = rev
    return {key: current[key] for key in sorted(current)}


def classify(code, type_map=TYPE_MAP):
    """R26.02 Map one source type code to its canonical type ID or refuse it."""
    if code not in type_map:
        raise Rejected("unsupported_type_code", code=code)
    return type_map[code]


def index_types(notices, type_map=TYPE_MAP):
    """R26.02 Classify every notice by its own source type code, keyed by notice ID (never title)."""
    return {n["notice_id"]: classify(n["type_code"], type_map) for n in notices}


def by_type(type_index, type_id):
    return sorted(nid for nid, tid in type_index.items() if tid == type_id)


def check_type_fixtures(type_map, labelled):
    """R26.02 Each mapped code needs a labelled example that classifies to its expected type."""
    report = {"ok": [], "missing": [], "wrong": []}
    for code in sorted(type_map):
        examples = [x for x in labelled if x["type_code"] == code]
        if not examples:
            report["missing"].append(code)
            continue
        for example in examples:
            got = by_type(index_types([example], type_map), example["label"])
            bucket = "ok" if got == [example["notice_id"]] else "wrong"
            report[bucket].append(example["notice_id"])
    return report


def index_lots(notices):
    """R26.03 Index lots under (notice ID, lot ID); a repeated composite key is refused."""
    docs = {}
    for notice in notices:
        for lot in notice["lots"]:
            key = (notice["notice_id"], lot["lot_id"])
            if key in docs:
                raise Rejected("duplicate_lot_key", key=list(key))
            docs[key] = {"notice_id": notice["notice_id"], "lot_id": lot["lot_id"],
                         "title": lot["title"], "terms": words(lot["title"])}
    return docs


def search_lots(lot_docs, term):
    wanted = words(term)
    return sorted(key for key, doc in lot_docs.items() if all(w in doc["terms"] for w in wanted))


def parent_of(lot_docs, notices, key):
    """R26.03 Resolve the parent through the notice ID stored in the lot document."""
    stored = lot_docs[key]["notice_id"]
    parent = next(n for n in notices if n["notice_id"] == stored)
    return {"notice_id": parent["notice_id"], "title": parent["title"]}


def search_document(revision, lot, built_at):
    """R26.04 Copy the committed evidence locator and source observation instant into the document."""
    doc = {
        "notice_id": revision["notice_id"], "lot_id": lot["lot_id"], "seq": revision["seq"],
        "title": lot["title"], "evidence": deepcopy(revision["evidence"]),
        "observed_at": revision["observed_at"],
    }
    doc["content_digest"] = digest(doc)
    doc["built_at"] = built_at
    return doc


def schema_major(version):
    parts = version.split(".") if isinstance(version, str) else []
    if len(parts) != 2 or not all(p.isdigit() for p in parts):
        raise Rejected("invalid_schema_version", version=version)
    return int(parts[0])


class SearchIndex:
    """R26.05 A tiny current index that only accepts projection batches of a supported major version."""

    def __init__(self, supported=SUPPORTED_MAJORS):
        self.supported = tuple(supported)
        self.docs = {}
        self.accepted = []

    def accept_batch(self, batch, built_at):
        try:
            major = schema_major(batch.get("schema_version"))
            if major not in self.supported:
                raise Rejected("unsupported_schema_major", major=major)
        except Rejected as refusal:
            return {"decision": "rejected", "reason": refusal.reason, "batch": batch["batch_id"]}
        projected = current_projection(batch["revisions"])
        for nid, rev in projected.items():
            for lot in rev["lots"]:
                self.docs[f"{nid}/{lot['lot_id']}"] = search_document(rev, lot, built_at)
        self.accepted.append(batch["batch_id"])
        return {"decision": "accepted", "batch": batch["batch_id"], "notices": sorted(projected)}

    def search(self, term):
        wanted = words(term)
        return sorted(k for k, d in self.docs.items() if all(w in words(d["title"]) for w in wanted))

    def visible_digest(self):
        return digest({k: d["content_digest"] for k, d in self.docs.items()})


def diff_record(before, after):
    """R26 Private diff of two visible document maps (keys to content digests)."""
    return {
        "added": sorted(set(after) - set(before)),
        "removed": sorted(set(before) - set(after)),
        "changed": sorted(k for k in set(before) & set(after) if before[k] != after[k]),
    }
