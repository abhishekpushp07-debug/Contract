"""A fictional harbour board's two maintenance groups and local extracts."""
from base64 import b64decode, b64encode
from hashlib import sha256
from html import escape

from identity.fixtures import delivery
from lots import scope
from .report import discover

BASE = "https://board.example/east/"
REF = "HAR-071"
CLOCK = "2026-04-03T10:00:00Z"


def invitation():
    parent = delivery(title="Harbour lights", reference=REF)
    evidence = dict(url=BASE + "groups.txt", observed_at=CLOCK, access="official_link_only",
                    sha256=sha256(b"Group 1\nGroup 2\n").hexdigest())
    event = dict(id="register", issued_on="2026-04-01", predecessor=None, scope=scope(parent),
                 evidence=evidence, expected=["1", "2"],
                 add=[dict(label=f"Group {i}", citation=f"Line {i}") for i in (1, 2)])
    return dict(delivery=parent, events=[event])


def page(body, name="notice.txt", operation="detail"):
    url = BASE + name
    tenant = dict(buyer="canal", source_id="board", tenant="east", selector="east")
    citation = dict(kind="official", source="Harbour board directory, p. 8", observed_at=CLOCK)
    identity = dict(candidates=[dict(tenant, url=url, display_name="Harbour")],
                    links=[dict(tenant, url=url, evidence=citation)])
    request = dict(tenant, operation=operation)
    if operation == "detail":
        request["official_id"] = REF
    capture = dict(source_key=delivery()["observation"]["source_key"], url=url,
                   mime="text/plain" if name.endswith(".txt") else "text/html",
                   observed_at=CLOCK, fetched_at=CLOCK, processed_at=CLOCK,
                   body_b64=b64encode(body.encode()).decode())
    return dict(identity=identity, request=request, capture=capture)


def listing(label="NIT.pdf", path="NIT.pdf"):
    body = ("<table><tr><th>Reference</th><th>Title</th><th>Lot</th><th>Documents</th></tr>"
            f"<tr><td>{REF}</td><td>Harbour lights</td><td>Group 1</td>"
            f'<td><a href="{escape(path)}">{escape(label)}</a></td></tr></table>')
    return page(body, "listing.html", "listing")


def detail(*rows):
    cells = [("Tender ID", REF), ("Title", "Harbour lights"), *rows]
    data = "".join(f"<tr><th>{escape(k)}</th><td>{escape(v)}</td></tr>" for k, v in cells)
    return page("<table>" + data + "</table>", "detail.html")


def notice(*lines, heading="Notice Inviting Tender", number=1, name="notice.txt"):
    header = f"{heading}\nTender ID: {REF}\n"
    return page((header + "\f") * (number - 1) + header + "\n".join(lines), name)


def review(doc, access="reviewed_copy", route=None, retrieved=False, retry=False, contents=None):
    item = dict(document_id=doc["document_id"], revision_id=doc["revision_id"], access=access,
                observed_at="2026-04-04T12:00:00Z", citation="Board document policy, table B")
    if route:
        item["route"] = route
    if retrieved:
        if contents is None:
            contents = ("Harbour lights\n" + doc["references"][0]["label"] + "\n").encode()
        item["attempts"] = [dict(outcome="retrieved", complete=True, url=doc["url"],
             at="2026-04-05T08:00:00Z", body_b64=b64encode(contents).decode(),
             length=len(contents), sha256=sha256(contents).hexdigest())]
    if retry:
        item["attempts"].append(dict(outcome="failed", url=doc["url"],
            at="2026-04-06T08:00:00Z", reason="timeout"))
    return item


def exit_example():
    panel = dict(invitation=invitation(), select="1", details=[detail(
        ("Notice Inviting Tender", "Group 1 | file=notice.txt | url=" + BASE + "notice.txt"),
        ("BOQ", "Group 1 | file=bill.txt | url=" + BASE + "bill.txt"))],
        notices=[notice("Group 1 | Clause 6 | Drawing A")])
    docs = discover(panel)["documents"]
    body = b64decode(panel["notices"][0]["capture"]["body_b64"])
    panel["reviews"] = [review(docs[0], retrieved=True, contents=body),
                        review(docs[1], retrieved=True, contents=b"Harbour lights\n1 Lantern\n")]
    return panel


def fixture(n):
    panel = dict(invitation=invitation())
    if n in (1, 2):
        panel["listings"] = [listing()]
    if n in (2, 14, 15):
        size = "size=130 KB | " if n == 15 else ""
        panel["details"] = [detail(("BOQ", "Group 1 | file=BOQ_A.XLS | " + size +
                                            "url=" + BASE + "BOQ_A.XLS"))]
    elif n in (3, 4, 8, 10, 11, 12, 16, 21, 26):
        lines = {
            3: "Group 1 | Clause 3 | See Annexure C",
            4: "Group 1 | Clause 8 | Departmental SBD",
            8: "Group 1 | Clause 6 | Drawings for foundations",
            10: "Group 1 | Clause 2 | External reference 71 | issuer=Water ministry"
                " | url=https://water.example/manual/71",
            11: "Group 1 | Clause 4 | BOQ",
            12: "Group 2 | Clause 1 | Drawing B",
            16: "Group 1 | Clause 17 | Annexure D",
            21: "Group 1 | Clause 9 | Annexure lighting",
            26: "Group 1 | Clause 2 | Drawing C",
        }
        panel["notices"] = [notice(lines[n], number=9 if n == 16 else 1)]
    elif n in (5, 13):
        items = [("Work item documents", f"Group {lot} | file={name}.pdf | url={BASE}{name}.pdf")
                 for lot, name in ((1, "lantern"), (1, "post"), (1, "wire"), (2, "dock"))]
        panel["details"] = [detail(*(items if n == 5 else items[:1]))]
    elif n == 6:
        panel["notices"] = [notice(f"Group 1 | Order 5 | Replacement form | url={BASE}new.pdf",
                                      heading="Corrigendum", name="order.txt")]
    elif n == 7:
        panel["notices"] = [
            notice(f"Group 1 | Clause 1 | NIT | url={BASE}invitation.txt"),
            notice(f"Group 1 | Reply 1 | Pre-bid replies | url={BASE}reply.txt",
                   heading="Pre-bid responses", name="answers.txt")]
    elif n == 9:
        panel["details"] = [detail(("Financial price schedule", "Group 1 | file=price.xlsx"
                                    " | url=" + BASE + "price.xlsx"))]
    elif n in (17, 18, 19, 20, 23):
        panel["listings"] = [listing("BOQ", "prices.txt")]
    elif n == 22:
        panel["details"] = [detail(("BOQ-I", "Group 1 | url=" + BASE + "first.xls"))]
        panel["notices"] = [notice(f"Group 1 | Order 3 | BOQ-II | replaces=BOQ-I | url={BASE}new.xls",
                                      heading="Corrigendum", name="order.txt")]
    elif n in (24, 25):
        labels = ["SBD", "BOQ", "Drawings"] if n == 24 else [f"Form {i}" for i in range(1, 9)]
        panel["details"] = [detail(*[(label, f"Group 1 | url={BASE}item{i}.txt")
                                     for i, label in enumerate(labels)])]
    elif n != 1:
        raise ValueError("Unknown example")
    if n in (18, 19, 20, 23, 24, 25, 26):
        docs = discover(panel)["documents"]
        if n == 19:
            reviews = [review(docs[0], "official_link_only")]
        elif n in (20, 26):
            route = "Office login" if n == 20 else "Inspect at the division office"
            reviews = [review(docs[0], "restricted", route)]
        else:
            missing = {24: 1, 25: 7}.get(n)
            reviews = [review(doc, retrieved=i != missing, retry=n == 23) for i, doc in enumerate(docs)]
        panel["reviews"] = reviews
    return panel
