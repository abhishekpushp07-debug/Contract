"""R28 group 1: authority grouping, Department picker, aliases, portal shortcuts and scope."""
from v3.r28.core import Rejected, fold

GROUP_ORDER = ("national", "state")
HEADINGS = {"national": "National", "state": "State"}
PICKER_LABEL = "Department"
PHONE_COLUMNS = 32


def authority_groups(authorities):
    """R28.01 Group authorities in the fixed National-then-State sequence, whatever the input order."""
    buckets = {level: [] for level in GROUP_ORDER}
    for item in authorities:
        if item["level"] not in buckets:
            raise Rejected("unknown_authority_level", id=item["id"])
        buckets[item["level"]].append((item["name"], item["id"]))
    return [{"heading": HEADINGS[level], "items": sorted(buckets[level])} for level in GROUP_ORDER if buckets[level]]


def phone_lines(groups, columns=PHONE_COLUMNS):
    """R28.01 Text rendering of the list at phone width: headings flush, names indented and clipped."""
    lines = []
    for group in groups:
        lines.append(group["heading"])
        for name, _ in group["items"]:
            lines.append("  " + (name if len(name) <= columns - 2 else name[:columns - 3] + "…"))
    return lines


def picker_view(selected, registry, columns=PHONE_COLUMNS):
    """R28.02 The label and accessible name stay Department; the selection fills only the value element."""
    if selected is not None and selected not in registry:
        raise Rejected("unknown_authority", id=selected)
    value = registry[selected]["name"] if selected else "All departments"
    shown = value if len(value) <= columns else value[:columns - 1] + "…"
    return {"label": PICKER_LABEL, "accessible_name": PICKER_LABEL, "value": value, "shown": shown,
            "title": value, "selected": selected}


def alias_index(registry):
    """R28.03 Map folded full names and reviewed aliases to one authority ID; collisions are refused."""
    index = {}
    for aid, item in sorted(registry.items()):
        for spelling in [item["name"], *item.get("aliases", [])]:
            key = fold(spelling)
            if index.get(key, aid) != aid:
                raise Rejected("ambiguous_alias", alias=spelling)
            index[key] = aid
    return index


def resolve_department(text, registry):
    """R28.03 Exact alias or full-name lookup only; no substring or fuzzy guess."""
    aid = alias_index(registry).get(fold(text))
    if aid is None:
        raise Rejected("unknown_department", text=text)
    return aid


def department_family(aid, registry):
    """R28.03 An authority plus its reviewed sub-units (for example railway zones under Indian Railways)."""
    family, frontier = {aid}, [aid]
    while frontier:
        parent = frontier.pop()
        for child, item in registry.items():
            if item.get("parent") == parent and child not in family:
                family.add(child)
                frontier.append(child)
    return family


def national(notice, registry):
    return registry[notice["authority"]]["level"] == "national"


def state_lots(notice, state):
    """R28.05 Lots with a confirmed work site in the state (issuer geography never counts)."""
    return [lot["id"] for lot in notice["lots"]
            if any(s["confirmed"] and s["state"] == state for s in lot["sites"])]


def select(notices, registry, scope=None, department=None, state=None):
    """R28.05 National scope, department and work state are separate predicates joined with AND."""
    if scope not in (None, "national"):
        raise Rejected("unknown_scope", scope=scope)
    family = department_family(resolve_department(department, registry), registry) if department else None
    hits = {}
    for notice in notices:
        if not notice["verified"]:
            continue
        if scope == "national" and not national(notice, registry):
            continue
        if family is not None and notice["authority"] not in family:
            continue
        lots = state_lots(notice, state) if state else [lot["id"] for lot in notice["lots"]]
        if lots:
            hits[notice["id"]] = lots
    return dict(sorted(hits.items()))


def run_saved(saved, notices, registry):
    """R28.03 Re-run a saved query whose department may be a full name or an alias."""
    return sorted(select(notices, registry, scope=saved.get("scope"), department=saved.get("department"),
                         state=saved.get("state")))


def result_page(hits, shortcuts):
    """R28.04 Count only verified notices; portal shortcuts live in a separate navigation collection."""
    for item in shortcuts:
        if item.get("kind") != "portal" or set(item) & {"id", "lots"}:
            raise Rejected("shortcut_not_navigation", label=item.get("label"))
    return {"notices": sorted(hits), "count": len(hits), "shortcuts": [dict(s) for s in shortcuts]}
