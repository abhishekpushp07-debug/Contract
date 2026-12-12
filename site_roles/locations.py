"""Resolve whole place names against one dated jurisdiction and feature register."""
import re

from geo import Directory
from geo.directory import LAST_DAY, day, fingerprint, normalized
from lots.model import bounded, plain
from policy.model import fields, require

FEATURES = ("airport", "building", "station", "road", "block")
LEVELS = ("state", "ut", "district", "city", "municipality", "town", "ward")
MAX_CANDIDATES = 32


def _dated(row):
    require(day(row["start"]) <= day(row.get("end") or LAST_DAY), "Invalid directory interval")
    if "end" in row and row["end"] is not None:
        day(row["end"])
    plain(row["evidence"])
    plain(row["target"], 128)


def _active(row, issued):
    return row["start"] <= issued <= (row.get("end") or LAST_DAY)


def _place(candidate, feature=None):
    # Do not expose all directory aliases, or treat a local feature as a coordinate.
    result = {k: candidate[k] for k in (
        "key", "label", "kind", "state_code", "district", "city", "ancestors", "matched_by",
        "chain_verified", "evidence", "parent_sources", "start", "end")}
    result["name_source"] = candidate.get("name_source")
    result["feature"] = feature
    result["precision"] = feature["kind"] if feature else candidate["kind"]
    if feature:
        result["chain_verified"] &= feature["verified"]
    return result


def _typed(name):
    level, _, rest = name.strip().partition(" ")
    if level.lower() in (*LEVELS, "block") and rest:
        return level.lower(), rest.strip()
    return None, name.strip()


def _failure(status, candidates, context=None):
    return dict(status=status, place=None, candidates=candidates, context=context)


def _in_context(candidate, key):
    return key == candidate["key"] or key in candidate["ancestors"]


class Gazetteer:
    """A pinned directory. All lookups require an issuer date."""

    def __init__(self, panel):
        release = panel["directory"]
        require(isinstance(release, dict), "Expected directory")
        for row in bounded(release.get("regions"), "regions", 4096):
            require(isinstance(row, dict), "Expected region")
            for field in ("key", "parent", "label", "evidence", "hi"):
                if row.get(field) is not None:
                    value = row[field]
                    require(isinstance(value, str) and len(value) <= (1024 if field == "evidence" else 128),
                            "Long directory value")
            for alias in bounded(row.get("aliases", []), "aliases", 32):
                plain(alias, 128)
        self.directory = Directory(release)
        features = bounded(panel.get("features", []), "features", 1024)
        self.index = {}
        for row in features:
            fields(row, "kind label target start verified evidence", "end")
            _dated(row)
            plain(row["label"], 256)
            require(row["kind"] in FEATURES and type(row["verified"]) is bool, "Invalid feature")
            if row["kind"] == "station":
                require(re.fullmatch("[A-Z0-9]{1,12}", row["label"]), "Invalid station code")
            self.index.setdefault(normalized(row["label"]), []).append(row)
        self.codes = bounded(panel.get("lgd", []), "lgd", 4096)
        for row in self.codes:
            fields(row, "code target start approved evidence", "end")
            _dated(row)
            require(re.fullmatch("[0-9]{1,18}", plain(row["code"]))
                    and type(row["approved"]) is bool, "Invalid LGD mapping")
        self.edition = dict(release=self.directory.release, snapshot=self.directory.snapshot,
                            source=self.directory.source, revision=self.directory.revision,
                            features_sha256=fingerprint(features), lgd_sha256=fingerprint(self.codes))

    def by_key(self, key, issued):
        result = self.directory.resolve(dict(id="anchor", key=key, raw="", date=issued,
                                             source=self.directory.source))
        return result["candidates"][0] if result["candidates"] else None

    def _attach(self, place, issued):
        records = [row for row in self.codes if _active(row, issued)]
        claims = [row for row in records if row["target"] == place["key"]]
        if not claims:
            return
        row = claims[0]
        if len(claims) == 1 and row["approved"] and sum(c["code"] == row["code"] for c in records) == 1:
            place["lgd"] = row
        else:
            place["lgd_review"] = True

    def _lookup(self, name, issued, kind):
        if kind in ("block", "station"):
            results = []
        else:
            results = [_place(r) for r in self.directory.search(name, issued, kind)]
            if kind == "ward":
                seen = {r["key"] for r in results}
                results.extend(_place(r) for r in self.directory.search("Ward " + name, issued, kind)
                               if r["key"] not in seen)
        features = [row for row in self.index.get(normalized(name), ())
                    if (kind == row["kind"] or (not kind and row["kind"] not in ("station", "block")))
                    and _active(row, issued)
                    and (kind != "station" or row["label"] == name)]
        require(len(results) + len(features) <= MAX_CANDIDATES, "Too many candidate places")
        for row in features:
            candidate = self.by_key(row["target"], issued)
            require(candidate and candidate["kind"] in (
                ("district",) if row["kind"] == "block" else ("city", "municipality", "town", "district")),
                "Feature lacks dated jurisdiction")
            results.append(_place(candidate, row))
        return results

    def locate(self, raw, issued, *, kind=None):
        """Optional comma suffix identifies a separate ancestor, never a fallback match."""
        name, comma, suffix = raw.partition(",")
        if not comma and not kind and normalized(name) not in self.index:
            left, sep, right = name.rpartition(" in ")
            if sep and normalized(left) in self.index:
                name, comma, suffix = left, sep, right
        whole = name.strip()
        prefix = None
        if not kind:
            prefix, name = _typed(name)
        choices = self._lookup(name.strip(), issued, kind or prefix)
        kind = kind or prefix
        # A building's full name can itself start with a level word.
        if prefix and normalized(whole) in self.index:
            choices.extend(self._lookup(whole, issued, None))
            require(len(choices) <= MAX_CANDIDATES, "Too many candidate places")
        context = None
        if comma:
            level, value = _typed(suffix)
            if level == "block":
                return _failure("invalid_context", choices)
            options = self.directory.search(value, issued, level)
            require(len(options) <= MAX_CANDIDATES, "Too many context candidates")
            if len(options) != 1 or not options[0]["chain_verified"]:
                return _failure("uncertain_context", choices, [_place(o) for o in options])
            context = _place(options[0])
        if kind == "block" and (not context or context["kind"] != "district"):
            return _failure("district_required", choices, context)
        if kind == "ward" or any(c["kind"] == "ward" for c in choices):
            if not context or context["kind"] not in ("municipality", "town", "city"):
                return _failure("local_body_required", choices, context)
        eligible = choices
        if context:
            eligible = [c for c in choices if _in_context(c, context["key"])]
            if not eligible and choices:
                return _failure("context_conflict", choices, context)
        if len(eligible) != 1:
            return _failure("ambiguous" if eligible else "unmapped", eligible, context)
        place = eligible[0]
        if not place["chain_verified"]:
            return _failure("unverified", eligible, context)
        self._attach(place, issued)
        return dict(status="verified", place=place, candidates=[], context=context)

    def corridor(self, raw, issued):
        endpoints = raw.split(" -> ")
        if len(endpoints) != 2:
            return _failure("invalid_route", [])
        resolved = [self.locate(item, issued) for item in endpoints]
        if (any(item["place"] is None for item in resolved)
                or len({(item["place"]["key"], fingerprint(item["place"]["feature"]))
                        for item in resolved}) != 2):
            return _failure("uncertain_route", resolved)
        place = dict(precision="corridor", endpoints=resolved)
        return dict(status="verified", place=place, candidates=[], context=None)
