"""Apply complete local releases and pin queries to a validated edition."""

from collections import defaultdict
from copy import deepcopy
from datetime import timedelta
import json
import re

from geo import Directory
from geo.directory import LAST_DAY, day, fields, fingerprint, normalized, require


MAX_BYTES = 1_048_576
CODE = r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}"
KEY = re.compile(rf"((?:state|ut):{CODE})(?:/([a-z_]+):({CODE}))?")
PARENTS = {
    "state": (), "ut": (), "district": ("state", "ut"),
    "subdistrict": ("district",), "subdivision": ("district",),
    "block": ("district", "subdistrict", "subdivision"),
    "village": ("district", "subdivision", "subdistrict", "block"),
    "agglomeration": ("district",),
    "municipality": ("district", "agglomeration"),
    "city": ("district", "agglomeration"), "town": ("district", "agglomeration"),
    "ward": ("municipality", "city", "town"),
}
UPPER = {"state", "ut", "district"}


def _bounded(data):
    """Check the object graph before copying, hashing or walking any hierarchy."""
    budget = MAX_BYTES
    stack = [(data, 0)]
    while stack:
        value, depth = stack.pop()
        require(depth <= 10, "nesting_limit", "snapshot")
        if type(value) in (list, dict):
            require(len(value) <= 512, "container_limit", "snapshot")
            if type(value) is dict:
                for key in value:
                    require(type(key) is str and len(key) <= 64, "invalid_field", "snapshot")
                    budget -= len(key)
                value = value.values()
            stack.extend((child, depth + 1) for child in value)
        elif type(value) is str:
            require(len(value) <= 512 and all(c.isprintable() or c in "\u200c\u200d" for c in value),
                    "invalid_text", "snapshot")
            budget -= len(value)
        else:
            require(value is None or type(value) is bool, "invalid_type", "snapshot")
        budget -= 1
        require(budget >= 0, "size_limit", "snapshot")
    require(len(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()) <= MAX_BYTES,
            "size_limit", "snapshot")


def _id(value):
    require(type(value) is str and re.fullmatch(CODE, value), "invalid_identifier", "reference")
    return value


def _text(value):
    require(type(value) is str and normalized(value), "invalid_text", "name")
    return value


def _key(value):
    match = KEY.fullmatch(value) if type(value) is str else None
    require(match, "invalid_key", "typed key")
    state, kind, code = match.groups()
    if kind is None:
        kind, code = state.split(":")
    else:
        require(kind in PARENTS and PARENTS[kind], "invalid_kind", "typed key")
    return state, kind, code


def _scope(item, scope):
    require(all(item.get(k, v) == v for k, v in scope.items()), "scope_mismatch", "reference")


def _array(value, limit, minimum=0):
    require(type(value) is list and minimum <= len(value) <= limit, "invalid_count", "reference")
    return value


def _record(item, scope):
    fields(item, "tenant source key name start end parent evidence verified names short successors "
                 "boundary_review", "record")
    _scope(item, scope)
    key = item.get("key")
    state, kind, code = _key(key)
    _text(item.get("name"))
    if "short" in item:
        _text(item["short"])
    if "boundary_review" in item:
        _id(item["boundary_review"])
    _id(item.get("evidence"))
    verified = item.get("verified", False)
    require(type(verified) is bool, "invalid_verification", key)
    start, end = item.get("start"), item.get("end")
    first = day(start)
    if end is not None:
        require(first <= day(end), "invalid_interval", key)
    parent = item.get("parent")
    if parent is not None:
        root, parent_kind, _ = _key(parent)
        require(root == state and parent_kind in PARENTS[kind], "invalid_parent", key)
    names = _array(item.get("names", []), 12)
    for name in names:
        fields(name, "form text evidence", "name")
        require(name.get("form") in ("historical", "hi", "transliteration"), "invalid_form", key)
        _text(name.get("text"))
        _id(name.get("evidence"))
    successors = _array(item.get("successors", []), 12)
    for target in successors:
        require(target != key and _key(target)[:2] == (state, kind)
                and end is not None and end != LAST_DAY, "invalid_successor", key)
    require(len(set(successors)) == len(successors), "duplicate_successor", key)
    return dict(item, code=code, kind=kind, state=state, parent=parent, names=names, end=end,
                successors=successors, verified=verified)


def _through(row):
    return row["end"] or LAST_DAY


def _next(stamp):
    return (day(stamp) + timedelta(days=1)).isoformat()


def _active(row, stamp):
    return row["start"] <= stamp <= _through(row)


def _parent_mapping(row, versions):
    """Require an unbroken parent path across the whole child interval."""
    if not PARENTS[row["kind"]]:
        return "complete"
    if row["parent"] is None:
        return "incomplete"
    cursor = row["start"]
    for parent in versions.get(row["parent"], ()):
        if _through(parent) < cursor:
            continue
        if parent["start"] > cursor:
            break
        if parent["mapping"] != "complete":
            return parent["mapping"]
        if _through(parent) >= _through(row):
            return "complete"
        cursor = _next(_through(parent))
    return "quarantined"


class Edition:
    def __init__(self, release, scope):
        fields(release, "id source tenant evidence status published downloaded records", "release")
        require(all(release.get(k) == v for k, v in scope.items()), "scope_mismatch", "release")
        self.id = _id(release.get("id"))
        self.published = day(release.get("published")).isoformat()
        require(day(release.get("downloaded")) >= day(self.published), "invalid_download", self.id)
        _id(release.get("evidence"))
        self.status = release.get("status")
        require(self.status in ("validated", "withdrawn"), "invalid_status", self.id)
        self.raw = release
        self.revision = fingerprint(release)
        self.versions = defaultdict(list)
        for item in _array(release.get("records"), 512, 1):
            row = _record(item, scope)
            self.versions[row["key"]].append(row)

        for key, versions in self.versions.items():
            versions.sort(key=lambda r: r["start"])
            for prior, current in zip(versions, versions[1:]):
                require(_through(prior) < current["start"], "overlap", key)
                require(not prior["successors"] and _next(prior["end"]) == current["start"],
                        "recycled_code", key)
            last = versions[-1]
            for target in last["successors"]:
                require(target in self.versions and self.versions[target][0]["start"] == _next(last["end"]),
                        "invalid_successor", key)

        self.rows = [v for key in sorted(self.versions) for v in self.versions[key]]
        # PARENTS is topological. A missing or gapped path never creates an entity.
        for kind in PARENTS:
            for row in self.rows:
                if row["kind"] == kind:
                    row["mapping"] = _parent_mapping(row, self.versions)
        # Delegate the shared administrative levels to the dated C002 directory.
        regions = [dict(key=r["key"], kind=r["kind"], parent=r["parent"], state_code=r["state"],
                        start=r["start"], end=r["end"], label=r["name"], verified=r["verified"],
                        aliases=[a["text"] for a in r["names"]], evidence=r["evidence"])
                   for r in self.rows if r["kind"] in UPPER and r["mapping"] == "complete"]
        self.directory = Directory(dict(release=self.id, snapshot=self.published,
                                        source=scope["source"], regions=regions))

    def at(self, key, stamp):
        return next((r for r in self.versions.get(key, ()) if _active(r, stamp)), None)

    def chain(self, row, stamp):
        result = [row]
        while result[-1]["kind"] not in UPPER:
            result.append(self.at(result[-1]["parent"], stamp))
        top = self.directory.resolve(dict(id="path", date=stamp, raw=result[-1]["name"],
                                          source=self.id, key=result[-1]["key"]))
        require(top["status"] == "resolved", "invalid_chain", row["key"])
        result.extend(self.at(key, stamp) for key in top["ancestors"])
        return result


def _comparable(versions):
    """Successor membership is semantic. Preserve the supplied order in both editions."""
    return [dict(row, successors=sorted(row["successors"])) for row in versions]


def _boundary(before, current, *editions):
    """Find the interval requiring review, using only evidence available by this edition."""
    if before["parent"] == current["parent"]:
        return None
    start = max(before["start"], current["start"])
    end = min(_through(before), _through(current))
    if start > end:
        # A split transfers a ward on the day *after* the old interval closes.
        # The retirement may be documented in either of the two releases.
        if (current["kind"] != "ward" or _through(before) >= current["start"]
                or _next(before["end"]) != current["start"]):
            return None
        for edition in editions:
            old_body = edition.at(before["parent"], before["end"])
            if old_body and old_body["end"] == before["end"] and len(old_body["successors"]) > 1:
                break
        else:
            return None
        start, end = current["start"], _through(current)
    return dict(key=current["key"], old_parent=before["parent"], new_parent=current["parent"],
                start=start, end=None if end == LAST_DAY else end, evidence=current.get("boundary_review"))


def _internal_reviews(edition):
    """Detect adjacent changes even if one release supplies the entire history."""
    for key in sorted(edition.versions):
        versions = edition.versions[key]
        for before, current in zip(versions, versions[1:]):
            if change := _boundary(before, current, edition):
                yield change


def _diff(old, new, internal):
    left, right = old.versions, new.versions
    common = sorted(left.keys() & right.keys())
    changed = [key for key in common if _comparable(left[key]) != _comparable(right[key])]
    added = sorted(right.keys() - left.keys())
    review = []
    for key in changed:
        for current in right[key]:
            for before in left[key]:
                if change := _boundary(before, current, old, new):
                    review.append(change)
    for change in internal:
        if (change["key"] in changed or change["key"] in added) and change not in review:
            review.append(change)
    return dict(previous=old.id, release=new.id, added=added,
                removed=sorted(left.keys() - right.keys()), changed=changed, boundary_reviews=review)


def _review_changes(editions):
    """Carry unconfirmed reparenting forward, including for dependent units."""
    retired, prior = {}, []
    pending = defaultdict(list)
    diffs = []
    for edition in editions:
        if edition.status == "withdrawn":
            continue
        for key, versions in edition.versions.items():
            last = versions[-1]
            retirement = (last["end"], frozenset(last["successors"]))
            if key in retired:
                require(retirement == retired[key], "recycled_code", key)
            if last["successors"]:
                retired[key] = retirement
        internal = list(_internal_reviews(edition))
        changes = internal.copy()
        for old in prior:
            diff = _diff(old, edition, internal)
            if old is prior[-1]:
                diffs.append(diff)
            for change in diff["boundary_reviews"]:
                if change not in changes:
                    changes.append(change)
        for change in changes:
            if change["evidence"] is None:
                pending[edition.id, change["key"]].append(change)
        prior.append(edition)
    return diffs, pending


def _match(row, term, prefix):
    names = [dict(text=row["name"], form="official", evidence=row["evidence"]), *row["names"]]
    return [n for n in names if (normalized(n["text"]).startswith(term) if prefix
                                 else normalized(n["text"]) == term)]


def _lookup(edition, query, scope, pending):
    fields(query, "id tenant source evidence date raw kind parent district mode key", "assertion")
    _scope(query, scope)
    _id(query.get("id"))
    _id(query.get("evidence"))
    stamp = day(query.get("date")).isoformat()
    term = normalized(_text(query.get("raw")))
    kind = query.get("kind")
    require(kind is None or type(kind) is str and kind in PARENTS, "invalid_kind", "assertion")
    mode = query.get("mode", "exact")
    require(mode in ("exact", "suggest"), "invalid_mode", "assertion")
    prefix = mode == "suggest"
    for field in ("key", "parent"):
        if field in query:
            _key(query[field])
    district = normalized(_text(query["district"])) if "district" in query else None
    candidates, blockers = [], []
    for row in edition.rows:
        key = row["key"]
        if ((kind and kind != row["kind"]) or ("key" in query and query["key"] != key)
                or not _active(row, stamp)):
            continue
        matches = _match(row, term, prefix)
        if not matches:
            continue
        if row["mapping"] != "complete":
            blockers.append(dict(key=key, reason=row["mapping"]))
            continue
        path = edition.chain(row, stamp)
        if "parent" in query and not any(r["key"] == query["parent"] for r in path[1:]):
            continue
        area = next((r for r in path if r["kind"] == "district"), None)
        if district and not (area and _match(area, district, False)):
            continue
        if not all(r["verified"] for r in path):
            blockers.append(dict(key=key, reason="unverified"))
            continue
        if any(_active(c, stamp) for r in path for c in pending.get((edition.id, r["key"]), ())):
            blockers.append(dict(key=key, reason="boundary_review"))
            continue
        ancestors = [{k: r[k] for k in ("key", "name", "evidence")} for r in path[1:]]
        candidates.append(dict(key=key, kind=row["kind"], code=row["code"], name=row["name"],
                               start=row["start"], end=row["end"], evidence=row["evidence"],
                               parent=row["parent"], state=row["state"], ancestors=ancestors,
                               district=area["key"] if area else None, matches=matches,
                               city=next((r["key"] for r in path if r["kind"] in
                                          ("city", "town", "municipality")), None)))
    if prefix:
        status = "suggestions"
    elif blockers:
        status = "incomplete" if all(b["reason"] == "incomplete" for b in blockers) else "review"
    elif len(candidates) > 1:
        status = "ambiguous"
    else:
        status = "resolved" if candidates else "unmapped"
    selected = candidates[0] if status == "resolved" else {}
    return dict(id=query["id"], assertion=query, release=edition.id, revision=edition.revision,
                scope=scope.copy(), state=selected.get("state"),
                status=status, key=selected.get("key"), precision=selected.get("kind"),
                district=selected.get("district"), city=selected.get("city"), point=None,
                candidates=candidates, withheld=blockers)


def apply_reference_release(snapshot):
    """Validate complete local editions, preserve originals and resolve dated claims."""
    _bounded(snapshot)
    snapshot = deepcopy(snapshot)
    fields(snapshot, "tenant source releases pin queries", "snapshot")
    scope = {k: _id(snapshot.get(k)) for k in ("tenant", "source")}
    releases = _array(snapshot.get("releases"), 8, 1)
    total = 0
    for raw in releases:
        require(type(raw) is dict, "invalid_release", "snapshot")
        total += len(_array(raw.get("records"), 512, 1))
    require(total <= 1024, "record_limit", "snapshot")
    editions = [Edition(r, scope) for r in releases]
    editions.sort(key=lambda e: e.published)
    require(len({e.id for e in editions}) == len({e.published for e in editions}) == len(editions),
            "duplicate_release", "snapshot")
    valid = [e for e in editions if e.status == "validated"]
    require(valid, "no_validated_release", "snapshot")
    pin = _id(snapshot.get("pin", valid[-1].id))
    edition = next((e for e in valid if e.id == pin), None)
    require(edition, "invalid_pin", pin)
    diffs, pending = _review_changes(editions)
    queries = _array(snapshot.get("queries", []), 64)
    results, seen = [], set()
    count = 0
    for query in queries:
        result = _lookup(edition, query, scope, pending)
        require(result["id"] not in seen, "duplicate_query", result["id"])
        seen.add(result["id"])
        count += len(result["candidates"]) + len(result["withheld"])
        require(count <= 1024, "candidate_limit", "snapshot")
        results.append(result)
    warnings = [dict(release=e.id, reason="withdrawn") for e in editions if e.status == "withdrawn"]
    for row in edition.rows:
        reason = row["mapping"] if row["mapping"] != "complete" else None
        if not row["verified"]:
            warnings.append(dict(key=row["key"], start=row["start"], reason="unverified"))
        if reason:
            warnings.append(dict(key=row["key"], start=row["start"], reason=reason))
    for (release, key), changes in sorted(pending.items()):
        if release == pin:
            warnings.append(dict(key=key, reason="boundary_review", changes=changes))
    return dict(scope=scope, release=pin, revision=edition.revision, published=edition.published,
                snapshot_sha256=fingerprint(snapshot), downloaded=edition.raw["downloaded"],
                archive=deepcopy([e.raw for e in editions]), directory=deepcopy(edition.rows),
                diffs=diffs, results=results, warnings=warnings)
