"""Validate the declared panel. Never infer a buyer, grant or clock from a name."""

from datetime import datetime
from urllib.parse import urlsplit


def require(test, message):
    if not test:
        raise ValueError(message)


def text(value, field):
    require(isinstance(value, str) and value.strip() and value == value.strip(),
            f"{field} must be a nonempty trimmed string")
    return value


def rows(value, field):
    require(isinstance(value, list), f"{field} must be an array")
    return value


def labels(value, field):
    return sorted({text(item, field) for item in rows(value, field)})


def fields(obj, required, optional=""):
    require(isinstance(obj, dict), "Expected a JSON object")
    missing = set(required.split()) - obj.keys()
    unknown = obj.keys() - set((required + " " + optional).split())
    require(not missing, f"Missing fields {sorted(missing)}")
    require(not unknown, f"Unknown fields {sorted(unknown)}")


def instant(value):
    try:
        dt = datetime.fromisoformat(text(value, "timestamp"))
    except ValueError as exc:
        raise ValueError("Expected ISO 8601 timestamp with UTC offset") from exc
    require(dt.tzinfo is not None and "T" in value, "An explicit time and UTC offset are required")
    return dt


def link(value):
    parts = urlsplit(text(value, "official_url"))
    require(parts.scheme in {"https", "http"} and parts.hostname and parts.username is None
            and not any(c.isspace() for c in value), "Invalid public source URL")
    return value


def unique(records, field):
    """Exact repeated rows are idempotent. Conflicting rows fail before publication."""
    result = {}
    for row in rows(records, field):
        require(isinstance(row, dict), f"Expected an object in {field}")
        key = text(row.get("id"), f"{field}.id")
        require(result.setdefault(key, row) == row, f"Conflicting {field} ID {key}")
    return result


def directory(records):
    """Directory IDs are stable keys. Only explicit aliases may share a legal buyer."""
    buyers, aliases = {}, {}
    for row in rows(records, "authorities"):
        fields(row, "id jurisdiction kind", "aliases offices parent")
        key = text(row["id"], "authority.id")
        jurisdiction = text(row["jurisdiction"], "jurisdiction")
        level, _, region = jurisdiction.partition("/")
        require(jurisdiction == "centre" or (level in {"state", "ut"} and region.strip()),
                "Expected centre, state/<name> or ut/<name>")
        entity = dict(jurisdiction=jurisdiction, kind=text(row["kind"], "kind"),
                      parent=row.get("parent"), aliases=[], offices=[])
        stored = buyers.setdefault(key, entity)
        require(all(stored[k] == entity[k] for k in ("jurisdiction", "kind", "parent")),
                f"Conflicting authority {key}")
        for name in ("aliases", "offices"):
            stored[name] = labels(stored[name] + rows(row.get(name, []), name), name)
        for alias in stored["aliases"]:
            require(aliases.setdefault((jurisdiction, alias), key) == key,
                    f"Ambiguous alias {alias} in {jurisdiction}")
    for key in buyers:
        seen = set()
        current = key
        while current is not None:
            text(current, "parent")
            require(current in buyers and current not in seen, "Invalid authority hierarchy")
            seen.add(current)
            current = buyers[current]["parent"]
    return buyers


def source_panel(records, buyers):
    panel = {}
    for key, source in unique(records, "sources").items():
        fields(source, "id buyer", "checked_at target_minutes")
        buyer = text(source["buyer"], "source.buyer")
        require(buyer in buyers, f"Unknown buyer {buyer}")
        target = source.get("target_minutes")
        require(target is None or (type(target) is int and target > 0),
                "Check targets must be positive whole minutes")
        checked = source.get("checked_at")
        if checked is not None:
            instant(checked)
        panel[key] = dict(buyer=buyer, checked_at=checked, target_minutes=target,
                          status="unmeasured" if checked else "unverified", recall=None)
    return panel
