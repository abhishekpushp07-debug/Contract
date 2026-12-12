"""Validate reporting lines and build review and coverage projections."""

from policy.model import require, rows


ROLES = ("agent_id", "beneficiary_id", "owner_id", "executor_id")


def validate_hierarchy(buyers, offices):
    """Validate the entire edition before lookup, including unobserved branches."""
    for index in (buyers, offices):
        checked = set()
        for key in index:
            chain = set()
            while key is not None and key not in checked:
                require(key in index, f"Unknown hierarchy parent {key}")
                require(key not in chain, "Hierarchy cycle")
                chain.add(key)
                key = index[key].get("parent_id")
            checked.update(chain)

    # The administrative parent cannot confer or override legal identity.
    for office in offices.values():
        if "parent_id" in office:
            parent = offices[office["parent_id"]]
            owner = office.get("buyer_id")
            require(owner in buyers and parent.get("buyer_id") == owner,
                    "Nested offices must cite the same known legal buyer")


def lineage(index, key):
    """Return the root through the requested entity in a validated hierarchy."""
    path = []
    while key is not None:
        path.append(key)
        key = index[key].get("parent_id")
    return path[::-1]


def review_merges(proposals, buyers):
    """An unapproved suggestion has no authority to change a buyer or office."""
    review = []
    for proposal in proposals:
        left, right = proposal["left_id"], proposal["right_id"]
        require(left != right and left in buyers and right in buyers,
                "A merge proposal needs two distinct known legal buyers")
        registrations = [
            dict(id=key, registration_id=buyers[key].get("registration_id"),
                 evidence=buyers[key]["evidence"])
            for key in (left, right)
        ]
        first, second = (row["registration_id"] for row in registrations)
        if first and second and first != second:
            status, reason = "rejected", "different_registrations"
        else:
            status, reason = "held", "approval_required"
        review.append(dict(proposal, registrations=registrations, status=status, reason=reason))
    return review


def _reconcile(results):
    """Group exact unresolved claims for review without joining identities by name."""
    groups = {}
    for row in results:
        if row["status"] != "unresolved":
            continue
        observation = row["observation"]
        claim = dict(printed_name=observation["printed_name"],
                     office_id=observation.get("office_id"), reason=row["reason"])
        for field in ("buyer_id", "raw_unit", "portal_tenant", "portal_code",
                      "abbreviation", "state", "official_name", *ROLES):
            if field in observation:
                claim[field] = observation[field]
        group = groups.setdefault(tuple(claim.items()), dict(claim, notice_ids=[]))
        group["notice_ids"].append(observation["id"])
    return list(groups.values())


def project(results, buyers, offices, requested):
    """Count issuing entities once, in the order of their first resolved notice."""
    issuers, divisions, ancestors, participants = {}, {}, {}, {}
    for result in results:
        if result["status"] != "resolved":
            continue
        buyer, office = result["buyer_id"], result["office_id"]
        issuers[buyer] = buyers[buyer]
        divisions[office] = offices[office]
        for key in result.get("path", []):
            if key not in (buyer, office):
                ancestors[key] = buyers[key] if key in buyers else offices[key]
        for key in result.get("roles", {}).values():
            participants[key] = buyers[key].copy()
            for parent in lineage(buyers, key)[:-1]:
                ancestors[parent] = buyers[parent]

    report = dict(legal_buyers=list(issuers.values()), offices=list(divisions.values()),
                  results=results)
    shown = issuers.keys() | divisions.keys() | participants.keys()
    extra = [row for key, row in ancestors.items() if key not in shown]
    if extra:
        report["ancestors"] = extra
    if participants:
        report["role_buyers"] = list(participants.values())
    for name in rows(requested, "reports"):
        if name == "coverage":
            report[name] = dict(legal_buyer_ids=list(issuers), office_ids=list(divisions))
        elif name == "reconciliation":
            report[name] = _reconcile(results)
        else:
            raise ValueError("Expected coverage or reconciliation in reports")
    return report
