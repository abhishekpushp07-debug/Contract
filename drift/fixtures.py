"""Reserved-domain synthetic panels. The private summary example regenerates its bytes."""
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
from html import escape

from provenance.fixtures import _pdf
from sources.onboarding import evaluate


def table(labels, records, *, section=False):
    header = "".join(f"<th>{escape(label)}</th>" for label in labels)
    rows = []
    for record in records:
        cells = []
        for label, value in zip(labels, record, strict=True):
            cell = escape(value)
            if label == "Documents" and cell:
                cell = f'<a href="{cell}">Notice</a>'
            cells.append(f"<td>{cell}</td>")
        rows.append("<tr>" + "".join(cells) + "</tr>")
    body = "<table><tr>" + header + "</tr>" + "".join(rows) + "</table>"
    if section:
        body = "<section>" + body + "</section>"
    return '<main id="tenders">' + body + "</main>"


def capture(key, url, markup, day, mime="text/html"):
    clock = f"2026-05-{day:02}T08:00:"
    data = markup.encode()
    return dict(source_key=key, url=url, mime=mime, http_status=200,
                observed_at=clock+"00Z", fetched_at=clock+"01Z", processed_at=clock+"02Z",
                sha256=sha256(data).hexdigest(), body_b64=b64encode(data).decode())


def comparison(old, new, *, tenant="upland", mime="text/html"):
    scope = dict(buyer="transport", source_id="board", tenant=tenant, selector="bridges")
    url = "https://bridge.example/" + tenant + ("/plans.pdf" if mime == "application/pdf" else "/open")
    route = dict(scope, url=url)
    citation = dict(kind="official", source="Roads directory p. 6", observed_at="2026-02-01T08:00:00Z")
    identity = dict(candidates=[dict(route, display_name="Bridge works")],
                    links=[dict(route, evidence=citation)])
    key = evaluate(identity)["profiles"][0]["source_key"]
    return dict(identity=identity, request=dict(scope, operation="listing"),
                revision="R-0007", retention="fields",
                baseline=capture(key, url, old, 3, mime), current=capture(key, url, new, 4, mime))


def _repair(n):
    count = 6 if n in (23, 24) else 1
    labels = ["Reference", "Title", "Submission End"]
    old = [[f"BR-{i:03}", f"Bridge {i}", "2026-06-01 15:00 IST"] for i in range(1, count + 1)]
    new = [[ref, name, "2026-06-03 16:00 IST"] for ref, name, end in old]
    changes = table(["Bid Reference", *labels[1:]], new)
    check = comparison(table(labels, old), changes)
    latest = check["current"]
    goldens = {}
    for key, records in (("baseline", old), ("current", new)):
        goldens[key] = dict(sha256=check[key]["sha256"],
                            records=[dict(reference=r, title=t, deadline=d) for r, t, d in records])
    repair = check["repair"] = dict(goldens=goldens)
    if n == 24:
        reviews = [dict(reference=ref, reviewer="office-B", citation=f"Register p. {i+1}", approved=i < 6)
                   for i, (ref, _, _) in enumerate(new, 1)]
        repair["approvals"] = dict(source_key=latest["source_key"], selector="bridges", url=latest["url"],
                                   observed_at=latest["observed_at"], sha256=latest["sha256"],
                                   parser_version="drift-register-2", reviews=reviews)
    if n in (25, 26):
        health = capture(latest["source_key"], latest["url"], changes, 7)
        replays = [deepcopy(latest)] if n == 26 else []
        repair["incident"] = dict(first="2026-05-04", last="2026-05-06", health=health, replays=replays)
    return check


def _sample(n):
    if n >= 20:
        return _repair(n)
    if n == 13:
        return comparison(_pdf().decode("ascii"), "<html><body>File unavailable</body></html>",
                          mime="application/pdf")
    count = {3: 1, 4: 20, 5: 12, 6: 20, 18: 20}.get(n, 3)
    labels = ["Reference", "Title", "Submission End", "Documents", "Language", "Tender Status",
              "Estimate", "EMD"]
    data = [[f"BR-{i:03}", f"Bridge {i}", "2026-06-01 15:00 IST", f"/notice/{i}.pdf", "hi",
             "Open", "INR 850000", "INR 2000"] for i in range(1, count + 1)]
    if n == 3:
        data[0][1] = "Notice Inviting Tender (NIT) 01"
    old = table(labels, data)
    if n == 2:
        labels.pop(0)
        for row in data:
            row.pop(0)
    elif n == 3:
        data[0][0] = "A1;B2;C3;D4;E5;F6"
    elif n in (4, 5, 6, 7, 8, 9):
        for i, row in enumerate(data):
            if n == 4 and i < 15:
                row[0] = ""
            if n == 5:
                row[2] = ""
            if n == 6 and i >= 2:
                row[3] = ""
            if n == 7:
                row[4] = "fr"
            if n == 8:
                row[5] = "Queued"
            if n == 9:
                row[6:] = ["INR 0", "INR 0.00"]
    elif n == 15:
        labels[-1] = "Tender Fee"
    elif n == 16:
        data[1][1] = ""
    elif n == 18:
        data.clear()
    elif n == 19:
        labels[0] = "Procurement key"
    new = table(labels, data, section=n in (12, 14, 17))
    if n == 1:
        new = old.replace(' id="tenders"', "")
    if n == 10:
        new = "<p>Sign in to continue</p>"
    if n == 11:
        new = "<html><body><p>Scheduled maintenance</p></body></html>"
    check = comparison(old, new)
    if n == 17:
        check["retention"] = "summary"
    if n == 18:
        check["proposed_withdrawals"] = [f"BR-{i:03}" for i in range(1, 21)]
    return check


def fixture(n):
    check = _sample(n)
    checks = [check]
    if n == 14:
        labels = ["Reference", "Title", "Deadline"]
        data = [["BT-12", "Walkway", "2026-06-02 13:00 IST"]]
        other = table(labels, data, section=True)
        checks.append(comparison(other, other, tenant="coast"))
    return dict(checks=checks)


def stored_fixture(n):
    panel = fixture(n)
    if n == 17:
        for key in ("baseline", "current"):
            del panel["checks"][0][key]["body_b64"]
        panel["synthetic_recipe"] = "P030.17"
    return panel


def expand(panel):
    if panel.get("synthetic_recipe") == "P030.17":
        panel = deepcopy(panel)
        del panel["synthetic_recipe"]
        sample = _sample(17)
        for key in ("baseline", "current"):
            panel["checks"][0][key]["body_b64"] = sample[key]["body_b64"]
    return panel
