"""Derive typed roles from individual printed fields, retaining the source positions."""
from .reader import DESTINATIONS
from .stations import stations

_STAGES = {
    "technically open": "technical_opening",
    "technical open": "technical_opening",
    "commercial open": "commercial_opening",
    "awarded": "award",
    "cancelled": "cancelled",
}
_CLASSES = {"purchase tender": "procurement", "procurement": "procurement",
            "scrap sale": "auction", "auction": "auction"}
_FORMS = {"nit": "nit", "short advertisement": "short_advertisement"}


def interpret(row, route, labels, warnings):
    """Return one appearance. No identifier doubles as an inferred city or buyer."""
    evidence = {f["label"]: dict(raw=f["raw"], cell=f["cell"])
                for f in row["fields"] if f["label"] in labels}

    def raw(label):
        value = evidence.get(label, {}).get("raw")
        return value if value and value.strip() else None

    def warn(code, label):
        warnings.append(dict(code=code, reference=row["reference"], field=label))

    def classify(label, vocabulary):
        value = raw(label)
        if value is None:
            return None
        category = vocabulary.get(" ".join(value.casefold().split()))
        if category is None:
            warn("unknown_term", label)
        return category

    buyer = dict(id=route["buyer"], agency=raw("Issuing Agency"), ministry=raw("Ministry"),
                 office=raw("Office"), unit_code=raw("Unit Code"))
    family = route["family"]
    sites, sections = [], []
    if family == "railway":
        zone, division = raw("Zone"), raw("Buyer Division")
        buyer.update(division=division, zone=zone, zone_code=raw("Zone Code"),
                     division_parent=zone if division else None)
        if division and not zone:
            warn("missing_parent_zone", "Zone")
        sites, sections = stations(evidence["Work Description"], warn)
    if family == "psu":
        buyer.update(parent_psu=raw("PSU"), plant=raw("Plant"))
        if buyer["plant"] and not buyer["parent_psu"]:
            warn("missing_parent_psu", "PSU")
    if family == "airport" and raw("Airport"):
        sites.append(dict(kind="airport", name=raw("Airport"), evidence=evidence["Airport"]))
    if family == "roads" and route["channel"] == "scheme" and not raw("Scheme"):
        warn("missing_scheme", "Scheme")

    destinations = [
        dict(role=role, url=raw(label), evidence=evidence[label]["cell"],
             access="reference_only", fetch_allowed=False)
        for label, role in DESTINATIONS.items() if raw(label)
    ]
    return dict(page=route["page"], reference=row["reference"], source_key=row["source_key"],
                tenant=row["tenant"], family=family, channel=route["channel"], role=route["role"],
                raw_id=row["raw_id"],
                title=row["title"], buyer=buyer, worksites=sites, sections=sections, city=None,
                category=raw("Category"), opportunity=classify("Transaction", _CLASSES),
                native_status=raw("Status"), stage=classify("Status", _STAGES),
                form=classify("Notice Type", _FORMS), document_reference=raw("Document Reference"),
                complete_sbd=False, manifest=destinations, state=raw("State"), scheme=raw("Scheme"),
                package=raw("Package"), award=raw("Award") if route["role"] == "outcome" else None,
                original=None, evidence=evidence)


def connect(records, warnings):
    """Cross-posts and outcomes need an exact target on a cited route for this buyer."""
    targets = {}
    for row in records:
        scope = (row["buyer"]["id"], row["family"], row["role"], row["source_key"], row["raw_id"])
        targets.setdefault(scope, []).append(row)
    for row in records:
        if row["family"] == "psu":
            key_field, id_field = "GeM Source Key", "GeM Bid"
            target = ("gem", "original_bid")
        elif row["role"] == "outcome":
            key_field, id_field = "NIT Source Key", "NIT No"
            target = ("infrastructure", "notice")
        else:
            continue
        key, number = (row["evidence"].get(f, {}).get("raw") for f in (key_field, id_field))
        if not (key or number):
            continue
        candidates = targets.get((row["buyer"]["id"], *target, key, number), ())
        if len(candidates) != 1:
            warnings.append(dict(code="original_unresolved", reference=row["reference"],
                                 field=id_field))
            continue
        match = candidates[0]
        row["original"] = {k: match[k] for k in ("source_key", "tenant", "raw_id", "reference")}
