"""Passive OOXML inventory. No spreadsheet engine or relationship traversal."""
import re
from xml.etree import ElementTree

from .limits import Hold, check

_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def _parse(data):
    check(len(data) <= 512 * 1024, "xml_size", "oversized")
    try:
        xml = data.decode("utf-8-sig")
        # Parse decoded Unicode only. Reject DTD, entities, CDATA and comments.
        check("<!" not in xml and "\0" not in xml and
              "<?" not in re.sub(r"^<\?xml\s+[^?]*\?>", "", xml), "xml_declaration")
        # Bound namespace expansion before handing any tags to the parser.
        check(xml.count("<") <= 32768 and xml.count("=") <= 32768 and
              all(len(tag) <= 1024 for tag in xml.split("<")[1:]),
              "xml_structure", "oversized")
        root = ElementTree.fromstring(xml)
    except (UnicodeError, ElementTree.ParseError):
        raise Hold("invalid_xml") from None
    check(sum(1 for _ in root.iter()) <= 16384, "xml_nodes", "oversized")
    return root


def read_workbook(parts, report):
    report.update(kind="spreadsheet", formulas_executed=False, external_refresh=False,
                  macros_executed=False, preview="inventory_only")
    rows = report["members"]
    check(not report["collisions"] and all(row["state"] == "inspected" for row in rows),
          "incomplete_workbook", "held")
    path_map = {row["path"]: data for row, data in parts}
    workbook = _parse(path_map["xl/workbook.xml"])
    check(workbook.tag == _MAIN+"workbook", "invalid_workbook")
    sheets = workbook.findall(_MAIN+"sheets/"+_MAIN+"sheet")
    names = [sheet.get("name") for sheet in sheets]
    check(0 < len(names) <= 100 and all(n and n.isprintable() and len(n) <= 31 for n in names)
          and len({n.casefold() for n in names}) == len(names), "invalid_sheets")
    formulas, external, macros = 0, [], []
    for name, data in path_map.items():
        lower = name.casefold()
        if lower.endswith(("vbaproject.bin", "vbadata.xml")) or lower.startswith("xl/macrosheets/"):
            macros.append(name)
        if lower == "xl/connections.xml" or lower.startswith("xl/externallinks/"):
            external.append(name)
        if lower.endswith(".rels"):
            relationships = _parse(data)
            if any(e.get("TargetMode", "").casefold() == "external" for e in relationships):
                external.append(name)
        if lower.startswith("xl/worksheets/") and lower.endswith(".xml"):
            sheet = _parse(data)
            check(sheet.tag == _MAIN+"worksheet", "invalid_worksheet")
            formulas += sum(1 for _ in sheet.iter(_MAIN+"f"))
    report.update(sheets=names, formula_count=formulas, external_parts=sorted(set(external)),
                  macro_parts=macros)
    if external:
        report["warnings"].append("external_data_inert")
    if macros:
        report["warnings"].append("macros_inert")
