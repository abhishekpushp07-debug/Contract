"""Read already authorized local bytes or replay a single reviewed C051 job."""
from hashlib import sha256
import json

from budget.model import fields
from identity.model import MAX_INPUT, encode
from ingestion import replay as route
from ingestion.detect import COMPOUND, _biff
from policy.model import require
from transfers.stream import CAP, _blocks, unpack
from .package import read_package


def _routed(panel):
    routed = route(panel)
    require(len(routed["observations"]) == len(routed["decisions"]) == len(routed["jobs"]) == 1,
            "Expected a single reviewed job")
    job, decision, observation = routed["jobs"][0], routed["decisions"][0], routed["observations"][0]
    require(job["reader"] in ("workbook", "legacy_workbook") and job["state"] == "queued"
            and job["mode"] == "offline" and decision["reader_review"] == "current"
            and job["decision_id"] == decision["decision_id"], "Workbook review unavailable")
    saved = panel["file"]
    if "body_b64" in saved:
        data = unpack(saved["body_b64"], CAP)
    else:
        chunks = saved["transfer"]["steps"][-1]["response"]["chunks"]
        data = b"".join(body for _, body in _blocks(chunks))
    require(len(data) == decision["bytes"] and sha256(data).hexdigest() == decision["sha256"],
            "Mismatched representation")
    source = dict(**routed["identity"], scope=observation["route"]["scope"], as_of=routed["as_of"],
                  binding=decision["binding"], transfer_reference=decision["transfer_reference"],
                  job_id=job["job_id"], reader=job["reader"], review_id=job["review_id"],
                  name=decision["name"], declared_mime=decision["declared_mime"],
                  captured_at=observation["captured_at"], transfer_mime=observation["transfer_mime"])
    return data, source, set(decision["warnings"])


def inspect_sheets(blob):
    """Inspect authorized bytes in memory or an exact {file, manifest} review request."""
    source, warnings = None, set()
    if isinstance(blob, dict):
        raw = encode(blob).encode()
        require(len(raw) <= MAX_INPUT, "Oversized workbook request")
        blob, source, warnings = _routed(json.loads(raw))
    else:
        warnings.add("caller_authorized_bytes_no_source_review")
    require(type(blob) is bytes and 0 < len(blob) <= CAP, "Expected bounded workbook bytes")
    if blob.startswith(COMPOUND):
        require(_biff(blob), "Unsupported compound document")
        result = dict(kind="xls", signature="cfb_biff8", status="decoder_unavailable", sheets=None)
        warnings.add("legacy_cells_unavailable")
    else:
        require(blob.startswith(b"PK\x03\x04"), "Unsupported workbook")
        result = read_package(blob, warnings)
    result.update(sha256=sha256(blob).hexdigest(), bytes=len(blob), source=source, warnings=sorted(warnings),
                  access="private", network_started=False, macros_executed=False, formulas_executed=False,
                  external_refresh=False, publication_allowed=False, download_allowed=False)
    return result


def _contents(cell):
    if cell is None:
        return None
    return {k: v for k, v in cell.items() if k != "evidence"}


def _compare(before, after):
    for item in (before, after):
        require(item["status"] == "inspected" and item["source"] is not None, "Uncomparable inputs")
    a, b = before["source"], after["source"]
    require(all(a[k] == b[k] for k in ("tenant", "source_key", "name"))
            and all(a["scope"][k] == b["scope"][k] for k in
                    ("tender_id", "lot_id", "document_id", "role")), "Different source or document")
    left, right = ({sheet["name"]: sheet["cells"] for sheet in book["sheets"]}
                   for book in (before, after))
    changes = []
    for name in sorted(left.keys() | right.keys()):
        old, new = left.get(name, {}), right.get(name, {})
        for ref in sorted(old.keys() | new.keys()):
            prior, current = _contents(old.get(ref)), _contents(new.get(ref))
            if prior != current:
                changes.append(dict(sheet=name, cell=ref, before=prior, after=current))
    return dict(before=before, after=after, cell_changes=changes,
                removed_sheets=sorted(left.keys() - right.keys()), added_sheets=sorted(right.keys() - left.keys()))


def replay(panel):
    """CLI and case interface. Re-run C051 for every input, including each version."""
    require(len(encode(panel).encode()) <= MAX_INPUT, "Oversized request")
    if isinstance(panel, dict) and "before" in panel:
        fields(panel, "before after")
        return _compare(inspect_sheets(panel["before"]), inspect_sheets(panel["after"]))
    fields(panel, "file manifest")
    return inspect_sheets(panel)


def validate(panel, report):
    """Check the exact JSON shape, types and values against the evidence."""
    def compare(expected, given, path):
        require(type(expected) is type(given), "Mismatch at " + path)
        if isinstance(expected, dict):
            for name, child in expected.items():
                key = path + "." + name
                require(name in given, "Mismatch at " + key)
                compare(child, given[name], key)
            require(len(expected) == len(given), "Mismatch at " + path)
        elif isinstance(expected, list):
            require(len(expected) == len(given), "Mismatch at " + path)
            for index, (child, other) in enumerate(zip(expected, given)):
                compare(child, other, path + "." + str(index))
        else:
            require(expected == given, "Mismatch at " + path)
    expected = inspect_sheets(panel) if type(panel) is bytes else replay(panel)
    compare(expected, report, "workbook")
    return True
