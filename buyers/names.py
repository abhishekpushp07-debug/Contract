"""Check cited office aliases, dated legal names and successor links offline."""

from datetime import date
from graphlib import CycleError, TopologicalSorter
from unicodedata import normalize

from policy.model import fields, require, rows, text


def _key(label):
    """Only for comparison. Never replace a source string with this key."""
    return normalize("NFC", " ".join(label.split()).casefold())


def _day(value, field):
    try:
        day = date.fromisoformat(text(value, field))
    except ValueError as exc:
        raise ValueError(f"Expected YYYY-MM-DD for {field}") from exc
    require(day.isoformat() == value, f"Expected YYYY-MM-DD for {field}")
    return value  # Canonical calendar dates sort chronologically.


def _inactive(day, index, ids, reason):
    for key in ids:
        end = index[key].get("deactivated_on")
        if end and not day:
            return "missing_notice_date"
        if end and day >= end:
            return reason
    return None


_TABLES = {
    "portal_accounts": ("tenant code office_id evidence", ""),
    "abbreviations": ("abbreviation state office_id evidence", ""),
    "official_names": ("buyer_id name language evidence", "valid_from valid_to"),
    "successors": ("buyer_id successor_id effective_on evidence", ""),
}


def _records(table, records, buyers, offices):
    for row in rows(records, table):
        fields(row, *_TABLES[table])
        for field, value in row.items():
            if field == "name":
                require(isinstance(value, str) and value.strip(), "Expected a nonempty official name")
            elif field in ("valid_from", "valid_to", "effective_on"):
                _day(value, field)
            else:
                text(value, f"{table}.{field}")
                if field in ("buyer_id", "successor_id"):
                    require(value in buyers, f"Unknown legal buyer in {table}")
                elif field == "office_id":
                    require(value in offices, f"Unknown office in {table}")
        if "valid_from" in row and "valid_to" in row:
            require(row["valid_from"] < row["valid_to"], "Empty official name validity period")
        yield row.copy()


class Names:
    """One trusted registry edition, with separate indexes for each scope."""

    def __init__(self, panel, buyers, offices):
        self.buyers, self.offices = buyers, offices
        for index in (buyers, offices):
            for row in index.values():
                if "deactivated_on" in row:
                    _day(row["deactivated_on"], "deactivated_on")

        self.tables = {table: list(_records(table, panel[table], buyers, offices))
                       for table in _TABLES if table in panel}
        self.accounts = {}
        self.abbreviations = {}
        self.titles = {}
        for row in self.tables.get("portal_accounts", []):
            key = row["tenant"], row["code"]
            self.accounts.setdefault(key, []).append(row["office_id"])
        for row in self.tables.get("abbreviations", []):
            label = _key(row["abbreviation"])
            for state in (row["state"], None):  # Unscoped candidates are for review only.
                self.abbreviations.setdefault((label, state), []).append(row["office_id"])
        for row in self.tables.get("official_names", []):
            self.titles.setdefault(row["buyer_id"], []).append(row)

        succession = TopologicalSorter()
        for row in self.tables.get("successors", []):
            succession.add(row["successor_id"], row["buyer_id"])
        try:
            succession.prepare()
        except CycleError as exc:
            raise ValueError("Successor cycle") from exc

    def export(self):
        return {table: [row.copy() for row in records] for table, records in self.tables.items()}

    def resolve(self, observation):
        """Return candidate ID, failure reason and any review details."""
        if "notice_date" in observation:
            _day(observation["notice_date"], "notice_date")

        office = observation.get("office_id")
        tenant, code = observation.get("portal_tenant"), observation.get("portal_code")
        abbreviation, state = observation.get("abbreviation"), observation.get("state")
        if not (tenant or code or abbreviation):
            return office, None, {}

        claims = []
        if tenant or code:
            if not (tenant and code):
                reason = "missing_tenant" if code else "missing_portal_code"
                return None, reason, dict(candidate_office_ids=[])
            claims.append(self.accounts.get((tenant, code), []))
        if abbreviation:
            claims.append(self.abbreviations.get((_key(abbreviation), state), []))

        candidates = dict.fromkeys(claims[0])
        for claim in claims[1:]:
            allowed = set(claim)
            candidates = {key: None for key in candidates if key in allowed}
        details = dict(candidate_office_ids=list(candidates))
        if abbreviation and not state:
            return None, "missing_state", details
        if not candidates:
            return None, "conflicting_alias" if all(claims) else "unknown_alias", details
        if office:
            if office not in candidates:
                return None, "conflicting_office", details
            return office, None, details
        if len(candidates) > 1:
            return None, "ambiguous_office", details
        return next(iter(candidates)), None, details

    def check_active(self, observation, buyer_ids):
        """Check the same notice date for each identified legal participant."""
        return _inactive(observation.get("notice_date"), self.buyers, buyer_ids, "inactive_buyer")

    def check_path(self, observation, office_ids, buyer_id):
        """Check the original issuing path at notice time, without following successors."""
        day = observation.get("notice_date")
        reason = (_inactive(day, self.offices, office_ids, "inactive_office")
                  or self.check_active(observation, [buyer_id]))
        if reason:
            return reason, {}

        titles = self.titles.get(buyer_id, [])
        if not day and any("valid_from" in row or "valid_to" in row for row in titles):
            return "missing_notice_date", {}
        current = [row.copy() for row in titles
                   if ("valid_from" not in row or row["valid_from"] <= day)
                   and ("valid_to" not in row or day < row["valid_to"])]
        details = dict(official_names=current) if titles else {}
        if "official_name" in observation:
            query = _key(observation["official_name"])
            if not any(_key(row["name"]) == query for row in current):
                return "conflicting_name", details
        return None, details
