"""Illustrative private lot evidence. No credentials, network or active sources."""
from sources.onboarding import _source_key

from .model import scope


def row(revision=1, lot="A", source_id="A", tenant="east", tender_id="T7",
        buyer="borough", selector="orders", citation="Order register p4",
        documents=None, **overrides):
    item = dict(buyer=buyer, source_id=source_id, tenant=tenant, selector=selector,
                source_key=_source_key((buyer, source_id, tenant)), tender_id=tender_id,
                lot=lot, revision=revision, observed_at="2026-06-01T08:00:00Z",
                title="Supply and installation", reference="NIT/04-A",
                deadline="2026-06-15T15:00", lifecycle="open")
    item["evidence"] = dict(scope=scope(item), revision=revision, citation=citation)
    if documents is not None:
        item["evidence"]["documents"] = documents
    return dict(item, **overrides)


def find(item, **search):
    return dict(source_key=item["source_key"], tenant=item["tenant"],
                selector=item["selector"], **search)


def _text(doc="SBD-v1", words="Install roof drainage at all entrances"):
    return dict(role="SBD", access="index_text", document=doc, pages=[dict(text=words, page=7)])


def fixture(n):
    a = row()
    if n == 1:
        return dict(revisions=[a])
    if n == 2:
        return dict(revisions=[a], queries=[find(a, reference="NIT/04-A"), find(a, reference="04")])
    if n == 3:
        return dict(revisions=[row(documents=[_text()])], queries=[find(a, q="roof drainage")])
    if n == 4:
        return dict(revisions=[row(title="civil-works")],
                    queries=[find(a, q="civil works"), find(a, q="civil-works")])
    if n == 5:
        return dict(revisions=[row(title="पुल निर्माण")], queries=[find(a, q="पुल"), find(a, q="निर्माण")])
    if n == 6:
        return dict(revisions=[row(title="BOQ and EMD")], queries=[find(a, q="BOQ"), find(a, q="EMD")])
    if n == 7:
        place = dict(role="worksite", lot="A", key="state:BR/district:D12", citation="Site plan p2")
        return dict(revisions=[row(locations=[place], extra={"buyer_city": "City P"})],
                    queries=[find(a, district="state:BR/district:D12")])
    if n == 8:
        goods = dict(lot="A", category="goods", citation="Order p1")
        works = dict(lot="B", category="works", citation="Order p2")
        return dict(revisions=[row(categories=[goods]), row(lot="B", categories=[works])],
                    queries=[find(a, category="works")])
    if n == 9:
        return dict(revisions=[row(publication=dict(local="2026-05-29T10:07", basis="Asia/Kolkata"))])
    if n == 10:
        return dict(revisions=[row(deadline="2026-06-15")])
    if n == 11:
        return dict(revisions=[row(documents=[
            dict(role="SBD", access="link_only", document="Bid-8"),
            dict(role="BOQ", access="downloadable", document="Bill-2")])])
    if n == 12:
        return dict(revisions=[row(lifecycle="cancelled", deadline=None), row(lot="B")],
                    queries=[find(a, lifecycle="open")])
    if n == 13:
        return dict(revisions=[a, row(observed_at="2026-06-02T06:00:00Z")])
    if n == 14:
        return dict(revisions=[a], faults=[dict(position=1, fail="before_outbox")])
    if n == 15:
        return dict(revisions=[row(10, deadline="2026-06-22T15:00"), row(9)])
    if n == 16:
        return dict(revisions=[a, row(2, lifecycle="cancelled", deadline=None,
                                      citation="Cancellation p3")], queries=[find(a, lifecycle="open")])
    if n == 17:
        return dict(revisions=[row(4)], faults=[dict(position=1, fail="temporary")], drain=True)
    if n == 18:
        b = row(source_id="B", observed_at="2026-06-01T08:11:00Z")
        return dict(revisions=[a, b], as_of="2026-06-01T08:12:00Z",
                    faults=[dict(position=i, fail="defer") for i in (1, 2)])
    if n == 19:
        return dict(revisions=[row(tender_id=k) for k in ("T14", "T1", "T7", "T4")], repair=2)
    if n == 20:
        return dict(revisions=[a, row(lot="B")], replacement=dict(alias="blue", revisions=[a]))
    if n == 21:
        keys = [f"lot-{i:04}" for i in range(1, 1201)]
        return dict(revisions=[], key_sample=dict(database=keys, index=keys[:-1]))
    if n == 22:
        old = row(documents=[_text()])
        new = row(2, documents=[_text("SBD-v2", "Install covered roof drainage")])
        hit = dict(scope=scope(new), revision=2, document="SBD-v1", page=7, text="roof drainage")
        return dict(revisions=[old, new], highlights=[hit, dict(hit, document="SBD-v2")])
    if n == 23:
        orphan = scope(a)
        del orphan["tender_id"]
        return dict(revisions=[a], highlights=[dict(scope=orphan, revision=1)])
    if n == 24:
        return dict(revisions=[row(7) for _ in range(4)])
    if n == 25:
        return dict(revisions=[], storage_sample=dict(before_bytes=2_000_000_000,
                                                     after_bytes=2_600_000_000, added_records=100_000))
    if n == 26:
        return dict(revisions=[row(11), row(12, deadline="2026-06-30T15:00"), row(tender_id="T4")],
                    faults=[dict(position=2, fail="defer")], repair=2)
    raise ValueError("Unknown case")
