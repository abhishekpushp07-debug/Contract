"""Reopen private source bytes and index addressable evidence, independently of labels."""

from dataclasses import dataclass, field

from audit import baseline
from boq import read_items
from budget.model import code, digest, fields
from clauses import extract_sections
from drawings import inspect_members
from ocr import replay as recognise
from pdftext import replay as read_pdf
from policy.model import require
from workbook import inspect_sheets


@dataclass
class Reading:
    sha256: str
    scope: dict
    file_type: str
    pages: int | None
    reader_sha256: str
    warnings: set = field(default_factory=set)
    anchors: dict = field(default_factory=dict)

    def add(self, address, raw, locator, role="text"):
        require(address not in self.anchors, "Ambiguous address")
        self.anchors[address] = dict(raw=raw, locator=locator, role=role)


def _pdf(data, route, language):
    if route == "scan":
        fields(data, "page_image locale")
        require(data["locale"] == language+"-IN", "Mismatched scan language")
        for page in data["page_image"]["pages"]:
            fields(page, "page regions", "marks")
            for region in page["regions"]:
                fields(region, "kind words")
                for word in region["words"]:
                    fields(word, "box")
        report = recognise(data)
        sha = report["original_sha256"]
    elif route == "clause":
        fields(data, "source hash", "parser")
        report = extract_sections(data)
        sha = report["hash"]
    else:
        fields(data, "source hash", "version")
        report = read_pdf(data)
        sha = report["hash"]
    source = report["scope"]
    scope = dict(**source["identity"], route=source["route"], binding=source["binding"],
                 transfer=source["transfer_reference"], observation=source["observed"])
    pages = report["pages"]
    out = Reading(sha, scope, "pdf", report.get("page_count", len(pages)), digest(report))
    out.warnings.update(source["inspection_warnings"])
    for page in pages:
        n = page["page"]
        out.warnings.update(page["warnings"])
        if route == "scan":
            for i, region in enumerate(page.get("regions", []), 1):
                out.add(f"p{n}.r{i}", region["raw"], region["locator"], region["kind"])
        elif route == "pdftext":
            require(not page["images"], "Use a scan reader for images")
            if page["status"] not in ("complete", "blank"):
                out.warnings.add("incomplete_page")
            for span in page["spans"]:
                pointer = dict(page=n, object_id=page["object_id"], span=span["id"],
                               box=span["box"], stream=span["stream"], offset=span["offset"])
                out.add(f"p{n}.s{span['id']}", span["text"], pointer)
    if route == "clause":
        out.warnings.update(report["warnings"])
        if report["conflicts"]:
            out.warnings.add("clause_conflicts")
        for i, section in enumerate(report["sections"], 1):
            if section["kind"] == "clause":
                out.warnings.update(section["warnings"])
                out.add(f"section{i}", section["raw"], dict(id=section["id"],
                        citations=section["citations"]), "clause")
    return out


def _workbook(data, route):
    if route == "boq":
        report = read_items(data)
        edition, = report["editions"]
        sheet, = edition["files"]
        require(sheet["kind"] == "workbook", "Expect a workbook BOQ")
        out = Reading(sheet["sha256"], sheet["source"], "xlsx", None, digest(report))
        out.warnings.update(sheet["warnings"])
        if not edition["inventory_complete"]:
            out.warnings.add("incomplete_inventory")
        for package in sheet["packages"]:
            for row in package["rows"]:
                out.warnings.update(row["issues"])
                if row["kind"] == "item" and row["raw_unit"]:
                    loc = row["cells"]["unit"]["locator"]
                    out.add(loc["sheet"]+"!"+loc["cell"], row["raw_unit"], loc, "unit")
        return out
    fields(data, "file manifest")
    report = inspect_sheets(data)
    out = Reading(report["sha256"], report["source"], report["kind"], None, digest(report))
    out.warnings.update(report["warnings"])
    out.add("format", report["kind"], dict(sha256=out.sha256), "format")
    for sheet in report["sheets"] or []:
        for cell, item in sheet["cells"].items():
            if not item["formula"] and item["value"] is not None:
                out.add(sheet["name"]+"!"+cell, str(item["value"]), item["evidence"], "cell")
    return out


def _archive(data):
    report = inspect_members(data)
    source = report["source"]
    profile = data["transfer"]["locator"]["manifest"]["invitation"]["delivery"]["profile"]
    scope = dict(tenant=profile["tenant"], source_key=source["route"]["scope"]["source_key"],
                 route=source["route"]["scope"], binding=source["binding"],
                 transfer=source["transfer_reference"])
    out = Reading(report["sha256"], scope, report["kind"], None, digest(report))
    out.warnings.update(report["warnings"])
    if report["state"] != "available":
        out.warnings.add("incomplete_inventory")
    for member in report["members"] or []:
        out.warnings.update(member["warnings"])
        if member.get("verified") and member["state"] == "available":
            out.add("member"+str(member["ordinal"]), member["path"],
                    dict(reference=member["reference"], sha256=member["sha256"]), "member")
    return out


def reviewed_route(scope):
    """PDF and archive evidence expose route, workbook evidence exposes scope."""
    return scope["route"] if "route" in scope else scope["scope"]


def reopen(doc, source):
    route, language = doc["route"], doc["language"]
    require(language in ("en", "hi"), "Unsupported language")
    require(doc["quality"] in (("poor", "clean") if route == "scan" else ("native",)),
            "Unexpected sample quality")
    data = doc["request"]
    if route in ("scan", "pdftext", "clause"):
        result = _pdf(data, route, language)
    elif route in ("workbook", "boq"):
        result = _workbook(data, route)
    else:
        require(route == "archive", "Unknown route")
        result = _archive(data)
    scope = result.scope
    observed = reviewed_route(scope)
    require(result.sha256 == doc["sha256"] and scope["source_key"] == source["source_key"]
            and scope["tenant"] == source["tenant"] and observed["tender_id"] == doc["tender_id"],
            "Evidence belongs to a different document, source, tenant or tender")
    require(observed["role"] == doc["kind"], "Document kind differs from reviewed role")
    code(observed["lot_id"])
    if "low_contrast" in result.warnings:
        require(doc["quality"] == "poor", "Low contrast misclassified as clean")
    return result


def reconcile(frozen, documents, citation):
    """Compare the observed file inventory with a separate manual sample frame."""
    register = frozen["register"]
    fields(register, "start end reference")
    reference = register["reference"]
    files = [dict(invitation=d["tender_id"], id=d["sha256"], kind=d["kind"], status="public")
             for d in documents]
    ids = sorted({row["invitation"] for row in files})
    observed = dict(citation=code(citation), invitations=ids, files=files)
    source = frozen["source"]
    audit = baseline(dict(documents=[dict(source=source["source_key"], stratum=source["family"],
                       label="Blind document sample", collector=observed, **register)]))
    window, = audit["windows"]
    inventory = window["files"]
    require(window["missing"] == window["collector_only"] == [] and
            len(reference["files"]) == len(files) == len(inventory["matched"]) and
            inventory["missing"] == inventory["collector_only"] == [],
            "Blind sample differs from the independent register")
    return dict(coverage=audit["coverage"], start=window["start"], end=window["end"],
                reference=window["reference_citation"], observed=window["collector_citation"],
                matched=len(inventory["matched"]), register_sha256=digest(register))
