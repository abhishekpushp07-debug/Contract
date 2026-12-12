"""Compact recipes for deterministic synthetic exchanges. No captured materials."""
from base64 import b64encode
from copy import deepcopy

from .metadata import EXCEL_XML


def _workbook(quantity):
    return ('<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" '
            'xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">'
            '<Worksheet ss:Name="Quantities"><Table><Row>'
            '<Cell><Data ss:Type="String">Piles</Data></Cell>'
            f'<Cell><Data ss:Type="Number">{quantity}</Data></Cell>'
            '</Row></Table></Worksheet></Workbook>').encode()


_FIRST = "2026-04-01T00:00:00Z"
_SECOND = "2026-04-01T01:00:00Z"
_THIRD = "2026-04-01T02:00:00Z"
_TAG = '"NIT-007"'
_PDF = "application/pdf"
_ROUTE = dict(source_key="ferry", url="https://bids.example/public/notice")
_SAMPLES = {
    "original": b"%PDF-1.7\n%NIT 007\n%%EOF\n",
    "amended": b"%PDF-1.7\n%NIT 007-A\n%%EOF\n",
    "english": b"Notice",
    "hindi": "सूचना".encode(),
    "denied": b"<html>Denied</html>",
    "empty": b"",
    "schedule": _workbook(12),
    "revised-schedule": _workbook(15),
}


def _full(sample, at, tag=_TAG, mime=_PDF, **extra):
    headers = {"Content-Type": mime, "Content-Length": str(len(_SAMPLES[sample]))}
    if tag is not None:
        headers["ETag"] = tag
    headers.update(extra)
    return dict(_ROUTE, status=200, checked_at=at, headers=headers, sample=sample)


def _repeat(tag=_TAG):
    return dict(_ROUTE, status=304, checked_at=_SECOND, headers={"ETag": tag},
                conditional={"If-None-Match": tag})


def fixture(n):
    if not 1 <= n <= 26:
        raise ValueError("Unknown case")
    resource = dict(_ROUTE, mime=_PDF, recheck=True, retain=True)
    first = _full("original", _FIRST)
    steps = [first]
    panel = dict(resources=[resource], steps=steps, freshness_seconds=3600,
                 full_seconds=86400, as_of=_SECOND)
    if n >= 22:
        panel["diagnostics"] = True
    if n == 1:
        first["headers"]["ETag"] = '"Notice,Rev-007"'
    elif n == 2:
        weak = 'W/"rev-007"'
        first["headers"]["ETag"] = weak
        steps.append(_repeat(weak))
    elif n == 3:
        first["headers"].pop("ETag")
        first["headers"]["Last-Modified"] = "Tue, 31 Mar 2026 18:00:00 GMT"
    elif n == 4:
        resource["mime"] = "text/plain"
        steps.clear()
        for sample, language in (("english", "en"), ("hindi", "hi")):
            step = _full(sample, _FIRST, f'"{language}"', "text/plain", Vary="Accept-Language")
            steps.append(dict(step, request={"Accept-Language": language}))
    elif n == 5:
        first.update(request={"Accept": _PDF})
        second = _full("amended", _FIRST, '"alternative"')
        steps.append(dict(second, request={"Accept": "*/*"}))
    elif n in (6, 7):
        steps.append(_repeat())
        if n == 7:
            panel["as_of"] = _THIRD
    elif n == 8:
        steps[:] = [dict(_ROUTE, checked_at=_FIRST, status=304, headers={})]
    elif n == 9:
        steps.append(dict(_full("amended", _SECOND, '"revision"'),
                          conditional={"If-None-Match": _TAG}))
    elif n == 10:
        steps.append(_full("empty", _SECOND, '"bad"'))
    elif n == 11:
        steps.append(_full("original", _SECOND, '"renamed"'))
    elif n == 12:
        steps.append(dict(_ROUTE, status=500, headers={}, checked_at=_SECOND))
    elif n == 13:
        steps.append(_full("denied", _SECOND))
    elif n == 14:
        first.update(sample="partial-800KB")
        first["headers"]["Content-Length"] = "1000000"
    elif n == 15:
        first["headers"].pop("ETag")
        first["headers"]["Cache-Control"] = "public, No-Store"
        first["sample"] = "ephemeral"
    elif n == 16:
        first["headers"]["Cache-Control"] = "max-age=600"
    elif n == 17:
        first["headers"].update({"Date": "Thu, 01 Apr 2027 00:00:00 GMT",
                                 "Cache-Control": "max-age=31536000"})
    elif n == 18:
        first["headers"]["Date"] = "Tue, 31 Mar 2026 23:59:58 GMT"
    elif n == 19:
        first.update(published_at="2026-03-01T00:00:00Z")
        panel["as_of"] = _FIRST
    elif n == 20:
        first["headers"].pop("ETag")
        steps.append(_full("original", _SECOND, None))
    elif n == 21:
        panel.update(full_seconds=7200, as_of=_THIRD)
        steps.extend([_repeat(), _full("amended", _THIRD)])
    elif n == 22:
        steps.extend([_full("original", _SECOND, '"edition-2"'),
                      _full("original", _THIRD, '"edition-3"')])
        panel["as_of"] = _THIRD
    elif n == 23:
        resource.update(url="https://bids.example/public/quantities.xml", mime=EXCEL_XML)
        steps[:] = [dict(_full("schedule", _FIRST, '"sheet-1"', EXCEL_XML), url=resource["url"]),
                    dict(_full("revised-schedule", _SECOND, '"sheet-2"', EXCEL_XML),
                         url=resource["url"], conditional={"If-None-Match": '"sheet-1"'})]
    elif n == 24:
        first["sample"] = "notice-4MB"
        first["headers"]["Content-Length"] = "4000000"
        steps.append(_repeat())
    elif n == 25:
        steps.append(_full("amended", _SECOND))
    elif n == 26:
        # Both sources share a locator. Only the second was revalidated.
        panel["resources"].append(dict(resource, source_key="harbour"))
        steps.extend([dict(_full("original", _FIRST), source_key="harbour"),
                      dict(_repeat(), source_key="harbour", checked_at="2026-04-01T03:30:00Z")])
        panel["as_of"] = "2026-04-01T04:00:00Z"
    return panel


def materialize(recipe):
    panel = deepcopy(recipe)
    for step in panel["steps"]:
        if "sample" not in step:
            continue
        sample = step.pop("sample")
        if sample == "partial-800KB":
            data = b"P" * 800_000
        elif sample == "notice-4MB":
            end = b"\n%%EOF\n"
            data = b"%PDF-1.7\n%".ljust(4_000_000 - len(end), b"A") + end
        elif sample == "ephemeral":
            step["headers"]["ETag"] = '"transient-only"'
            data = b"%PDF-1.7\n%Private\n%%EOF\n"
        else:
            data = _SAMPLES[sample]
        step["body_b64"] = b64encode(data).decode("ascii")
    return panel
