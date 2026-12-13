"""Reconstruct excerpts from reviewed captures. Never accept claimed report values."""
from budget.model import code, fields
from detail.readers import key
from lots import inspect as inspect_lots
from normalize import normalize as listing
from pdftext import Reader
from policy.model import require
from tables import build_table


IDENTITY = ("source_id", "source_key", "selector", "buyer", "tenant")


def _listing(data):
    report = listing(data)
    require(report["status"] == "parsed", "Unusable listing")
    source = report["source"]
    scope = {k: source[k] for k in IDENTITY}
    cells = report["fields"]
    scope.update(official_id=cells["official_id"]["raw"], lot=None)
    records = [{k: row[k] for k in ("label", "raw", "evidence")}
               for row in [*cells.values(), *report["unmapped"]]]
    records.sort(key=lambda x: x["evidence"]["cell"]["row"])
    provenance = dict(capture=source, dictionary=report["dictionary"],
                      reader_warnings=report["warnings"], held=report["held_for_review"])
    return scope, provenance, records


def _document(data):
    fields(data, "source hash page")
    reader = Reader(data["source"])
    page = reader.extract_page(data["hash"], data["page"])
    require(page["status"] == "complete" and not page["warnings"] and not page["images"],
            "Page needs visual review")
    records = []
    provenance = dict(capture=reader.scope, signature_verified=False)
    # A complete line, including its printed label. Choosing a substring could
    # silently turn a tentative opening into an unconditional closing.
    for line in filter(None, page["verbatim"].splitlines()):
        require(len(records) < 32 and page["search"].count(key(line)) == 1,
                "Too many or ambiguous lines")
        locator = reader.quote(data["hash"], data["page"], line)
        require("".join(r["text"] for r in locator["rectangles"]) == line,
                "Cannot reproduce printed line")
        if line == "Signed":
            provenance["signature_marker"] = locator
            continue
        label, separator, raw = line.partition(": ")
        require(separator and label and raw, "Expected labelled page lines")
        records.append(dict(label=label, raw=raw, evidence=locator))
    return reader.scope, provenance, records


def _table(data):
    fields(data, "source hash regions", "ocr")
    table = build_table(data)
    require(len(table["rows"]) == 1 and not table["warnings"] and not table["unresolved"]
            and table["preview"]["status"] == "candidate", "Table needs review")
    row = table["rows"][0]
    require(row["kind"] == "item" and not row["issues"] and not row["fragments"]
            and row["package"] == table["scope"]["route"]["lot"], "Uncertain lot or row")
    header = table["headers"][row["header"]-1]
    occurrence = header["occurrences"][row["occurrence"]-1]
    records = []
    for col, head, body in zip(header["columns"], occurrence["leaves"], row["cells"], strict=True):
        cell = table["cells"][body-1]
        require(not col["parent"] and not cell["issues"] and cell["text"] == cell["value"]
                and cell["value"] is not None, "Ambiguous schedule column")
        require(col["role"] in ("package", "fee", "deposit", "amount", "rate"),
                "Unsupported schedule column")
        records.append(dict(label=col["label"], raw=cell["text"], evidence=cell["locator"],
                            heading=table["cells"][head-1]["locator"], qualifiers=cell["qualifiers"]))
    return table["scope"], dict(capture=table["scope"], selection=table["selection"],
                                notes=table["notes"]), records


def read(source):
    fields(source, "kind version locale input")
    code(source["version"])
    kind, data = source["kind"], source["input"]
    require(kind in ("document", "listing", "table"), "Unknown evidence kind")
    if kind == "listing":
        scope, provenance, records = _listing(data)
    else:
        pdf, provenance, records = (_table if kind == "table" else _document)(data)
        invitation = data["source"]["manifest"]["checklist"]["invitation"]
        parent = inspect_lots(invitation)["parent"]["scope"]
        route = pdf["route"]
        require(parent["tender_id"] == route["tender_id"] and
                parent["source_key"] == pdf["identity"]["source_key"], "Document outside scope")
        scope = {k: pdf["identity"][k] for k in IDENTITY}
        scope.update(official_id=parent["reference"], lot=route["lot"])

    context = {}
    items = []
    for row in records:
        name = key(row["label"])
        if name in ("lot", "package", "lot no", "lot code"):
            name = "lot"
            lot = code(row["raw"])
            require(scope["lot"] in (None, lot), "Mismatched lot")
            scope["lot"] = lot
        elif name == "tender id":
            require(row["raw"] == scope["official_id"], "Wrong tender")
        elif name not in ("title", "tender title", "date format", "portal time zone"):
            items.append(row)
            continue
        require(name not in context and not row.get("qualifiers"), "Ambiguous declaration")
        context[name] = row
    provenance.update(kind=kind, version=source["version"], context=context, locale=source["locale"])
    return scope, provenance, items
