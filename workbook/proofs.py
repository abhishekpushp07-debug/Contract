"""Check independent observations, targeted regressions and serialized replay."""
from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from policy.model import require
from .fixtures import fixture
from .reader import replay, validate

S = "sheets.0."
C = S + "cells."
T = S + "stream."
E = "sheets.1.cells.G15.evidence"
EXPECTED = {
    1: {"source.name": "Finance.xlsx", "kind": "xls", "signature": "cfb_biff8",
        "source.reader": "legacy_workbook"},
    2: {S+"name": "Notice", S+"state": "visible", "sheets.1.name": "BOQ",
        "sheets.1.state": "visible", "sheets.2.name": "Costs", "sheets.2.state": "hidden"},
    3: {"sheets.1.name": "BOQ", "sheets.1.state": "veryHidden"},
    4: {C+"C2.shared_index": 4, C+"C3.shared_index": 4,
        C+"C2.value": "Steel & bolts", C+"C3.value": "Steel & bolts"},
    5: {C+"E3.raw": ".075", C+"E3.number_format": "0.0%", C+"E3.display": "7.5%"},
    6: {C+"A5.formula": "=SUM(A2:A4)", C+"A5.raw": "9"},
    7: {C+"B2.cache": "supplied", C+"B2.raw": "15.50", C+"B2.result_verified": False,
        C+"B2.formula": "=A2*2", "formulas_executed": False},
    8: {C+"B2.cache": "absent", C+"B2.value": None, C+"B2.raw": None, C+"B2.blank": False,
        C+"B2.formula": "=A2*2"},
    9: {"before.date_system": "1900", "after.date_system": "1904",
        "before.epoch_declared": True, "after.epoch_declared": True,
        "before."+C+"A1.raw": "1", "after."+C+"A1.raw": "1",
        "before."+C+"A1.date": "1900-01-01", "after."+C+"A1.date": "1904-01-02",
        "before."+C+"A1.display": "1900-01-01", "after."+C+"A1.display": "1904-01-02"},
    10: {S+"merges": ["B2:D2"], C+"B2.value": "Heading", T+"cells": 1},
    11: {"defined_names.0.name": "TenderRates", "defined_names.0.sheet": "BOQ",
         "defined_names.0.range": "D3:D7", "defined_names.0.expression": "BOQ!$D$3:$D$7"},
    12: {S+"columns": [dict(min=8, max=8, hidden=True)], C+"H4.value": "Tax basis"},
    13: {S+"filter_active": True, S+"filter_range": "A6:A8", C+"A7.value": 3,
         S+"rows.1": dict(row=7, hidden=True, hidden_in_active_filter=True)},
    14: {C+"G4.value": None, C+"G4.blank": True, C+"G5.value": 0, C+"G5.blank": False},
    15: {S+"protected": True, C+"A2.locked": False, C+"B2.locked": True, C+"B2.formula": "=A2*2"},
    16: {C+"A5.formula": "=[1]Prices!B2", C+"A5.external_reference": True,
         "external_relationships.0.target": "https://foreign.example/Rates.xlsx",
         "external_relationships.0.retrieved": False, "external_refresh": False},
    17: {"objects.0.kind": "embedding", "objects.0.path": "xl/embeddings/sample.bin",
         "objects.0.opened": False, "objects.0.bytes": 19,
         "objects.0.sha256": sha256(b"Embedded price note").hexdigest()},
    18: {"kind": "xlsm", "objects.0.kind": "macro", "objects.0.path": "xl/vbaProject.bin",
         "objects.0.raw_b64": "U3ludGhldGljIGluZXJ0IHByb2plY3QgbWFya2Vy",
         "objects.0.executed": False, "macros_executed": False},
    19: {T+"rows": 2, T+"cells": 2, T+"mode": "sparse", S+"rows.0.row": 1, S+"rows.1.row": 100000,
         C+"F100000.value": 11},
    20: {"source.name": "Finance.xls", "source.reader": "legacy_workbook", "kind": "xls",
         "status": "decoder_unavailable", "sheets": None, "warnings": ["legacy_cells_unavailable"]},
    21: {"calculation_mode": "manual", "caches_verified": False, C+"B2.result_verified": False,
         C+"B2.cache": "supplied"},
    22: {S+"hyperlinks.0.ref": "C7", S+"hyperlinks.0.target": "https://procurement.example/notice",
         S+"hyperlinks.0.retrieved": False, C+"C7.value": "Procurement"},
    23: {S+"dimension": "A1:XFD1048576", T+"rows": 1, T+"cells": 1, T+"mode": "sparse"},
    24: {T+"batch_size": 200, T+"rows": 417, T+"tail_rows": 17, T+"complete": True,
         T+"checkpoints": [dict(rows=200, cells=200, last_row=200), dict(rows=400, cells=400, last_row=400)],
         C+"A417.value": 417},
    25: {"cell_changes.0.sheet": "BOQ", "cell_changes.0.cell": "D8",
         "cell_changes.0.before.raw": "42.50", "cell_changes.0.after.raw": "44.00",
         "removed_sheets": [], "added_sheets": []},
    26: {C+"A3.formula": "=Costs!G15", "sheets.1.cells.G15.value": "38.25",
         E+".sheet": "Costs", E+".cell": "G15", E+".part": "xl/worksheets/sheet2.xml"},
}

WRONG = {
    1: ("kind", "xlsx"), 3: ("sheets.1.state", "visible"), 4: (C+"C2.value", 4),
    5: (C+"E3.raw", "7.5"), 6: (C+"A5.formula", 9), 7: (C+"B2.result_verified", True),
    9: ("after."+C+"A1.display", "1900-01-01"), 11: ("defined_names.0.sheet", None),
    14: (C+"G4.value", 0), 15: (C+"B2.locked", False),
    16: ("external_relationships.0.retrieved", True), 18: ("objects.0.executed", True),
    19: (T+"mode", "full_grid"), 21: ("caches_verified", True),
    22: (S+"hyperlinks.0.ref", None), 23: (T+"mode", "eager_all_cells"),
    25: ("cell_changes.0.cell", "entire_sheet"),
}


def _get(node, path):
    for key in path:
        node = node[int(key)] if isinstance(node, list) else node[key]
    return node


def _facts(n, result):
    for path, fact in EXPECTED[n].items():
        require(encode(_get(result, path.split("."))) == encode(fact), "Unexpected " + path)
    if n == 25:
        require(len(result["cell_changes"]) == 1, "Only D8 differs")
    for report in ([result["before"], result["after"]] if n in (9, 25) else [result]):
        require(report["access"] == "private" and report["source"]["tenant"] == "east" and
                report["source"]["scope"]["role"] == "boq" and not any(report[field] for field in (
                    "network_started", "external_refresh", "macros_executed", "formulas_executed",
                    "publication_allowed", "download_allowed")), "Invalid source or access")
        if report["sheets"] is not None:
            require(len(report["sheets"]) == {2: 3, 3: 2, 26: 2}.get(n, 1), "Wrong inventory")
            for sheet in report["sheets"]:
                require(len(sheet["cells"]) == sheet["stream"]["cells"], "Wrong cell count")
                for ref, cell in sheet["cells"].items():
                    require(cell["evidence"] == dict(sha256=report["sha256"], sheet=sheet["name"],
                                                     part=sheet["part"], cell=ref), "Unbound cell")


def _mutate(n, report):
    if n in WRONG:
        path, bad = WRONG[n]
        *parent, field = path.split(".")
        _get(report, parent)[field] = bad
        return path
    if n == 2:
        report["sheets"].pop()
        return "sheets"
    if n == 17:
        report["objects"].clear()
        report["members"] = [m for m in report["members"] if m["path"] != "xl/embeddings/sample.bin"]
        return "members"
    if n == 20:
        report.update(status="inspected", sheets=[])
        return "status"
    if n == 26:
        report["sheets"][1]["cells"]["G15"]["evidence"] = dict(sha256=report["sha256"])
        return E + ".sheet"
    sheet = report["sheets"][0]
    cells = sheet["cells"]
    if n == 8:
        cells["B2"].update(raw="0", value=0, cache="supplied")
        return C+"B2.raw"
    if n == 10:
        for ref in ("C2", "D2"):
            cells[ref] = deepcopy(cells["B2"])
            cells[ref]["evidence"]["cell"] = ref
        return S+"cells"
    if n == 12:
        del cells["H4"]
        return C+"H4"
    if n == 13:
        sheet["rows"].pop(1)
        del cells["A7"]
        return S+"rows"
    if n == 24:
        # Keep the completion claim, but drop the final 17 rows after the last checkpoint.
        sheet["rows"] = sheet["rows"][:400]
        for i in range(401, 418):
            del cells[f"A{i}"]
        return S+"rows"
    raise AssertionError("No negative control")


def prove(n):
    panel = fixture(n)
    original = encode(panel).encode()
    result = replay(panel)
    _facts(n, result)
    wrong = deepcopy(result)
    path = _mutate(n, wrong)
    try:
        validate(panel, wrong)
    except ValueError as exc:
        reason = str(exc)
        require(reason == "Mismatch at workbook." + path, "Wrong rejection reason")
    else:
        raise AssertionError("Mutation not caught")
    saved = json.loads(original)
    require(encode(replay(saved)) == encode(result), "Replay differed")
    return dict(case=f"P055.{n:02}", pocket=f"C055.{n-int(n > 7):02}", fixture=saved,
                expected=deepcopy(EXPECTED[n]), decision=result, input_sha256=sha256(original).hexdigest(),
                mutation_detected=reason, result="pass", replay="pass")
