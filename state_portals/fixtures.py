"""Small synthetic state registers for reproducible examples."""
from base64 import b64encode
from hashlib import sha256
from html import escape

from sources.onboarding import evaluate


def citation(tenant):
    return dict(kind="official", source=f"{tenant.title()} procurement directory and field guide",
                observed_at="2026-06-05T10:00:00Z")


def portal(tenant="delta", environment="production", **rules):
    scope = dict(buyer="council", source_id="works", tenant=tenant, selector="public")
    url = f"https://{tenant}.example/notices"
    candidate = dict(scope, url=url)
    identity = dict(candidates=[dict(candidate, display_name="Works Board")],
                    links=[dict(candidate, evidence=citation(tenant))])
    return dict(environment=environment, identity=identity,
                rules=dict(evidence=citation(tenant), **rules), pages=[])


def sample(site, headers=(), records=(("0042", "Lake repairs"),), *, section="listing",
           at="2026-06-07T10:00:00Z", bilingual=False, **metadata):
    profile, = evaluate(site["identity"])["profiles"]
    request = {k: profile[k] for k in ("buyer", "source_id", "tenant", "selector")}
    request["operation"] = "listing"
    if section == "detail":
        request.update(operation="detail", official_id=records[0][0])
    base = ("निविदा संख्या", "शीर्षक") if bilingual else ("Tender ID", "Title")
    labels = base + tuple(headers)
    head = "".join(f"<th>{escape(label)}</th>" for label in labels)
    body = "".join("<tr>" + "".join(f"<td>{v}</td>" for v in row) + "</tr>" for row in records)
    html = f"<table><tr>{head}</tr>{body}</table>".encode()
    capture = dict(source_key=profile["source_key"], url=profile["url"], mime="text/html",
                   observed_at=at, fetched_at=at, processed_at=at,
                   body_b64=b64encode(html).decode(), sha256=sha256(html).hexdigest())
    item = dict(request=request, capture=capture, section=section, **metadata)
    site["pages"].append(item)
    return item


def bundle(*sites):
    return dict(layout="state-register", portals=list(sites))


def fixture(n):
    settings = {
        5: dict(district_role="buyer"), 6: dict(default_status="active"), 8: dict(first_page=0),
        16: dict(bilingual="hi-en"), 18: dict(city_role="office"),
        21: dict(archive_route="unavailable"), 22: dict(mirror_url="https://dept.example/notices"),
        23: dict(refresh_minutes=30), 24: dict(archive_route="public"), 26: dict(outcomes="unavailable"),
    }
    site = portal(**settings.get(n, {}))
    fields = {
        5: {"District": "North Coast"}, 6: {"Status": "active"}, 9: {"NIT": "W-18/26"},
        13: {"Tender Fee": "800", "Processing Fee": "12.50"},
        14: {"EMD": "1450", "EMD Exemption": "  Only with a valid cooperative certificate  "},
        15: {"Estimate (lakh)": "2.75"}, 17: {"Deadline": "13-08-2026"},
        18: {"City": "Harbour"}, 19: {"Town 1": "Hillside", "Quantity 1": "12",
                                      "Town 2": "Jetty", "Quantity 2": "4"},
        20: {"Drawings": "Login required"},
    }
    if n in fields:
        sample(site, fields[n], [("0042", "Lake repairs", *fields[n].values())])
    elif n in (2, 3, 23):
        other = {2: portal("test", "test"), 3: portal("upland"),
                 23: portal("upland", refresh_minutes=90)}[n]
        for s in (site, other):
            sample(s, ["Authority"], [("0042", "Lake repairs", "07")])
        return bundle(site, other)
    elif n == 4:
        sample(site, ["Authority", "Division"],
               [("0042", "Lake repairs", "07", "01"), ("0043", "River survey", "07", "02")])
    elif n == 7:
        sample(site, filter="Works")
        sample(site, records=[("0042", "Lake repairs"), ("0043", "Survey")], filter="Services")
    elif n == 8:
        sample(site, ["Page", "Last Page"], [("0042", "Lake repairs", "0", "1")])
        sample(site, ["Page", "Last Page"], [("0043", "Survey", "1", "1")])
    elif n == 10:
        sample(site, ["NIT", "Lot"], [("0042", "Lake repairs", "W-18/" + i, i)
                                      for i in ("1", "2", "3")])
    elif n in (11, 25):
        sample(site, ["Lot", "Deadline"], [("0042", "Lake repairs", i, "01-08-2026")
                                           for i in ("1", "2")])
        sample(site, ["Lot", "Corrigendum", "Deadline"],
               [("0042", "Lake repairs", "2", "EXT-7", "08-08-2026")],
               section="corrigenda", at="2026-06-09T11:00:00Z")
    elif n == 12:
        sample(site)
        links = '<a href="/annex.pdf">Annexure</a><a href="/other.pdf">Other</a>'
        sample(site, ["Documents"], [("0042", "Lake repairs", links)], section="detail",
               authorized_documents=["https://delta.example/annex.pdf"])
    elif n == 16:
        sample(site, records=[("0042", "झील की मरम्मत")], bilingual=True)
    elif n == 24:
        sample(site, ["Status"], [("0042", "Lake repairs", "active")],
               section="history", at="2026-06-06T11:22:00Z")
        sample(site, ["Status"], [("0042", "Lake repairs", "closed")], section="closed")
    elif n in (1, 21, 22, 26):
        sample(site)
    else:
        raise ValueError("Unknown register example")
    return bundle(site)
