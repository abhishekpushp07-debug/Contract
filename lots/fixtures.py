"""Synthetic invitation extracts and cited rows on a reserved test domain."""
from hashlib import sha256

from identity.fixtures import delivery
from .tree import scope


def _event(parent, previous=None, **values):
    name = "order" if previous else "issue"
    source = f"Illustrative {name} for road maintenance"
    return dict(id=name, predecessor=previous, scope=scope(parent),
                issued_on="2026-04-04" if previous else "2026-04-01",
                evidence=dict(url=f"https://board.example/east/{name}.pdf",
                              access="official_link_only", sha256=sha256(source.encode()).hexdigest(),
                              observed_at="2026-04-05T10:00:00Z"), **values)


def _row(label, **facts):
    return dict(label=label, citation=f"Table 1, {label}", **facts)


def _doc(name, role, file, **values):
    return dict(id=name, role=role, url=f"https://board.example/east/{file}",
                access="official_link_only", citation=f"Annex A, {name}", **values)


def _change(lot, before, after):
    return dict(lot=lot, citation=f"Order, row {lot}", predecessor="issue",
                before=before, after=after)


def _panel(units, reference="RD/018", **facts):
    parent = delivery(reference=reference, title="Road maintenance")
    return dict(delivery=parent, events=[_event(parent, add=units, **facts)])


def fixture(n):
    one, two = _row("Lot 1"), _row("Lot 2")
    nit = _doc("notice", "nit", "issue.pdf", shared=True)
    sbd = _doc("terms", "sbd", "conditions.pdf", shared=True)
    groups = [_row(f"Group {i}") for i in range(1, 7)]
    packages = [_row(f"Package BR-07-{i}") for i in (19, 20, 21)]
    extra, amendment = {}, {}
    if n in (1, 5):
        units = [_row("Schedule " + name) for name in (("A", "B") if n == 1 else ("II", "III"))]
    elif n == 2:
        units = [_row("Work serial 03"), _row("Work serial 04")]
    elif n == 3:
        units = [_row("Drain restoration GR-04 near market"), _row("Resurfacing GR-05")]
    elif n in (4, 7):
        units = packages[:2] if n == 4 else packages
    elif n == 6:
        units = [one]
        items = [dict(number=f"{i:02}", description=f"Survey line {i}") for i in range(1, 41)]
        extra["documents"] = [_doc("lines", "boq", "BOQ-Lot-1.xlsx", items=items)]
    elif n == 8:
        units = [one, dict(two, sublots=["A", "B"])]
    elif n == 9:
        units = [dict(groups[1], title="Repair bridge"), dict(groups[2], title="Relay footpath")]
    elif n == 10:
        units = [dict(one, worksites=["Gaya"]), dict(two, worksites=["Patna"])]
    elif n == 11:
        units = [one, two, _row("Lot 3"), _row("Lot 4", estimate=700000)]
    elif n == 12:
        units = [one, dict(two, emd=5000)]
    elif n == 13:
        units = [dict(one, deadline="2026-05-14T15:30"), dict(two, deadline="2026-05-15T15:30")]
    elif n == 14:
        units = [one, two]
        extra["documents"] = [nit, sbd]
    elif n == 15:
        units = [one, two, _row("Lot 3")]
        extra["documents"] = [_doc("rates", "boq", "BOQ-Lot-3.xlsx")]
    elif n == 16:
        units = [one]
        extra["documents"] = [_doc(name, "form", name + ".pdf", lot="1")
                              for name in ("offer", "security", "experience")]
    elif n == 17:
        units = [one, two, _row("Lot 3")]
        extra["combined"] = [dict(lots=["1", "3"], citation="Joint award allowed, clause 4")]
    elif n == 18:
        units = [two, one]
    elif n == 19:
        units = groups
        amendment["targets"] = ["7"]
        amendment["add"] = [_row("Group 7")]
    elif n == 20:
        units = groups
        amendment["targets"] = ["4"]
        amendment["revise"] = [_change("4", dict(status="active"), dict(status="withdrawn"))]
    elif n == 21:
        units = [dict(one, title="Bridge"), dict(two, title="Paving")]
        amendment["targets"] = ["1"]
        amendment["revise"] = [_change("1", dict(title="Bridge"), dict(title="Bridge deck"))]
    elif n == 22:
        units = [dict(one, estimate=10), dict(two, estimate=10)]
        extra.update(estimate=20, expected=["1", "2"])
    elif n == 23:
        units = groups
    elif n == 24:
        units = [_row("Group 01", title="Signs"), _row("Group 02", title="Lighting")]
        extra["documents"] = [nit, sbd, _doc("signs", "boq", "signs.xlsx", lot="01"),
                              _doc("lights", "boq", "lights.xlsx", lot="02")]
    elif n == 25:
        units = [_row(f"Lot {i}", deadline="2026-05-12T10:00") for i in range(1, 4)]
        amendment["targets"] = ["3"]
        amendment["revise"] = [_change("3", dict(deadline="2026-05-12T10:00"),
                                       dict(deadline="2026-05-18T10:00"))]
    elif n == 26:
        units = [_row(f"Package M-{i}") for i in (1, 2, 4, 5)]
        extra["expected"] = [f"M-{i}" for i in range(1, 6)]
    else:
        raise ValueError("Unknown example")
    panel = _panel(units, **extra)
    if amendment:
        panel["events"].append(_event(panel["delivery"], previous="issue", **amendment))
    if n == 24:
        panel["select"] = "02"
    result = dict(panel=panel)
    if n in (6, 23):
        result["sibling"] = _panel([two], reference="RD/019",
                                  documents=[_doc("extra", "boq", "BOQ-Lot-2.xlsx",
                                                  items=[dict(number="01", description="Grading")])])
    return result
