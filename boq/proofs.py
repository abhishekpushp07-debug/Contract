"""Independent observations and one deliberately incorrect reading per example."""
from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from policy.model import require
from .fixtures import fixture
from .reader import read_items, validate

FILE = "editions.0.files.0."
PACKAGE = FILE+"packages.0."
R = PACKAGE+"rows.0."
S = PACKAGE+"rows.1."
CHANGE = "comparisons.0.changes.0."
T = PACKAGE+"totals."
PREVIEW = ("1 | Provide and fit rebated hardwood doors including all brass fittings, hinges, "
           "stops and seals | 21.750 sq.m | 8")
EXPECTED = {
    1: {FILE+"sheet": "Schedule-B", FILE+"cover_header.sheet": "Sheet1",
        PACKAGE+"cover.quantity": "1", PACKAGE+"cover.raw_unit": "Job", R+"rate": "8"},
    2: {R+"kind": "section", R+"specification": "Section 3 Earthwork", S+"serial": "11",
        S+"section": "3", T+"item_count": 1},
    3: {R+"serial": "04(a)"},
    4: {R+"schedule_code": dict(raw="SOR 2022 R/71", code="R/71", edition="2022")},
    5: {FILE+"kind": "pdf", R+"specification": "Dress rubble\nto template",
        R+"cells.description.locator.page": 1, R+"cells.description.locator.runs.1.text": "to template"},
    6: {R+"quantity": "15", R+"raw_unit": "cum", R+"unit": "m³"},
    7: {R+"raw_unit": "sq.m", S+"raw_unit": "m²", R+"unit": "m²", S+"unit": "m²"},
    8: {R+"scale": 3, R+"quantity": "1.250", R+"cells.quantity.raw": "1.25"},
    9: {R+"cells.rate.solid_argb": "FFFFFF00", R+"cells.rate.locator.cell": "F12",
        R+"cells.quantity.locator.cell": "E12", R+"quantity": "4", R+"rate": "31"},
    10: {R+"quote": "unquoted", R+"rate": None, R+"quantity": "7", R+"cells.rate.blank": True},
    11: {R+"kind": "provisional", R+"quote": "allowance", R+"amount": "5000",
         R+"values.amount": "₹5000", R+"additive": False},
    12: {R+"gst.basis": "excluded", R+"gst.note": "7", S+"specification": "Note 7 GST excluded"},
    13: {FILE+"lot_label": "Lot A", R+"serial": "1", "editions.0.files.1.lot_label": "Lot B",
         "editions.0.files.1.packages.0.rows.0.serial": "1", "editions.0.files.1.packages.0.rows.0.issues": []},
    14: {R+"serial": "5A", S+"serial": "5B", S+"alternative_to.serial": "5A", S+"additive": False,
         T+"after_adjustment": None},
    15: {R+"kind": "section", S+"serial": "5.2", S+"parent.serial": "5"},
    16: {S+"kind": "subtotal", S+"derived": True, S+"additive": False, T+"after_adjustment": "16"},
    17: {FILE+"lot_label": "Lot A", R+"serial": "07", S+"serial": "07", R+"issues": ["duplicate_item"],
         S+"issues": ["duplicate_item"], R+"specification": "Stone facing", S+"specification": "Floor grout"},
    18: {CHANGE+"old_serial": ["5"], CHANGE+"kind": "changed", CHANGE+"fields": ["quantity"],
         CHANGE+"quantity_delta": "+2", R+"quantity": "12", "editions.1.files.0.packages.0.rows.0.quantity": "14"},
    19: {CHANGE+"kind": "changed", CHANGE+"basis": "code", CHANGE+"fields": ["serial"],
         CHANGE+"old_serial": ["4"], CHANGE+"new_serial": ["6"]},
    20: {CHANGE+"kind": "added", CHANGE+"new_serial": ["P19"], CHANGE+"old_serial": [],
         R+"serial": "P18", "editions.1.files.0.packages.0.rows.1.serial": "P18"},
    21: {CHANGE+"kind": "removed", CHANGE+"old_serial": ["P4"], CHANGE+"new_serial": [],
         "editions.1.inventory_complete": True, "editions.1.files.0.packages.0.rows.0.serial": "P5"},
    22: {R+"raw_unit": "cartload", R+"conversion": dict(status="unresolved", target="tonnes", factor=None)},
    23: {R+"serial": "Q17", R+"cells.serial.locator.sheet": "BOQ", R+"cells.serial.locator.cell": "F9"},
    24: {R+"quantity": "3", R+"rate": None, R+"computed": None, T+"after_adjustment": None},
    25: {R+"preview": PREVIEW, R+"raw_unit": "sq.m", R+"quantity": "21.750"},
    26: {"export.effective_revision": "A", "export.files.0.effective": True, "export.files.1.effective": False,
         "export.files.1.revision": "B", "export.files.0.revision": "A"},
}

WRONG = {
    1: (FILE+"sheet", "Sheet1"), 3: (R+"serial", "4"), 5: (R+"specification", "Dress rubble"),
    6: (R+"raw_unit", "m3"), 8: (R+"scale", 2),
    12: (R+"gst.basis", "included"),
    23: (R+"cells.serial.locator", {"row": 9}),
    25: (R+"preview", PREVIEW.replace(" sq.m", " sq.")),
}


def _get(obj, path):
    for name in path.split("."):
        obj = obj[int(name)] if isinstance(obj, list) else obj[name]
    return obj


def _facts(n, panel, result):
    expected = deepcopy(EXPECTED[n])
    if n == 26:
        chosen, later = (e["files"][0]["sha256"] for e in panel["editions"])
        require(chosen != later, "Expected distinct representations")
        expected.update({"export.chosen_sha256": [chosen], "export.files.0.sha256": chosen,
                         "export.files.1.sha256": later})
    for path, fact in expected.items():
        require(encode(_get(result, path)) == encode(fact), "Unexpected "+path)
    if 18 <= n <= 21:
        require(len(result["comparisons"][0]["changes"]) == 1, "Expected one change")
    for i, relation in ((12, "gst"), (14, "alternative_to"), (15, "parent")):
        if n == i:
            left, right = (S, R) if i == 12 else (R, S)
            require(_get(result, right+relation+".row") == _get(result, left+"id"), "Missing link")
    require(result["scope"]["tenant"] == "east" and result["access"] == "private"
            and not any(result[k] for k in ("network_started", "publication_allowed", "download_allowed",
                                             "publisher_authenticated")), "Wrong boundary")
    return expected


def _mutate(n, result):
    if n in WRONG:
        path, value = WRONG[n]
        parent, name = path.rsplit(".", 1)
        _get(result, parent)[name] = value
        return path
    files = result["editions"][0]["files"]
    package = files[0]["packages"][0]
    rows = package["rows"]
    first = rows[0]
    if n == 2:
        first.update(kind="item", additive=True, rate="11", quote="quoted", computed="11")
        return R+"kind"
    if n == 4:
        first["schedule_code"].update(edition=None, code="71")
        return R+"schedule_code.edition"
    if n == 7:
        first["unit"] = rows[1]["unit"] = "m"
        return R+"unit"
    if n == 9:
        first["cells"]["rate"] = deepcopy(first["cells"]["quantity"])
        first["rate"] = first["quantity"]
        return R+"cells.rate.locator.cell"
    if n == 10:
        first.update(quote="quoted", rate="0")
        return R+"rate"
    if n == 11:
        first.update(kind="item", quote="quoted", additive=True)
        return R+"kind"
    if n == 13:
        other = files.pop()["packages"][0]["rows"][0]
        other.update(lot="A", issues=["duplicate_item"])
        rows.append(other)
        return "editions.0.files"
    if n == 14:
        rows[1].update(additive=True, alternative_to=None)
        return S+"alternative_to"
    if n == 15:
        rows[1].update(parent=None, section=None, kind="section")
        return S+"kind"
    if n == 16:
        rows[1].update(kind="item", additive=True, derived=False)
        return S+"kind"
    if n == 17:
        rows.pop(0)
        rows[0]["issues"].clear()
        return PACKAGE+"rows"
    if n == 22:
        first["conversion"].update(status="resolved", factor="1.7")
        return R+"conversion.status"
    if n == 24:
        first["computed"] = package["totals"]["after_adjustment"] = "0"
        return R+"computed"
    if n == 26:
        result["export"] = {"revision": "latest"}
        return "export"
    changes = result["comparisons"][0]["changes"]
    change, = changes
    if n == 18:
        change.update(before=[], old_serial=[], kind="added")
        return CHANGE+"before"
    if n == 19:
        changes[:] = [dict(change, kind="removed", after=[], new_serial=[]),
                      dict(change, kind="added", before=[], old_serial=[])]
        return "comparisons.0.changes"
    current = result["editions"][1]["files"][0]["packages"][0]["rows"]
    if n == 20:
        change.update(kind="changed", old_serial=["P18"], new_serial=["P18"], fields=["rate"],
                      before=[first["id"]], after=[current[1]["id"]])
        return CHANGE.rstrip(".")
    if n == 21:
        current.append(dict(first, revision="B"))
        changes.clear()
        return "editions.1.files.0.packages.0.rows"
    raise AssertionError("No mutation")


def prove(n):
    panel = fixture(n)
    encoded = encode(panel).encode()
    result = read_items(panel)
    expected = _facts(n, panel, result)
    bad = deepcopy(result)
    path = _mutate(n, bad)
    try:
        validate(panel, bad)
    except ValueError as error:
        reason = str(error)
        require(reason == "BOQ mismatch at decision."+path, "Unexpected rejection: "+reason)
    else:
        raise AssertionError("Defective result accepted")
    saved = json.loads(encoded)
    require(encode(read_items(saved)) == encode(result), "Replay mismatch")
    return dict(case=f"P056.{n:02}", pocket=f"C056.{n-int(n > 6):02}", input_sha256=sha256(encoded).hexdigest(),
                fixture=saved, expected=expected, decision=result, mutation_detected=reason,
                result="pass", replay="pass")
