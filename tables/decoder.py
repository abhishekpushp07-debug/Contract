"""Build private table candidates directly from a checked PDF selection."""
from copy import deepcopy
import json

from budget.model import code, fields, number
from identity.model import MAX_INPUT, encode, key
from pdftext import Reader
from policy.model import require
from validators.metadata import utc

from .layout import extract_region, ocr_index
from .schedule import append_page, summarize


def _resolve(result, locator):
    require(type(locator) is dict, "Invalid cell locator")
    ident = number(locator.get("cell"), len(result["cells"]))
    cell = result["cells"][ident-1]
    require(encode(cell["locator"]) == encode(locator), "Cell source changed")
    return cell


def _edits(report, edits):
    require(type(edits) is list and len(edits) <= 64, "Too many edits")
    scope = report["scope"]
    grant = scope["reader_grant"]
    for edit in edits:
        fields(edit, "locator before after reviewer at reason")
        code(edit["reviewer"])
        require("review" in grant["readers"] and
                utc(grant["valid_from"]) <= utc(edit["at"]) <= utc(scope["observed"]) < utc(grant["expires"]),
                "Review unavailable")
        for name in ("reason", "after"):
            s = edit[name]
            require(type(s) is str and 0 < len(s) <= 256 and s == s.strip() and s.isprintable(),
                    "Invalid review text")
        cell = _resolve(report, edit["locator"])
        require(cell.get("role") in ("deposit", "amount", "rate", "quantity", "description", "fee")
                and cell["value"] and not cell["qualifiers"] and
                cell["value"] == edit["before"] != edit["after"] and "reviewed_value" not in cell,
                "Stale or ambiguous cell correction")
        row = next((row for row in report["rows"] if cell["id"] in row["cells"]), None)
        require(row and row["kind"] == "item" and not row["fragments"]
                and not set(row["issues"])-{"manual_correction"}, "Ambiguous target row")
        if "manual_correction" not in row["issues"]:
            row["issues"].append("manual_correction")
        cell["reviewed_value"] = edit["after"]
        report["audit"].append(edit)


def _decode(data, reader, schema):
    report = dict(schema=schema, hash=reader.sha256, scope=reader.scope, pages=[], cells=[], rows=[],
                  headers=[], notes=[], titles=[], edges=[], unresolved=[], warnings=[], audit=[],
                  counts=dict(stated=None), ocr=data.get("ocr", []), access="private",
                  network_started=False, publication_allowed=False, download_allowed=False)
    selected = data["regions"]
    require(type(selected) is list and 1 <= len(selected) <= 12, "Invalid region list")
    report["selection"] = key("table", reader.sha256, schema, selected)
    observations = ocr_index(report["ocr"], reader)
    prior = None
    for region in selected:
        fields(region, "page box")
        n = number(region["page"], reader.page_count)
        require(prior is None or n == prior+1, "Expected consecutive physical pages")
        prior = n
        page = reader.extract_page(data["hash"], n)
        matrix, notes = extract_region(page, region["box"], report, observations)
        require(len(report["cells"]) <= 2048, "Table exceeds cell limit")
        if page["warnings"] or page["status"] != "complete":
            report["warnings"].append(dict(page=n, reason="source_warning"))
        if report["pages"][-1]["axes"]["method"] == "inferred":
            report["warnings"].append(dict(page=n, reason="inferred_grid"))
        append_page(report, matrix, notes)
    require(not observations, "OCR evidence outside selection")
    _edits(report, data.get("edits", []))
    summarize(report)
    return report


def build_table(regions):
    """Decode a single bounded schedule, possibly across consecutive leaves."""
    try:
        raw = encode(regions).encode()
        require(len(raw) <= MAX_INPUT, "Oversized request")
        data = json.loads(raw)
        fields(data, "source hash regions", "ocr edits schema compare_v1")
        schema = data.get("schema", "V2")
        require(schema in ("V1", "V2") and type(data.get("compare_v1", False)) is bool,
                "Unknown table schema")
        reader = Reader(data["source"])
        result = _decode(data, reader, schema)
        if data.get("compare_v1"):
            require(schema == "V2" and not data.get("edits"), "Use unedited V2 for comparison")
            result["previous"] = _decode(data, reader, "V1")
        return result
    except (RecursionError, TypeError, AttributeError, KeyError, IndexError, OverflowError, UnicodeError):
        raise ValueError("Invalid table evidence") from None


def reopen(regions, locator):
    """Resolve a cell to its exact PDF rectangle and original glyph runs."""
    cell = _resolve(build_table(regions), locator)
    return dict(deepcopy(cell["locator"]), text=cell["text"])


def validate(regions, result):
    """Rebuild and compare every field, including provenance, types and order."""
    def check(a, b, path):
        message = "Table mismatch at " + path
        require(type(a) is type(b), message)
        if type(a) is list:
            require(len(a) == len(b), message)
            for i, item in enumerate(a):
                check(item, b[i], f"{path}.{i}")
        elif type(a) is dict:
            for k, v in a.items():
                require(k in b, message+"."+k)
                check(v, b[k], path+"."+k)
            require(a.keys() == b.keys(), message)
        else:
            require(a == b, message)

    check(build_table(regions), result, "report")
    return True
