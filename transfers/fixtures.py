"""Synthetic drawing observations. Every saved panel is directly usable as input."""
from base64 import b64encode
from hashlib import sha256

from locators.fixtures import DIRECTORY, example, materialize
from .report import binding


def drawing(mark, length):
    head, end = b"%PDF-1.7\n", b"\n%%EOF"
    return head + mark * (length - len(head) - len(end)) + end


def block(data, ms, repeat=1):
    return dict(data_b64=b64encode(data).decode(), ms=ms, repeat=repeat)


def response(body, *, tag="a", offset=None, cut=None, mime="application/pdf"):
    start = offset or 0
    h = {"Content-Type": mime, "ETag": f'"{tag}"', "Accept-Ranges": "bytes",
         "Content-Length": str(len(body) - start)}
    if offset is not None:
        h["Content-Range"] = f"bytes {offset}-{len(body)-1}/{len(body)}"
    part = body[start:cut]
    return dict(headers=h, status=206 if offset is not None else 200,
                expected_sha256=sha256(body).hexdigest(), eof=cut is None, end_ms=25,
                chunks=[block(part[i:i + 65536], 10) for i in range(0, len(part), 65536)])


def panel(suffix="pdf", lot="1"):
    spec = example(lot)
    href = "docs/sheet." + suffix
    spec.update(role="drawing", record=DIRECTORY + "catalogue/plan", file="D-31",
                label="Drawing", public_paths=[spec["entry"], DIRECTORY + href])
    spec["history"][0]["anchors"] = [dict(href=href, text="Download sheet", label="Drawing")]
    locator = materialize(spec)
    plan = dict(hosts={"board.example": dict(per_minute=30, concurrent=4, bytes_per_day=16000000)},
                sources=dict(board=dict(per_minute=30, tenants=dict(east=dict(buyer="canal",
                             per_minute=30, evidence="policy-7", hosts=["board.example"])))))
    grant = dict(binding=binding(locator, 1), collection=True, metadata=True, review="policy-7",
                 valid_from="2026-04-05T00:00:00Z", expires="2026-04-08T00:00:00Z")
    return dict(locator=locator, anchor=1, plan=plan, grant=grant,
                max_bytes=4000000, total_ms=10000, steps=[])


def add(data, saved=None, **kwargs):
    i = len(data["steps"])
    step = dict(binding=data["grant"]["binding"], at=f"2026-04-07T12:00:{i:02}Z", workers=["west"])
    if saved is not None:
        step["response"] = saved
    step.update(kwargs)
    data["steps"].append(step)


def fixture(n):
    if type(n) is not int or not 1 <= n <= 26:
        raise ValueError("Unknown transfer")
    data = panel("bin" if n in (4, 8) else "xlsx" if n == 16 else "pdf")
    old, new = drawing(b"A", 200), drawing(b"B", 200)
    first = response(old)
    if n == 1:
        data["grant"]["expires"] = "2026-04-07T11:00:00Z"
        add(data)
    elif n == 2:
        data["plan"]["hosts"]["board.example"]["bytes_per_day"] = 2000000
        add(data, advertised_bytes=4000000)
    elif n == 4:
        stream = response(b"".join(ch * 1000000 for ch in (b"x", b"y", b"z")),
                          mime="application/octet-stream")
        stream["chunks"] = [block(c, i, 50000) for i, c in enumerate(
            [b"x"] * 20 + [b"y"] * 20 + [b"z"] * 20, 1)]
        stream["end_ms"] = 65
        add(data, stream)
    elif n == 5:
        data["max_bytes"] = 200
        first["chunks"].append(block(b"X", 20))
        add(data, first)
    elif n in (6, 26):
        data["total_ms"] = 40
        if n == 6:
            first.update(chunks=[block(old[:90], 25), block(old[90:], 45)], end_ms=50)
        else:
            first["end_ms"] = 41
        add(data, first)
    elif n == 7:
        body = drawing(b"t", 100000)
        first = response(body)
        first.update(chunks=[block(body[:50000], 10), block(body[50000:], 20)])
        add(data, first)
    elif n == 8:
        add(data, response(b"abc", mime="application/octet-stream"))
    elif n in (9, 10, 11, 12, 13, 14, 18, 19, 25):
        cut = {9: 60, 13: 63}.get(n, 100)
        interrupted = response(old, cut=cut)
        if n == 10:
            interrupted["headers"]["Accept-Ranges"] = "none"
        add(data, interrupted)
        if n in (9, 11, 12):
            add(data, response(old, offset=101 if n == 12 else cut))
        elif n in (13, 25):
            add(data, response(new, offset=cut, tag="b"))
            add(data, response(new, tag="b"))
        elif n == 14:
            add(data, response(new, tag="b"))
        elif n == 19:
            add(data, restored_b64=b64encode(b"Z" * 100).decode())
    elif n == 15:
        add(data, response(b""))
    elif n == 16:
        html = b'<html><form action="/login">Sign in</form></html>'
        add(data, response(html, mime="text/html"))
    elif n == 17:
        short = response(drawing(b"C", 600), cut=500)
        short["eof"] = True
        add(data, short)
    elif n == 20:
        add(data, dict(status=503, headers={"Retry-After": "6"}, chunks=[], eof=True, end_ms=0))
        add(data)
    elif n == 21:
        first.update(chunks=[block(old[:-1], 10), block(old[-1:], 20)])
        add(data, first)
    elif n == 22:
        add(data, response(drawing(b"M", 433)))
    elif n == 23:
        add(data, first, workers=["west", "north"])
    elif n == 24:
        add(data, first)
        add(data, response(b"%PDF-1.7\nincomplete drawing", tag="b"))
    else:
        add(data, first)
    return data
