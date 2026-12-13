"""Hand-labelled examples and single-purpose checks of erroneous table readings."""
from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from policy.model import require

from .decoder import build_table, reopen, validate
from .fixtures import fixture


HEAD = "headers.0.columns."
AXES = "pages.0.axes."
EXPECTED = {
    1: {AXES+"method": "ruled", "rows.0.values": ["Tiles", "21", "m²"],
        **{f"cells.{i}.locator.box": box for i, box in enumerate([
            [60, 648, 220, 680], [220, 648, 380, 680], [380, 648, 540, 680],
            [60, 616, 220, 648], [220, 616, 380, 648], [380, 616, 540, 648]])}},
    2: {AXES+"method": "inferred", AXES+"confidence": "moderate", AXES+"x": [58, 158, 318, 542],
        "rows.0.values": ["4", "2", "8"], "rows.1.values": ["7", "3", "9"]},
    3: {"cells.0.col_span": 2, HEAD+"0.parent": "Package A", HEAD+"1.parent": "Package A",
        HEAD+"0.package": "A", HEAD+"1.package": "A", HEAD+"1.label": "Rate", "rows.0.package": "A"},
    4: {"titles.0.text": "Schedule II", HEAD+"0.label": "Item", HEAD+"1.label": "Rate"},
    5: {HEAD+"0.label": "Supply", HEAD+"1.label": "Installation", HEAD+"0.parent": "Rate",
        HEAD+"1.parent": "Rate", "headers.0.occurrences.0.parents": [1, 1]},
    6: {"cells.2.row_span": 3, "rows.0.package": "Lot 7", "rows.1.package": "Lot 7",
        "rows.2.package": "Lot 7", "rows.1.cells": [3, 5], "rows.2.cells": [3, 6]},
    7: {HEAD+"0.role": "code", HEAD+"1.label": "Sr.No", HEAD+"1.role": "serial",
        "rows.0.serial": "09", "rows.0.values": ["4002", "09"]},
    8: {"edges": [dict(previous=2, page=3, marker=1, basis="printed_marker")],
        "notes.0.run.text": "continued from 2", "rows.1.page": 3},
    9: {"headers.0.occurrences.1.page": 2, "rows.1.header": 1, "rows.1.values": ["Pipe", "6"],
        "counts.extracted": 2},
    10: {"rows.0.kind": "unit", "rows.0.values": [None, "m²"], "cells.3.value": "m²"},
    11: {"rows.2.kind": "subtotal", "rows.2.values": ["Subtotal", "125"], "counts.extracted": 2},
    12: {"rows.0.issues": ["split_row"], "rows.0.values": ["7", "Supply and..."],
         "rows.1.values": ["8", "Remove debris"], "preview.gaps": [1]},
    13: {"cells.3.value": "₹5000*", "cells.3.qualifiers.0.text": "* Exempt for registered MSMEs",
         "cells.3.qualifiers.0.marker": "*", "rows.0.qualified": [4], "preview.qualified": [1]},
    14: {"rows.0.serial": "6", "rows.0.values": ["6", "Excavate and...\nbackfill"],
         "rows.0.fragments.0.page": 2, "rows.0.fragments.0.cells": [7, 8], "counts.extracted": 1},
    15: {"rows.0.values": ["0", None], "cells.2.text": "0", "cells.3.value": None,
         "cells.3.locator.runs": []},
    16: {"cells.4.locator.page": 2, "cells.4.locator.box": [210, 616, 250, 648], "cells.4.text": "630",
         "cells.5.text": "East"},
    17: {"rows.0.package": "A-01", HEAD+"1.package": "A-01", "counts.extracted": 1},
    18: {"rows.0.package": "A", "rows.1.package": "B", "rows.1.header": 2,
         "rows.0.values": ["Pipe", "800"], "rows.1.values": ["Pipe", "900"]},
    19: {"cells.3.value": "Remove debris\nand dispose", "counts.extracted": 1,
         "cells.3.locator.runs.1.text": "and dispose"},
    20: {"unresolved.0.reason": "ocr_drift", "unresolved.0.cells": [8, 9],
         "unresolved.0.run.text": "2400", "rows.0.values": ["F", None, None, "50"],
         HEAD+"1.package": "A", HEAD+"2.package": "B", "preview.gaps": [1]},
    21: {"counts": dict(stated=12, extracted=11, difference=1), "preview.status": "partial",
         "warnings": [dict(reason="row_count_mismatch", difference=1)]},
    22: {"unresolved.0.run.text": "350", "unresolved.0.reason": "straddles_boundary",
         "unresolved.0.run.box": [291, 627, 309, 637], "unresolved.0.cells": [3, 4]},
    23: {"rows.2.cells": [7, 8], "cells.7.role": "deposit", "cells.7.locator.page": 1,
         "cells.7.locator.box": [300, 552, 540, 584], "cells.7.text": "360"},
    24: {"schema": "V2", "cells.3.row_span": 1, "previous.schema": "V1",
         "previous.rows.0.values": ["Tile", "5"]},
    25: {"audit.0.before": "57", "audit.0.after": "51", "audit.0.reviewer": "reviewer-7",
         "audit.0.locator.cell": 4, "cells.3.text": "57", "cells.3.reviewed_value": "51"},
    26: {"preview.included": [1, 2, 4, 5, 6, 7, 8, 10], "preview.gaps": [3, 9],
         "preview.verified": False, "preview.status": "partial", "counts.extracted": 10},
}


def _at(obj, path):
    for k in path.split("."):
        obj = obj[int(k)] if isinstance(obj, list) else obj[k]
    return obj


def _fault(n, wrong):
    rows, cells = wrong["rows"], wrong["cells"]
    if n == 1:
        wrong["lines"] = [c["text"] for c in cells]
        cells.clear()
        return "cells"
    if n == 2:
        wrong["paragraph"] = " ".join(v for row in rows for v in row["values"])
        rows.clear()
        return "rows"
    if n == 6:
        for row in rows[1:]:
            row["package"] = None
        return "rows.1.package"
    if n in (9, 14, 19):
        extra = deepcopy(rows[-1])
        if n == 9:
            extra.update(values=["Item", "Qty"], cells=[5, 6])
        elif n == 14:
            extra.update(values=["6", "backfill"], page=2, cells=[7, 8])
        else:
            extra.update(values=[None, "and dispose"])
        rows.append(extra)
        return "rows"
    if n == 12:
        rows[0]["values"][1] += " Remove debris"
        rows[0]["issues"].clear()
        return "rows.0.values.1"
    if n == 13:
        cells[3]["qualifiers"].clear()
        rows[0]["qualified"].clear()
        wrong["preview"]["qualified"].clear()
        return "cells.3.qualifiers"
    if n == 20:
        rows[0]["values"][2] = "2400"
        rows[0]["issues"].clear()
        return "rows.0.values.2"
    if n == 21:
        wrong["warnings"].clear()
        wrong["preview"].update(status="candidate", verified=True)
        return "warnings"
    if n == 24:
        wrong["previous"] = deepcopy({k: v for k, v in wrong.items() if k != "previous"})
        return "previous.schema"
    if n == 25:
        cells[3].update(text="51", value="51")
        wrong["audit"].clear()
        return "cells.3.text"
    if n == 26:
        wrong["preview"].update(status="complete", verified=True, gaps=[], included=list(range(1, 11)))
        return "preview.status"
    path, value = {
        3: (HEAD+"1.package", "B"), 4: (HEAD+"0.label", "Schedule II"),
        5: (HEAD+"1.parent", None), 7: ("rows.0.serial", "4002"), 8: ("edges", []),
        10: ("cells.3.value", "m"), 11: ("rows.2.kind", "item"), 15: ("cells.3.value", "0"),
        16: ("cells.4.locator.box", [210, 616, 410, 648]), 17: ("rows.0.package", "A01"),
        18: ("rows.1.package", "A"), 22: ("unresolved", []),
        23: ("cells.7.locator.box", [0, 780, 612, 792]),
    }[n]
    parent, _, field = path.rpartition(".")
    (_at(wrong, parent) if parent else wrong)[field] = value
    return path + {16: ".2", 23: ".0"}.get(n, "")


def prove(n):
    data = fixture(n)
    encoded = encode(data).encode()
    decision = build_table(data)
    for path, expected in EXPECTED[n].items():
        require(_at(decision, path) == expected, "Wrong measurement " + path)
    if n == 1:
        require(len(decision["cells"]) == 6 and all(c["locator"]["runs"] for c in decision["cells"]),
                "Missing cell evidence")
    if n == 9:
        require(len(decision["headers"]) == 1, "Repeated logical header")
    if n == 17:
        second = build_table(dict(data, regions=[dict(page=1, box=[58, 434, 542, 502])]))
        require(second["rows"][0]["package"] is None and second["rows"][0]["values"] == ["Valve", "7"],
                "Leaked lot code")
    if n == 23:
        opened = reopen(data, decision["cells"][7]["locator"])
        require(opened["text"] == "360" and opened["runs"][0]["box"] == [303, 563, 321, 573],
                "Missing original highlight")
    if n == 24:
        require("row_span" not in decision["previous"]["cells"][3], "Overwritten schema")
        validate(dict(data, schema="V1", compare_v1=False), decision["previous"])
    if n == 25:
        require(decision["audit"][0]["locator"] == decision["cells"][3]["locator"], "Lost source")
    wrong = deepcopy(decision)
    path = _fault(n, wrong)
    try:
        validate(data, wrong)
    except ValueError as error:
        reason = str(error)
        require(reason == "Table mismatch at report." + path, "Wrong rejection " + reason)
    else:
        raise AssertionError("Incorrect table accepted")
    saved = json.loads(encoded)
    require(encode(build_table(saved)) == encode(decision), "Table replay changed")
    return dict(case=f"P054.{n:02}", pocket=f"C054.{n-int(n > 5):02}", fixture=saved,
                input_sha256=sha256(encoded).hexdigest(), expected=deepcopy(EXPECTED[n]),
                decision=decision, mutation_detected=reason, result="pass", replay="pass")
