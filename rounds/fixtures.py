"""Fictional registers on reserved domains with same-numbered and zero-padded packages."""
from hashlib import sha256

from identity.fixtures import delivery
from lots import scope


def receipt(url, body, seen):
    return dict(access="official_link_only", url=url, observed_at=seen,
                sha256=sha256(body.encode()).hexdigest())


def invitation(buyer="parks", call="I"):
    notice = delivery(record=buyer + "-" + call, buyer=buyer, tenant=buyer, section=call,
                      title="Footpath repairs", reference="FP-16", round=call, financial_year="2026-27")
    rows = [dict(label="Package " + name, title="Path " + name, citation="Table A, row " + name,
                 deadline="2026-05-20T11:00", opening="2026-05-21T09:00", emd=4000,
                 estimate=80000, status="withdrawn" if name == "8" else "active")
            for name in ("1", "2", "02", "8")]
    base = notice["profile"]["url"]
    schedule = "\n".join(f"{r['label']} | {r['title']} | {r['deadline']} | {r['status']}" for r in rows)
    doc = dict(id="rates", role="boq", lot="2", url=base + "/rates.xlsx",
               access="official_link_only", citation="Annex B, file 2")
    original = dict(id="issue", scope=scope(notice), predecessor=None, issued_on="2026-04-01",
                    evidence=receipt(base + "/schedule.txt", schedule, "2026-04-02T12:00:00Z"),
                    add=rows, expected=["1", "2", "02", "8"], documents=[doc])
    return dict(delivery=notice, events=[original])


def order(invite, action, number="C-4", effective="2026-04-08T10:00"):
    notice = invite["delivery"]
    values = {row["name"]: row["raw"] for row in notice["observation"]["fields"]}
    headers = dict(Order=number, Buyer=notice["profile"]["buyer"], Reference=values["reference"],
                   Year=values["financial_year"], Round=values["round"], Issued="2026-04-07",
                   Effective=effective, Action=action)
    body = "\n".join(k + ": " + v for k, v in headers.items())
    url = notice["profile"]["url"] + "/" + number + ".txt"
    return dict(scope=scope(notice), text=body, processed_at="2026-04-09T12:00:00Z",
                receipt=receipt(url, body, "2026-04-09T10:00:00Z"))


def fixture(n):
    if 4 <= n <= 26:
        return series(n)
    primary = invitation()
    panel = dict(invitations=[primary], as_of="2026-04-10T12:00", known_at="2026-04-11T14:00:00Z")
    if n == 1:
        panel["invitations"].append(invitation("water"))
        stop = order(primary, "Cancel entire NIT")
    elif n == 2:
        stop = order(primary, "Cancel only Package 2")
    elif n == 3:
        stop = order(primary, "Administrative withdrawal of entire NIT", "W-7")
    else:
        raise ValueError("Unknown example")
    panel["orders"] = [stop]
    return panel


def road(record, ref, call, codes, *, issued="2026-09-01", deadline="2026-10-05T11:00",
         clause=None, title="Harbour road repairs", original=False, files=True, length="4 km"):
    """One independent, self-contained delivery and schedule per call."""
    extra = {}
    if clause:
        extra["extra_predecessor"] = clause
    if original:
        extra.update(extra_terms="Three-year maintenance", extra_file_rights="On-site review only")
    notice = delivery(record, buyer="roads", tenant="works", section=record, title=title,
                      kind="detail", reference=ref, round=call, financial_year="2026-27", **extra)
    seen = issued + "T10:00:00Z"
    notice["observation"].update(observed_at=seen, fetched_at=seen, processed_at=seen)
    base = notice["profile"]["url"]
    lots = [dict(label="Package " + code, title="Section " + code, citation="Schedule A, " + code,
                 deadline=deadline, specification=length + " of resurfacing") for code in codes]
    docs = []
    if files:
        docs.append(dict(id="rates-" + record, url=base + "/rates.xlsx", lot=codes[-1], role="boq",
                         access="official_link_only", citation="Appendix B"))
    if original:
        docs.append(dict(id="plan", url=base + "/plan.txt", lot=codes[-1], role="form",
                         access="official_link_only", citation="Appendix C"))
    text = "\n".join([ref, call, *[str(row) for row in lots + docs]])
    issue = dict(id="notice-" + record, scope=scope(notice), issued_on=issued, predecessor=None,
                 expected=list(codes), add=lots, documents=docs,
                 evidence=receipt(base + "/schedule.txt", text, issued + "T10:15:00Z"))
    return dict(delivery=notice, events=[issue])


def resolution(invite, *, number="STOP", action="Cancel entire NIT", reason=None,
               issued="2026-10-05", effective="2026-10-05T13:00", seen="2026-10-06",
               published=None):
    item = order(invite, action, number, effective)
    text = item["text"].replace("Issued: 2026-04-07", "Issued: " + issued)
    if reason:
        text += "\nReason: " + reason
    if published:
        text += "\nPublished: " + published
    item.update(text=text, receipt=receipt(item["receipt"]["url"], text, seen + "T09:00:00Z"),
                processed_at=seen + "T11:00:00Z")
    return item


def sighting(invite, source="gazette"):
    facts = {item["name"]: item["raw"] for item in invite["delivery"]["observation"]["fields"]}
    copy = delivery("post", buyer="roads", tenant="public", source=source, **facts)
    seen = "2026-10-10T08:00:00Z"
    copy["observation"].update(observed_at=seen, fetched_at=seen, processed_at=seen)
    return copy


def series(n):
    partial = n == 20
    codes = ["1", "2", "3", "4", "5"] if partial else ["1", "2"]
    deadline = "2026-11-06T11:00" if n in (19, 26) else "2026-10-05T11:00"
    old = road("initial", "NIT-07", "First call", codes, original=True,
               deadline=deadline, length="10 km")
    panel = dict(invitations=[old], orders=[], as_of="2026-10-20T10:00", known_at="2026-10-21T11:00:00Z")
    if n == 17:
        panel["orders"] = [resolution(old, reason="Administrative grounds.")]
    elif n == 18:
        panel["orders"] = [resolution(old, published="2026-10-06T08:00:00Z"),
                           resolution(old, published="2026-10-06T08:00:00Z", seen="2026-10-07")]
    elif n == 19:
        panel["orders"] = [resolution(old), resolution(old, number="UNDO", action="Revoke cancellation STOP",
                           issued="2026-10-08", effective="2026-10-08T11:00", seen="2026-10-09")]
    if n in (17, 18, 19):
        return panel
    if n != 11:
        panel["orders"].append(resolution(old))
    labels = "Package 2, Package 4" if partial else "Package 2"
    citation = "Replaces NIT-07 | First call | 2026-27 | " + labels
    if n in (4, 6, 21, 22):
        citation = None
    name = "Second Re-Tender" if n == 7 else "Second call"
    ref = "NIT-07" if n == 6 else "NIT 12"
    latest = road("fresh", ref, name, ["2", "4"] if partial else ["2"],
                  issued="2026-10-09", deadline="2026-11-12T11:00", clause=citation,
                  files=n != 12, title="Harbour road surface repairs" if n == 21 else "Harbour road repairs")
    panel["invitations"].append(latest)
    if n == 22:
        another = road("alternate", "NIT-06", "First call", ["2"])
        panel["invitations"].append(another)
    if n == 23:
        panel["sightings"] = [sighting(latest)]
    if n == 25:
        nearby = road("nearby", "NIT 15", "First call", ["2"], issued="2026-10-09",
                      deadline="2026-11-12T11:00", title="Harbour road repairs", length="2 km")
        panel["invitations"].append(nearby)
    return panel
