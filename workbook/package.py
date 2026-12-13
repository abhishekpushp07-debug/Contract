"""Bind workbook relationships to verified local parts, with all active content inert."""
from base64 import b64encode
from hashlib import sha256
import re

from ingestion.packages import OFFICE, SPREADSHEET, _relationships, _types
from inspection.archive import unpack
from inspection.limits import Budget
from inspection.workbook import _MAIN as M, _parse
from policy.model import require
from .cells import RID, bounds, flag, integer, rich_text, single, styles
from .sheets import Limits, worksheet

BOOK = "xl/workbook.xml"
RELS = "xl/_rels/workbook.xml.rels"
NAMED = re.compile(r"=?(?:'((?:[^']|'')+)'|([^'!]+))!(\$?[A-Z]{1,3}\$?[1-9][0-9]{0,6}"
                   r"(?::\$?[A-Z]{1,3}\$?[1-9][0-9]{0,6})?)")


def _named_ranges(book, names, warnings):
    section = single(book, "definedNames")
    result = []
    if section is not None:
        for item in section:
            expression = item.text
            require(item.tag == M + "definedName" and item.get("name") and expression,
                    "Invalid defined name")
            local = item.get("localSheetId")
            scope = names[integer(local, len(names)-1)] if local is not None else None
            entry = dict(name=item.get("name"), expression=expression, scope=scope,
                         sheet=None, range=None, hidden=flag(item, "hidden"))
            match = NAMED.fullmatch(expression)
            if match:
                name = (match[1] or match[2]).replace("''", "'")
                ref = match[3].replace("$", "")
                if name in names:
                    bounds(ref)
                    entry.update(sheet=name, range=ref)
            if entry["sheet"] is None:
                warnings.add("unresolved_defined_name")
            result.append(entry)
    return result


def _inventory(parts, overrides, warnings):
    members, objects, external, links = [], [], [], {}
    for row, body in parts:
        path = row["path"]
        lower = path.casefold()
        item = dict(path=path, sha256=row["sha256"], bytes=len(body), ordinal=row["ordinal"],
                    content_type=overrides.get("/" + path))
        members.append(item)
        if lower.endswith(".rels"):
            links[path] = _relationships(body)
            for key, rel in links[path].items():
                mode = rel.get("TargetMode", "Internal")
                require(mode in ("Internal", "External"), "Invalid relationship mode")
                if mode == "External":
                    external.append(dict(part=path, id=key, type=rel.get("Type"),
                                         target=rel.get("Target"), retrieved=False))
                    warnings.add("external_relationship_inert")
        if lower.startswith("xl/externallinks/") or lower == "xl/connections.xml":
            warnings.add("external_data_inert")
        if lower.startswith("xl/embeddings/"):
            objects.append(dict(item, kind="embedding", opened=False))
            warnings.add("embedded_object_inert")
        if (lower.endswith(("vbaproject.bin", "vbadata.xml")) or lower.startswith("xl/macrosheets/")
                or (item["content_type"] or "").casefold() == "application/vnd.ms-office.vbaproject"):
            objects.append(dict(item, kind="macro", executed=False, raw_b64=b64encode(body).decode()))
            warnings.add("macro_inert")
    return members, objects, external, links


def _target(rel):
    require(rel.get("TargetMode", "Internal") == "Internal", "External workbook part")
    raw = rel.get("Target")
    return raw[1:] if raw.startswith("/") else "xl/" + raw


def _table(kind, rels, files, overrides):
    targets = [_target(rel) for rel in rels.values() if rel.get("Type") == OFFICE + "/" + kind]
    if not targets:
        require(f"xl/{kind}.xml" not in files, "Unbound data part")
        return None
    require(len(targets) == 1 and targets[0] == f"xl/{kind}.xml" and targets[0] in files
            and overrides.get("/" + targets[0]) == SPREADSHEET + kind + "+xml", "Missing data part")
    return _parse(files[targets[0]])


def _bindings(book, rels, files, overrides):
    section = single(book, "sheets")
    require(section is not None and 1 <= len(section) <= 100, "Missing sheets")
    ids, links, paths, names = set(), set(), set(), set()
    result = []
    for item in section:
        sheet_id = integer(item.get("sheetId"), 4294967295, 1)
        name, state, rid = item.get("name"), item.get("state", "visible"), item.get(RID)
        require(item.tag == M + "sheet" and name and name.isprintable() and len(name) <= 31
                and name.casefold() not in names and sheet_id not in ids
                and state in ("visible", "hidden", "veryHidden")
                and rid in rels and rid not in links and rels[rid].get("Type") == OFFICE + "/worksheet",
                "Invalid sheet binding")
        path = _target(rels[rid])
        require(re.fullmatch(r"xl/worksheets/[A-Za-z0-9_-]+\.xml", path)
                and path in files and path not in paths
                and overrides.get("/"+path) == SPREADSHEET + "worksheet+xml", "Unresolved worksheet")
        ids.add(sheet_id)
        links.add(rid)
        paths.add(path)
        names.add(name.casefold())
        result.append(dict(name=name, state=state, sheet_id=sheet_id, part=path, relationship=rid))
    require(links == {key for key, rel in rels.items() if rel.get("Type") == OFFICE + "/worksheet"}
            and paths == {path for path in files if re.fullmatch(r"xl/worksheets/[^/]+\.xml", path)},
            "Unbound worksheet")
    return result


def read_package(data, warnings):
    budget, inventory = Budget({}), dict(members=[])
    parts = unpack(data, inventory, budget)
    require(not inventory["collisions"] and
            all(row["state"] == "inspected" for row in inventory["members"]), "Incomplete archive")
    files = {row["path"]: body for row, body in parts}
    require({"[Content_Types].xml", "_rels/.rels", BOOK, RELS} <= files.keys()
            and "word/document.xml" not in files, "Not a workbook package")
    overrides = _types(files["[Content_Types].xml"])
    members, objects, external, links = _inventory(parts, overrides, warnings)
    office = [rel for rel in links["_rels/.rels"].values() if rel.get("Type") == OFFICE+"/officeDocument"]
    require(len(office) == 1 and office[0].get("TargetMode", "Internal") == "Internal"
            and office[0].get("Target") in (BOOK, "/" + BOOK), "Invalid workbook target")
    book = _parse(files[BOOK])
    require(book.tag == M + "workbook", "Invalid workbook")
    rels = links[RELS]
    info = _bindings(book, rels, files, overrides)
    names = _named_ranges(book, [i["name"] for i in info], warnings)
    formats = styles(_table("styles", rels, files, overrides))
    table = _table("sharedStrings", rels, files, overrides)
    strings = []
    if table is not None:
        require(table.tag == M + "sst", "Invalid shared strings")
        strings = [rich_text(item) for item in table.findall(M + "si")]
    calc, settings = single(book, "calcPr"), single(book, "workbookPr")
    mode = calc.get("calcMode") if calc is not None else None
    require(mode in (None, "auto", "autoNoTable", "manual"), "Invalid calculation mode")
    if mode == "manual":
        warnings.add("manual_calculation")
    epoch = "1904" if flag(settings, "date1904") else "1900"
    limits, sheets = Limits(), []
    digest = sha256(data).hexdigest()
    for sheet in info:
        path = sheet["part"]
        sheet_rels = "xl/worksheets/_rels/" + path.split("/")[-1] + ".rels"
        sheet.update(sha256=digest, part_sha256=sha256(files[path]).hexdigest())
        sheets.append(worksheet(files[path], links.get(sheet_rels, {}), sheet, formats,
                                strings, epoch, limits, warnings))
    return dict(kind="xlsm" if "macroEnabled" in overrides["/" + BOOK] else "xlsx",
                status="inspected", sheets=sheets, members=members, objects=objects, used=budget.used,
                external_relationships=external, defined_names=names, date_system=epoch,
                epoch_declared=settings is not None and settings.get("date1904") is not None,
                calculation_mode=mode, caches_verified=False)
