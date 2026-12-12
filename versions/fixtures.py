"""Fictional Harbour board. All captures and receipts are embedded in the saved input."""
from base64 import b64encode
from hashlib import sha256
from io import BytesIO
from urllib.parse import urlsplit
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

from amendment import extract_digest
from documents.fixtures import pdf, workbook
from locators.fixtures import DIRECTORY, example, materialize
from manifest.fixtures import BASE, REF, invitation
from objects.evidence import MIME
from transfers import binding, verify
from transfers.fixtures import panel, response, add
from .evidence import record_id, review_digest

NOW = "2026-04-07T14:00:00Z"
START = "2026-04-05T00:00:00Z"
END = "2026-04-09T00:00:00Z"
EXPIRED = "2026-04-07T13:00:00Z"


def book(amount, *, price=True):
    sheets = [("Instructions", [["Enter a unit rate"]])]
    if price:
        sheets.append(("Price schedule", [["Item", "Quantity", "Rate"], ["Lamp", amount, 15]]))
    return workbook(*sheets)


def archive(names, method=ZIP_STORED):
    data = BytesIO()
    with ZipFile(data, "w") as z:
        for name in names:
            z.writestr(ZipInfo(name), ("Schedule " + name).encode(), compress_type=method)
    return data.getvalue()


def observation(ref, minute, body, *, lot="1", role="boq", entry="A", name="BOQ.xlsx",
                path=None, printed=None, label=None, previous=None, mirror=False,
                expired=False, amendment=None):
    """Create one separately reviewed transfer. 'printed' is the public anchor label."""
    spec = example(lot)
    role_title = {"boq": "BOQ", "nit": "NIT", "drawing": "Drawing", "annexure": "Annexure"}[role]
    path = path or "docs/" + name
    url = DIRECTORY + path
    title = label or ("Mirror" if mirror else "Open file")
    spec.update(role=role, label=role_title, file="F-" + entry,
                record=DIRECTORY + "catalogue/" + entry, public_paths=[spec["entry"], url])
    spec["history"] = [dict(at=f"2026-04-07T11:{minute:02}:00Z",
                            anchors=[dict(href=path, text=title, label=printed or name)])]
    if amendment:
        spec["history"][0]["amendment"] = amendment
    locator = materialize(spec)
    saved = panel()
    saved["locator"] = locator
    saved["grant"].update(binding=binding(locator, 1), expires=END)
    mime = MIME[name.rsplit(".", 1)[1].lower()]
    add(saved, dict(response(body, tag=ref, mime=mime), end_ms=1000),
        at=f"2026-04-07T12:{minute:02}:00Z")
    receipt = verify(saved)["history"][-1]
    rules = []
    for action in ("metadata", "link", "retain", "extract", "mirror"):
        rule = dict(id=action, owner="canal", action=action, effect="allow", path=urlsplit(url).path,
                    start=START, end=EXPIRED if expired and action == "mirror" else END)
        rule["class"] = role
        if action == "retain":
            rule["days"] = 4
        rules.append(rule)
    terms = dict(id="terms-" + ref, origin="https://board.example", url=BASE + "terms",
                 evidence="Board policy section 7", observed_at="2026-04-04T10:00:00Z", rules=rules)
    source = dict(id=ref, transfer=saved, name=name, url=url, kind="original",
                  algorithm="sha256", digest=receipt["sha256"], body_b64=b64encode(body).decode(),
                  policy=dict(binding=saved["grant"]["binding"], kind="original", snapshots=[terms],
                              transfer_id=receipt["reference"]))
    review = dict(authority="mirror" if mirror else "official", processed_at="2026-04-07T13:00:00Z",
                  citation="Attachment register entry " + ref)
    if label and label != "Revised" and not mirror:
        review["assertion"] = dict(label=label, sequence=int(label[1:]), predecessor=previous)
        if amendment:
            review["assertion"]["amendment"] = amendment
    row = dict(source=source, review=review)
    row["review_sha256"] = review_digest(row)
    return row


def order(first, second):
    """One effective C035 issuer amendment, distinct from either workbook capture."""
    invite = invitation()
    initial = invite["events"][0]
    initial["add"][0]["extra"] = dict(current_boq="v1")
    initial["documents"] = [dict(id="v1", role="boq", lot="1", url=first["source"]["url"],
                                 access="official_link_only", citation="Register line 1")]
    scope = initial["scope"]
    text = "\n".join(["Addendum Add02", "Buyer: canal", "Reference: " + REF,
                      "Issued: 2026-04-07", "Effective: 2026-04-07", "Scope: only Group 1",
                      "Predecessor: register", "p2 | 7.4 | boq | v1 | v2 | " + second["source"]["url"]])
    receipt = dict(url=BASE + "add02.txt", sha256=sha256(text.encode()).hexdigest(),
                   observed_at="2026-04-07T11:05:00Z", access="official_link_only")
    doc = dict(binding=dict(source_key=scope["source_key"], selector="east", tenant="east"),
               tender_id=scope["tender_id"], receipt=receipt, text=text)
    doc["extract_sha256"] = extract_digest(doc)
    return dict(invitations=[invite], known_at=NOW, as_of="2026-04-07T19:30",
                rows=[dict(id="change", document=doc, processed_at="2026-04-07T11:07:00Z")])


def request(row):
    source = row["source"]
    return dict(record_id=record_id(source), ref=source["id"], digest=source["digest"])


def fixture(n):
    if type(n) is not int or not 1 <= n <= 26:
        raise ValueError("Unknown case")
    data = dict(as_of=NOW, observations=[])
    rows = data["observations"]

    def capture(body, **kw):
        i = len(rows)
        rows.append(observation("file" + str(i + 1), i * 10, body, **kw))

    old, new = book(41), book(65)
    if n in (1, 6, 25):
        printed = "BOQ.xls" if n == 25 else "BOQ.xlsx"
        capture(old, printed=printed, label="v1")
        capture(old if n == 1 else new, lot="2", label="v1", printed=printed,
                path=None if n == 1 else "group2/BOQ.xlsx")
        if n == 25:
            data["reads"] = [request(r) for r in rows]
    elif n in (2, 10):
        lines = ["Notice Inviting Tender"]
        if n == 10:
            lines.append("Issued: 2026-03-28")
        capture(pdf(lines), role="nit", name="notice.pdf", label="R1")
    elif n in (5, 18, 26):
        for i, count in enumerate([4, 5], 1):
            capture(pdf(*[["Title block: Site Plan", f"Drawing {i}, page {p+1}"] for p in range(count)]),
                    entry="B" if n == 5 and i == 2 else "A", role="drawing", name="plan.pdf",
                    path=f"site{i}/plan.pdf" if n == 5 else None,
                    label="R1" if n == 5 or i == 1 else "R2", previous="R1" if n != 5 and i == 2 else None)
        if n == 26:
            data["audit"] = [dict(request(rows[1]), predecessor="R1")]
    elif n in (9, 11):
        capture(new, label="R3")
        if n == 11:
            capture(old, label="R2", mirror=True, path="slow/BOQ.xlsx")
    elif n in (16, 17):
        capture(archive(["map.txt", "terms.txt"]), role="annexure", name="lot.zip", label="R1")
        capture(archive(["map.txt" if n == 16 else "rates.txt", "terms.txt"], ZIP_DEFLATED),
                role="annexure", name="lot.zip", label="R2", previous="R1")
    else:
        capture(old, label=None if n == 22 else "v1", expired=n == 14)
        if n in (4, 15):
            capture(old, name="Rates.xlsx" if n == 4 else "BOQ.xlsx",
                    path=None if n == 4 else "alternate/BOQ.xlsx")
        elif n in (8, 12, 22):
            capture(new, label="Revised" if n == 8 else None, printed="Revised BOQ.xlsx" if n == 8 else None)
        else:
            amended = n in (7, 21)
            capture(book(65, price=False) if n == 19 else new, label="v2", previous="v1",
                    path="new/BOQ.xlsx" if amended else None, amendment="Add02" if amended else None)
            if amended:
                data["orders"] = order(*rows)
            if n == 13:
                capture(old, label="v3", previous="v2")
            if n == 14:
                data["reads"] = [request(r) for r in rows]
            if n in (21, 24):
                capture(old, label="v1", mirror=True, path="replica/BOQ.xlsx")
            if n == 23:
                data["watchers"] = [dict(id="estimators", record_id=record_id(rows[0]["source"]))]
    return data
