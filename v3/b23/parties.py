"""B23 party roles: the buyer comes only from the binding clause; titles, headings, logos and specs only mention."""
from v3.b23.common import Rejected

BINDING_FIELDS = ("contracting_party", "signatory", "award_authority", "purchase_terms", "attached_bid")
DISPLAY_FIELDS = ("title", "heading", "logos", "letterhead", "spec", "scope")


def names(registry):
    """B23 Casefolded legal names and documented aliases mapped to registry IDs."""
    table = {}
    for eid, row in registry.items():
        for name in [row["name"]] + list(row.get("aliases", ())):
            table[" ".join(name.casefold().split())] = eid
    return table


def find(text, registry):
    """B23 Registry IDs whose legal name or alias occurs in the text (longest names win, no overlaps)."""
    folded = " ".join(str(text).casefold().split())
    hits = []
    for name, eid in sorted(names(registry).items(), key=lambda kv: -len(kv[0])):
        if name in folded:
            hits.append(eid)
            folded = folded.replace(name, " ")
    return sorted(set(hits))


def chain(registry, eid):
    out = [eid]
    while registry[out[-1]].get("parent"):
        out.append(registry[out[-1]]["parent"])
    return out


def resolve(doc, registry, binding):
    """B23 Buyer from the one binding clause; named roles kept; display text recorded as non-binding mentions."""
    if binding not in BINDING_FIELDS:
        raise Rejected("not-a-binding-field", doc=doc["id"], field=binding)
    clause = doc.get(binding)
    if not clause:
        raise Rejected("no-binding-clause", doc=doc["id"], field=binding)
    found = find(clause, registry)
    if len(found) != 1:
        raise Rejected("binding-clause-not-unique", doc=doc["id"], found=found)
    buyer = found[0]
    if registry[buyer]["kind"] == "platform":
        raise Rejected("platform-as-buyer", doc=doc["id"], entity=buyer)
    roles = {}
    for role in doc.get("roles", ()):
        ids = find(role["text"], registry)
        if len(ids) != 1 or ids[0] == buyer:
            raise Rejected("role-not-resolved", doc=doc["id"], role=role["role"], found=ids)
        roles.setdefault(role["role"], []).append(ids[0])
    mentions = {}
    for field in DISPLAY_FIELDS:
        value = doc.get(field)
        texts = value if isinstance(value, list) else [value] if value else []
        ids = sorted({eid for text in texts for eid in find(text, registry)} - {buyer})
        if ids:
            mentions[field] = ids
    return {"doc": doc["id"], "buyer": buyer, "buyer_kind": registry[buyer]["kind"], "basis": binding,
            "owners": chain(registry, buyer)[1:], "roles": {k: sorted(v) for k, v in roles.items()},
            "mentions": mentions}
