"""R26 group 2: geographic matching on canonical state and district IDs and worksite roles only."""
import json
from pathlib import Path

from v3.r26.core import Rejected, fold

DIRECTORY = Path(__file__).resolve().parents[2] / "geo" / "data" / "directory.json"
ROLES = ("issuer", "delivery", "worksite")


def load_registry(extra=()):
    """R26.06 District registry keyed by (state ID, district ID) from the bundled directory plus extras."""
    release = json.loads(DIRECTORY.read_text(encoding="utf-8"))
    rows = [{"state_id": r["parent"], "district_id": r["key"], "label": r["label"],
             "aliases": list(r["aliases"]), "active": r["end"] is None}
            for r in release["regions"] if r["kind"] == "district"]
    rows.extend(dict(x) for x in extra)
    registry = {}
    for row in rows:
        key = (row["state_id"], row["district_id"])
        if key in registry:
            raise Rejected("duplicate_district", key=list(key))
        registry[key] = row
    return registry


def district(registry, state_id, district_id):
    """R26.06 Join on both IDs; the label is display only."""
    row = registry.get((state_id, district_id))
    if row is None:
        raise Rejected("unknown_district", state_id=state_id, district_id=district_id)
    return {"state_id": state_id, "district_id": district_id, "label": row["label"]}


def district_facets(registry, notices):
    """R26.06 Count distinct notices per (state ID, district ID) worksite; labels may repeat."""
    counts = {}
    for notice in notices:
        for key in sorted(set(_worksites(notice))):
            counts[key] = counts.get(key, 0) + 1
    return [dict(district(registry, *key), notices=n) for key, n in sorted(counts.items())]


def alias_table(registry, extra_aliases=()):
    """R26.07 Normalized names and aliases within each state, mapped to the district IDs they name."""
    table = {}
    entries = [(r["state_id"], name, r["district_id"]) for r in registry.values() if r["active"]
               for name in [r["label"], *r["aliases"]]]
    entries.extend((a["state_id"], a["alias"], a["district_id"]) for a in extra_aliases)
    for state_id, name, district_id in entries:
        table.setdefault((state_id, fold(name)), set()).add(district_id)
    return table


def resolve_alias(table, state_id, raw):
    """R26.07 Resolve a spelling within its state; refuse a spelling claimed by several active districts."""
    found = table.get((state_id, fold(raw)), set())
    if not found:
        raise Rejected("unknown_district_name", state_id=state_id, raw=raw)
    if len(found) > 1:
        raise Rejected("ambiguous_alias", state_id=state_id, raw=raw, candidates=sorted(found))
    return next(iter(found))


def resolve_address(table, buildings, state_id, raw):
    """R26.08 A registered building wins; otherwise only a whole district name or alias resolves."""
    for building in buildings:
        if fold(building["name"]) in fold(raw):
            return building["district_id"]
    try:
        return resolve_alias(table, state_id, raw)
    except Rejected:
        return None


def _worksites(notice):
    return [(a["state_id"], a["district_id"]) for a in notice["addresses"]
            if a["role"] == "worksite" and a["district_id"] is not None]


def place_notice(table, buildings, notice):
    """R26.08/R26.10 Resolve each address in its own role; a missing site clause leaves the worksite null."""
    placed = dict(notice, addresses=[])
    roles = set()
    for address in notice["addresses"]:
        if address["role"] not in ROLES:
            raise Rejected("unknown_role", role=address["role"])
        roles.add(address["role"])
        resolved = resolve_address(table, buildings, address["state_id"], address["raw"])
        placed["addresses"].append(dict(address, district_id=resolved))
    if "worksite" not in roles:
        placed["addresses"].append({"role": "worksite", "state_id": None, "raw": None, "district_id": None})
    return placed


def match_worksite(notices, selected):
    """R26.08/R26.09 Distinct notices whose worksite district set meets the selected set."""
    chosen = set(selected)
    return sorted({n["notice_id"] for n in notices if {d for _, d in _worksites(n)} & chosen})


def named_facets(notices):
    """R26.10 Named district facets exclude null worksites; unassigned notices are counted apart."""
    named, unassigned = {}, 0
    for notice in notices:
        sites = {d for _, d in _worksites(notice)}
        for district_id in sorted(sites):
            named[district_id] = named.get(district_id, 0) + 1
        if not sites:
            unassigned += 1
    return {"named": dict(sorted(named.items())), "unassigned": unassigned}
