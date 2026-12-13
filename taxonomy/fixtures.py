"""Small synthetic orders and independently reviewed example labels."""
from base64 import b64encode
from html import escape

from sources.onboarding import evaluate


def example_detail(title, *rows, identifier="B-07", tenant="central", selector="orders",
                   date="2026-04-12"):
    """Build one example in the same offline detail grammar as a caller."""
    scope = dict(buyer="borough", source_id="purchases", tenant=tenant, selector=selector)
    url = "https://borough.example/" + tenant + "/detail"
    route = dict(scope, url=url)
    citation = dict(kind="official", source="Borough register section 3",
                    observed_at="2026-03-28T08:00:00Z")
    identity = dict(candidates=[dict(route, display_name="Borough purchase register")],
                    links=[dict(route, evidence=citation)])
    cells = [("Tender ID", identifier), ("Title", title), *rows]
    body = "<table>" + "".join(f"<tr><th>{escape(label)}</th><td>{escape(raw)}</td></tr>"
                              for label, raw in cells) + "</table>"
    source = evaluate(identity)["profiles"][0]["source_key"]
    capture = dict(source_key=source, url=url, body_b64=b64encode(body.encode()).decode(),
                   mime="text/html", observed_at=date + "T10:15:00Z",
                   fetched_at=date + "T10:15:01Z", processed_at=date + "T10:15:03Z")
    return dict(request=dict(scope, operation="detail", official_id=identifier),
                identity=identity, capture=capture)


def _record(title, *rows, **kwargs):
    return dict(detail=example_detail(title, *rows, **kwargs))


def _alias(record, label, category, **extra):
    detail = record["detail"]
    return dict(source_key=detail["capture"]["source_key"], selector=detail["request"]["selector"],
                label=label, category=category, review="Category register entry 16", **extra)


_ORG = "Issuing Organization"
_CAT = "Procurement Category"
_MAIN = "Principal Scope"
_EXAMPLES = {
    3: ("Construction of road plus drainage",),
    4: ("Supply-only generator sets",),
    5: ("Architectural design contract for construction of a municipal building",),
    6: ("Supply and install solar panels",),
    7: ("Design services", (_CAT, "Services")),
    8: ("Switch room package", ("Schedule", "SITC of generator sets")),
    9: ("Laptop purchase", (_ORG, "Road Department")),
    10: ("नाली निर्माण", ("Schedule", "Drain construction")),
    11: ("Laptop purchase", (_CAT, "General Supply")),
    12: ("Drainage works", (_MAIN, "Road renewal"), ("Secondary Scope", "Drainage works")),
    13: ("Road renewal", (_MAIN, "Road renewal"), ("Schedule", "Culvert construction")),
    14: ("Water programme", (_ORG, "Water Board"), ("Item list p9", "Pump supply")),
    15: ("Requests buses", (_ORG, "Education Department")),
    16: ("Invitation for bids",),
    17: ("Sewer construction",),
    19: ("New package", (_CAT, "QXFR")),
    23: ("Road repair", ("Schedule", "Drain construction")),
    24: ("Road renewal", ("Schedule", "Drainage works"), ("Item list p2", "Drainage works")),
}


def fixture(n):
    if n in _EXAMPLES:
        data = dict(records=[_record(*_EXAMPLES[n])])
        if n == 17:
            data.update(compare_t2=True, version="T3")
        return data
    if n == 1:
        return dict(records=[_record(title, (_ORG, "Road Department"), identifier=f"RB-{i}")
                             for i, title in enumerate(("Steel supply", "Road repair", "Design services"))])
    if n == 2:
        local, other = [_record("Minor package", (_CAT, "Civil Miscellaneous"), tenant=name)
                        for name in ("central", "south")]
        return dict(records=[local, other], aliases=[_alias(local, "Civil Miscellaneous", "civil")])
    if n == 18:
        return dict(records=[_record(title, identifier=f"W-{i}") for i, title in enumerate(
                        ("Water works", "Potable water works", "Sewer works"))],
                    version="T3", compare_t2=True, split_review=dict(
                        parent="water", children=["potable", "sewer"], citation="Revision minutes 3.2"))
    if n == 20:
        return dict(records=[dict(_record("Steel supply", identifier=f"G-{i:02}"),
                                  review=dict(citation=f"Sample sheet row {i + 1}",
                                              labels=["steel" if i < 18 else "works"]))
                             for i in range(20)])
    if n == 21:
        return dict(records=[dict(_record(title, identifier=f"D-{i}"),
                                  review=dict(citation=f"Drilling audit line {i + 1}", labels=["drilling"]))
                             for i, title in enumerate(("Borewell drilling", "Well drilling works",
                                                        "Ground programme", "Deep aquifer package"))])
    if n == 22:
        return dict(records=[dict(previous=example_detail("Pump supply", date="2026-04-01"),
                                  detail=example_detail("Pump supply", ("Amendment", "Pump installation")))])
    if n == 25:
        return dict(records=[_record(title, identifier=f"R-{i}") for i, title in enumerate(
            ("Road renewal with drainage", "Road repair", "Drain construction"))],
                    query=["road", "drainage"])
    if n == 26:
        order = _record("Depot package", (_CAT, "Plant class E"))
        unrelated = _record("Steel supply", (_CAT, "Goods"), identifier="B-08")
        alias = _alias(order, "Plant class E", "electrical", revoked_by="Correction 9")
        return dict(records=[order, unrelated], aliases=[alias])
    raise ValueError("Missing example")
