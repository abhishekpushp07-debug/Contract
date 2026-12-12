"""Original, synthetic captures for the flat register reader."""
from base64 import b64encode
from hashlib import sha256
import json


def _table(headers, *rows):
    title = "".join(f"<th>{label}</th>" for label in headers)
    data = "".join("<tr>" + "".join(f"<td>{v}</td>" for v in row) + "</tr>" for row in rows)
    return f"<table><tr>{title}</tr>{data}</table>"


def _page(html, *, tenant="east", detail=False):
    url = "https://works.example/board/2026/list/1"
    identity = dict(buyer="water", source_id="board", tenant=tenant, selector=f"zone-{tenant}")
    key = json.dumps(["water", "board", tenant], separators=(",", ":")).encode()
    citation = dict(kind="official", source="Water directory 2026", observed_at="2026-02-01T09:00:00Z")
    scope = dict(identity, url=url)
    candidate = dict(scope, display_name="Water works")
    link = dict(scope, evidence=citation)
    capture = dict(source_key="src-" + sha256(key).hexdigest(), url=url,
                   observed_at="2026-02-02T10:00:00Z", fetched_at="2026-02-02T10:00:04Z",
                   processed_at="2026-02-02T10:00:15Z", mime="text/html",
                   body_b64=b64encode(html.encode()).decode("ascii"))
    request = dict(identity, operation="detail" if detail else "listing")
    if detail:
        request["official_id"] = "008"
    return dict(identity=dict(candidates=[candidate], links=[link]), request=request, capture=capture)


def fixture(n):
    labels = ["Tender ID", "Title"]
    row = ["008", "Repair pumps"]
    table = _table(labels, row)
    if n == 1:
        return _page(table)
    if n == 2:
        east, west = _page(table), _page(table, tenant="west")
        for key in ("candidates", "links"):
            east["identity"][key].extend(west["identity"][key])
        west["identity"] = east["identity"]
        return [east, west]
    if n == 3:
        return dict(_page(table + " " * 512), max_bytes=128)
    if n == 4:
        panel = _page(table)
        del panel["capture"]["observed_at"]
        return panel
    if n == 5:
        return _page(_table(labels, row, ["009", "Replace valves"]))
    if n == 6:
        return _page(_table(labels + ["EMD"], row + ["  "]), detail=True)
    if n == 7:
        return _page(_table(labels + ["Corrigendum", "Lot"], row + ["EXT-1", "4"]), detail=True)
    if n == 8:
        link = '<a href="../forms/standard.pdf">Works SBD (English)</a>'
        return _page(_table(labels + ["File"], row + [link]), detail=True)
    if n == 9:
        return _page(table + '<a rel="next" href="2">Next</a>')
    if n == 10:
        panel = _page(table, detail=True)
        del panel["request"]["tenant"]
        return panel
    if n == 11:
        return _page(_table(labels + ["City"], row + [""]))
    if n == 12:
        return _page(_table(["Reference", "Title"], ["000017", "Roadwork"]))
    if n == 13:
        return _page(_table(labels + [" Basin No. "], row + [" 07-B "]))
    if n == 14:
        return _page(_table(labels + ["Amount"], row + ["₹19x50"]))
    if n == 15:
        return _page(_table(labels + ["Bid Value"], row + ["₹121.05"]))
    if n == 16:
        return _page(_table(labels, ["W/08", "Masonry"]))
    if n == 17:
        return _page(table + '<a href="2" rel="next" data-page="2">Page 2</a>')
    if n == 18:
        return _page('<html><title>Sign in</title><form><input type="password"></form>'
                     + table + '</html>')
    if n == 19:
        return _page("<html><p>No results</p></html>")
    if n == 20:
        return _page("<html><title>Maintenance</title><body></body></html>")
    if n == 21:
        link = '<a href="../files/spec.pdf">Specification</a>'
        return _page('<base href="../../documents/pumps/">'
                     + _table(labels + ["Documents"], row + [link]), detail=True)
    if n == 22:
        return dict(_page(_table(labels, *[[str(i), "Inspect sensor"] for i in range(32)])),
                    budget_ms=25)
    if n == 23:
        return _page(_table(["Bid Number", "Subject", "  Amount", "क्षेत्र"],
                            ["003/06", "Pump &amp; motor", "N/A", "पूर्व"]))
    if n == 24:
        return _page(_table(labels + ["City"], row + ["Patna"]))
    if n == 25:
        panel = _page(table)
        panel["request"]["operation"] = "award"
        return panel
    if n == 26:
        return _page(_table(labels + ["Bid Value"], row + ["INR 50.75"]))
    raise ValueError("Unknown adapter example")
