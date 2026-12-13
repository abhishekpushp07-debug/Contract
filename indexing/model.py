"""Project one reviewed lot into a scoped, searchable offline document."""
from datetime import datetime, timezone, timedelta
from hashlib import sha256
import re
import unicodedata

from identity.model import encode
from policy.model import fields, require, rows, text
from sources.onboarding import _source_key
from taxonomy.rules import path
from validators.metadata import utc, stamp

LIMIT = 1 << 20
SHARDS = 4
KEYS = "source_key tenant selector tender_id lot"
STATES = ("unknown", "open", "estimated_closed", "closed", "awarded", "cancelled", "withdrawn")
REMOVED = ("cancelled", "withdrawn")
IST = timezone(timedelta(minutes=330))


def bounded(data):
    """Bound Python callers too, before serialization, copying or recursion."""
    stack = [(data, 0)]
    budget = LIMIT
    while stack:
        x, depth = stack.pop()
        require(depth <= 14, "Too deeply nested")
        if type(x) in (list, dict):
            require(len(x) <= 2048, "Collection limit")
            if type(x) is dict:
                for key in x:
                    require(type(key) is str and len(key) <= 64, "Invalid key")
                    budget -= len(key)
                x = x.values()
            stack.extend((item, depth + 1) for item in x)
        elif type(x) is str:
            require(len(x) <= 8192, "String limit")
            budget -= len(x)
        else:
            require(x is None or type(x) is bool or
                    (type(x) is int and abs(x) < 2**63), "Unsupported number or type")
        budget -= 1
        require(budget >= 0, "Input limit")
    require(len(encode(data).encode()) <= LIMIT, "Input limit")


def string(value, limit=256):
    text(value, "evidence")
    require(len(value) <= limit and all(c.isprintable() or c in "\u200c\u200d" for c in value),
            "Unsupported text")
    return value


def integer(x, low=1, high=2**53 - 1):
    require(type(x) is int and low <= x <= high, "Expected bounded integer")
    return x


def digest(data):
    return sha256(encode(data).encode()).hexdigest()


def scope(row):
    return {k: row[k] for k in KEYS.split()}


def tokens(value):
    folded = unicodedata.normalize("NFKC", value).casefold()
    return "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in folded).split()


def _local(value, day=True):
    if value is None:
        return None, None
    string(value)
    if day and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        datetime.fromisoformat(value)
        return "day", None
    require(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}", value),
            "Local minute required")
    local = datetime.fromisoformat(value).replace(tzinfo=IST)
    require(local.year >= 1950, "Outside supported civil time range")
    return "minute", stamp(local.astimezone(timezone.utc))


def _files(evidence):
    files, passages, ids = [], [], set()
    for f in rows(evidence.get("documents", []), "documents"):
        fields(f, "document role access", "pages")
        doc = string(f["document"])
        require(doc not in ids and len(ids) < 32, "Duplicate or excess document")
        ids.add(doc)
        access = f["access"]
        require(access in ("link_only", "downloadable", "index_text", "restricted", "unknown"),
                "Unknown access")
        files.append(dict(document=doc, role=string(f["role"]), access=access,
                          downloadable=access == "downloadable"))
        if "pages" in f:
            require(access == "index_text", "Text indexing not permitted")
            pages = rows(f["pages"], "pages")
            require(0 < len(pages) <= 64, "Page limit")
            seen = set()
            for item in pages:
                fields(item, "page text")
                page = integer(item["page"], 1, 100000)
                require(page not in seen, "Duplicate page")
                seen.add(page)
                raw = string(item["text"], 8192)
                passages.append(dict(document=doc, page=page, text=raw, tokens=tokens(raw)))
    return files, passages


def project(row):
    fields(row, KEYS + " buyer source_id revision observed_at evidence title",
           "reference lifecycle deadline estimate_inr publication locations categories extra warnings")
    for k in ("buyer", "source_id", "tenant", "selector", "tender_id"):
        require(re.fullmatch(r"[A-Za-z0-9_-]{1,128}", string(row[k])), "Invalid identity")
    string(row["lot"], 128)
    require(row["tender_id"].lower() not in ("unknown", "none", "null", "pending"), "Missing ID")
    identity = (row["buyer"], row["source_id"], row["tenant"])
    require(row["source_key"] == _source_key(identity), "Source mismatch")
    key = scope(row)
    seq = integer(row["revision"])
    observed = utc(row["observed_at"])
    evidence = row["evidence"]
    fields(evidence, "scope revision citation", "documents")
    require(evidence["scope"] == key and integer(evidence["revision"]) == seq, "Unbound evidence")
    files, passages = _files(evidence)
    title = string(row["title"], 2048)
    terms = tokens(title)
    reference = row.get("reference")
    if reference is not None:
        string(reference)
    status = row.get("lifecycle", "unknown")
    require(status in STATES, "Unsupported lifecycle")
    deadline = row.get("deadline")
    precision, instant = _local(deadline)
    require(status not in REMOVED or not deadline, "Removed lot has current deadline")
    if status == "open":
        require(deadline and deadline[:10] >= observed.astimezone(IST).date().isoformat()
                and (not instant or utc(instant) > observed), "No current window at observation")
    publication = row.get("publication")
    if publication is not None:
        fields(publication, "local basis")
        require(publication["basis"] == "Asia/Kolkata", "Unsupported clock basis")
        _, start = _local(publication["local"], False)
        require(start and utc(start) <= observed, "Publication clock")
        publication = dict(publication, utc=start)
    estimate = row.get("estimate_inr")
    if estimate is not None:
        integer(estimate, 0)
    locations = rows(row.get("locations", []), "locations")
    for site in locations:
        fields(site, "role key lot citation")
        require(site["role"] in ("worksite", "delivery") and site["lot"] == key["lot"],
                "Not an evidenced site for this lot")
        require(re.fullmatch(r"(state|ut):[A-Za-z0-9_-]+/district:[A-Za-z0-9_-]+",
                             string(site["key"])), "Expected dated district key")
        string(site["citation"])
    categories = rows(row.get("categories", []), "categories")
    for label in categories:
        fields(label, "category lot citation")
        require(label["lot"] == key["lot"], "Wrong classification scope")
        string(label["citation"])
        path(label["category"], "T3")
    extra = row.get("extra", {})
    require(type(extra) is dict and len(extra) <= 32, "Invalid extra fields")
    for k, v in extra.items():
        string(k)
        string(v, 1024)
    warnings = [string(w) for w in rows(row.get("warnings", []), "warnings")]
    if status == "unknown":
        warnings.append("lifecycle_unconfirmed")
    if not deadline:
        warnings.append("no_current_deadline")
    if precision == "day":
        warnings.append("time_unspecified")
    doc = dict(key, buyer=row["buyer"], source_id=row["source_id"],
               title=title, normalized_title=" ".join(terms), tokens=terms, reference=reference,
               citation=string(evidence["citation"], 1024), publication=publication,
               deadline=deadline, precision=precision, deadline_utc=instant,
               basis="Asia/Kolkata" if deadline else None, estimate_inr=estimate,
               lifecycle=status, locations=locations, categories=categories, files=files,
               passages=passages, extra=extra, warnings=warnings)
    stable = digest(key)
    # Revision fences and observation clocks do not mint new semantic fingerprints.
    return dict(doc, key=stable, revision=seq, observed_at=row["observed_at"],
                shard=int(stable, 16) % SHARDS, fingerprint=digest(doc))


def query(documents, request):
    fields(request, "source_key tenant selector", "lot reference q lifecycle district category")
    for value in request.values():
        string(value)
    if "lifecycle" in request:
        require(request["lifecycle"] in STATES, "Unknown state")
    words = set(tokens(request.get("q", "")))
    require("q" not in request or words, "Empty search terms")
    found = []
    for doc in documents:
        if any(doc[k] != request[k] for k in ("source_key", "tenant", "selector",
                                               "lot", "reference", "lifecycle") if k in request):
            continue
        if "district" in request and not any(s["key"] == request["district"] for s in doc["locations"]):
            continue
        if "category" in request and not any(request["category"] in path(c["category"], "T3")
                                              for c in doc["categories"]):
            continue
        pointers = [dict(document=p["document"], page=p["page"]) for p in doc["passages"]
                    if words and words.issubset(p["tokens"])]
        if not pointers and not words.issubset(doc["tokens"]):
            continue
        found.append(dict(key=doc["key"], tender_id=doc["tender_id"], lot=doc["lot"],
                          revision=doc["revision"], pointers=pointers))
    return found
