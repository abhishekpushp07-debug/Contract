"""Synthetic, replayable local observations on reserved example domains."""

from base64 import b64encode
from hashlib import sha256
from urllib.parse import urlsplit

from identity.fixtures import delivery
from locators.fixtures import example, materialize
from lots import scope
from manifest import discover
from manifest.fixtures import invitation, listing, notice, review

BASE = "https://board.example/east/"
REFERENCE = "HAR-071"
OBSERVED = "2026-04-03T10:00:00Z"
START = "2026-04-06T10:00:00Z"
END = "2026-04-13T10:00:00Z"
FRIDAY = "2026-04-10T08:00:00Z"
MONDAY = "2026-04-13T08:00:00Z"
BOQ = b"item,quantity\nlantern,17\n"


def panel(*tenders):
    return dict(start=START, end=END, attempt_cap=3, open_bonus=8, tenders=list(tenders))


def issued(*lines, reference=REFERENCE, source="board", buyer="canal", deadline=None):
    """One notice, one controlled lot, with an independently scoped source."""
    parent = delivery(reference=reference, source=source, buyer=buyer, title="Harbour lights")
    base = "https://" + source + ".example/east/"
    event = invitation()["events"][0]
    event.update(scope=scope(parent))
    event["evidence"]["url"] = base + "groups.txt"
    if deadline:
        event["add"][0]["deadline"] = deadline
    url = base + "notice.txt"
    audience = dict(buyer=buyer, source_id=source, tenant="east", selector="east")
    citation = dict(kind="official", source="Department register, page 9", observed_at=OBSERVED)
    identity = dict(candidates=[dict(audience, url=url, display_name="Works department")],
                    links=[dict(audience, url=url, evidence=citation)])
    request = dict(audience, operation="detail", official_id=reference)
    body = "Notice Inviting Tender\nTender ID: " + reference + "\n" + "\n".join(
        f"Group 1 | Clause {i} | {line}" for i, line in enumerate(lines, 1))
    capture = dict(source_key=parent["observation"]["source_key"], url=url, mime="text/plain",
                   observed_at=OBSERVED, fetched_at=OBSERVED, processed_at=OBSERVED,
                   sha256=sha256(body.encode()).hexdigest(), body_b64=b64encode(body.encode()).decode())
    manifest = dict(invitation=dict(delivery=parent, events=[event]), select="1",
                    notices=[dict(identity=identity, request=request, capture=capture)])
    return dict(manifest=manifest)


def file_line(label="BOQ", name="bill.csv", root=BASE):
    return label + " :: Mandatory | url=" + root + name


def fail(doc, when, code=404):
    return dict(url=doc["url"], outcome="failed", reason=f"HTTP {code}", at=when)


def success(doc, when, body=BOQ):
    return dict(url=doc["url"], outcome="retrieved", complete=True, at=when,
                sha256=sha256(body).hexdigest(), length=len(body), body_b64=b64encode(body).decode())


def terms(tender, *, mirrors=None, deny=False):
    """One complete dated policy with an independent rule for each file."""
    manifest = discover(tender["manifest"])
    identity = manifest["identity"]
    origin = "https://" + identity["source_id"] + ".example"
    snapshot = dict(id=identity["source_id"] + "-terms", origin=origin, url=origin + "/terms",
                    observed_at=OBSERVED, evidence="Terms of supply, article 7", rules=[])
    copies = []
    for i, doc in enumerate(manifest["documents"]):
        scope = {"owner": identity["buyer"], "class": doc["role"], "path": urlsplit(doc["url"]).path,
                 "start": OBSERVED, "end": "2027-01-01T00:00:00Z"}
        snapshot["rules"].append(dict(scope, id=f"link-{i}", action="link", effect="allow"))
        if deny:
            snapshot["rules"].append(dict(scope, id=f"manual-{i}", action="retrieve", effect="deny"))
        if mirrors is not None:
            rule = f"mirror-{i}"
            snapshot["rules"].append(dict(scope, id=rule, action="mirror",
                                           effect="allow" if i < mirrors else "deny"))
            if i < mirrors:
                copies.append(dict(document_id=doc["document_id"], revision_id=doc["revision_id"],
                                   sha256=doc["last_attempt"]["sha256"], snapshot=snapshot["id"], rule=rule))
    tender["terms"] = dict(source_key=identity["source_key"], snapshots=[snapshot], copies=copies)


def _locator(refresh):
    data = example()
    data["history"][0]["anchors"][0]["expires"] = "2026-04-06T18:00:00+05:30"
    if refresh:
        data["history"].append(dict(at="2026-04-07T08:00:00Z", anchors=[
            dict(href="docs/reissued.pdf", label="BOQ", text="View the new schedule")]))
        data["public_paths"].append(data["entry"].removesuffix("detail.html") + "docs/reissued.pdf")
    record = materialize(data)
    manifest = record.pop("manifest")
    manifest["select"] = record["lot"]
    del record["as_of"]
    return dict(manifest=manifest, locators=[record])


def _two_departments(n):
    primary = issued(file_line())
    alt = issued(file_line(root="https://marine.example/east/"), source="marine", buyer="harbour")
    doc = discover(primary["manifest"])["documents"][0]
    other = discover(alt["manifest"])["documents"][0]
    if n == 16:
        for place, item in ((primary, doc), (alt, other)):
            place["manifest"]["reviews"] = [review(item, "official_link_only")]
    else:
        primary["manifest"]["reviews"] = [review(doc, retrieved=True, contents=BOQ)]
        body = b"item,quantity\nlantern,77\n" if n == 17 else BOQ
        alt["manifest"]["reviews"] = [review(other, retrieved=True, contents=body)]
    alt["manifest"]["reviews"][0]["citation"] = "Marine department policy, schedule C"
    terms(primary, mirrors=0)
    terms(alt, mirrors=1 if n == 18 else None)
    primary["alternates"] = [dict(alt, document_id=doc["document_id"], revision_id=doc["revision_id"],
                                  alternate_revision=other["revision_id"],
                                  citation="Joint circular 22, cross-listing table, row 3")]
    return primary


def _week():
    tender = issued(file_line("BOQ A", "a.csv"), file_line("BOQ B", "b.csv"),
                    file_line("Drawing C", "c.pdf"))
    docs = discover(tender["manifest"])["documents"]
    a, b, c = docs
    plans = [[fail(a, "2026-04-05T08:00:00Z"), success(a, "2026-04-14T08:00:00Z")],
             [fail(b, "2026-04-08T10:00:00Z"), success(b, FRIDAY)], [fail(c, MONDAY)]]
    tender["manifest"]["reviews"] = [dict(review(doc), attempts=attempts)
                                     for doc, attempts in zip(docs, plans, strict=True)]
    return tender


def fixture(n):
    if n in (1, 10, 11, 12, 21, 23):
        names = {
            1: ["See Annexure F :: Mandatory"],
            10: ["Brochure :: Optional", "BOQ :: Mandatory"],
            11: ["Annual report :: Unrelated footnote", "Annexure A :: Mandatory"],
            12: ["Drawing 9 :: Mandatory :: Expected available 2026-04-20"],
            21: ["BOQ A :: Mandatory", "BOQ B :: Mandatory", "Drawing 5 :: Mandatory"],
            23: ["Annexure D :: Mandatory"],
        }
        return panel(issued(*names[n]))
    if n in (2, 3, 4, 19):
        label, route = {
            2: ("Drawings", "Office inspection at the engineer's office"),
            3: ("SBD detailed", "Access after fee of ₹500"),
            4: ("Annexure for bidders", "Bidder sign-in required"),
            19: ("Form D", "Collect at the official pickup counter, Gate 2"),
        }[n]
        tender = issued(label + " :: Mandatory :: " + route)
        doc = discover(tender["manifest"])["documents"][0]
        tender["manifest"]["reviews"] = [review(doc, "restricted", route)]
        return panel(tender)
    if n == 6:
        tender = issued(file_line("Price schedule", "prices.csv"))
        withdrawal = notice("Group 1 | Order 9 | Price schedule :: Withdrawn by issuer | url=" +
                            BASE + "prices.csv", heading="Corrigendum", name="order9.txt")
        stamp = "2026-04-10T12:00:00Z"
        withdrawal["capture"].update(observed_at=stamp, fetched_at=stamp, processed_at=stamp)
        tender["manifest"]["notices"].append(withdrawal)
        return panel(tender)
    if n in (8, 15):
        return panel(_locator(n == 15))
    if n == 9:
        return panel(dict(manifest=dict(invitation=invitation(), select="1",
                                        listings=[listing("Drawing.pdf", "#")])))
    if n in (16, 17, 18):
        return panel(_two_departments(n))
    if n == 22:
        return panel(issued("BOQ :: Mandatory", reference="HAR-059", deadline="2026-01-01T12:00:00Z"),
                     issued("BOQ :: Mandatory", deadline="2026-05-01T12:00:00Z"))
    if n == 24:
        tender = issued(*(file_line(f"Form {i}", f"form{i}.txt") for i in range(5)))
        docs = discover(tender["manifest"])["documents"]
        tender["manifest"]["reviews"] = [
            review(doc, retrieved=True) if i < 3 else review(doc, "official_link_only")
            for i, doc in enumerate(docs)]
        terms(tender, mirrors=3)
        return panel(tender)
    if n == 26:
        return panel(_week())
    tender = issued(file_line())
    doc = discover(tender["manifest"])["documents"][0]
    report = review(doc)
    if n == 5:
        report = review(doc, "official_link_only")
    elif n == 7:
        report["attempts"] = [fail(doc, FRIDAY, 503)]
    elif n == 13:
        report["attempts"] = [fail(doc, FRIDAY)]
    elif n == 14:
        report["attempts"] = [fail(doc, when) for when in (START, FRIDAY, MONDAY)]
    elif n == 20:
        report["attempts"] = [success(doc, FRIDAY), fail(doc, MONDAY, 503)]
    elif n == 25:
        report["attempts"] = [fail(doc, START), success(doc, FRIDAY)]
    else:
        raise ValueError("Unknown example")
    tender["manifest"]["reviews"] = [report]
    if n in (5, 13):
        terms(tender, deny=n == 13)
    return panel(tender)
