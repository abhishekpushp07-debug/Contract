"""Illustrative linked notices and reviewed register transcriptions on reserved hosts."""
from base64 import b64encode, b64decode
from hashlib import sha256
import re

from amendments import discover_amendments
from amendments.fixtures import row, stream
from budget.model import digest
from identity.fixtures import delivery
from identity.model import encode
from lots import scope
from .evidence import parent_key

AT = "2026-04-07T10:12:00Z"
NEXT = "2026-04-08T10:12:00Z"
WEEK = "2026-04-14T10:12:00Z"
EXTENSION = {"before": "2026-06-10T15:00", "after": "2026-06-15T15:00"}


def invitation(reference="NIT-7", lots=("01",), *, source="board", tenant="east", buyer="canal",
               title="Canal repairs", issued_on="2026-04-01", deadline="2026-06-10T15:00",
               financial_year=None, round=None, portal_id=None, division=None, observed_at=None):
    facts = dict(reference=reference, portal_id=portal_id, financial_year=financial_year,
                 round=round, extra_division=division)
    token = digest(facts)[:20]
    parent = delivery("record-" + token, buyer=buyer, source=source, tenant=tenant, title=title,
                      **{k: v for k, v in facts.items() if v is not None})
    at = observed_at or max("2026-04-02T11:00:00Z", issued_on + "T12:00:00Z")
    parent["observation"].update(observed_at=at, processed_at=at, fetched_at=at)
    units = [dict(label="Lot " + lot, citation="Register row " + lot, title=title,
                  **({"deadline": deadline} if deadline else {})) for lot in lots]
    receipt = dict(url=f"https://{source}.example/{tenant}/issue-{token}.pdf",
                   observed_at=at, sha256=digest(units), access="official_link_only")
    issue = dict(id="original", scope=scope(parent), predecessor=None, issued_on=issued_on,
                 evidence=receipt, expected=list(lots), add=units)
    return dict(delivery=parent, events=[issue])


def request(notice, lots=("01",), *, native="C-1", issued_on="2026-04-06", observed_at=AT,
            payload=None, citation="Order item 1", claims=None, title=None, deadline=None, portal=None,
            published="", visible="", zone=""):
    """Return a complete synthetic panel. Use claims for custom or multi-parent evidence."""
    profile = notice["delivery"]["profile"]
    values = {f["name"]: f["raw"] for f in notice["delivery"]["observation"]["fields"]}
    if claims is None:
        claim = dict(lots=list(lots), reference=values["reference"])
        for field in ("portal_id", "financial_year", "round", "extra_division"):
            if field in values:
                claim[field.removeprefix("extra_")] = values[field]
        claims = [claim]
    kind, tender = "docket", native
    if len(claims) == 1:
        for name in ("portal_id", "worksheet", "reference"):
            raw = claims[0].get(name)
            if raw:
                key = raw["value"] if name == "worksheet" else raw
                if re.fullmatch(r"[A-Za-z0-9]+(?:[-./_][A-Za-z0-9]+)*", key) and len(key) <= 96:
                    kind, tender = name, key
                    break
    extract = dict(issued_on=issued_on, parents=claims, key_kind=kind, citation=citation)
    if payload is not None:
        extract["payload"] = payload
    if deadline is not None:
        extract["deadline"] = deadline
    body = encode(extract)
    targets = [code for claim in claims for code in claim["lots"]]
    anchors = {f"Parent{i}": claim["href"] for i, claim in enumerate(claims) if "href" in claim}
    entry = row(tender, native, title=title or values["title"], body=body,
                published=published, visible=visible, zone=zone,
                documents=list(anchors) or None, lot=targets[0] if len(targets) == 1 else "")
    scan = stream("corrections", [[entry]], at=observed_at, portal=portal or profile["source_id"],
                  tenant=profile["tenant"], buyer=profile["buyer"])
    if anchors:
        capture = scan["current"][0]["capture"]
        html = b64decode(capture["body_b64"])
        for name, url in anchors.items():
            html = html.replace(f"/docs/{name}.pdf".encode(), url.encode())
        capture.update(body_b64=b64encode(html).decode(), sha256=sha256(html).hexdigest())
    discovery = dict(as_of=observed_at, scans=[scan])
    candidate, = discover_amendments(discovery)["candidates"]
    amendment = dict(discovery=discovery, id=candidate["id"], body_sha256=sha256(body.encode()).hexdigest())
    return dict(amendment=amendment, candidates=[notice])


def _review(notice, action, reason):
    return dict(operator="reviewer-8", case="44", reason=reason, citation="Signed decision log entry 44",
                action=action, parent=parent_key(notice))


def fixture(n):
    first = dict(at=AT, rule="r5")
    second = dict(at=NEXT, rule="r5")
    if n == 1:
        return request(invitation("NIT/7-A"))
    if n == 2:
        panel = request(invitation(portal_id="33", source="a"))
        panel["candidates"].append(invitation(portal_id="33", source="b"))
    elif n == 3:
        panel = request(invitation("NIT-9", division="North", title="Works"), title="Canal repairs")
        panel["candidates"].append(invitation("NIT-9", division="South"))
    elif n == 4:
        panel = request(invitation(financial_year="2026-27"))
        panel["candidates"].append(invitation(financial_year="2025-26", issued_on="2025-05-01"))
    elif n == 5:
        panel = request(invitation("07", ("lot-2", "lot-3")),
                        claims=[dict(reference="07", lots=["lot-2"], package="07/lot-2")])
    elif n in (6, 8, 9, 17, 21):
        target = "T21" if n == 9 else "T12"
        exact = invitation("NIT-12", portal_id=target, title="Works")
        claim = dict(lots=["01"], portal_id=target)
        if n == 6:
            claim = dict(lots=["01"], href=exact["events"][0]["evidence"]["url"])
        elif n == 9:
            claim = dict(lots=["01"], worksheet=dict(sheet="BOQ", cell="B3", filename="T13.xlsx",
                        sha256=sha256(b"BOQ!B3=T21").hexdigest(), value="T21"))
        title = "North canal bank repair" if n == 21 else "North canal bank"
        panel = request(exact, claims=[claim], title=title)
        panel["candidates"].append(invitation("NIT-13", portal_id="T13", title="North canal bank"))
    elif n == 7:
        exact = invitation(portal_id="Y9", source="official")
        alias = dict(source_id="official", origin="https://official.example", portal_id="Y9",
                     source_key=exact["events"][0]["scope"]["source_key"], citation="Joint portal order, line 8")
        panel = request(exact, portal="catalog", claims=[dict(lots=["01"], portal_id="X8", alias=alias)])
    elif n in (10, 25):
        title = "North canal outlet repair" if n == 10 else "Unknown works"
        panel = request(invitation(title="North canal outlet", portal_id="T2"),
                        title=title, claims=[dict(lots=["01"])])
        panel["candidates"].append(invitation("NIT-8", portal_id="T3", title="North outlet repair"))
    elif n == 11:
        panel = request(invitation("NIT-12", portal_id="T2", financial_year="2026-27"),
                        claims=[dict(lots=["01"], reference="NIT-12", financial_year="2026-27")])
        panel["candidates"].append(invitation("NIT-12", portal_id="T3", financial_year="2026-27"))
    elif n == 12:
        panel = request(invitation(division="West", title="West canal work"),
                        claims=[dict(reference="NIT-7", lots=["01"], division="East")])
    elif n == 13:
        panel = request(invitation(issued_on="2026-04-07", observed_at="2026-04-07T08:00:00Z"))
    elif n == 14:
        panel = request(invitation(lots="ABCD"), lots="BD")
    elif n == 15:
        claims = [dict(lots=["01"], portal_id=i) for i in ("T2", "T5")]
        panel = request(invitation("NIT-2", portal_id="T2"), claims=claims, citation="Signed order 1, table A")
        panel["candidates"].append(invitation("NIT-5", portal_id="T5"))
    elif n in (16, 26):
        at = NEXT if n == 16 else WEEK
        panel = request(invitation(portal_id="T77", observed_at=at))
        panel["amendment"]["steps"] = [first, dict(second, at=at)]
    elif n == 19:
        panel = request(invitation(portal_id="T8"))
        panel["amendment"]["steps"] = [dict(first, rule="r4"), second]
    elif n == 20:
        left, right = invitation("NIT-2", portal_id="T2"), invitation("NIT-3", portal_id="T3")
        panel = request(left)
        panel["candidates"].append(right)
        recorded, corrected = [dict(parent=parent_key(p), lot="01") for p in (left, right)]
        panel["amendment"]["audit"] = [
            dict(id=f"association-{i}", recorded=recorded, verified=corrected if i == 23 else recorded,
                 citation=f"Audit register row {i}") for i in range(1, 51)]
    elif n in (18, 22, 23, 24):
        a = invitation("NIT-2", portal_id="T9" if n == 18 else "T2")
        b = invitation("NIT-2", portal_id="T3")
        panel = request(a, claims=[dict(reference="NIT-2", lots=["01"])],
                        deadline=EXTENSION if n == 24 else None)
        panel["candidates"].append(b)
        steps = [dict(first, review=_review(a, "approve", "Signed annex confirms the portal record"))]
        if n == 23:
            steps.append(dict(second, review=_review(a, "revoke", "Erroneous selection")))
        elif n != 18:
            steps.append(dict(second, review=_review(b, "replace", "Corrected annex names T3")))
        if n == 24:
            panel["candidates"].append(invitation("NIT-4", portal_id="T4"))
        panel["amendment"]["steps"] = steps
    else:
        raise ValueError("Unknown example")
    return panel
