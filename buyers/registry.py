"""Build a hierarchy from cited registry rows and explicit notice identifiers."""

from policy.model import fields, rows, text


def _index(panel, table, required, optional=""):
    index = {}
    for row in rows(panel[table], table):
        fields(row, required, optional)
        for field, value in row.items():
            if field == "printed_name":
                if not isinstance(value, str) or not value.strip():
                    raise ValueError("Expected a nonempty printed_name")
            elif value is not None or field in required.split():
                text(value, f"{table}.{field}")
        if row["id"] in index:
            raise ValueError(f"Duplicate {table} ID {row['id']}")
        index[row["id"]] = row.copy()
    return index


def _resolve(observation, offices, buyers):
    """A supplied buyer ID can corroborate an office link, never supply a missing one."""
    office = offices.get(observation.get("office_id"))
    if not observation.get("office_id"):
        reason = "missing_office"
    elif not office:
        reason = "unknown_office"
    elif not office.get("buyer_id"):
        reason = "missing_parent"
    elif office["buyer_id"] not in buyers:
        reason = "unknown_parent"
    elif observation.get("buyer_id") not in (None, office["buyer_id"]):
        reason = "conflicting_parent"
    else:
        return dict(observation=observation, status="resolved",
                    office_id=office["id"], buyer_id=office["buyer_id"])
    return dict(observation=observation, status="unresolved", reason=reason,
                office_id=None, buyer_id=None)


def evaluate(panel):
    """Keep every observation and emit each referenced office and buyer once."""
    fields(panel, "legal_buyers offices observations")
    buyers = _index(panel, "legal_buyers", "id name evidence")
    offices = _index(panel, "offices", "id name evidence", "buyer_id")
    observations = _index(panel, "observations", "id printed_name source", "office_id buyer_id")
    if buyers.keys() & offices.keys():
        raise ValueError("Legal buyers and offices require distinct IDs")

    results = [_resolve(row, offices, buyers) for row in observations.values()]
    matched_buyers = {}
    matched_offices = {}
    for result in results:
        if result["status"] == "resolved":
            buyer, office = result["buyer_id"], result["office_id"]
            matched_buyers[buyer] = buyers[buyer]
            matched_offices[office] = offices[office]
    return dict(legal_buyers=list(matched_buyers.values()), offices=list(matched_offices.values()),
                results=results)
