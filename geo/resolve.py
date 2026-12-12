"""Resolve publication claims separately from search names and directory revisions."""

from copy import deepcopy

from .directory import Catalog, PARENTS, day, fields, normalized, require, text


def as_of(releases, date):
    """Select by publication of the directory, independently of each notice's date."""
    day(date)
    seen, by_date = set(), {}
    for item in releases:
        require(isinstance(item, dict), "invalid_fields", "release")
        name = text(item.get("release"), "release")
        stamp = day(item.get("snapshot")).isoformat()
        require(name not in seen and stamp not in by_date, "duplicate_snapshot", stamp)
        seen.add(name)
        by_date[stamp] = item
    selected = max((stamp for stamp in by_date if stamp <= date), default=None)
    require(selected, "no_snapshot", date)
    return Directory(by_date[selected])


def _query(assertion):
    fields(assertion, "id date raw source kind parent key role nationwide", "assertion")
    text(assertion.get("id"), "id")
    text(assertion.get("source"), "source")
    day(assertion.get("date"))
    require(isinstance(assertion.get("raw"), str), "invalid_text", "raw")
    role = assertion.get("role", "worksite")
    require(role in ("issuer", "responsibility", "district", "worksite"), "invalid_role", role)
    kind = assertion.get("kind")
    if kind is not None:
        require(text(kind, "kind") in PARENTS, "invalid_kind", kind)
    for name in ("key", "parent"):
        if assertion.get(name) is not None:
            text(assertion[name], name)
    nationwide = assertion.get("nationwide", False)
    require(type(nationwide) is bool, "invalid_scope", "nationwide")
    if role == "district":
        require(kind in (None, "district"), "invalid_scope", role)
        kind = "district"
    if nationwide:
        require(kind in (None, "national") and assertion.get("parent") is None,
                "invalid_scope", "nationwide")
        kind = "national"
    return dict(assertion, role=role, kind=kind, nationwide=nationwide)


class Directory(Catalog):
    def _possible(self, query):
        if query.get("key"):
            return {query["key"]}
        if query["nationwide"]:
            return self._national
        return self._names.get(normalized(query["raw"]), set())

    def _name_match(self, row, query):
        if query.get("key"):
            return "key", None
        if query["nationwide"]:
            return "national", None
        lookup = normalized(query["raw"])
        if query["raw"] != row["label"] and query["raw"] in row["aliases"]:
            return "alias", row
        if normalized(row["label"]) == lookup:
            return "label", row
        if any(normalized(alias) == lookup for alias in row["aliases"]):
            return "alias", row
        # Official names bridge versions of the same entity. An alias alone
        # expires with its row. A split or merge never rewrites a past identity.
        for version in self._versions[row["key"]]:
            if normalized(version["label"]) == lookup:
                return "other_version_label", version
        return None, None

    def _matches(self, query, keys):
        """Yield a dated record, its ancestors and the supporting name version."""
        for key in sorted(keys):
            row = self._at(key, query["date"])
            if not row or (query["kind"] and row["kind"] != query["kind"]):
                continue
            matched_by, name_row = self._name_match(row, query)
            if not matched_by:
                continue
            chain = self._chain(row, query["date"])
            if query.get("parent") and not any(query["parent"] == p["key"] for p in chain[1:]):
                continue
            yield chain, matched_by, name_row

    @staticmethod
    def _candidate(chain, matched_by, name_row):
        def first_of(*kinds):
            return next((row["key"] for row in chain if row["kind"] in kinds), None)

        candidate = deepcopy(chain[0])
        candidate.update(
            state_code=first_of("state", "ut"), district=first_of("district"),
            city=first_of("city", "municipality", "town"), matched_by=matched_by,
            ancestors=[p["key"] for p in chain[1:]],
            parent_sources=[{k: p[k] for k in ("key", "evidence", "verified")} for p in chain[1:]],
            chain_verified=all(p["verified"] for p in chain)
            and (name_row is None or name_row["verified"]),
        )
        if name_row:
            candidate["name_source"] = {field: name_row[field]
                                        for field in ("label", "start", "end", "evidence", "verified")}
        return candidate

    def _candidates(self, query):
        return [self._candidate(*match) for match in self._matches(query, self._possible(query))]

    def search(self, raw, date, kind=None, parent=None):
        """Search names or aliases for entities active on the given day."""
        query = _query(dict(id="search", source="query", raw=raw, date=date,
                            kind=kind, parent=parent))
        return self._candidates(query)

    def _edition(self):
        return dict(release=self.release, snapshot=self.snapshot, revision=self.revision,
                    directory_source=self.source)

    def resolve(self, assertion):
        query = _query(assertion)
        candidates = self._candidates(query)
        chosen = candidates[0] if len(candidates) == 1 else {}
        status = "resolved" if chosen else "ambiguous" if candidates else "unmapped"
        result = {k: query[k] for k in ("id", "date", "source", "raw", "role")}
        result.update({k: chosen.get(k) for k in ("key", "label", "kind", "state_code", "parent",
                                                 "district", "city", "verified", "chain_verified",
                                                 "evidence")})
        result.update(self._edition())
        result.update(status=status, candidates=candidates, assertion=deepcopy(assertion),
                      ancestors=list(chosen.get("ancestors", [])))
        return result

    def notice(self, assertions):
        """Resolve one notice without transferring office or remit to the worksite."""
        require(isinstance(assertions, list) and assertions, "invalid_assertions", "notice")
        rows = [self.resolve(a) for a in assertions]
        require(len({r["id"] for r in rows}) == len(rows), "duplicate_assertion", "notice")
        districts = [r for r in rows if r["role"] == "district" and r["key"]]
        work = [r for r in rows if r["role"] == "worksite" and r["key"]]
        disputed = len({r["key"] for r in districts}) > 1 or any(
            (site[k] and site[k] != claim[k])
            for site in work for claim in districts for k in ("district", "state_code")
        )
        review = [r["id"] for r in rows if r["status"] != "resolved" or not r["chain_verified"]]
        if disputed:
            review = [r["id"] for r in rows if r["role"] in ("worksite", "district")
                      or r["id"] in review]
        return dict(assertions=rows, review=review,
                    status="disputed" if disputed else "review" if review else "ok")


def worksite_filter(notices, key):
    """Filter worksite claims with a verified path, withholding disputed geography."""
    text(key, "key")
    return [notice for notice in notices if notice["status"] != "disputed"
            and any(row["role"] == "worksite" and row["status"] == "resolved"
                    and row["chain_verified"]
                    and (row["key"] == key or key in row["ancestors"])
                    for row in notice["assertions"])]
