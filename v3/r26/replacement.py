"""R26 group 5: build a replacement index beside the serving one, verify it, switch and roll back."""
from copy import deepcopy

from v3.r26.core import Rejected, digest, words
from v3.r26.textmatch import lookup_key


class Interrupted(RuntimeError):
    """R26.21 The background build stopped before every channel was written."""


class Catalog:
    """R26.21 Named index versions plus reader aliases; readers only ever go through an alias."""

    def __init__(self):
        self.versions = {}
        self.aliases = {"serving": None, "rehearsal": None}
        self.switches = []

    def resolve(self, alias="serving"):
        name = self.aliases[alias]
        if name is None:
            raise Rejected("no_index_bound", alias=alias)
        return name

    def manifest(self, name):
        return deepcopy(self.versions[name]["manifest"])


def build(catalog, name, rows, observed_at, built_at, stop_after=None, on_row=None):
    """R26.21 Write rows channel by channel into a distinct namespace; aliases are never touched here."""
    if name in catalog.versions:
        raise Rejected("namespace_exists", name=name)
    channels = sorted({r["channel"] for r in rows})
    version = {"docs": {}, "manifest": {"name": name, "observed_at": observed_at, "built_at": built_at,
                                        "channels": channels, "done": [], "complete": False}}
    catalog.versions[name] = version
    written = 0
    for channel in channels:
        for row in sorted((r for r in rows if r["channel"] == channel), key=lambda r: r["doc_id"]):
            if stop_after is not None and written == stop_after:
                raise Interrupted(f"{name} stopped in channel {channel}")
            version["docs"][row["doc_id"]] = deepcopy(row)
            written += 1
            if on_row:
                on_row(channel, written)
        version["manifest"]["done"].append(channel)
    version["manifest"]["complete"] = True
    version["manifest"]["digest"] = visible_digest(version["docs"].values())
    return catalog.manifest(name)


def visible_digest(docs):
    return digest(sorted((d["doc_id"], digest(d)) for d in docs))


def bucket_counts(rows):
    counts = {}
    for row in rows:
        counts[(row["channel"], row["status"])] = counts.get((row["channel"], row["status"]), 0) + 1
    return counts


def compare_counts(source_rows, index_rows):
    """R26.22 Full join of (channel, status) counts; a bucket missing on one side counts as zero."""
    left, right = bucket_counts(source_rows), bucket_counts(index_rows)
    return [{"channel": c, "status": s, "source": left.get((c, s), 0), "index": right.get((c, s), 0)}
            for c, s in sorted(set(left) | set(right)) if left.get((c, s), 0) != right.get((c, s), 0)]


def find(docs, reference):
    key = lookup_key(reference)
    return sorted((d for d in docs if lookup_key(d["reference"]) == key), key=lambda d: d["doc_id"])


def check_known(docs, pinned):
    """R26.23 Compare pinned (reference, authority scope, work districts) triples with the result sets."""
    failures = []
    for expect in pinned:
        hits = find(docs, expect["reference"])
        observed = {"scopes": sorted({d["scope"] for d in hits}),
                    "districts": sorted({x for d in hits for x in d["districts"]})}
        wanted = {"scopes": [expect["scope"]], "districts": sorted(expect["districts"])}
        if "states" in expect:
            observed["states"] = sorted({d["state"] for d in hits})
            wanted["states"] = sorted(expect["states"])
        if observed != wanted:
            failures.append({"reference": expect["reference"], "expected": wanted, "observed": observed})
    return failures


def promote(catalog, name, source_rows, pinned, switched_at):
    """R26.21/R26.22/R26.23 Switch the serving alias only after a complete, reconciled build."""
    version = catalog.versions[name]
    if not version["manifest"]["complete"]:
        return {"decision": "refused", "reason": "incomplete_build", "serving": catalog.aliases["serving"]}
    docs = list(version["docs"].values())
    mismatched = compare_counts(source_rows, docs)
    if mismatched:
        return {"decision": "refused", "reason": "count_mismatch", "serving": catalog.aliases["serving"],
                "buckets": mismatched}
    failures = check_known(docs, pinned)
    if failures:
        return {"decision": "refused", "reason": "known_query_mismatch", "serving": catalog.aliases["serving"],
                "failures": failures}
    previous = catalog.aliases["serving"]
    catalog.aliases["serving"] = name
    catalog.switches.append({"from": previous, "to": name, "at": switched_at})
    return {"decision": "switched", "from": previous, "serving": name}


def search(catalog, q, limit=2, cursor=None, alias="serving", between=None):
    """R26.24 Resolve the index once per request (or from the cursor) and use it for count and cards."""
    name = cursor["version"] if cursor else catalog.resolve(alias)
    if cursor and cursor["q"] != q:
        raise Rejected("cursor_query_mismatch")
    if name not in catalog.versions:
        raise Rejected("cursor_version_gone", version=name)
    docs = catalog.versions[name]["docs"]
    wanted = words(q)
    keys = sorted(k for k, d in docs.items() if d["status"] == "active" and all(w in words(d["title"]) for w in wanted))
    total = len(keys)
    if between:
        between()
    offset = cursor["offset"] if cursor else 0
    cards = [{"doc_id": k, "version": name, "reference": docs[k]["reference"]} for k in keys[offset:offset + limit]]
    following = {"version": name, "q": q, "offset": offset + limit} if offset + limit < total else None
    manifest = catalog.versions[name]["manifest"]
    return {"version": name, "total": total, "cards": cards, "next": following,
            "observed_at": manifest["observed_at"]}


def rehearse_revert(catalog, drill_clock):
    """R26.25 Point the rehearsal reader at the version served before the last switch; keep its own clock."""
    if not catalog.switches or catalog.switches[-1]["from"] is None:
        raise Rejected("no_prior_version")
    prior = catalog.switches[-1]["from"]
    catalog.aliases["rehearsal"] = prior
    manifest = catalog.manifest(prior)
    return {"rehearsal": prior, "serving": catalog.aliases["serving"], "observed_at": manifest["observed_at"],
            "built_at": manifest["built_at"], "drill_clock": drill_clock,
            "disclosure": f"Showing index {prior} observed {manifest['observed_at']}"}


def rollback(catalog, at):
    """R26 exit rollback: point serving reads back to the preceding index and disclose its timestamp."""
    if not catalog.switches or catalog.switches[-1]["from"] is None:
        raise Rejected("no_prior_version")
    last = catalog.switches[-1]
    catalog.aliases["serving"] = last["from"]
    catalog.switches.append({"from": last["to"], "to": last["from"], "at": at})
    manifest = catalog.manifest(last["from"])
    return {"serving": last["from"], "observed_at": manifest["observed_at"],
            "disclosure": f"Showing index {last['from']} observed {manifest['observed_at']}"}
