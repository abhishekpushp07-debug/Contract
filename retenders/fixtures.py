"""Fictional issuer notices, including independent lot schedules and source deliveries."""
from base64 import b64encode
from hashlib import sha256

from identity.fixtures import delivery
from identity.model import encode
from lots import scope
from rounds.fixtures import resolution

OLD_BOQ = b"item,tonnes\nasphalt,40\n"
NEW_BOQ = b"item,tonnes\nasphalt,55\n"


def invitation(portal, reference, wording, lots, *, issued, title="Market Road resurfacing",
               year="2026-27", buyer="works", division="North", district="Lake",
               tenant="district", source="board", lineage=None, reason=None, fee=None, boq=None):
    """Create a synthetic C036 register using printed lot codes as keys."""
    facts = dict(portal_id=portal, reference=reference, round=wording, financial_year=year,
                 extra_package="all", extra_lot="all")
    for field, raw in (("extra_division", division), ("extra_district", district),
                       ("extra_lineage", lineage), ("extra_reason", reason), ("extra_fee_inr", fee)):
        if raw is not None:
            facts[field] = str(raw)
    if boq is not None:
        facts["extra_file_sha256"] = sha256(boq).hexdigest()
    notice = delivery(portal, buyer=buyer, tenant=tenant, source=source, kind="detail",
                      section=portal, title=title, **facts)
    stamp = issued + "T09:00:00Z"
    notice["observation"].update(fetched_at=stamp, observed_at=stamp, processed_at=stamp)
    notice["profile"]["evidence"]["observed_at"] = issued + "T08:00:00Z"
    url = notice["profile"]["url"]
    rows = [dict(label="Package " + code, title="Road section " + code,
                 citation="Schedule, row " + str(n), **terms)
            for n, (code, terms) in enumerate(lots.items(), 1)]
    documents = []
    if boq is not None:
        documents.append(dict(id="rates-" + portal, role="boq", lot=next(iter(lots)),
                              url=url + "/rates.csv", access="official_link_only",
                              citation="Schedule, annex B"))
    event = dict(scope=scope(notice), id="issue-" + portal, issued_on=issued, predecessor=None,
                 expected=list(lots), add=rows, documents=documents)
    event["evidence"] = dict(url=url + "/schedule.json", access="official_link_only",
                             observed_at=issued + "T09:10:00Z",
                             sha256=sha256(encode(event).encode()).hexdigest())
    return dict(delivery=notice, events=[event])


def mirror(invite, source):
    parent = invite["delivery"]
    facts = {r["name"]: r["raw"] for r in parent["observation"]["fields"]}
    post = delivery("syndication", source=source, tenant="gazette", buyer=parent["profile"]["buyer"],
                    **facts)
    stamp = "2026-05-05T09:30:00Z"
    post["observation"].update(fetched_at=stamp, observed_at=stamp, processed_at=stamp)
    return post


def fixture(n):
    if not 1 <= n <= 26:
        raise ValueError("Unknown example")
    prior, current = {3: ("14", "16"), 8: ("T12", "T15"), 18: ("T0", "T9"),
                      24: ("T3", "T9")}.get(n, ("T8", "T9"))
    ref = "NIT 14" if n == 3 else "Road 08"
    wording = {1: "second invitation", 2: "3rd call", 19: "First call",
               20: "First call", 23: "First call"}.get(n, "Second call")
    title = "Resurfacing" if n == 19 else "Market Road resurfacing"
    year = "2021-22" if n == 23 else "2026-27"
    old_close = "2021-04-19T11:00" if n == 23 else "2026-04-19T11:00"
    if n == 17:
        old_close = "2026-05-12T11:00"
    mapping = [("A", "A")]
    if n == 6:
        mapping = [("A", "A1"), ("A", "A2"), ("B", "B")]
    elif n == 10:
        mapping = [("A", "East"), ("A", "West")]
    elif n == 11:
        mapping = [("A", "AB"), ("B", "AB")]
    elif n == 16:
        mapping = [("B", "B")]
    elif n == 26:
        mapping = [(f"L{x:02}", f"L{x:02}") for x in range(1, 21)]
    old_lots = {a: dict(deadline=old_close, emd=12500) for a, _ in mapping}
    fresh_lots = {b: dict(deadline="2026-05-19T11:00") for _, b in mapping}
    if n == 7:
        for lots, amount in ((old_lots, "40"), (fresh_lots, "55")):
            lots["A"]["extra"] = dict(item="asphalt", quantity=amount, unit="tonnes")
    if n == 10:
        fresh_lots["West"]["deadline"] = "2026-05-22T10:00"
    if n == 13:
        old_lots["A"]["extra"] = dict(prior_closes="2026-04-12T10:00 -> 2026-04-15T11:00")
    if n == 16:
        old_lots["A"] = dict(deadline=old_close, extra=dict(award="Award order AW-18"))
    prior_notice = invitation(prior, ref, "First call", old_lots, fee=500,
                              issued="2021-04-04" if n == 23 else "2026-04-04",
                              year=year, boq=OLD_BOQ if n == 12 else None, title=title,
                              district=None if n == 19 else "Lake")
    clause = (f"Replaces {prior} | {ref} | {year} | First call | " +
              "; ".join(f"Package {a} -> Package {b}" for a, b in mapping))
    new = invitation(current, "Road 09", wording, fresh_lots, issued="2026-05-04",
                     title="Town hall repainting" if n == 20 else title,
                     buyer="water" if n == 23 else "works",
                     division=None if n == 20 else "North",
                     district={5: "Hill", 19: None}.get(n, "Lake"),
                     lineage=None if n in (19, 20, 23) else clause,
                     reason="No bids received" if n == 15 else None, boq=NEW_BOQ if n == 12 else None)
    panel = dict(invitations=[prior_notice, new], current=current, orders=[],
                 as_of="2026-05-08T11:00", known_at="2026-05-09T11:00:00Z")
    if n == 4:
        panel["invitations"].append(invitation("T7", "Road 07", "First call", old_lots,
                                               issued="2026-04-02", division="South"))
    if n == 12:
        panel["files"] = {prior: b64encode(OLD_BOQ).decode(), current: b64encode(NEW_BOQ).decode()}
    if n == 17:
        panel["orders"] = [resolution(prior_notice, issued="2026-04-21", effective="2026-04-22T10:00",
                                      seen="2026-04-23", reason="Reissue approved")]
    if n == 18:
        panel["invitations"].pop(0)
    if n == 20:
        panel["invitations"][0] = invitation(prior, ref, "First call", {"Z": dict(deadline=old_close)},
                                               issued="2026-04-04", title=title, division=None)
    if n in (21, 22):
        panel["lookup"] = current if n == 21 else prior
    if n == 25:
        panel["syndication"] = [mirror(new, source) for source in ("bulletin", "market")]
    if n in (24, 26):
        # The reviewer must first see the evidence-bound IDs. Findings come from a
        # separate manual sample, identified here by printed lot, never list order.
        from .resolver import link_successor
        panel["reviews"] = []
        for edge in link_successor(panel)["edges"]:
            finding = dict(edge=edge["id"], operator="auditor", at="2026-05-07T09:00:00Z")
            if n == 24:
                finding.update(action="revoke", citation="Correction 17 names a different road")
            else:
                finding.update(action="audit", correct=edge["new_lot"] != "L17",
                               citation="Reviewed schedule row " + edge["new_lot"])
            panel["reviews"].append(finding)
    return panel
