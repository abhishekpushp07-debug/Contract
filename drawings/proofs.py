"""Independent expected observations, deliberate faults and sorted JSON replays."""
from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from policy.model import require
from .fixtures import fixture
from .reader import inspect_members, validate

M = "members.0."
N = M + "archive.members.0."
DRAW = M + "drawing."
REV = DRAW + "revisions."
EDGE = M + "citations.0."
RASTER = "members.0.raster."
PDF = "2ae187a04e90d340841d20a6720bddceaeb2aa456c5ba906186a248861237477"
ZIP = "e40c63fd616bd4823be8476d87793e771cbe172cdbcaec441e2e96a602af78c6"
LARGE = "14519710567d20045eef27a21e1d65af8bb265d343916935a1ed165cc81df4d7"

EXPECTED = {
    1: {M+"path": "z.pdf", M+"ordinal": 1, "members.1.path": "a.pdf", "members.1.ordinal": 2},
    2: {M+"path": "wingA/plan.pdf", M+"offset": 0, M+"sha256": PDF},
    3: {M+"path": "wingA/plan.pdf", "members.1.path": "wingB/plan.pdf", "inventory.available": 2},
    4: {"limits.ratio": 100, M+"size": 4200, M+"compressed_bytes": 21, M+"warnings": ["ratio_limit"],
        M+"state": "limited", "used.expanded_bytes": 0},
    5: {"limits.expanded_bytes": 20_000_000, "used.expanded_bytes": 16_000_000,
        **{f"members.{i}.size": 8_000_000 for i in range(3)},
        M+"sha256": LARGE, "members.1.sha256": LARGE, "members.2.verified": False,
        "members.2.state": "limited", "members.2.warnings": ["expanded_bytes_limit"]},
    6: {M+"path": "../outside.pdf", M+"state": "rejected", M+"warnings": ["unsafe_path"],
        M+"materialized": False, "used.expanded_bytes": 0},
    7: {M+"state": "skipped", M+"path": "drawing-link", M+"warnings": ["special_entry"],
        M+"materialized": False, "used.expanded_bytes": 0},
    8: {M+"path": "BOQ-1.xlsx", M+"state": "gated", M+"warnings": ["password_protected"],
        "inventory.available": 0, "inventory.gated": 1, "used.expanded_bytes": 0},
    9: {"inventory.inventory_only": 2, "inventory.individually_verified": 0, M+"verified": False,
        "members.1.path": "rates.xlsx", "members.1.verified": False, "used.expanded_bytes": 0},
    10: {"kind": "rar", "members": None, "inventory": None, "preview": None,
         "warnings": ["decoder_unavailable"],
         "sha256": "0876bcffeacf49630702f0d63f16f0fcd9b344860a75d2c35a480c4df804e259"},
    11: {"limits.depth": 2, "used.members": 2, N+"state": "deferred", N+"path": "level-3.zip",
         N+"warnings": ["depth_limit"], N+"directory_opened": False},
    12: {M+"path": "D-11.DXF", M+"kind": "dxf", M+"candidate": "DXF", DRAW+"number": "D-11"},
    13: {DRAW+"number": "SK/01-A", DRAW+"title_line": 28},
    14: {REV+"0.code": "A", REV+"0.status": "superseded", REV+"1.code": "B",
         REV+"1.status": "current", REV+"1.supersedes": "A"},
    15: {EDGE+"item": "7", EDGE+"drawing": "D-12", EDGE+"status": "listed",
         "members.1.drawing.number": "D-21", "members.2.drawing.number": "D-12"},
    16: {EDGE+"path": "D3.dwg", EDGE+"status": "expected_external",
         EDGE+"target": None, EDGE+"downloaded": False},
    17: {M+"path": "hidden.pdf", M+"state": "gated", M+"verified": False,
         M+"warnings": ["password_protected"]},
    18: {M+"vector": True, M+"kind": "dxf", M+"preview.status": "header_checked",
         M+"sha256": "239dd7bd40d58bd881c0a2ea984e306ceed842e68f48e3275a665f818c2e9e31",
         "members.1.kind": "png", "members.1.verified": True},
    19: {RASTER+"width": 12000, RASTER+"height": 12000, RASTER+"target_width": 2000,
         RASTER+"target_height": 2000, RASTER+"rendered": False, "limits.pixels": 4_000_000},
    20: {DRAW+"sheets.0.code": "S1", DRAW+"sheets.1.code": "S2", DRAW+"sheets.0.line": 40,
         DRAW+"sheets.1.line": 52},
    21: {DRAW+"number": "5", REV+"0.code": "C", REV+"0.status": "superseded",
         REV+"1.code": "D", REV+"1.status": "current", REV+"1.supersedes": "C"},
    22: {"state": "partial", "inventory.available": 2, "members.2.verified": False,
         "members.2.state": "upstream_integrity_failure", "members.2.warnings": ["invalid_crc"]},
    23: {"sha256": ZIP, "retained_sha256": ZIP, M+"sha256": PDF, M+"materialized": False},
    24: {"source.route.scope.lot": "A", M+"path": "annexure/drawings.zip",
         M+"sha256": ZIP, N+"parent_sha256": ZIP, N+"lot": "A", N+"path": "plan.pdf"},
    25: {"resumed": 2, "inventory.available": 5, "used.pages": 5,
         **{f"members.{i}.path": f"sheet{i+1}.pdf" for i in range(5)}},
    26: {"state": "partial", "inventory.entries": 5, "inventory.available": 4, "inventory.gated": 1,
         "inventory.individually_verified": 4, M+"state": "gated", "download_allowed": False},
}


def _check(n, decision):
    for field, expected in EXPECTED[n].items():
        value = decision
        for part in field.split("."):
            value = value[int(part)] if isinstance(value, list) else value[part]
        require(encode(expected) == encode(value), "Unexpected " + field)
    rows = decision["members"] or []
    require(decision["sha256"] == decision["retained_sha256"] and
            len({row["reference"] for row in rows}) == len(rows) and
            all(row["parent_sha256"] == decision["sha256"] and
                row["parent_reference"] == decision["source"]["transfer_reference"] and
                row["verified"] == ("sha256" in row) for row in rows), "Unbound member")
    if n == 15:
        require(rows[0]["citations"][0]["target"] == rows[2]["reference"], "Wrong item link")
    if n == 18:
        preview = rows[0]["preview"]
        require(preview["sha256"] == rows[1]["sha256"] != rows[0]["sha256"] and
                preview["target"] == rows[1]["reference"], "Lost original")
    if n == 20:
        sheets = rows[0]["drawing"]["sheets"]
        require(len(sheets) == 2 and all(s["member"] == rows[0]["reference"] for s in sheets),
                "Lost sheet source")
    if n == 24:
        child = rows[0]["archive"]["members"][0]
        require(child["parent_reference"] == rows[0]["reference"], "Lost parent")


def _fault(n, altered):
    rows = altered["members"]
    row = rows[0] if rows else None
    if n == 1:
        rows.sort(key=lambda item: item["path"])
        return M+"reference", "alphabetical order"
    if n == 2:
        row["path"] = "plan.pdf"
        return M+"path", "flattened path"
    if n == 3:
        rows.pop()
        return "members", "one surviving drawing"
    if n in (4, 5):
        altered["used"]["expanded_bytes"] = sum(r["size"] for r in rows)
        return "used.expanded_bytes", "full expansion" if n == 4 else "24 MB consumed"
    if n in (6, 7):
        row["materialized"] = True
        if n == 6:
            row["output_path"] = "../outside.pdf"
        return M+"materialized", "outside write" if n == 6 else "link materialized"
    if n == 8:
        row.update(state="available", boq=dict(items=[], complete=True))
        return M+"state", "empty complete BOQ"
    if n == 9:
        row["verified"] = True
        return M+"verified", "unread contents verified"
    if n == 10:
        altered["inventory"] = dict(files=0)
        return "inventory", "no RAR files"
    if n == 11:
        inner = row["archive"]["members"][0]
        inner.update(directory_opened=True, archive=dict(members=[dict(path="level-4.zip",
                                                                    directory_opened=True)]))
        return N+"directory_opened", "traversed four levels"
    if n == 12:
        row["kind"] = "pdf"
        del row["candidate"]
        return M+"kind", "unlabelled PDF"
    if n == 13:
        row["drawing"]["number"] = "SK01"
        return DRAW+"number", "removed drawing suffix"
    if n in (14, 21):
        history = row["drawing"]["revisions"]
        history[0]["status"] = "current"
        if n == 21:
            history[1]["status"] = "superseded"
        return REV+"0.status", "two current revisions" if n == 14 else "C remains current"
    if n == 15:
        row["citations"][0].update(drawing="D-21", target=rows[1]["reference"])
        return EDGE+"drawing", "nearest filename"
    if n == 16:
        row["citations"][0]["downloaded"] = True
        return EDGE+"downloaded", "downloaded absent native file"
    if n == 17:
        row.update(path=None, state="missing")
        return M+"path", "missing unnamed attachment"
    if n == 18:
        row.update(vector=False, sha256=rows[1]["sha256"])
        return M+"sha256", "replaced original with raster"
    if n == 19:
        row["raster"].update(target_width=12000, target_height=12000, rendered=True)
        return RASTER+"target_width", "unbounded raster"
    if n == 20:
        row["drawing"]["sheets"] = [{"member": row["reference"]}]
        return DRAW+"sheets", "collapsed sheets"
    if n == 22:
        rows[2].update(state="available", download_complete=True)
        return "members.2.state", "complete download despite CRC"
    if n == 23:
        altered["retained_sha256"] = row["sha256"]
        return "retained_sha256", "rewritten archive"
    if n == 24:
        child = row["archive"]["members"][0]
        del child["parent_reference"], child["parent_sha256"], child["lot"]
        return N+"parent_reference", "orphan drawing"
    if n == 25:
        rows.extend(deepcopy(rows[:2]))
        return "members", "seven records on resume"
    if n == 26:
        altered["inventory"].update(available=5, gated=0, download_complete=True)
        return "inventory.available", "five-file download"
    raise ValueError("Unknown mutation")


def prove(n):
    original = fixture(n)
    raw = encode(original).encode()
    decision = inspect_members(original)
    _check(n, decision)
    altered = deepcopy(decision)
    field, fault = _fault(n, altered)
    try:
        validate(original, altered)
    except ValueError as exc:
        reason = str(exc)
        require(reason == "Changed archive." + field, "Wrong rejection for " + fault)
    else:
        raise AssertionError("Accepted " + fault)
    saved = json.loads(raw)
    require(encode(inspect_members(saved)) == encode(decision), "Unstable replay")
    return dict(case=f"P059.{n:02}", pocket=f"C059.{n-int(n > 2):02}", fixture=saved,
                input_sha256=sha256(raw).hexdigest(), expected=deepcopy(EXPECTED[n]),
                decision=decision, mutation=fault, mutation_detected=reason,
                result="pass", replay="pass")
