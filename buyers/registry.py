"""Resolve notices against one cited edition of the buyer registry."""

from policy.model import fields, require, rows, text

from .names import Names
from .organization import ROLES, lineage, project, review_merges, validate_hierarchy


def _index(panel, table, required, optional=""):
    index = {}
    for row in rows(panel[table], table):
        fields(row, required, optional)
        for field, value in row.items():
            if field in ("printed_name", "official_name", "raw_unit"):
                require(isinstance(value, str) and value.strip(), f"Expected a nonempty {field}")
            elif field == "page":
                require(type(value) is int and value > 0, "Expected a positive integer page")
            elif value is not None or field not in ("buyer_id", "office_id"):
                text(value, f"{table}.{field}")
        require(row["id"] not in index, f"Duplicate {table} ID {row['id']}")
        index[row["id"]] = row.copy()
    return index


def _resolve(observation, offices, buyers, names):
    """Only the issuing office can supply its legal parent."""
    office_id, reason, details = names.resolve(observation)

    def unresolved(why):
        return dict(observation=observation, status="unresolved", reason=why,
                    office_id=None, buyer_id=None, **details)

    if reason:
        return unresolved(reason)
    if not office_id:
        return unresolved("missing_office")
    if office_id not in offices:
        return unresolved("unknown_office")
    buyer_id = offices[office_id].get("buyer_id")
    if not buyer_id:
        return unresolved("missing_parent")
    if buyer_id not in buyers:
        return unresolved("unknown_parent")
    if observation.get("buyer_id") not in (None, buyer_id):
        return unresolved("conflicting_parent")

    office_path = lineage(offices, office_id)
    reason, dates = names.check_path(observation, office_path, buyer_id)
    details.update(dates)
    if reason:
        return unresolved(reason)

    roles = {role: observation[role] for role in ROLES if role in observation}
    if any(key not in buyers for key in roles.values()):
        return unresolved("unknown_role")
    buyer_path = lineage(buyers, buyer_id)
    related = buyer_path[:-1]  # The owning buyer was already checked with its office.
    for key in roles.values():
        related.extend(lineage(buyers, key))
    if related:
        reason = names.check_active(observation, related)
        if reason:
            return unresolved(reason)
    if roles:
        details["roles"] = roles
    if "page" in observation:
        details["evidence"] = dict(source=observation["source"], page=observation["page"])

    # Preserve the original two-level response for plain, unclassified links.
    path = buyer_path + office_path
    if len(path) > 2 or "category" in buyers[buyer_id] or "category" in offices[office_id]:
        details["path"] = path
    return dict(observation=observation, status="resolved",
                office_id=office_id, buyer_id=buyer_id, **details)


def evaluate(panel):
    """Validate an edition before resolving or exporting any observation."""
    fields(panel, "legal_buyers offices observations",
           "portal_accounts abbreviations official_names successors merge_proposals reports")
    buyers = _index(panel, "legal_buyers", "id name evidence",
                    "category subtype registration_id parent_id deactivated_on")
    offices = _index(panel, "offices", "id name evidence",
                     "buyer_id category parent_id deactivated_on")
    observations = _index(panel, "observations", "id printed_name source",
                          "office_id buyer_id raw_unit page portal_tenant portal_code "
                          "abbreviation state official_name notice_date " + " ".join(ROLES))
    require(not buyers.keys() & offices.keys(), "Legal buyers and offices require distinct IDs")
    validate_hierarchy(buyers, offices)
    names = Names(panel, buyers, offices)
    results = [_resolve(row, offices, buyers, names) for row in observations.values()]
    report = project(results, buyers, offices, panel.get("reports", []))
    report.update(names.export())
    if "merge_proposals" in panel:
        proposals = _index(panel, "merge_proposals", "id left_id right_id evidence")
        report["merge_review"] = review_merges(proposals.values(), buyers)
    return report
