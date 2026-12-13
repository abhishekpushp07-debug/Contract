"""Synthetic register extracts with exact linked actions on reserved hosts."""
from amendments.fixtures import pages, row
from budget.model import digest
from identity.model import encode
from linking import parent_key
from linking.fixtures import invitation, request


def order(source, lots, action, *, native="C-18", day="2026-05-18", effective=None,
          seen="2026-05-18T14:07:00Z", citation="Issuer order, page 1", published="",
          visible="", portal=None, **payload):
    body = dict(action=action, effective_at=effective or day, **payload)
    return request(source, lots, native=native, issued_on=day, observed_at=seen,
                   payload=body, citation=citation, published=published, visible=visible,
                   portal=portal)["amendment"]


def _files(issue, names):
    issue["documents"] = []
    for role, lot in names:
        name = role + ("-" + lot if lot else "")
        suffix = ".xlsx" if role == "boq" else ".pdf"
        scope = dict(lot=lot) if lot else dict(shared=True)
        issue["documents"].append(dict(id=name, role=role, citation="Register annex " + name,
                                      url="https://board.example/files/" + name + suffix,
                                      access="official_link_only", **scope))
    issue["evidence"]["sha256"] = digest([issue["add"], issue["documents"]])


def fixture(n):
    units = ["1", "2", "02"] if n == 3 else ["A", "B", "C"]
    notice = invitation("NIT-5" if n == 4 else "Canal-9", units,
                        division="R" if n == 4 else None, financial_year="2026-27")
    issue = notice["events"][0]
    if n == 3:
        for item in issue["add"]:
            item["label"] = item["label"].replace("Lot", "Package")
        issue["evidence"]["sha256"] = digest(issue["add"])
    if n == 11:
        _files(issue, [("boq", "A"), ("boq", "B"), ("nit", None)])
    if n in (14, 15, 18):
        _files(issue, [("nit", None), ("sbd", None), ("boq", "B")])
    parent = parent_key(notice)
    panel = dict(candidates=[notice], as_of="2026-05-18T20:00", known_at="2026-05-18T16:00:00Z")
    if n == 4:
        panel["candidates"].insert(0, invitation("NIT-5", units, division="S", financial_year="2026-27"))
    targets = ["2"] if n == 3 else (["B"] if n in (10, 11, 12, 13, 14, 24, 25) else units)
    action = {1: "Bid opening postponed", 2: "Bidder K withdraws offer",
              3: "Cancel only Package 2", 7: "Administrative withdrawal of entire NIT",
              8: "Supplier A withdraws during evaluation",
              9: "Corrigendum 3 hereby cancelled"}.get(n, "Cancel only Lot B" if targets == ["B"]
                                                      else "Cancel entire NIT")
    native = f"Order-{n}"
    options = dict(native=native)
    if n in (1, 20):
        options.update(citation="Signed order, page 1, clause 3")
    if n in (5, 22):
        options.update(published="2026-05-18T11:20:00Z")
    if n == 6:
        options.update(effective="2026-05-19T10:00")
    if n == 13:
        panel["reminders"] = [dict(parent=parent, lot=lot, id="remind-" + lot) for lot in ("B", "A")]
    if n == 14:
        panel["watches"] = [dict(parent=parent, lot="B", id="watch-42")]
    if n == 16:
        options.update(reason=dict(page=2, excerpt="Administrative grounds."))
    if n == 20:
        listing = row("Canal-9", lot="A", body=encode(dict(status="Active", parent=parent)))
        panel["listings"] = pages("notices", [[listing]], at="2026-05-18T14:15:00Z")
    if n == 21:
        panel["cutoff"] = "2026-05-18T13:00:00Z"
        options.update(published="2026-05-18T12:40:00Z", visible="2026-05-18T12:45:00Z")
    if n == 23:
        options.update(visible="2026-05-18T14:05:00Z")
    if n in (21, 23):
        panel["alerts"] = [dict(order=native, at="2026-05-18T14:11:00Z",
                                citation="Private alert log, row 8")]
    if n == 26:
        options.update(case="17", citation="Case 17, signed cancellation, page 1")
    primary = order(notice, targets, action, **options)
    panel["orders"] = [primary]
    if n == 18:
        panel.update(as_of="2026-08-09T10:00", known_at="2026-08-09T08:00:00Z")
        panel["orders"].append(order(notice, targets, action, seen="2026-08-09T04:00:00Z", **options))
    if n in (19, 25):
        panel["orders"].append(order(notice, targets, "Revoke cancellation " + native,
                                     native="Reinstate-7", seen="2026-05-19T11:00:00Z",
                                     day="2026-05-19", reason=dict(page=1, excerpt="Approval restored.")))
        panel.update(as_of="2026-05-19T17:00", known_at="2026-05-19T12:00:00Z")
    if n == 22:
        panel["echoes"] = []
        for source in ("gazette", "district"):
            echo = order(notice, targets, action, portal=source, **options)
            capture, = echo["discovery"]["scans"][0]["current"]
            panel["echoes"].append(dict(order=native, capture=capture, citation="Reprint in " + source))
    return panel
