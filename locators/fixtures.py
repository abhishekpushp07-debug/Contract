"""Synthetic publisher layout. Generate transient query values only in memory."""
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
from html import escape
from urllib.parse import urljoin
from xml.etree.ElementTree import Element, SubElement, tostring

from manifest import discover
from manifest.fixtures import BASE, REF, invitation, page, review

ENTRY = BASE + "tenders/detail.html"
DIRECTORY = BASE + "tenders/"
FILES = "https://attachments.example/approved/"
MONDAY = "2026-04-06T08:00:00Z"
TUESDAY = "2026-04-07T08:00:00Z"
OLD = "2026-04-06T18:00:00+05:30"
FRESH = "2026-04-07T18:00:00+05:30"
BOQ = "item,quantity\nlantern,41\n"


def example(lot="1"):
    return dict(lot=lot, entry=ENTRY, role="boq", label="BOQ", file="B-22",
                record=DIRECTORY + "catalogue/boq", as_of="2026-04-07T12:00:00Z",
                public_paths=[ENTRY, DIRECTORY + "docs/boq.pdf"],
                history=[dict(at=MONDAY, anchors=[dict(href="docs/boq.pdf",
                              text="View bill", label="BOQ")])])


def renewal():
    data = example()
    data["history"] = []
    for i, (when, expiry) in enumerate(((MONDAY, OLD), (TUESDAY, FRESH)), 1):
        link = dict(href=f"edition-{i}/bill.csv", expires=expiry, transient="signed",
                    label="BOQ", text="Download quantities",
                    probe=dict(outcome="file", contents=BOQ, format="csv"))
        data["history"].append(dict(at=when, anchors=[link]))
    return data


def fixture(n, lot="1"):
    data = example(lot)
    first = data["history"][0]
    a = first["anchors"][0]
    if n == 1:
        a["text"] = "Revised Price Schedule"
    elif n in (2, 3):
        base = DIRECTORY
        if n == 3:
            base = first["base"] = DIRECTORY + "canonical/"
            data["public_paths"].append(base)
        a["href"] = "docs/boq.xlsx"
        data["public_paths"].append(base + a["href"])
    elif n == 4:
        a.update(once="yes", transient="signed")
    elif n == 5:
        a["label"] = "R2 Financial Schedule"
    elif n == 6:
        a["href"] = DIRECTORY + "docs/boq.pdf"
    elif n == 7:
        a.update(expires=FRESH)
    elif n == 8:
        a.update(session="yes", transient="session")
    elif n == 9:
        url = "https://institute.example/drawings/D4.pdf"
        data.update(role="external", label="External reference D4", record=url, issuer="Port Institute")
        a.update(href=url, label="Drawing D4", text="Institute drawing")
    elif n == 10:
        a["href"] = "https://unlisted.example/drawing.pdf"
    elif n == 11:
        a["href"] = BASE + "archive/old.pdf"
    elif n == 12:
        destination = FILES + "Bill.pdf"
        data["public_paths"].append(destination)
        a["probe"] = dict(outcome="file", contents="%PDF-1.7\nBill\n%%EOF", format="pdf",
                          redirects=[dict(status=302, location=destination)])
    elif n == 13:
        a["href"] = "DocS/Bill_R2.PdF"
        data["public_paths"].append(DIRECTORY + a["href"])
    elif n == 14:
        a["href"] += "?lot=" + lot
    elif n == 15:
        a.update(transient="signed", expires=FRESH)
    elif n in (16, 17, 21, 23):
        if n in (17, 21):
            a["probe"] = dict(outcome="file", contents="%PDF-1.7\nBill\n%%EOF", format="pdf")
        second = deepcopy(first)
        second.update(at=TUESDAY)
        if n == 17:
            second["anchors"][0]["probe"] = dict(outcome="failed")
        elif n == 21:
            second["anchors"][0]["probe"].update(contents="%PDF-1.7\nRevised bill\n%%EOF")
        elif n == 23:
            second.update(anchors=[], amendment="Amendment-4")
        data["history"].append(second)
    elif n == 18:
        a["expires"] = OLD
    elif n in (19, 20, 25):
        data = renewal()
        if n == 19:
            still_there = deepcopy(data["history"][0]["anchors"][0])
            del still_there["probe"]
            data["history"][1]["anchors"] = [still_there]
        if n == 20:
            del data["history"][1]["anchors"][0]["probe"]
    elif n == 22:
        a["probe"] = dict(outcome="sign_in")
    elif n == 24:
        a.update(once="yes", transient="signed", probe=dict(outcome="failed"))
    elif n == 26:
        a.update(probe=dict(outcome="file", contents="%PDF-1.7\nBill\n%%EOF", format="pdf"))
        first["anchors"].append(dict(href="mirror/boq.pdf", label="BOQ", text="Mirror",
                                     transient="signed", expires=OLD))
    else:
        raise ValueError("Unknown example")
    return data


def _manifest(data):
    descriptor = "Group " + data["lot"] + " | url=" + data["record"]
    if data.get("issuer"):
        descriptor += " | issuer=" + data["issuer"]
    markup = ("<table><tr><th>Tender ID</th><td>" + REF + "</td></tr>"
              "<tr><th>Title</th><td>Harbour lights</td></tr>"
              "<tr><th>" + escape(data["label"]) + "</th><td>" +
              escape(descriptor) + "</td></tr></table>")
    manifest = dict(invitation=invitation(), details=[page(markup, "tenders/detail.html")])
    report = discover(manifest, select=data["lot"])
    doc = report["documents"][0]
    mode = "official_link_only" if doc["role"] == "external" else "reviewed_copy"
    manifest["reviews"] = [review(doc, mode)]
    return manifest, report["identity"]["source_key"], doc


def _digest(value):
    return sha256(value.encode()).hexdigest()


def _saved(data, item):
    attrs = dict(id=REF, lot=data["lot"], role=data["role"], record=data["record"],
                 visibility="public", complete="yes")
    if "amendment" in item:
        attrs.update(amendment=item["amendment"])
    section = Element("section", attrs)
    if "base" in item:
        SubElement(section, "base", href=item["base"])
    probes = []
    for ordinal, source in enumerate(item["anchors"], 1):
        attr = dict(source)
        probe, text = attr.pop("probe", None), attr.pop("text")
        transient = attr.pop("transient", None)
        if transient:
            # A deterministic synthetic value. No account, signing key or session.
            name = "sid" if transient == "session" else "token"
            attr["href"] += ("&" if "?" in attr["href"] else "?") + name + "=" + _digest(attr["href"])
        SubElement(section, "a", file=data["file"], **attr).text = text
        if probe:
            start = end = urljoin(item.get("base", data["entry"]), attr["href"])
            for step in probe.get("redirects", []):
                end = urljoin(end, step["location"])
            row = dict(ordinal=ordinal, at=item["at"], start_sha256=_digest(start),
                       end_sha256=_digest(end), redirects=probe.get("redirects", []),
                       outcome=probe["outcome"], citation="Approved copy register row " + str(ordinal))
            if "contents" in probe:
                body = probe["contents"].encode()
                row["copy"] = dict(complete=True, length=len(body), sha256=sha256(body).hexdigest(),
                                   body_b64=b64encode(body).decode(), format=probe["format"])
            probes.append(row)
    # JSON object order has no meaning. Stable XML bytes keep evidence
    # digests reproducible after a saved specification is read back.
    for element in section.iter():
        element.attrib = dict(sorted(element.attrib.items()))
    body = tostring(section, encoding="unicode")
    detail = page(body, "tenders/detail.html")
    detail["capture"].update(sha256=_digest(body), observed_at=item["at"],
                             fetched_at=item["at"], processed_at=item["at"])
    for probe in probes:
        probe.update(page_sha256=_digest(body))
    return dict(detail=detail, probes=probes)


def materialize(data):
    """Build a complete caller panel from a secret-free, replayable example."""
    manifest, source, doc = _manifest(data)
    policy = dict(source=source, revision="April", agent="Bids/1 (help@board.example)",
                  grants=[dict(id="issuer", origin="https://board.example", path="/east/tenders/",
                               addresses=["93.184.216.34"]),
                          dict(id="attachments", origin="https://attachments.example",
                               path="/approved/", addresses=["93.184.216.35"])])
    return dict(manifest=manifest, lot=data["lot"], document_id=doc["document_id"],
                revision_id=doc["revision_id"], entry=data["entry"], as_of=data["as_of"],
                public_paths=data["public_paths"], policy=policy,
                history=[_saved(data, item) for item in data["history"]])
