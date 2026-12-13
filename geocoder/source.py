"""Tie lot fields and optional page citations to a single reference edition."""
from collections import defaultdict
import json
import re

from gazetteer import apply_reference_release
from gazetteer.release import MAX_BYTES
from geo.directory import LAST_DAY, day
from identity.model import encode, key
from lots import inspect
from lots.model import bounded, code, plain
from policy.model import fields, require
from site_roles import resolve

EXTRA = {
    "bidder_scope": "eligibility", "payment_office": "payment_office",
    "boq_site": "worksite", "work_guess": "worksite",
}
SUPPORT = ("work_pin", "work_key")
PIN = re.compile(r"[1-9][0-9]{5}")


def freeze(value):
    """Apply a depth and size budget before canonicalizing even native API inputs."""
    budget = MAX_BYTES
    stack = [(value, 0)]
    while stack:
        obj, depth = stack.pop()
        require(depth <= 18, "Too many nested containers")
        if type(obj) in (dict, list):
            require(len(obj) <= 1024, "Container too large")
            if type(obj) is dict:
                for field in obj:
                    require(type(field) is str and len(field) <= 128, "Invalid field")
                    budget -= len(field)
                obj = obj.values()
            stack.extend((child, depth + 1) for child in obj)
        elif type(obj) is str:
            budget -= len(obj)
        else:
            require(obj is None or type(obj) is bool or
                    type(obj) is int and abs(obj) < 10 ** 15, "Invalid value")
        budget -= 1
        require(budget >= 0, "Oversized input")
    payload = encode(value).encode()
    require(len(payload) <= MAX_BYTES, "Oversized input")
    return json.loads(payload)


def _directory(atlas):
    """Project levels shared with the lot reader. Keep its exact edition and typed IDs."""
    regions = []
    for r in atlas["directory"]:
        if r["mapping"] != "complete":
            continue
        if r["kind"] not in ("state", "ut", "district") and not (
                r["kind"] in ("city", "town", "municipality") and "/district:" in r["parent"]):
            continue
        regions.append(dict(key=r["key"], kind=r["kind"], parent=r["parent"],
                            state_code=r["state"], label=r["name"],
                            aliases=[n["text"] for n in r["names"]], evidence=r["evidence"],
                            start=r["start"], end=r["end"], verified=r["verified"]))
    return dict(release=atlas["release"], source=atlas["scope"]["source"],
                snapshot=atlas["published"], regions=regions)


def _pin_index(panel):
    index = defaultdict(list)
    for item in bounded(panel.get("pins", []), "postal rows", 128):
        fields(item, "pin target verified start evidence", "end")
        require(PIN.fullmatch(plain(item["pin"])) and type(item["verified"]) is bool
                and day(item["start"]) <= day(item.get("end", LAST_DAY)), "Invalid postal row")
        plain(item["evidence"])
        plain(item["target"], 128)
        index[item["pin"]].append(item)
    return index


def _pages(panel, rows):
    by_field = defaultdict(list)
    for row in rows:
        ev = row["evidence"]
        by_field[row["lot"], ev["event"], ev.get("label", ev["field"]), row["raw"]].append(ev)
    for pointer in bounded(panel.get("pages", []), "page citations", 128):
        fields(pointer, "lot event field raw page")
        page = pointer["page"]
        address = (code(pointer["lot"]), plain(pointer["event"]), plain(pointer["field"]),
                   plain(pointer["raw"], 2048))
        targets = by_field.get(address)
        require(targets and type(page) is int and 1 <= page <= 100000
                and all("page" not in ev for ev in targets), "Unbound or repeated page")
        for ev in targets:
            ev["page"] = page


def _extension(warning, lot):
    field = warning["label"]
    ev = dict(warning["evidence"], label=field)
    return dict(id=key("place", lot["lot_id"], ev, warning["raw"]),
                lot=lot["id"], lot_id=lot["lot_id"], active=lot["status"] == "active",
                issued_on=lot["history"][0]["issued_on"], field=field, evidence=ev,
                raw=warning["raw"], observed=warning["raw"], role=EXTRA.get(field, "support"),
                status="supplemental", place=None, candidates=[], context=None)


def read(panel):
    fields(panel, "invitation atlas", "features pages pins queries truth")
    fields(panel["atlas"], "tenant source releases", "pin")
    fields(panel["invitation"], "delivery events")
    atlas = apply_reference_release(panel["atlas"])
    tree = inspect(panel["invitation"])
    lots = {lot["id"]: lot for lot in tree["lots"]}
    require(atlas["scope"]["tenant"] == tree["parent"]["profile"]["tenant"], "Different tenants")
    source = resolve(dict(invitation=panel["invitation"], directory=_directory(atlas),
                          features=panel.get("features", [])))
    rows = source["assertions"]
    support = defaultdict(dict)
    pins = _pin_index(panel)
    warnings = []
    for w in source["warnings"]:
        if w["code"] != "unmapped_label":
            if w["code"] == "withdrawn":
                warnings.append(w)
            continue
        name = w["label"]
        if name in EXTRA:
            rows.append(_extension(w, lots[w["lot"]]))
        elif name in SUPPORT:
            row = _extension(w, lots[w["lot"]])
            if name == "work_pin":
                require(PIN.fullmatch(row["raw"]), "Invalid PIN")
                row["links"] = [r for r in pins[row["raw"]]
                                if r["start"] <= row["issued_on"] <= r.get("end", LAST_DAY)]
            support[w["lot"]][name] = row
        else:
            warnings.append(w)
    require(len(rows) <= 64, "Too many claims")
    _pages(panel, rows + [r for group in support.values() for r in group.values()])
    for lot in lots:
        if not any(r["lot"] == lot and r["role"] in ("worksite", "delivery")
                   and r["field"] not in ("work_guess", "title") for r in rows):
            warnings.append(dict(code="no_direct_site", lot=lot))
    history = [{k: lot[k] for k in ("id", "lot_id", "label", "status", "history")}
               for lot in lots.values()]
    provenance = {k: source[k] for k in ("profile", "scope", "evidence", "directory")}
    provenance["atlas"] = {k: atlas[k] for k in ("scope", "release", "revision", "warnings",
                                                 "published", "downloaded", "snapshot_sha256")}
    return dict(**provenance, lots=history, warnings=warnings, support=dict(support),
                assertions=rows), atlas["directory"]
