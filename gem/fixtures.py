"""Synthetic, source-shaped examples on reserved domains."""
from base64 import b64encode
from hashlib import sha256
import json

from sources.onboarding import evaluate


NUMBER = "GEM/2026/B/12345"
CLOSE = "2026-05-15T15:00:00+05:30"
OBSERVED = "2026-05-03T06:00:00Z"
LATER = "2026-05-04T06:00:00Z"


def bid(**changes):
    return {"number": NUMBER, "title": "Water pumps", "listing_class": "domestic", **changes}


def source(*items, channel="gem", at=OBSERVED, tenant="east", url=None):
    """Build a synthetic scoped register. All clocks and citations are examples."""
    url = url or f"https://{channel}.example/bids"
    scope = dict(buyer="works", source_id=channel, tenant=tenant, selector="water")
    evidence = dict(kind="official", source="Synthetic register directory",
                    observed_at="2026-04-16T06:00:00Z")
    identity = dict(candidates=[dict(scope, url=url, display_name="Water office")],
                    links=[dict(scope, url=url, evidence=evidence)])
    body = json.dumps({"rows": items}, ensure_ascii=False, sort_keys=True).encode()
    key = evaluate(identity)["profiles"][0]["source_key"]
    capture = dict(source_key=key, url=url, mime="application/json",
                   body_b64=b64encode(body).decode(), sha256=sha256(body).hexdigest(),
                   observed_at=at, fetched_at=at, processed_at=at[:11]+"07:20:00Z")
    return dict(channel=channel, permission_ref="Offline review grant 17",
                request=dict(scope, operation="listing"), identity=identity, capture=capture)


def document(kind="bid_pdf", label="Bid specification", path="bid", **extra):
    return {"kind": kind, "label": label, "access": "public", "url": f"https://gem.example/{path}.pdf", **extra}


def _version(version, minimum, at):
    doc = document("specification", "Technical requirements", "minimum")
    fact = dict(document=1, version=version, minimum=minimum,
                sha256=sha256(minimum.encode()).hexdigest(), page=3, pages=4)
    return source(bid(documents=[doc], specification=fact), at=at)


def fixture(n):
    first, second = dict(location="Gaya", quantity=20), dict(location="Buxar", quantity=30)
    example = {
        1: bid(),
        2: bid(listing_class="global"),
        4: bid(),
        5: bid(number="GEM/2026/B/0012345"),
        6: bid(ministry="Water Ministry", department="Pumping Division"),
        7: bid(organization="Example Pumps PSU"),
        8: bid(office="Patna", worksite="Buxar"),
        9: bid(office="Patna", consignees=[first]),
        10: bid(closes_at=CLOSE),
        11: bid(closes_at=CLOSE, opens_at="2026-05-16T11:00:00+05:30"),
        12: bid(status="Awarded"),
        13: bid(documents=[document()]),
        14: bid(documents=[document(), document("annexure", "Service levels", "sla")]),
        15: bid(listed_at="2026-05-01T08:00:00Z", documents=[
            document("amendment", "Corrigendum 1", "correction", number=NUMBER)]),
        17: bid(consignees=[first, second]),
        18: bid(consignees=[first, second]),
        19: bid(issuer_published_at="2026-05-03T10:00:00+05:30",
                search_visible_at="2026-05-03T04:42:00Z"),
        23: bid(documents=[dict(kind="attachment", label="Eligible bidder file", access="bidder_only")]),
        24: bid(documents=[document()], pdf_closing=dict(
            document=1, page=2, pages=8, sha256="b"*64, closes_at=CLOSE)),
    }
    if n == 3:
        return dict(sources=[source(bid(), bid(number="GEM/2026/R/12345"))])
    if n == 16:
        return dict(sources=[_version("A", "10 litres", OBSERVED), _version("B", "15 litres", LATER)])
    if n == 20:
        return dict(sources=[source(bid()), source(bid(listing_class="global"))])
    if n == 21:
        return dict(sources=[source(bid(closes_at=CLOSE)), source(bid(closes_at=CLOSE), at=LATER)])
    if n == 22:
        return dict(sources=[source(bid()), source(bid(), channel="cppp")])
    if n == 25:
        sample = [f"GEM/2026/B/40{i}" for i in range(1, 6)]
        return dict(sources=[source(*(bid(number=i) for i in sample[:4]))],
                    sample=dict(evidence="Independent bid register page 5", numbers=sample))
    if n == 26:
        return dict(sources=[source(bid(documents=[document()]))],
                    untested_classes=["rate_schedule", "drawing"])
    return dict(sources=[source(example[n])])
