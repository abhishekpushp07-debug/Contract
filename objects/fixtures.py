"""Offline SBD observations from separate tenants on a fictional board."""
from base64 import b64decode, b64encode
from hashlib import sha256
from urllib.parse import urlsplit

from identity.fixtures import delivery
from identity.model import key
from lots import scope
from manifest import discover
from manifest.fixtures import BASE, REF, review
from locators.fixtures import DIRECTORY, example, materialize
from transfers import binding
from transfers.fixtures import panel, response, add

BODY = b"%PDF-1.7\nStandard bidding document\n%%EOF"
START = "2026-04-07T12:00:00Z"
CHECK = "2026-04-07T12:00:03Z"
END = "2026-04-08T00:00:00Z"
LATER = "2026-04-10T00:00:00Z"
ORIGIN = "https://board.example"


def _transfer(buyer, tenant, body):
    # Rebuild the invitation, detail observations and document review under
    # the actual tenant identity, including its source, lot and revision IDs.
    spec = example()
    href = "docs/standard.pdf"
    spec.update(role="sbd", record=DIRECTORY + "catalogue/standard", file="S-4",
                label="SBD", public_paths=[spec["entry"], DIRECTORY + href],
                as_of="2026-04-07T11:00:00Z")
    spec["history"][0]["anchors"] = [dict(href=href, text="Download terms", label="SBD")]
    locator = materialize(spec)
    base = f"{ORIGIN}/{tenant}/"
    invitation = locator["manifest"]["invitation"]
    parent = delivery(buyer=buyer, tenant=tenant, title="Harbour lights", reference=REF)
    invitation["delivery"] = parent
    invitation["events"][0].update(scope=scope(parent))
    invitation["events"][0]["evidence"]["url"] = base + "groups.txt"
    source = parent["observation"]["source_key"]
    locator["policy"]["source"] = source
    locator["policy"]["grants"][0]["path"] = f"/{tenant}/tenders/"
    locator["entry"] = spec["entry"].replace(BASE, base)
    locator["public_paths"] = [p.replace(BASE, base) for p in spec["public_paths"]]
    manifest = locator["manifest"]
    for page in [manifest["details"][0], locator["history"][0]["detail"]]:
        identity = page["identity"]
        for record in [page["request"], *identity["candidates"], *identity["links"]]:
            record.update(buyer=buyer, tenant=tenant, selector=tenant)
            if "url" in record:
                record.update(url=locator["entry"])
        capture = page["capture"]
        markup = b64decode(capture["body_b64"]).replace(BASE.encode(), base.encode())
        capture.update(source_key=source, url=locator["entry"], body_b64=b64encode(markup).decode())
        if "sha256" in capture:
            capture.update(sha256=sha256(markup).hexdigest())
    del manifest["reviews"]
    doc, = discover(manifest, select="1")["documents"]
    manifest.update(reviews=[review(doc, "reviewed_copy")])
    locator.update(document_id=doc["document_id"], revision_id=doc["revision_id"])
    data = panel()
    data.update(locator=locator)
    tenants = data["plan"]["sources"]["board"]["tenants"]
    tenants[tenant] = dict(tenants.pop("east"), buyer=buyer)
    data["grant"]["binding"] = binding(locator, 1)
    add(data, dict(response(body), end_ms=1000), at="2026-04-07T11:34:59Z")
    return data


def source(ref, buyer, tenant, body=BODY, *, mirror=True, retain=LATER, kind="original"):
    transfer = _transfer(buyer, tenant, body)
    url = transfer["locator"]["public_paths"][-1]
    rules = []
    for action in ["retain", "link", "extract"] + (["mirror"] if mirror else []):
        rule = dict(id=action, action=action, effect="allow", owner=buyer, path=urlsplit(url).path,
                    start="2026-04-05T00:00:00Z", end=END if action == "mirror" else retain)
        rule["class"] = "sbd"
        if action == "retain":
            rule.update(days=7)
        rules.append(rule)
    terms = dict(id=tenant + "-v1", origin=ORIGIN, url=ORIGIN + "/terms",
                 evidence=buyer + " bulletin 44", observed_at="2026-04-04T10:00:00Z", rules=rules)
    digest = sha256(body).hexdigest()
    review_id = transfer["grant"]["binding"]
    transfer_id = key("transfer", review_id, digest, "2026-04-07T11:35:00Z", None)
    policy = dict(binding=review_id, transfer_id=transfer_id, kind=kind, snapshots=[terms])
    if kind == "extracted":
        policy["operator_review"] = buyer + "-review"
    return dict(id=ref, transfer=transfer, url=url, name=buyer + ".pdf", kind=kind,
                body_b64=b64encode(body).decode(), digest=digest, algorithm="sha256", policy=policy)


def request(row, at=CHECK, *, op="download", audience="public", **kwargs):
    if audience == "operator" and "operator_review" in row["policy"]:
        kwargs.setdefault("review", row["policy"]["operator_review"])
    return dict(op=op, at=at, ref=row["id"], binding=row["policy"]["binding"],
                audience=audience, **kwargs)


def fixture(n):
    if type(n) is not int or not 1 <= n <= 26:
        raise ValueError("Unknown object case")
    body = b"%PDF-1.7\n" + b"r" * 1009 + b"\n%%EOF" if n == 3 else BODY
    a = source("A", "water", "east", body, kind="extracted" if n in (9, 19) else "original",
               retain=END if n == 8 else LATER)
    key = "sha256:" + a["digest"]
    sources = [a]
    first = dict(at=START, op="acquire", refs=["A"])
    steps = [first]
    if n in (1, 6, 7, 8, 11, 12, 14, 21, 26):
        b = source("B", "power", "west", BODY.replace(b"bidding", b"offer") if n == 11 else BODY,
                   mirror=n not in (7, 26))
        sources.append(b)
        second = dict(at=START, op="acquire", refs=["B"])
        if n == 14:
            first["refs"].append("B")
        else:
            steps.append(second)
    if n == 2:
        del a["algorithm"]
    elif n == 5:
        a["name"] = "Schedule.xlsx"
    elif n == 7:
        steps.extend([request(a), request(b)])
    elif n == 9:
        steps.extend([request(a), request(a, audience="operator")])
    elif n == 10:
        first.update(readback_b64=b64encode(body.replace(b"bidding", b"missing")).decode())
        steps.append(request(a))
    elif n == 11:
        second.update(target=key)
        steps.extend([request(b), request(a)])
    elif n == 12:
        sources.append(source("C", "roads", "north"))
        steps.extend([dict(op="acquire", at=START, refs=["C"]), dict(op="withdraw", at=CHECK, ref="C")])
    elif n == 13:
        first.update(fault="rollback")
        steps.append(request(a))
    elif n == 15:
        steps = [dict(op="abandon", at=START, ref="A"), dict(op="clean", at=CHECK),
                 dict(op="clean", at="2026-04-07T12:02:00Z")]
    elif n == 16:
        steps.append(request(a, at="2026-04-08T00:00:03Z"))
    elif n == 17:
        steps.append(dict(at=CHECK, op="hash", key=key))
    elif n == 18:
        steps.extend([request(a, op="issue", ticket="read"),
                      request(a, at="2026-04-07T12:00:32Z", op="redeem", ticket="read"),
                      request(a, at="2026-04-07T12:00:33Z", op="redeem", ticket="read")])
    elif n == 19:
        steps.append(request(a, audience="operator", via="intermediary"))
    elif n == 20:
        steps.extend([request(a, at="2026-04-07T23:59:59Z", op="issue", ticket="initial"),
                      request(a, at=END, op="issue", ticket="next")])
    elif n == 21:
        steps.extend([request(a), request(b), dict(op="withdraw", at=CHECK, ref="A"),
                      request(a), request(b)])
    elif n == 22:
        steps.extend([dict(op="collect", at=END, key=key), dict(op="collect", at=LATER, key=key)])
    elif n == 23:
        steps.extend([dict(op="lose", at=START, key=key), request(a),
                      dict(op="restore", at=CHECK, ref="A", body_b64=a["body_b64"],
                           algorithm="sha256", digest=a["digest"]), request(a)])
    elif n == 24:
        steps.extend([dict(op="storage", at=CHECK, online=False), request(a)])
    elif n == 25:
        steps.append(dict(op="lose", at=CHECK, key=key))
    elif n == 26:
        steps.extend([request(b), request(a)])
    return dict(sources=sources, steps=steps, ttl_seconds=30, grace_seconds=90)
