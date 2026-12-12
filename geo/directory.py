"""Validation and indexing of a single dated geography release."""

from collections import defaultdict
from copy import deepcopy
from datetime import date as Date
import hashlib
import json
import unicodedata


class DirectoryError(ValueError):
    """A stable error code plus a diagnostic for the importing operator."""

    def __init__(self, code, detail):
        self.code = code
        super().__init__(f"{code}: {detail}")


def require(condition, code, detail):
    if not condition:
        raise DirectoryError(code, detail)


def text(value, field):
    require(isinstance(value, str) and value.strip(), "invalid_text", field)
    return value


def fields(value, allowed, field):
    require(isinstance(value, dict) and value.keys() <= set(allowed.split()),
            "invalid_fields", field)


def day(value):
    """Require a calendar day in YYYY-MM-DD format, including for historic reads."""
    try:
        parsed = Date.fromisoformat(value)
    except (TypeError, ValueError):
        raise DirectoryError("invalid_date", str(value)) from None
    require(parsed.isoformat() == value, "invalid_date", value)
    return parsed


def normalized(value):
    # Fold Latin accents, preserving meaningful combining marks in Indian scripts.
    chars, latin = [], False
    for char in unicodedata.normalize("NFD", value.casefold()):
        if not unicodedata.category(char).startswith("M"):
            latin = unicodedata.name(char, "").startswith("LATIN ")
        elif latin:
            continue
        chars.append(char)
    return " ".join(unicodedata.normalize("NFC", "".join(chars)).split())


def fingerprint(value):
    data = json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


PARENTS = {
    "national": (), "state": (), "ut": (),
    "district": ("state", "ut"),
    "municipality": ("district",), "town": ("district",), "city": ("district",),
    "ward": ("municipality", "town", "city", "district"),
}
LAST_DAY = Date.max.isoformat()


def _row(item):
    fields(item, "key kind label start end parent aliases verified evidence state_code hi", "region")
    row = dict(end=None, parent=None, aliases=[], verified=False, evidence=None)
    row.update(deepcopy(item))
    key = text(row.get("key"), "key")
    text(row.get("label"), "label")
    require(text(row.get("kind"), "kind") in PARENTS, "invalid_kind", key)
    for field in ("parent", "state_code", "hi", "evidence"):
        if row.get(field) is not None:
            text(row[field], field)
    day(row.get("start"))
    if row["end"] is not None:
        require(day(row["end"]) >= day(row["start"]), "invalid_interval", key)
    require(isinstance(row["aliases"], list), "invalid_aliases", key)
    for alias in row["aliases"]:
        text(alias, "alias")
    if row.get("hi") and row["hi"] not in row["aliases"]:
        row["aliases"].append(row["hi"])
    require(type(row["verified"]) is bool, "invalid_verification", key)
    require(not row["verified"] or row["evidence"], "missing_evidence", key)
    return row


def _disjoint(versions, key):
    versions.sort(key=lambda row: row["start"])
    for prior, current in zip(versions, versions[1:]):
        require((prior["end"] or LAST_DAY) < current["start"], "overlap", key)


class Catalog:
    """A detached copy of one input release. Query methods return fresh records."""

    def __init__(self, data):
        fields(data, "release snapshot source regions changes metadata", "release")
        require(isinstance(data.get("metadata", {}), dict), "invalid_metadata", "release")
        self.metadata = deepcopy(data.get("metadata", {}))
        self.release = text(data.get("release"), "release")
        self.snapshot = day(data.get("snapshot")).isoformat()
        self.source = text(data.get("source"), "source")
        require(isinstance(data.get("regions"), list), "invalid_regions", self.release)
        self._versions = defaultdict(list)
        self._names = defaultdict(set)
        self._national = set()
        for item in data["regions"]:
            row = _row(item)
            key = row["key"]
            self._versions[key].append(row)
            if row["kind"] == "national":
                self._national.add(key)
            for name in [row["label"], *row["aliases"]]:
                self._names[normalized(name)].add(key)
        for key, versions in self._versions.items():
            require(len({v["kind"] for v in versions}) == 1, "changed_kind", key)
            _disjoint(versions, key)
        _disjoint([v for key in self._national for v in self._versions[key]], "national")
        for versions in self._versions.values():
            for row in versions:
                self._validate_chain(row)
        self._events = self._changes(data.get("changes", []))
        self.revision = fingerprint(data)

    def _at(self, key, date):
        for row in self._versions.get(key, ()):
            if row["start"] <= date <= (row["end"] or LAST_DAY):
                return row
        return None

    def _chain(self, row, date):
        chain = [row]
        while chain[-1]["parent"]:
            chain.append(self._at(chain[-1]["parent"], date))
        return chain

    def _validate_chain(self, row):
        """Check every span of parent validity, including revisions mid-child."""
        key = row["key"]
        stack = [(row, row["start"], row["end"] or LAST_DAY, ())]
        while stack:
            child, start, end, path = stack.pop()
            require(child["key"] not in path, "cycle", key)
            parent = child["parent"]
            if parent is None:
                require(not PARENTS[child["kind"]], "invalid_parent", key)
                state = None if child["kind"] == "national" else child["key"]
                if row.get("state_code") is not None or row["kind"] == "district":
                    require(row.get("state_code") == state, "invalid_parent", key)
                continue
            cursor = start
            for version in self._versions.get(parent, ()):
                stop = min(version["end"] or LAST_DAY, end)
                if stop < cursor:
                    continue
                require(version["start"] <= cursor, "invalid_parent", key)
                stack.append((version, cursor, stop, (*path, child["key"])))
                if stop == end:
                    break
                cursor = Date.fromordinal(day(stop).toordinal() + 1).isoformat()
            else:
                raise DirectoryError("invalid_parent", key)
        if row["parent"] is not None:
            parent_kind = self._versions[row["parent"]][0]["kind"]
            require(parent_kind in PARENTS[row["kind"]], "invalid_parent", key)

    def _changes(self, events):
        require(isinstance(events, list), "invalid_changes", self.release)
        links = set()
        for event in events:
            fields(event, "before after date", "change")
            before = text(event.get("before"), "before")
            after = text(event.get("after"), "after")
            date = day(event.get("date"))
            require(date > Date.min and before != after, "invalid_change", before)
            prior_day = Date.fromordinal(date.toordinal() - 1).isoformat()
            old, new = self._at(before, prior_day), self._at(after, date.isoformat())
            require(old and new and old["end"] == prior_day and new["start"] == date.isoformat(),
                    "invalid_change", before)
            link = (before, after, date.isoformat())
            require(link not in links, "duplicate_change", before)
            links.add(link)
        return sorted(links, key=lambda link: (link[2], link[0], link[1]))

    def predecessors(self, key):
        text(key, "key")
        out = []
        for before, after, date in self._events:
            if after == key:
                prior_day = Date.fromordinal(day(date).toordinal() - 1).isoformat()
                out.append(dict(deepcopy(self._at(before, prior_day)), date=date))
        return out

    def successors(self, key):
        text(key, "key")
        return [dict(deepcopy(self._at(after, date)), date=date)
                for before, after, date in self._events if before == key]

    def coverage(self, date, kind="district"):
        day(date)
        require(text(kind, "kind") in PARENTS, "invalid_kind", kind)
        active = [row for key in self._versions
                  if (row := self._at(key, date)) and row["kind"] == kind]
        verified = sorted(row["key"] for row in active
                          if all(p["verified"] for p in self._chain(row, date)))
        return dict(date=date, kind=kind, named=len(active), verified=len(verified),
                    verified_keys=verified, named_keys=sorted(row["key"] for row in active))
