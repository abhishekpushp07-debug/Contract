"""Synthetic board registers and corresponding offline file captures."""
from base64 import b64encode
from copy import deepcopy
from datetime import timedelta
from hashlib import sha256
from urllib.parse import urlsplit

from amendment import extract_digest
from documents.fixtures import pdf
from identity.fixtures import delivery
from locators.fixtures import DIRECTORY, ENTRY, _saved
from lots import scope
from manifest import discover
from manifest.fixtures import BASE, REF, detail, invitation, notice, review
from objects.evidence import MIME
from transfers import binding, verify
from transfers.fixtures import add, panel as transfer, response
from validators.metadata import utc
from versions import review_digest
from versions.fixtures import book
from .evidence import publication_digest

PUBLISHED = "2026-04-07T13:10:00Z"
STARTED = "2026-04-07T13:15:00Z"
GENERATED = "2026-04-07T13:30:00Z"
DELIVERY = "2026-04-07T13:40:00Z"
END = "2026-04-09T00:00:00Z"
MEETING = "2026-04-04T09:30:00Z"
NOTICE = DIRECTORY + "invitation.pdf"
DRAWING = DIRECTORY + "drawing.pdf"
SBD = DIRECTORY + "terms.pdf"
BOQ = DIRECTORY + "BOQ.xlsx"
ORDER = BASE + "change.txt"


def register(lots, *, common=False, round_id=None, rows=(), notices=()):
    invite = invitation()
    args = {} if round_id is None else dict(round=round_id)
    invite["delivery"] = delivery(reference=REF, title="Harbour lights", portal_id="BR-0071", **args)
    event = invite["events"][0]
    event.update(scope=scope(invite["delivery"]), expected=list(lots),
                 add=[dict(label="Group " + local, citation="Lot schedule " + local) for local in lots])
    event["evidence"]["sha256"] = sha256("\n".join("Group " + s for s in lots).encode()).hexdigest()
    if common:
        event["documents"] = [dict(id="notice", role="nit", shared=True, url=NOTICE,
                                   access="official_link_only", citation="Common notice, item 1")]
    manifest = dict(invitation=invite, notices=list(notices))
    if rows:
        table = [("Round", round_id)] if round_id else []
        table += [(label, f"Group {lot} | file={name} | url={url}") for lot, label, name, url in rows]
        saved = detail(*table)
        saved["capture"]["url"] = ENTRY
        for key in ("candidates", "links"):
            saved["identity"][key][0]["url"] = ENTRY
        manifest["details"] = [saved]
    return manifest


def _terms(role, path, actions, token):
    rules = []
    for action in actions:
        rule = dict(id=token + "-" + action, owner="canal", path=path, action=action, effect="allow",
                    start="2026-04-03T10:00:00Z", end=END)
        rule["class"] = role
        if action == "retain":
            rule["days"] = 5
        rules.append(rule)
    return rules


def _policy(rules, token):
    return dict(id=token, origin="https://board.example", url=BASE + token,
                observed_at="2026-04-03T10:00:00Z", evidence="Board file terms, clause 11", rules=rules)


def _copy(manifest, doc, ref, body, name, label, previous=None, amendment=None, alternate=None):
    """Generate a real transfer anchored to the same lot and checklist revision."""
    data = transfer()
    when = "2026-04-07T12:20:00Z" if previous else "2026-04-07T12:00:00Z"
    url = alternate or doc["url"]
    locator = data["locator"]
    catalogue = deepcopy(manifest)
    catalogue["reviews"] = [review(doc)]
    spec = dict(lot=doc["lot"], role=doc["role"], record=doc["url"], file="file-" + doc["lot"],
                entry=ENTRY)
    page = dict(at="2026-04-07T11:30:00Z" if previous else "2026-04-07T11:00:00Z",
                anchors=[dict(href=url, text=label, label=name)])
    if amendment:
        page.update(amendment=amendment)
    locator.update(manifest=catalogue, lot=doc["lot"], document_id=doc["document_id"],
                   revision_id=doc["revision_id"], public_paths=[ENTRY, url], history=[_saved(spec, page)])
    data["grant"].update(binding=binding(locator, 1), expires=END)
    mime = MIME[name.rsplit(".", 1)[1].lower()]
    add(data, dict(response(body, tag=ref, mime=mime), end_ms=1000), at=when)
    receipt = verify(data)["history"][-1]
    rules = _terms(doc["role"], urlsplit(url).path,
                   ["metadata", "retain", "mirror", "extract", "display_title", "link"], ref)
    policy = dict(kind="original", transfer_id=receipt["reference"], binding=data["grant"]["binding"],
                  snapshots=[_policy(rules, "custody-" + ref)])
    source = dict(id=ref, name=name, kind="original", transfer=data, policy=policy, url=url,
                  algorithm="sha256", body_b64=b64encode(body).decode(), digest=receipt["sha256"])
    assertion = dict(label=label, sequence=int(label[1:]), predecessor=previous)
    if amendment:
        assertion.update(amendment=amendment)
    row = dict(source=source, review=dict(authority="official", processed_at="2026-04-07T13:00:00Z",
                                         citation="Issue register " + ref, assertion=assertion))
    row["review_sha256"] = review_digest(row)
    return row, receipt["captured_at"]


def _order(manifest, lot, previous, new, when):
    invite = deepcopy(manifest["invitation"])
    event = invite["events"][0]
    row, = [r for r in event["add"] if r["label"] == "Group " + lot]
    row.update(extra=dict(current_boq="R1"))
    event["documents"] = [dict(id="R1", role="boq", lot=lot, url=previous,
                               access="official_link_only", citation="BOQ register 1")]
    text = "\n".join(["Corrigendum Add02", "Buyer: canal", "Reference: " + REF,
                      "Issued: 2026-04-07", "Effective: 2026-04-07", "Scope: only Group " + lot,
                      "Predecessor: register", "p2 | 7.4 | boq | R1 | R2 | " + new])
    receipt = dict(url=ORDER, sha256=sha256(text.encode()).hexdigest(),
                   observed_at="2026-04-07T11:15:00Z", access="official_link_only")
    doc = dict(binding=dict(source_key=event["scope"]["source_key"], selector="east", tenant="east"),
               tender_id=event["scope"]["tender_id"], receipt=receipt, text=text)
    doc["extract_sha256"] = extract_digest(doc)
    local = (utc(when) + timedelta(hours=5, minutes=30)).strftime("%Y-%m-%dT%H:%M")
    return dict(invitations=[invite], known_at=when, as_of=local,
                rows=[dict(id="change", document=doc, processed_at="2026-04-07T11:16:00Z")])


def publication(manifest, *, revision=1, when=PUBLISHED, previous=None, copies=None, change=None):
    """Each copy supplies one or two consecutive (issuer filename, bytes) pairs by URL."""
    timelines, reviews = [], []
    for i, doc in enumerate(discover(manifest)["documents"], 1):
        url = doc["url"]
        if not url:
            continue
        if not copies or url not in copies:
            reviews.append(dict(review(doc, "official_link_only"), observed_at=max(
                "2026-04-04T12:00:00Z", doc["first_seen_at"])))
            continue
        rows = []
        for j, (name, body) in enumerate(copies[url], 1):
            row, captured = _copy(manifest, doc, f"source{i}r{j}", body, name, f"R{j}",
                                  previous="R1" if j == 2 else None,
                                  alternate=change if j == 1 else None,
                                  amendment="Add02" if change and j == 2 else None)
            rows.append(row)
        timeline = dict(observations=rows)
        if change:
            timeline.update(orders=_order(manifest, doc["lot"], change, url, when))
        timelines.append(timeline)
        receipt = review(doc, retrieved=True, contents=body)
        receipt["attempts"][0]["at"] = captured
        reviews.append(receipt)
    saved = dict(manifest, reviews=reviews)
    pub = dict(revision=revision, published_at=when, effective_at=when, manifest=saved,
               previous=previous and previous["sha256"], citation=f"Publication register row {revision}",
               timelines=timelines)
    pub["sha256"] = publication_digest(pub)
    return pub


def panel(publications, lots, *, round_id=None):
    rules, seen = [], set()
    for pub in publications:
        register = discover(pub["manifest"])
        for doc in register["documents"]:
            role = doc["role"] or "unknown"
            url = doc["url"] or register["sources"][doc["references"][0]["evidence"]["source_id"]]["url"]
            if (role, url) not in seen:
                seen.add((role, url))
                rules.extend(_terms(role, urlsplit(url).path, ["metadata", "link", "display_title",
                                                              "mirror"], f"slot{len(seen)}"))
    source = register["identity"]["source_key"]
    return dict(publications=publications, started_at=STARTED, generated_at=GENERATED,
                delivery_at=DELIVERY, terms=dict(source_key=source, snapshots=[_policy(rules, "pack")]),
                request=dict(source_key=source, round=round_id, financial_year=None, lots=list(lots),
                             aliases=[dict(kind="buyer", raw=REF)]))


def replacement(lot="3", before=41, after=68):
    old = DIRECTORY + "prices-old.xlsx"
    first = register([lot], rows=[(lot, "BOQ I", "BOQ-I.xlsx", old)])
    prior = [("BOQ-I.xlsx", book(before))]
    one = publication(first, copies={old: prior}, revision=6)
    correction = notice(f"Group {lot} | Order 2 | Corrigendum Add02 | url={ORDER}",
                        heading="Corrigendum", name="corrections.txt")
    correction["capture"].update(observed_at="2026-04-07T11:17:00Z",
                                 fetched_at="2026-04-07T11:17:00Z", processed_at="2026-04-07T11:17:00Z")
    new = register([lot], rows=[(lot, "BOQ II", "BOQ-II.xlsx", BOQ)], notices=[correction])
    two = publication(new, revision=7, when="2026-04-07T13:25:00Z", previous=one, change=old,
                      copies={BOQ: prior + [("BOQ-II.xlsx", book(after))]})
    return panel([one, two], [lot])


def fixture(n):
    if type(n) is not int or not 1 <= n <= 26:
        raise ValueError("Unknown pack example")
    if n == 24:
        return replacement()
    if n == 2:
        calls = [publication(register(["1"], round_id=r, rows=[
            ("1", "Drawing", f"plan-{r}.pdf", DIRECTORY + f"plan-{r}.pdf")])) for r in ("01", "02")]
        return panel(calls, ["1"], round_id="02")
    if n == 4:
        old = publication(register(["1"], common=True), revision=2)
        new = publication(register(["1"], common=True, rows=[("1", "Drawing", "drawing.pdf", DRAWING)]),
                          revision=3, when="2026-04-07T13:11:00Z", previous=old)
        result = panel([old, new], ["1"])
        result["request"].update(revision=2)
        return result
    selected, lots = ["1"], ["1"]
    common, rows, copies, notices = False, [], {}, []
    drawing = ("1", "Drawing", "drawing.pdf", DRAWING)
    sbd = ("1", "SBD", "terms.pdf", SBD)
    if n in (1, 5, 23):
        common = True
        if n == 5:
            selected = lots = ["1", "2", "3", "4"]
    elif n in (3, 7):
        lots = ["02", "03"] if n == 3 else ["A", "B"]
        selected = lots[1:]
        common = n == 3
        rows = [(s, "BOQ", "BOQ_" + s + ".xlsx", DIRECTORY + "BOQ_" + s + ".xlsx") for s in lots]
    elif n in (6, 8):
        common = True
        if n == 6:
            selected, lots = ["5"], ["1", "2", "3", "4", "5"]
            rows = [(s, "SBD", "terms.pdf", SBD) for s in lots[:-1]]
        else:
            selected, lots = ["2"], ["1", "2", "3"]
            notices = [notice(*(f"Group {s} | Order 2 | Corrigendum Add02 | url={ORDER}"
                                for s in ("1", "3")), heading="Corrigendum", name="correction.txt")]
    elif n in (9, 10):
        if n == 9:
            url = DIRECTORY + "minutes.pdf"
            rows = [("1", "Clarification", "minutes.pdf", url)]
            copies[url] = [("minutes.pdf", pdf(["Pre-bid meeting minutes", "Meeting: " + MEETING,
                                               "Lighting requirement clarified"]))]
        else:
            url = DIRECTORY + "spec.pdf"
            rows = [("1", "Work item documents - amended technical specification", "spec-II.pdf", url)]
            copies[url] = [(f"spec-{v}.pdf", pdf(["Technical specifications", "Issue " + v]))
                           for v in ("I", "II")]
    elif n in (11, 14, 16, 21, 25):
        common = n in (14, 21)
        rows = [drawing]
    elif n in (12, 13):
        rows = [("1", "BOQ II", "BOQ-II.xlsx", BOQ)]
        copies[BOQ] = [("BOQ-I.xlsx", book(41)), ("BOQ-II.xlsx", book(68))]
    elif n in (15, 18, 19, 22):
        rows = [sbd]
        copies[SBD] = [("terms.pdf", pdf(["Standard bidding document"]))]
        if n == 15:
            rows.append(drawing)
            copies[DRAWING] = [("drawing.pdf", pdf(["Title block: Site Plan"]))]
        if n == 19:
            rows.append(("1", "Drawing", "TERMS.PDF", DRAWING))
            copies[DRAWING] = [("TERMS.PDF", pdf(["Title block: Site Plan"]))]
    elif n in (17, 20, 26):
        common = True
        if n == 17:
            notices = [notice("Group 1 | Clause 4 | Annexure C :: Mandatory")]
        elif n == 20:
            rows = [sbd, drawing, ("1", "BOQ", "BOQ.xlsx", BOQ),
                    ("1", "Clarification", "minutes.pdf", DIRECTORY + "minutes.pdf")]
        else:
            rows = [sbd]
            notices = [notice("Group 1 | Clause 8 | BOQ :: Mandatory")]
    else:
        raise ValueError("Incomplete example")
    manifest = register(lots, common=common, rows=rows, notices=notices)
    result = panel([publication(manifest, copies=copies, revision=7 if n == 23 else 1)], selected)
    if n == 1:
        result["request"]["aliases"].append(dict(kind="portal", raw="BR-0071"))
    if n == 23:
        result.update(started_at="2026-04-08T12:00:00Z", generated_at="2026-04-08T12:05:00Z",
                      delivery_at="2026-04-08T12:06:00Z")
    for rule in result["terms"]["snapshots"][0]["rules"]:
        if n == 14 and rule["action"] == "display_title" and rule["class"] == "drawing":
            rule["end"] = "2026-04-07T13:00:00Z"
        if n == 15 and rule["action"] == "mirror" and rule["class"] == "drawing":
            rule.update(effect="deny")
        if n == 22 and rule["action"] == "mirror":
            rule.update(withdrawn_at="2026-04-07T13:35:00Z")
    return result
