"""Check observed facts against a separate ledger of synthetic reading expectations."""
from base64 import b64decode, b64encode
from copy import deepcopy
from hashlib import sha256
import json

from .fixtures import fixture
from .inspection import inspect


_PROFILE = "profiles.0."
_PAGE = _PROFILE + "pages.0."
_SECOND = _PROFILE + "pages.1."
_ROW = _PAGE + "observations.0."
_OTHER = _SECOND + "observations.0."
_VARIANT = "profiles.1.pages.0.observations.0."
_PORTAL = "https://linden.example/works/"
_KEY = "src-bc6cd6b2477eb7477c14920443ba29cc4fe1bd98aa4df886920deb42d43cfec6"
_TWELVE = ["LN_0001/A", "LN_0002/A", "LN_0003/A", "LN_0004/A", "LN_0005/A", "LN_0006/A",
           "LN_0007/A", "LN_0008/A", "LN_0009/A", "LN_0010/A", "LN_0011/A", "LN_0012/A"]

# The first fact of each case is also the target of its negative control.
_EXPECTED = {
    1: {"profiles.1.homepage": "https://cedar.example/works/home", "profiles.1.tenant": "cedar",
        _PROFILE+"homepage": _PORTAL+"home", _PROFILE+"tenant": "linden",
        _PROFILE+"routes.home.evidence.kind": "official", "profiles.1.routes.home.evidence.kind": "official"},
    2: {_PROFILE+"selected_route": "active", _PROFILE+"active_ids.39": "LN_0040/A",
        _PAGE+"route": "latest", _SECOND+"route": "active", _SECOND+"observations.39.raw_id": "LN_0040/A"},
    3: {_PAGE+"source.sha256": "8fe009969e67e6f893b881394e24a3704918baad4fcc3c0e99b8fef940c67879",
        _PAGE+"source.url": _PORTAL+"latest", _PAGE+"coverage": "partial",
        _PAGE+"observations.9.raw_id": "LN_0010/A", _PROFILE+"selected_route": None,
        _PROFILE+"ticker_truncated": None},
    4: {_OTHER+"extension": True, _OTHER+"amendment": "Date extension", _OTHER+"raw_id": "007-A",
        _SECOND+"source.url": _PORTAL+"corrigendum", _ROW+"raw_id": "007-A",
        _ROW+"extension": None, _ROW+"kind": "listing", _OTHER+"kind": "amendment"},
    5: {_PAGE+"query.closing_filter": "Today", _PAGE+"source.observed_at": "2026-07-14T06:20:00Z"},
    6: {_SECOND+"source.sha256": "de71fcdd5d025be829b7473940da6bfd2ac5f6873a229420f3c4df7ca459a688",
        _SECOND+"source.url": _PORTAL+"archive", _OTHER+"raw_id": "007-A",
        _ROW+"closing": "16-Jul-2026 15:00", _SECOND+"source.observed_at": "2026-08-02T06:20:00Z"},
    7: {_ROW+"fields.1.name": "title", _ROW+"fields.1.label": "  Tender\nTitle ",
        _ROW+"fields.0.label": " Tender   ID ", _ROW+"title": "Water pumps", _ROW+"raw_id": "007-A"},
    8: {_ROW+"title": "  Pump house (civil & electrical work)  ",
        _ROW+"fields.1.raw": "  Pump house (civil & electrical work)  "},
    9: {_ROW+"tender_reference": "D/2026-27/008", _ROW+"raw_id": "007-A",
        _ROW+"fields.2.label": "Tender Reference Number", _ROW+"fields.2.raw": "D/2026-27/008"},
    10: {_ROW+"identifier_status": "pending", _ROW+"raw_id": None, _ROW+"identity": None,
         _ROW+"tender_reference": "D/2026-27/008", _PROFILE+"active_ids": [],
         _PAGE+"warnings.0.code": "pending_identifier"},
    11: {_ROW+"organisation": "Works || Basin II || Pump Office 03",
         _ROW+"fields.2.label": "Organisation Chain"},
    12: {_ROW+"closing": "16-Jul-2026 15:00", _ROW+"opening": "16-Jul-2026 16:00",
         _PAGE+"source.processed_at": "2026-07-14T06:24:09Z"},
    13: {_ROW+"opening": "17-Jul-2026 10:30", _ROW+"closing": "16-Jul-2026 15:00"},
    14: {_ROW+"detail_url": _PORTAL+"detail/007-A", _ROW+"fields.1.links.0.href": "detail/007-A"},
    15: {_ROW+"search_url": _PORTAL+"search", _ROW+"detail_url": None,
         _PROFILE+"routes.search.evidence.kind": "official", _PAGE+"warnings.0.code": "unsupported_link",
         _PAGE+"warnings.1.code": "session_link"},
    16: {_PAGE+"query.default_window": "Latest quarter", _PAGE+"query.closing_filter": None,
         _PROFILE+"routes.active.default_window": "Latest quarter"},
    17: {_PROFILE+"ticker_truncated": True, _PAGE+"coverage": "partial",
         _PAGE+"observations.2.raw_id": "LN_0003/A", _PROFILE+"active_ids": _TWELVE[:8]},
    18: {_PAGE+"status": "parser_review", _PAGE+"observations": [], _PROFILE+"selected_route": None,
         _PAGE+"headings": ["Tender ID", "Local summary"], _PAGE+"coverage": "unknown"},
    19: {_PAGE+"coverage": "empty_for_query", _PAGE+"status": "empty", _PAGE+"observations": [],
         _PAGE+"query.closing_filter": "21-Jul-2026", _PAGE+"withdrawals": []},
    20: {_PAGE+"status": "stale_session", _PAGE+"http_status": 200, _PAGE+"observations": [],
         _PAGE+"coverage": "unknown"},
    21: {_PAGE+"status": "access_limited", _PAGE+"route": "search", _PAGE+"observations": [],
         _PROFILE+"support.search": "access_limited", "fetch_allowed": False},
    22: {_PAGE+"coverage": "capped", _PAGE+"query.page": 2, _PAGE+"query.page_cap": 2,
         _PAGE+"warnings.0.code": "page_cap", _PAGE+"next_page": None, _PAGE+"fetch_allowed": False},
    23: {_VARIANT+"title": "Lake boundary walls", _VARIANT+"tenant": "cedar",
         _VARIANT+"raw_id": "007-A", _VARIANT+"organisation": "Lake Office",
         _VARIANT+"fields.0.label": "Name of Work", _ROW+"tenant": "linden"},
    # The independently noted ID at active row eleven is outside the five highlights.
    24: {_SECOND+"observations.10.raw_id": "LN_0011/A", _SECOND+"observations.10.tenant": "linden",
         _PROFILE+"active_ids": _TWELVE, _PAGE+"observations.4.raw_id": "LN_0005/A",
         _PROFILE+"ticker_truncated": True, _PROFILE+"selected_route": "active",
         _SECOND+"source.url": _PORTAL+"active", _SECOND+"source.source_key": _KEY},
    25: {_OTHER+"identity": [_KEY, "007-A"], _ROW+"identity": [_KEY, "007-A"],
         _SECOND+"route": "archive", _PAGE+"route": "active"},
    26: {_PROFILE+"support.award": "unverified", _PROFILE+"support.active": "parsed",
         _PROFILE+"support.archive": "unverified"},
}


def _encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def _locate(report, path):
    *parts, name = path.split(".")
    for key in parts:
        report = report[int(key)] if key.isdigit() else report[key]
    return report, int(name) if name.isdigit() else name


def verify(n, decision):
    for path, expected in _EXPECTED[n].items():
        try:
            parent, key = _locate(decision, path)
            value = parent[key]
        except (KeyError, TypeError, IndexError) as exc:
            raise AssertionError(path) from exc
        if _encode(expected) != _encode(value):
            raise AssertionError(path)
    return deepcopy(_EXPECTED[n])


def _combine(panel):
    """Move the extension column into the active row and drop its separate observation."""
    copied = deepcopy(panel)
    pages = copied["tenants"][0]["pages"]
    active = pages[0]["capture"]
    table = b64decode(active["body_b64"]).decode()
    correction = b64decode(pages.pop()["capture"]["body_b64"]).decode()
    for tag in ("th", "td"):
        start, end = f"<{tag}>", f"</{tag}>"
        last = correction.rsplit(start, 1)[1].split(end, 1)[0]
        table = table.replace(end+"</tr>", end+start+last+end+"</tr>")
    active["body_b64"] = b64encode(table.encode()).decode()
    merged = inspect(copied)
    if merged["profiles"][0]["pages"][0]["observations"][0]["extension"] is not True:
        raise AssertionError("The extension was lost during combination")
    return merged


def corrupt(n, panel, decision):
    if n == 4:
        return _combine(panel), "Merged the corrigendum and active listing before inspection"
    changed = deepcopy(decision)
    target = next(iter(_EXPECTED[n]))
    parent, key = _locate(changed, target)
    if n in (3, 6):
        page, source = _locate(changed, target.removesuffix(".sha256"))
        del page[source]
        return changed, "Detached the saved page source and digest"
    if n in (8, 9, 11):
        parent[key] = {8: "Pump house", 9: "D-2026-27-008", 11: "Pump Office 03"}[n]
        return changed, "Substituted a shortened display value"
    if n == 12:
        parent[key] = panel["tenants"][0]["pages"][0]["capture"]["processed_at"]
        return changed, "Substituted processing time for displayed closing time"
    if n == 26:
        parent[key] = "parsed"
        return changed, "Defaulted untested awards to parsed"
    del parent[key]
    return changed, "Removed the reported fact"


def prove(n):
    panel = fixture(n)
    snapshot = _encode(panel)
    decision = inspect(panel)
    expected = verify(n, decision)
    saved = _encode(decision)
    if _encode(inspect(json.loads(snapshot))) != saved:
        raise AssertionError("NIC reading changed on repeated inspection")
    changed, action = corrupt(n, panel, decision)
    if _encode(panel) != snapshot or _encode(decision) != saved:
        raise AssertionError("Changed the input or baseline")
    target = next(iter(expected))
    try:
        verify(n, changed)
    except AssertionError as exc:
        if str(exc) != target:
            raise
        return dict(kind="synthetic", case=f"P022.{n:02}", pocket=f"C022.{n-(n > 9):02}",
                    fixture=panel, input_sha256=sha256(snapshot.encode()).hexdigest(),
                    decision=decision, expected=expected, result="pass", replay="pass",
                    mutation_detected=f"{action} at {target}")
    raise AssertionError("Missed the NIC control")
