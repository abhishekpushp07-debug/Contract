"""Apply routing checks during the bounded inspection of saved ZIP entries."""
from hashlib import sha256
import re

from budget.model import fields
from inspection.archive import unpack
from inspection.limits import Budget, Hold, check
from inspection.report import _failures, _FORMATS, _inspect, _kind, _mime
from inspection.workbook import _MAIN, _parse, read_workbook
from policy.model import require

SCHEMA = "http://schemas.openxmlformats.org/"
PACKAGE = "{" + SCHEMA + "package/2006/relationships}"
TYPES = "{" + SCHEMA + "package/2006/content-types}"
OFFICE = SCHEMA + "officeDocument/2006/relationships"
SPREADSHEET = "application/vnd.openxmlformats-officedocument.spreadsheetml."


class MemberBudget(Budget):
    """C046 charges each member's declared expansion before dispatch at every depth."""

    def __init__(self, limits, member_limit):
        super().__init__(limits)
        self.member_limit = member_limit

    def charge(self, resource, amount):
        if resource == "expanded_bytes":
            check(amount <= self.member_limit, "member_bytes_limit", "oversized")
        super().charge(resource, amount)


def _relationships(data):
    root = _parse(data)
    check(root.tag == PACKAGE+"Relationships", "invalid_relationships", "held")
    ids = {}
    for item in root:
        identifier = item.get("Id")
        check(item.tag == PACKAGE+"Relationship" and identifier and identifier not in ids
              and item.get("Type") and item.get("Target"), "ambiguous_relationship", "held")
        ids[identifier] = item
    return ids


def _types(data):
    root = _parse(data)
    check(root.tag == TYPES+"Types", "invalid_content_types", "held")
    defaults, overrides = {}, {}
    for item in root:
        if item.tag == TYPES+"Override":
            name, target = item.get("PartName"), overrides
        else:
            check(item.tag == TYPES+"Default", "invalid_content_types", "held")
            name, target = item.get("Extension"), defaults
        check(name and name not in target and item.get("ContentType"), "ambiguous_content_type", "held")
        target[name] = item.get("ContentType")
    check(defaults.get("rels") == "application/vnd.openxmlformats-package.relationships+xml" and
          overrides.get("/xl/workbook.xml") in (SPREADSHEET+"sheet.main+xml",
              "application/vnd.ms-excel.sheet.macroEnabled.main+xml"), "invalid_workbook_type", "held")
    return overrides


def _sheets(parts):
    # Inspect only supplied local members. Never follow an external relationship.
    files = {member["path"]: body for member, body in parts}
    required = {"[Content_Types].xml", "_rels/.rels", "xl/workbook.xml", "xl/_rels/workbook.xml.rels"}
    check(required <= files.keys(), "missing_workbook_part", "held")
    overrides = _types(files["[Content_Types].xml"])
    roots = [rel for rel in _relationships(files["_rels/.rels"]).values()
             if rel.get("Type") == OFFICE+"/officeDocument"]
    check(len(roots) == 1 and roots[0].get("TargetMode", "Internal") == "Internal"
          and roots[0].get("Target") in ("xl/workbook.xml", "/xl/workbook.xml"),
          "invalid_workbook_relationship", "held")
    relations = _relationships(files["xl/_rels/workbook.xml.rels"])
    book = _parse(files["xl/workbook.xml"])
    sheets = book.findall(_MAIN+"sheets")
    check(len(sheets) == 1, "ambiguous_sheet_list", "held")
    ids, links, targets = set(), set(), set()
    for sheet in sheets[0]:
        number = sheet.get("sheetId", "")
        link = sheet.get("{"+OFFICE+"}id")
        check(sheet.tag == _MAIN+"sheet" and re.fullmatch(r"[1-9][0-9]{0,9}", number)
              and number not in ids and link in relations and link not in links,
              "invalid_sheet_reference", "held")
        ids.add(number)
        links.add(link)
        rel = relations[link]
        check(rel.get("Type") == OFFICE+"/worksheet" and rel.get("TargetMode", "Internal") == "Internal",
              "invalid_sheet_relationship", "held")
        raw = rel.get("Target")
        # The relationship source is /xl/workbook.xml. Accept package-root
        # targets and simple workbook-relative worksheet names only.
        path = raw[1:] if raw.startswith("/") else "xl/" + raw
        check(re.fullmatch(r"xl/worksheets/[A-Za-z0-9_-]+\.xml", path)
              and path not in targets and path in files
              and overrides.get("/"+path) == SPREADSHEET+"worksheet+xml",
              "unresolved_worksheet", "held")
        targets.add(path)
        # read_workbook has checked the namespace and root element.
        check(len(_parse(files[path]).findall(_MAIN+"sheetData")) == 1, "missing_sheet_data", "held")
    check(links == {i for i, rel in relations.items() if rel.get("Type") == OFFICE+"/worksheet"},
          "unbound_worksheet", "held")


def _read(data, name, mime, budget, depth, mimes=None):
    if _kind(data) != "zip":
        return _inspect(data, name, mime, budget, depth)
    # Retain the C046 unpacked parts only for the duration of this read. The
    # extra relationship checks use these bytes without a second expansion.
    node = dict(name=name, declared_mime=mime, kind="zip", bytes=len(data), sha256=sha256(data).hexdigest(),
                state="inspected", preview="held", warnings=[], members=[], archive_opened=False, depth=depth)
    try:
        check(depth <= budget.limits["depth"], "depth_limit", "held")
        parts = unpack(data, node, budget)
        if node["collisions"]:
            node["warnings"].append("name_collision")
        if any(row["path"] == "xl/workbook.xml" for row in node["members"]):
            read_workbook(parts, node)
            _sheets(parts)
        else:
            for row, payload in parts:
                declared = (mimes or {}).get(str(row["ordinal"]))
                row.update(_read(payload, row["path"], declared, budget, depth+1))
            node["preview"] = "inventory_only"
            if any("password_protected" in row["warnings"] for row in node["members"]):
                raise Hold("protected_archive", "encrypted")
            if any(row["state"] not in ("inspected", "recognized") for row in node["members"]):
                node["state"] = "partial"
                node["warnings"].append("members_held")
    except Hold as error:
        node.update(state=error.state, preview="held")
        node["warnings"].insert(0, error.reason)
    suffixes, types = _FORMATS[node["kind"]]
    suffix = name.rpartition(".")[-1].casefold() if "." in name else ""
    if suffix and suffix != "bin" and suffix not in suffixes:
        node["warnings"].append("extension_mismatch")
    if mime and mime.casefold() not in ("application/octet-stream", *types):
        node["warnings"].append("mime_mismatch")
    return node


def inspect_package(panel, receipt, data, member_limit):
    """Build the C046 private inventory with both limits active during expansion."""
    fields(panel, "transfer name", "body_b64 declared_mime member_mimes limits")
    name = panel["name"]
    require(isinstance(name, str) and 0 < len(name) <= 512 and name.strip() and name.isprintable(),
            "Invalid display name")
    budget = MemberBudget(panel.get("limits", {}), member_limit)
    mimes = panel.get("member_mimes", {})
    require(isinstance(mimes, dict) and len(mimes) <= 100 and
            all(re.fullmatch("[1-9][0-9]{0,2}", k) and _mime(v) for k, v in mimes.items()),
            "Invalid member declaration")
    latest = receipt["manifest"][-1]
    mime = _mime(panel.get("declared_mime", latest["mime"]))
    info = _read(data, name, mime, budget, 1, mimes)
    require(mimes.keys() <= {str(row["ordinal"]) for row in info["members"]}, "Unknown member")
    return dict(route=receipt["route"], binding=receipt["binding"], grant_id=receipt["grant_id"],
                transfer_reference=latest["reference"], captured_at=latest["captured_at"],
                transfer_mime=latest["mime"], original_sha256=latest["sha256"],
                file=info, failures=list(_failures(info)), limits=budget.limits, used=budget.used,
                network_started=False, fetch_allowed=False, publication_allowed=False,
                download_allowed=False, extraction_allowed=False, access="private")
