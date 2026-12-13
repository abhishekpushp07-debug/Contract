"""Synthetic local editions and reviewed extracts. All identifiers are illustrative."""
from hashlib import sha256

from identity.fixtures import delivery
from identity.model import encode
from lots import scope
from site_roles.fixtures import feature, unit

BR, DL = "state:BR", "ut:DL"
DB, GY, PT, SH = [f"{BR}/district:{k}" for k in ("DB", "GY", "PT", "SH")]
D_CITY, P_CITY, G_CITY = [f"{BR}/city:{k}" for k in ("DB", "PT", "GY")]
NEW, ND = "ut:DL/city:NEW", "ut:DL/district:ND"


def area(key, name, parent=None, **extra):
    return dict(key=key, name=name, parent=parent, verified=True, start="2020-01-01",
                evidence="map-" + key.replace("/", "-").replace(":", "-"), **extra)


def atlas(tenant="east"):
    records = [area(BR, "Bihar"), area(DL, "Delhi"),
               area(DB, "Darbhanga", BR, names=[
                   dict(text="दरभंगा", form="hi", evidence="table-hi"),
                   dict(text="Darbahnga", form="transliteration", evidence="spelling-review")]),
               area(GY, "Gaya", BR), area(PT, "Patna", BR), area(SH, "Saharsa", BR),
               area(ND, "Central Delhi", DL), area(NEW, "New Delhi", ND),
               area(P_CITY, "Patna", PT), area(D_CITY, "Darbhanga", DB), area(G_CITY, "Gaya", GY),
               area(BR + "/block:BH", "Baheri", DB),
               area(BR + "/village:01", "Rampur", DB), area(BR + "/village:02", "Rampur", GY)]
    source = dict(tenant=tenant, source="local-atlas")
    edition = dict(**source, id="edition-1", published="2026-01-05", downloaded="2026-01-09",
                   status="validated", evidence="atlas-review", records=records)
    return dict(**source, releases=[edition])


def receipt(data, name, tenant="east"):
    return dict(url=f"https://board.example/{tenant}/{name}.txt", access="official_link_only",
                sha256=sha256(encode(data).encode()).hexdigest(), observed_at="2026-05-10T11:00:00Z")


def panel(*units, reference="NIT-04", tenant="east", buyer="civil", title="Works notice"):
    notice = delivery(title=title, reference=reference, tenant=tenant, buyer=buyer)
    issue = dict(id="issue", scope=scope(notice), predecessor=None, issued_on="2026-04-01",
                 add=list(units), evidence=receipt(units, "schedule", tenant))
    return dict(invitation=dict(delivery=notice, events=[issue]), atlas=atlas(tenant))


def page(field, raw, number, lot="01"):
    return dict(lot=lot, field=field, raw=raw, event="issue", page=number)


def query(place, role="site"):
    return dict(place=place, role=role)


def fixture(n):
    office = "City Patna"
    if n == 1:
        return panel(unit(buyer_office=office, work_district="Darbhanga"))
    if n == 2:
        clause = "Clause 1: Worksite: Block Baheri, District Darbhanga"
        return dict(panel(unit(title="Road works", buyer_office=office, nit_clause=clause)),
                    pages=[page("nit_clause", clause, 3)])
    if n == 3:
        return dict(panel(unit(consignee_address="Consignee Store, City Gaya", meeting_venue=office)),
                    features=[feature("building", "Consignee Store", G_CITY)])
    if n == 4:
        data = panel(unit(title="Road from A to B", road_corridor="A -> B", buyer_office=office))
        data["atlas"]["releases"][0]["records"].extend([
            area(BR + "/town:A", "A", PT), area(BR + "/town:B", "B", DB)])
        return data
    if n == 5:
        return panel(unit("A", work_district="Darbhanga"), unit("B", work_district="Patna"))
    if n == 6:
        return panel(unit(title="Pipeline crossing", sites=["District Darbhanga", "District Saharsa"]))
    if n == 7:
        return panel(unit(title="Statewide rate contract", sites=["State Bihar"]))
    if n == 8:
        return panel(unit(sites=["State Bihar"], bidder_scope="All India"))
    if n == 9:
        return panel(unit(title="Gaya project", meeting_venue=office, work_district="Gaya"))
    if n == 10:
        return panel(unit(title="Treasury payment", payment_office="UT Delhi"))
    if n == 11:
        return dict(panel(unit(nit_clause="Clause 2: Worksite: City Gaya", work_pin="800001")),
                    pins=[dict(pin="800001", target=P_CITY, start="2020-01-01",
                               verified=True, evidence="Postal desk review 8")])
    if n == 12:
        return panel(unit(sites=["City New Delhi, District Patna"]))
    if n == 13:
        return dict(panel(unit(sites=["Darbhanga House in New Delhi"])),
                    features=[feature("building", "Darbhanga House", NEW)])
    if n == 14:
        return panel(unit(sites=["Village Rampur"]))
    if n == 15:
        return dict(panel(unit(title="Road construction", work_district="Darbhanga")),
                    queries=[query(DB), query(D_CITY)])
    if n == 16:
        return panel(unit(sites=["District  Darbahnga, State Bihar"]))
    if n == 17:
        return panel(unit(sites=["District दरभंगा", "District Darbhanga"]))
    if n == 18:
        return dict(panel(unit(sites=["District Gaya", "District Saharsa"])),
                    pages=[page("worksites", "District Gaya", 2), page("worksites", "District Saharsa", 4)])
    if n == 19:
        data = panel(unit(title="Public works at District A", boq_site="District B"))
        data["atlas"]["releases"][0]["records"].extend([
            area(BR + "/district:A", "A", BR), area(BR + "/district:B", "B", BR)])
        return data
    if n == 20:
        return panel(unit("A", sites=["District Darbhanga"], work_key=DB),
                     unit("B", work_guess="Saharsa"))
    if n == 21:
        return dict(panel(unit(work_location="Village Rampur")), queries=[query(D_CITY)])
    if n == 22:
        return dict(panel(unit(buyer_office="Darbhanga House in New Delhi", work_location="City Gaya")),
                    features=[feature("building", "Darbhanga House", NEW)],
                    queries=[query(G_CITY), query(D_CITY), query(NEW)])
    if n == 23:
        original = ["District Darbhanga"]
        data = panel(unit(sites=original))
        data["features"] = [feature("building", "Gaya Depot", G_CITY)]
        first, = data["invitation"]["events"]
        change = dict(lot="01", predecessor="issue", citation="Corrigendum page 1, new depot",
                      before=dict(worksites=original), after=dict(worksites=[*original, "Gaya Depot"]))
        data["invitation"]["events"].append(dict(
            id="addendum", scope=first["scope"], predecessor="issue", issued_on="2026-05-09",
            targets=["01"], revise=[change], evidence=receipt(change, "addendum")))
        return data
    if n == 24:
        return dict(panel(unit("A", work_district="Darbhanga"),
                          unit("B", consignee_address="District Darbhanga"),
                          unit("C", buyer_office="District Darbhanga")),
                    queries=[query(DB), query(DB, "worksite"), query(DB, "delivery")])
    if n == 25:
        return dict(panel(unit(buyer_office=office, work_location="City Gaya")),
                    queries=[query(P_CITY, "issuer"), query(P_CITY), query(G_CITY)])
    if n == 26:
        return dict(panel(*(unit(str(i), work_district="Darbhanga" if i <= 8 else "Unrecorded")
                            for i in range(1, 11))),
                    truth=[dict(lot=str(i), district=DB, citation=f"District field review, row {i}")
                           for i in range(1, 11)])
    raise ValueError("Unknown example")
