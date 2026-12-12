"""Compare releases by stable key and replay affected assertions in source order."""

from collections import defaultdict
from copy import deepcopy

from .directory import require
from .resolve import _query


def diff(old, new):
    previous, current = old._versions, new._versions
    added = current.keys() - previous.keys()
    deleted = previous.keys() - current.keys()
    modified = {k for k in current.keys() & previous.keys() if previous[k] != current[k]}
    renamed = []
    for key in sorted(modified):
        before, after = previous[key][-1]["label"], current[key][-1]["label"]
        if before != after:
            renamed.append(dict(key=key, before=before, after=after))

    def links(events):
        return [dict(before=a, after=b, date=d) for a, b, d in sorted(events)]

    return dict(added=sorted(added), deleted=sorted(deleted), renamed=renamed,
                changed=sorted(added | deleted | modified),
                links_added=links(set(new._events) - set(old._events)),
                links_deleted=links(set(old._events) - set(new._events)))


def _affected(old, new):
    """Parent changes can move an otherwise unchanged ward into a new scope."""
    children = defaultdict(set)
    for directory in (old, new):
        for key, versions in directory._versions.items():
            for row in versions:
                if row["parent"]:
                    children[row["parent"]].add(key)
    affected = set(diff(old, new)["changed"])
    queue = list(affected)
    while queue:
        added = children[queue.pop()] - affected
        affected.update(added)
        queue.extend(added)
    return affected


def replay(old, new, resolutions):
    """Migrate trusted, frozen resolve() outputs to a new or earlier release."""
    affected = _affected(old, new)
    reprocessed, skipped, results = [], [], []
    seen = set()
    for cached in resolutions:
        require(isinstance(cached, dict) and cached.get("revision") == old.revision
                and isinstance(cached.get("candidates"), list), "wrong_baseline", old.release)
        query = _query(cached.get("assertion"))
        identifier = query["id"]
        require(identifier not in seen, "duplicate_assertion", identifier)
        seen.add(identifier)
        require(all(cached.get(k) == query[k] for k in ("id", "date", "source", "raw", "role")),
                "wrong_assertion", identifier)

        # Include hits newly introduced by this edition, even for a previous
        # zero-candidate result. Compare only the affected slice at the notice date.
        prior = [c for c in cached["candidates"] if c["key"] in affected]
        possible = new._possible(query) & affected
        current = [new._candidate(*m) for m in new._matches(query, possible)]
        if current != prior:
            reprocessed.append(identifier)
            results.append(new.resolve(cached["assertion"]))
        else:
            skipped.append(identifier)
            results.append(dict(deepcopy(cached), **new._edition()))
    return dict(reprocessed=reprocessed, skipped=skipped, results=results)
