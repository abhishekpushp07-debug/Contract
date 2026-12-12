"""Independent expectations and one specific counterexample for each original check."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from itertools import count
import json
from unittest.mock import patch

from . import TableReader, amendments_for, decode_v1, replay
from .contract import _body
from .fixtures import fixture
from .oracle import expectation


_EAST = "src-5e7ae6eb1f5796b11050b1108749260dc9eae202c074af32e3bedb15cbc268ac"
_WEST = "src-2086d61ab0fe2ccd84172aa98cc78041624772b59ffa4458aa15176a9cd35650"
_BOARD = "https://works.example/board/"
_THIRD = dict(table="register", row=2, column=3)
_ROW = "observations.0."
_DOC = _ROW + "documents.0."
_CHANGED = "21472bd8ab522dcb590719608a30a89d9c35d8275ed4b8edcae96fcb51de38c8"
_EXPECTED = {
    1: {"manifest.operations": ["listing", "detail"], "manifest.name": "flat-register"},
    2: {"east.source.tenant": "east", "east.source.source_key": _EAST,
        "west.source.tenant": "west", "west.source.source_key": _WEST,
        "east." + _ROW + "source_key": _EAST, "west." + _ROW + "source_key": _WEST,
        "east." + _ROW + "tenant": "east", "west." + _ROW + "tenant": "west",
        "east." + _ROW + "reference": "649233420fc03e5cc9bdd78f7cc63952c252326d5c6bb51b292fd43800c51685",
        "west." + _ROW + "reference": "07a158c0516d9d655360c84cb50f33439606780f62325c0e93d40374535852d7"},
    3: {"status": "input_limit", "max_bytes": 128, "reader_calls": 0, "observations": []},
    4: {"status": "missing_provenance", "source.observed_at": None, "observations": [],
        "warnings": [dict(code="missing_provenance", field="observed_at")]},
    5: {"count": 2, _ROW+"kind": "listing", _ROW+"raw_id": "008",
        "observations.1.kind": "listing", "observations.1.raw_id": "009",
        _ROW+"reference": "452c94b765d2ce8b7c72750d32e27ceaf48d5a997650c410ca55644938428ae2",
        "observations.1.reference": "40f526e7b0b56c8391cc0fd9d65e5bf7c2d8ef9fbab6e0cab9a6a0db3666caa5"},
    6: {_ROW+"kind": "detail", _ROW+"emd": None, _ROW+"fields.2.raw": "  ",
        _ROW+"fields.2.name": "emd", "warnings": []},
    7: {_ROW+"kind": "amendment", _ROW+"amendment": "EXT-1", _ROW+"lot": "4",
        "lot_4": ["EXT-1"], "lot_5": []},
    8: {_DOC+"role": "SBD", _DOC+"cell": _THIRD, _DOC+"anchor": dict(
        ordinal=1, label="Works SBD (English)", href="../forms/standard.pdf",
        url=_BOARD+"2026/forms/standard.pdf")},
    9: {"manifest.pagination": True, "next_page.operation": "listing", "next_page.source_key": _EAST,
        "next_page.anchor.url": _BOARD+"2026/list/2", "fetch_allowed": False},
    10: {"manifest.lookup_requires": ["tenant", "official_id"], "status": "missing_tenant",
         "source": None, "observations": [], "reader_calls": 0},
    11: {_ROW+"city": None, _ROW+"fields.2.raw": "", _ROW+"fields.2.label": "City"},
    12: {_ROW+"raw_id": "000017", _ROW+"fields.0.raw": "000017"},
    13: {_ROW+"fields.2": dict(name=None, label=" Basin No. ", raw=" 07-B ", cell=_THIRD),
         "warnings": [dict(code="unknown_column", field=None, label=" Basin No. ", cell=_THIRD)]},
    14: {_ROW+"amount": None, "warnings": [dict(
        code="invalid_amount", field="amount", raw="₹19x50", cell=_THIRD)]},
    15: {"manifest.release": 2, "source.parser_version": "flat-register-2",
         _ROW+"amount": dict(currency="INR", paise=12105)},
    16: {"status": "parsed", "network_calls": 0, _ROW+"raw_id": "W/08", _ROW+"title": "Masonry"},
    17: {"count": 1, _ROW+"raw_id": "008", "next_page.page": 2,
         "next_page.anchor": dict(ordinal=1, label="Page 2", href="2", url=_BOARD+"2026/list/2"),
         "source.url": _BOARD+"2026/list/1"},
    18: {"status": "unexpected_content", "observations": [], "next_page": None,
         "warnings": [dict(code="unexpected_content", field="body_b64")]},
    19: {"status": "empty", "observations": [], "warnings": [], "withdrawals": []},
    20: {"status": "unparseable", "observations": [], "withdrawals": [],
         "warnings": [dict(code="unparseable", field="body_b64")]},
    21: {"document_base": _BOARD+"documents/pumps/", _DOC+"anchor.href": "../files/spec.pdf",
         _DOC+"anchor.url": _BOARD+"documents/files/spec.pdf", "source.url": _BOARD+"2026/list/1"},
    22: {"status": "timeout", "budget_ms": 25, "observations": [], "next_page": None,
         "warnings": [dict(code="timeout", field="budget_ms")]},
    23: {"identical": True, _ROW+"reference": _CHANGED, _ROW+"raw_id": "003/06",
         _ROW+"fields.2.label": "  Amount", _ROW+"fields.3.raw": "पूर्व",
         "warnings": [dict(code="invalid_amount", field="amount", raw="N/A", cell=_THIRD),
                      dict(code="unknown_column", field=None, label="क्षेत्र",
                           cell=dict(table="register", row=2, column=4))]},
    24: {_ROW+"city": "Patna", "legacy": dict(
        reference="c1ac403a110a01c285f381e5e64e432010f34f3b5d6e772d47081327170f2d79",
        raw_id="008", title="Repair pumps", kind="listing", source_key=_EAST)},
    25: {"operation": "award", "status": "unsupported_operation", "reader_calls": 0,
         "body_reads": 0, "fetch_allowed": False, "source": None, "observations": []},
    26: {"original": dict(parser_version="flat-register-1", label="Bid Value", raw="INR 50.75",
                          name=None, amount=None, warning="unknown_column"),
         "current.parser_version": "flat-register-2", "current.amount.paise": 5075,
         _ROW+"fields.2.raw": "INR 50.75", _ROW+"amount": dict(currency="INR", paise=5075)},
}


def _encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


def _parent(report, path):
    *parts, last = path.split(".")
    for part in parts:
        report = report[int(part)] if part.isdigit() else report[part]
    return report, int(last) if last.isdigit() else last


def verify(n, report):
    for path, expected in _EXPECTED[n].items():
        try:
            parent, key = _parent(report, path)
            actual = parent[key]
        except (TypeError, IndexError, KeyError) as error:
            raise AssertionError(f"Missing {path}") from error
        if _encode(actual) != _encode(expected):
            raise AssertionError(f"Incorrect {path}")
    return deepcopy(_EXPECTED[n])


def _run(n, panel):
    if n == 2:
        return dict(east=replay(panel[0]), west=replay(panel[1]))
    if n in (3, 10, 25):
        reader = TableReader()
        with patch.object(reader, "parse", wraps=reader.parse) as parse, \
                patch("adapter.contract._body", wraps=_body) as read:
            return dict(replay(panel, reader=reader), reader_calls=parse.call_count,
                        body_reads=read.call_count)
    if n == 16:
        with patch("socket.socket", side_effect=AssertionError) as sock, \
                patch("socket.getaddrinfo", side_effect=AssertionError) as dns:
            return dict(replay(panel), network_calls=sock.call_count + dns.call_count)
    if n == 22:
        # Spend one millisecond per real checkpoint, independent of machine speed.
        return replay(panel, clock_ns=count(0, 1_000_000).__next__)
    report = replay(panel)
    rows = report["observations"]
    if n in (5, 17):
        report["count"] = len(rows)
    elif n == 7:
        for lot in ("4", "5"):
            matches = amendments_for(report, _EAST, "008", lot)
            report["lot_"+lot] = [m["amendment"] for m in matches]
    elif n == 23:
        again = replay(json.loads(_encode(panel)))
        report["identical"] = _encode(report) == _encode(again)
    elif n == 24:
        report["legacy"] = decode_v1(json.loads(_encode(rows[0])))
    elif n == 26:
        source = report["source"]
        report["original"] = expectation(source["sha256"], "flat-register-1")
        current = report["current"] = expectation(source["sha256"], source["parser_version"])
        cell = rows[0]["fields"][2]
        if any(cell[k] != current[k] for k in ("label", "raw", "name")) or (
                rows[0]["amount"] != current["amount"] or report["warnings"]):
            raise AssertionError("Release expectation mismatch")
    return report


_REMOVE = {
    1: "manifest.operations", 2: "west.source", 3: "status", 8: _DOC+"anchor",
    9: "next_page", 12: _ROW+"raw_id", 14: "warnings", 15: "source.parser_version",
    16: "observations", 17: "next_page.anchor", 19: "status", 20: "status",
    21: _DOC+"anchor.url", 22: "status", 23: "identical", 24: "legacy",
}


def corrupt(n, panel, report):
    damaged = deepcopy(report)
    if n in _REMOVE:
        path = _REMOVE[n]
        parent, key = _parent(damaged, path)
        del parent[key]
        action = "Detached source evidence at" if n in (2, 8, 17) else "Removed"
        return damaged, f"{action} {path}"
    if n == 4:
        damaged["source"]["observed_at"] = damaged["source"]["fetched_at"]
        return damaged, "Filled the missing observation clock with the fetch time"
    if n == 5:
        class CombinedReader(TableReader):
            def parse(self, *args, **kwargs):
                page = super().parse(*args, **kwargs)
                first, second = page.rows
                cells = tuple(replace(a, raw=a.raw+" / "+b.raw)
                              for a, b in zip(first.cells, second.cells))
                return replace(page, rows=(replace(first, cells=cells),))

        merged = replay(panel, reader=CombinedReader())
        return dict(merged, count=len(merged["observations"])), "Merged both rows before projection"
    if n == 7:
        def without_lot(result, key, official_id, lot):
            return [r for r in result["observations"]
                    if r["source_key"] == key and r["raw_id"] == official_id]

        with patch(__name__ + ".amendments_for", without_lot):
            return _run(n, panel), "Repeated the sibling lot 5 lookup without filtering the lot"
    if n == 10:
        substituted = deepcopy(panel)
        substituted["request"]["tenant"] = "east"
        return _run(n, substituted), "Defaulted the missing tenant to east before lookup"
    if n in (18, 25):
        gate = "adapter.html._Register.unexpected" if n == 18 else "adapter.contract._supported"
        with patch(gate, return_value=(n == 25)):
            admitted = _run(n, panel)
        if admitted["status"] != "parsed":
            raise AssertionError("Control did not reverse the decision")
        reason = "login page" if n == 18 else "unsupported award request"
        return admitted, f"Reversed the decision and replayed the same {reason} through the adapter API"
    if n == 26:
        damaged["original"]["raw"] = ""
        return damaged, "Emptied the literal value in the original release expectation"
    row = damaged["observations"][0]
    if n == 6:
        row["emd"] = dict(currency="INR", paise=0)
        return damaged, "Defaulted a blank EMD to zero"
    if n == 11:
        row["city"] = "Patna"
        return damaged, "Defaulted an empty city to Patna"
    if n == 13:
        row["fields"][2]["raw"] = "Unassigned"
        return damaged, "Substituted a default for the unfamiliar basin value"
    raise AssertionError("Missing control")


def prove(n):
    panel = fixture(n)
    frozen = _encode(panel)
    report = _run(n, panel)
    expected = verify(n, report)
    original = _encode(report)
    if _encode(panel) != frozen or _encode(_run(n, json.loads(frozen))) != original:
        raise AssertionError("Changed input or unstable replay")
    mutant, description = corrupt(n, panel, report)
    if _encode(panel) != frozen or _encode(report) != original:
        raise AssertionError("Control changed the baseline")
    try:
        verify(n, mutant)
    except AssertionError:
        return dict(kind="synthetic", case=f"P021.{n:02}", pocket=f"C021.{n-(n > 19):02}",
                    fixture=panel, input_sha256=sha256(frozen.encode()).hexdigest(),
                    decision=report, expected=expected, replay="pass", result="pass",
                    mutation_detected=description)
    raise AssertionError("Missed the adapter mutation")
