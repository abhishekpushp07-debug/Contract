"""Read-only, deterministic search over caller-supplied historical observations."""
from collections import Counter, defaultdict
import re

from gazetteer.release import CODE
from geocoder.source import freeze
from indexing.model import _local, digest, integer, scope, string
from policy.model import fields, instant, require, rows
from taxonomy.rules import path
from validators.metadata import utc

from .rank import compile_terms, rank
from .snapshot import catalogue, reviewed

OPTIONS = ("q limit include_unknown min_inr max_inr close_from close_before "
           "state district city category access role view as_of profile approximate")
ACCESS = ("link_only", "downloadable", "index_text", "restricted", "unknown")


def _criteria(filters):
    require(type(filters) is dict, "Expected filters")
    if "archive" in filters:
        fields(filters, "archive", OPTIONS)
        mode = "catalogue"
    else:
        fields(filters, "source_key tenant selector revisions", OPTIONS + " geography")
        mode = "index"
    options = {k: v for k, v in filters.items() if k not in ("archive", "revisions", "geography")}
    if "q" in options:
        string(options["q"], 160)
    integer(options.setdefault("limit", 12), 1, 50)
    require(options.setdefault("profile", "r3") == "r3", "Unknown relevance profile")
    require(options.setdefault("view", "archive") in ("archive", "observed_open"), "Invalid view")
    require(mode != "catalogue" or options["view"] == "archive", "No live catalogue")
    for field in ("min_inr", "max_inr"):
        if field in options:
            integer(options[field], 0)
    require(options.get("min_inr", 0) <= options.get("max_inr", 2**53-1), "Invalid price range")
    options.setdefault("include_unknown", not {"min_inr", "max_inr"}.intersection(options))
    options.setdefault("approximate", False)
    require(all(type(options[f]) is bool for f in ("include_unknown", "approximate")), "Boolean required")
    if "as_of" in options:
        utc(options["as_of"])
    for key in ("close_from", "close_before"):
        if key in options:
            _local(string(options[key]), day=False)
    if "close_from" in options and "close_before" in options:
        require(options["close_from"] < options["close_before"], "Empty closing interval")
    if "state" in options:
        require(re.fullmatch(rf"(?:(?:state|ut):)?{CODE}", string(options["state"])), "State code")
    for name in ("district", "city"):
        if name in options:
            require(mode == "index" and re.fullmatch(rf"(?:state|ut):{CODE}/{name}:{CODE}",
                                                     string(options[name])), "Typed place required")
    if "access" in options:
        require(options["access"] in ACCESS, "Invalid access")
    if "role" in options:
        string(options["role"])
    if "category" in options:
        require(mode == "index", "Reviewed category required")
        path(options["category"], "T3")
    return options


def _eligible(doc, f):
    if (doc["lifecycle"] == "open") != (f["view"] == "observed_open"):
        return False
    value = doc["estimate_inr"]
    if value is not None and not f.get("min_inr", 0) <= value <= f.get("max_inr", 2**53-1):
        return False
    if "close_from" in f or "close_before" in f:
        if doc["precision"] != "minute":
            return False
        if "close_from" in f and doc["deadline"] < f["close_from"]:
            return False
        if "close_before" in f and doc["deadline"] >= f["close_before"]:
            return False
    if "category" in f and not any(f["category"] in path(c["category"], "T3") for c in doc["categories"]):
        return False
    if any(key in f for key in ("state", "district", "city")):
        def compatible(site):
            if "state" in f:
                state = site["state"]
                if not state or f["state"] not in (state, state.split(":")[1]):
                    return False
            return all(site[k] == f[k] for k in ("district", "city") if k in f)
        if not any(compatible(s) for s in doc["sites"]):
            return False
    return True


def _item(doc, f, terms):
    if not _eligible(doc, f):
        return None
    files = [file for file in doc["files"] if
             all(file[k] == f[k] for k in ("access", "role") if k in f)]
    if not files and ("access" in f or "role" in f):
        return None
    relevance = rank(doc, terms, f, files)
    if not relevance:
        return None
    result = {k: doc[k] for k in (
        "key", "revision", "observed_at", "issued", "reference", "title", "estimate_inr",
        "deadline", "precision", "basis", "sites", "categories", "citation", "lifecycle",
        "warnings", "extra", "geography", "checked", "issuer", "notice", "subject",
        "buyer", "source_id",
        "original_lot") if k in doc}
    return dict(result, **scope(doc), **relevance, files=files, live=False)


def _counts(matches):
    counts = defaultdict(Counter)
    for hit in matches:
        categories = {c["category"] for c in hit["categories"]}
        access = {file["access"] for file in hit["files"]}
        counts["category"].update(sorted(categories))
        counts["access"].update(sorted(access))
        counts["value"]["unknown" if hit["estimate_inr"] is None else "known"] += 1
    return {k: dict(counts[k]) for k in ("category", "access", "value")}


def _cursor(snapshot, keys, offset):
    return dict(snapshot=snapshot, keys=keys, offset=offset, checksum=digest([snapshot, keys, offset]))


def _select(documents, options, cursor):
    by_key = {d["key"]: d for d in documents}
    require(len(by_key) == len(documents), "Ambiguous lot")
    offset = 0
    keys = sorted(by_key)
    if cursor is not None:
        fields(cursor, "offset keys snapshot checksum")
        offset = integer(cursor["offset"], 1, len(documents))
        keys = [string(v, 64) for v in rows(cursor["keys"], "keys")]
        require(offset % options["limit"] == 0 and keys == sorted(set(keys))
                and all(k in by_key for k in keys), "Stale page")
    selected = [by_key[k] for k in keys]
    if "as_of" in options:
        now = utc(options["as_of"])
        require(all(instant(d.get("checked", d["observed_at"])) <= now for d in selected),
                "Observation beyond search clock")
    snapshot = digest([options, [digest(d) for d in selected]])
    if cursor is not None:
        require(cursor == _cursor(snapshot, keys, offset), "Changed filters, evidence or offset")
    return selected, snapshot, keys, offset


def _page(filters, cursor):
    options = _criteria(filters)
    docs = catalogue(filters["archive"]) if "archive" in filters else reviewed(filters)
    selected, snapshot, keys, offset = _select(docs, options, cursor)
    terms = compile_terms(options.get("q"), selected)
    matches = [item for doc in selected if (item := _item(doc, options, terms))]
    # Show the effect of an exclusion without treating an unstated value as zero.
    warnings = ["historical_observations_only", "publisher_and_coverage_unverified"]
    omitted = 0
    if not options["include_unknown"]:
        known = [item for item in matches if item["estimate_inr"] is not None]
        omitted = len(matches) - len(known)
        if omitted:
            warnings.append("unstated_values_excluded")
        matches = known
    # Stable secondary fields are independent of retrieval time and input order.
    matches.sort(key=lambda hit: (hit["tender_id"], hit["lot"]))
    matches.sort(key=lambda hit: hit["issued"] or "", reverse=True)
    matches.sort(key=lambda hit: hit["score"], reverse=True)
    tenders = {}
    for hit in matches:
        result = tenders.setdefault(hit["tender_id"], dict(hit, matching_lots=[]))
        result["matching_lots"].append(hit["lot"])
    total = len(tenders)
    require(offset == 0 or offset < total, "Page outside results")
    end = offset + options["limit"]
    next_page = _cursor(snapshot, keys, end) if end < total else None
    return dict(mode="archive", live=False, download_allowed=False, publication_allowed=False,
                fetch_allowed=False, profile=options["profile"], filters=options,
                snapshot=snapshot, total=total, matching_lots=len(matches), facets=_counts(matches),
                count_basis=dict(total="unique_tenders", facets="matching_lots_per_label",
                                 overlapping=True, scope="entire_snapshot_result"),
                items=list(tenders.values())[offset:end], next=next_page,
                omitted_unknown_lots=omitted, warnings=warnings)


def query(filters, cursor=None):
    """Return one page. Pass the same search and its 'next' object to continue."""
    try:
        request = freeze(dict(filters=filters, cursor=cursor))
        return _page(request["filters"], request["cursor"])
    except (IndexError, KeyError, TypeError, OverflowError, RecursionError) as error:
        raise ValueError("Invalid search input") from error
