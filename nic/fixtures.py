"""Invented state portals and short HTML captures for offline regression."""
from base64 import b64encode
from hashlib import sha256
import json


def _table(labels, rows):
    heading = "".join(f"<th>{label}</th>" for label in labels)
    data = "".join("<tr>" + "".join(f"<td>{v}</td>" for v in row) + "</tr>" for row in rows)
    return f"<table><thead><tr>{heading}</tr></thead><tbody>{data}</tbody></table>"


def _list(size):
    return _table(["Tender ID", "Tender Title"],
                  [(f"LN_{i:04}/A", f"Drain repairs, section {i}") for i in range(1, size + 1)])


def _tenant(samples, state="linden", *, search=False):
    scope = dict(buyer=f"{state}-state", source_id="nic", tenant=state, selector=state + "-works")
    identity = json.dumps([scope[k] for k in ("buyer", "source_id", "tenant")], separators=(",", ":"))
    key = "src-" + sha256(identity.encode()).hexdigest()
    root = f"https://{state}.example/works/"
    names = ["home", *samples]
    if search:
        names.append("search")
    routes = {}
    for name in names:
        citation = dict(kind="official", source=f"{state.title()} directory, {name} entry",
                        observed_at="2026-07-01T10:00:00Z")
        routes[name] = dict(url=root + name, evidence=citation)
    pages = []
    for route, html in samples.items():
        date = "2026-08-02" if route == "archive" else "2026-07-14"
        capture = dict(url=routes[route]["url"], source_key=key, mime="text/html",
                       observed_at=date+"T06:20:00Z", fetched_at=date+"T06:20:01Z",
                       processed_at=date+"T06:24:09Z", body_b64=b64encode(html.encode()).decode())
        pages.append(dict(route=route, capture=capture, http_status=200))
    return dict(scope, routes=routes, pages=pages)


def fixture(n):
    labels = ["Tender ID", "Tender Title"]
    row = ["007-A", "Water pumps"]
    listing = _table(labels, [row])
    samples = {"active": listing}
    if n in (1, 23):
        alternate = _table(["Name of Work", "Tender Identifier", "Issuing Authority"],
                           [["Lake boundary walls", "007-A", "Lake Office"]])
        return dict(tenants=[_tenant(samples), _tenant({"active": alternate}, "cedar")])
    if n == 2:
        samples = {"latest": _list(5), "active": _list(40)}
    elif n == 3:
        samples = {"latest": _list(10)}
    elif n == 4:
        samples["corrigendum"] = _table(labels + ["Corrigendum Type"], [row + ["Date extension"]])
    elif n in (6, 25):
        samples["active"] = _table(labels + ["Closing Date"], [row + ["16-Jul-2026 15:00"]])
        samples["archive"] = listing
    elif n == 7:
        samples["active"] = _table([" Tender   ID ", "  Tender\nTitle "], [row])
    elif n == 8:
        samples["active"] = _table(labels, [["007-A", "  Pump house (civil &amp; electrical work)  "]])
    elif n in (9, 10):
        ref = "D/2026-27/008"
        samples["active"] = (_table(labels + ["Tender Reference Number"], [row + [ref]]) if n == 9 else
                             _table(["Tender Reference Number", "Title"], [[ref, row[1]]]))
    elif n == 11:
        samples["active"] = _table(labels + ["Organisation Chain"],
                                   [row + ["Works || Basin II || Pump Office 03"]])
    elif n in (12, 13):
        opening = "16-Jul-2026 16:00" if n == 12 else "17-Jul-2026 10:30"
        samples["active"] = _table(labels + ["Bid Opening Date", "Closing Date"],
                                   [row + [opening, "16-Jul-2026 15:00"]])
    elif n in (14, 15):
        href = "detail/007-A" if n == 14 else "detail/007-A?session=expired"
        samples["active"] = _table(labels, [[row[0], f'<a href="{href}">{row[1]}</a>']])
    elif n == 17:
        samples = {"latest": _list(3), "active": _list(8)}
    elif n == 18:
        samples["active"] = _table(["Tender ID", "Local summary"], [row])
    elif n == 19:
        samples["active"] = "<p>No tenders found</p>"
    elif n == 20:
        samples["active"] = "<h1>Your session has expired.</h1><p>Please sign in again.</p>"
    elif n == 21:
        samples = {"search": '<form><label>Enter CAPTCHA</label><input name="captcha"></form>'}
    elif n == 22:
        samples["active"] += '<a rel="next" data-page="3" href="page/3">More</a>'
    elif n == 24:
        samples = {"latest": _list(5), "active": _list(12)}
    elif n not in (5, 16, 26):
        raise ValueError("Unknown NIC case")
    tenant = _tenant(samples, search=n == 15)
    if n in (5, 19):
        tenant["pages"][0]["closing_filter"] = "Today" if n == 5 else "21-Jul-2026"
    if n == 16:
        tenant["routes"]["active"]["default_window"] = "Latest quarter"
    if n == 22:
        tenant["pages"][0].update(page=2, page_cap=2)
    return dict(tenants=[tenant])
