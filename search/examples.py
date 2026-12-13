"""Invented lots for local search checks. No capture or real identifiers needed."""
from geocoder.examples import BR, G_CITY, area, panel, unit
from indexing.examples import find, row


def notice(key, title="Road repairs", reference=None, lot="A", labels=(), sites=(), **changes):
    categories = [dict(lot=lot, category=c, citation=f"Schedule {lot} item {i}")
                  for i, c in enumerate(labels, 1)]
    locations = [dict(lot=lot, role="worksite", key=place, citation=f"Route {lot} point {i}")
                 for i, place in enumerate(sites, 1)]
    values = dict(tender_id=key, lot=lot, title=title, reference=reference or "Order/" + key,
                  categories=categories, locations=locations, deadline="2026-05-30T12:00",
                  lifecycle="closed", citation=f"Register {key} schedule {lot}")
    return row(**dict(values, **changes))


def _location(reference, title, **fields):
    data = panel(unit("A", title=title, **fields), reference=reference, title=title)
    event = data["invitation"]["events"][0]
    lot = notice(event["scope"]["tender_id"], title, reference, buyer="civil",
                 source_id="board", selector="east", citation=event["add"][0]["citation"])
    return lot, data


def _request(*lots, **filters):
    return dict(filters=find(lots[0], revisions=list(lots), **filters))


def _geography(pairs, **options):
    lots, panels = zip(*pairs)
    return _request(*lots, geography=list(panels), **options)


def _district():
    pairs = []
    for code, (name, parent) in enumerate((
            ("North", "Delta"), ("East", "Delta"), ("Lake", "Delta"), ("Lake", "Harbour")), 1):
        lot, data = _location(f"R/{code}", "Jetty repairs",
                              work_location=f"Village {name}, District {parent}")
        district = BR + "/district:D"
        neighbour = BR + "/district:N"
        data["atlas"]["releases"][0]["records"].extend([
            area(district, "Delta", BR), area(neighbour, "Harbour", BR),
            area(BR + "/village:X", "North", district),
            area(BR + "/village:Y", "East", district),
            area(BR + "/village:Z", "Lake", district),
            area(BR + "/village:V", "Lake", neighbour)])
        pairs.append((lot, data))
    return _geography(pairs, district=BR + "/district:D")


def fixture(n):
    if n == 1:
        return _request(notice("A", "General repairs 55", "NIT/55"),
                        notice("B", "Lot paving", "NIT/55-3"), q="NIT/55-3")
    if n == 2:
        return _request(notice("A", "Road lighting and other repairs"),
                        notice("B", "Approach road repairs"), q='"road repairs"')
    if n == 3:
        return _request(notice("A", "Supply of potable water", labels=["potable"]),
                        notice("B", "Drainage construction", labels=["drainage"]),
                        notice("C", "Sewer treatment", labels=["sewer"]), q="नाली")
    if n == 4:
        return _request(notice("A", reference="NIT-76"), q="N.I.T. 76")
    if n == 5:
        return _geography([
            _location("ST/1", "Gaya office supplies", buyer_office="City Patna"),
            _location("ST/2", "Project repairs", work_location="City Gaya", buyer_office="City Patna")
        ], q="Gaya Patna")
    if n == 6:
        return _request(notice("A", "Rampur lighting", sites=["state:BR/district:D"]),
                        notice("B", "Rampur lighting", sites=["state:UP/district:D"]), state="BR")
    if n == 7:
        return _district()
    if n == 8:
        return _geography([
            _location("CT/1", "District offices", work_district="Gaya"),
            _location("CT/2", "Street lighting", work_location="City Gaya")
        ], city=G_CITY)
    if n == 9:
        return _request(notice("X", "Civil tender paving", labels=["civil"]),
                        notice("X", "Civil tender wiring", lot="B", labels=["electrical"]),
                        category="electrical")
    if n == 10:
        return _request(notice("A", deadline="2026-05-30T14:00"),
                        notice("B", deadline="2026-05-30T14:59"),
                        notice("C", deadline="2026-05-30T15:00"),
                        close_from="2026-05-30T14:00", close_before="2026-05-30T15:00")
    if n in (11, 12, 17):
        values = [notice("A", estimate_inr=4900000), notice("B", estimate_inr=5100000),
                  notice("C", estimate_inr=None)]
        if n == 17:
            return dict(_request(*values, include_unknown=False), reload=True)
        options = dict(max_inr=5000000)
        if n == 12:
            options.update(min_inr=100000, include_unknown=True)
        return _request(*values, **options)
    if n == 13:
        files = [dict(document="Spec-3", role="SBD", access="link_only"),
                 dict(document="List-1", role="BOQ", access="downloadable")]
        return _request(notice("A", documents=files), role="SBD")
    if n == 14:
        return _request(notice("X", "Road crossing A and B", sites=[
            BR + "/district:A", BR + "/district:B"]), state="BR")
    if n == 15:
        return _request(notice("A", observed_at="2026-06-01T08:30:00Z", deadline="2026-06-01T13:00"),
                        notice("C3", revision=3, deadline="2026-06-01T13:00", extra=dict(
                            material_amended_at="2026-06-01T04:00:00Z", amendment_citation="Change C3 page 2")),
                        as_of="2026-06-01T09:00:00Z", q="repairs")
    if n == 16:
        return _request(notice("A", "Closed municipal paving notice"),
                        notice("B", "Municipal paving", lifecycle="open",
                               deadline="2026-06-15T11:00"), q="municipal")
    if n in (18, 19):
        publication = dict(local="2026-05-08T12:00", basis="Asia/Kolkata")
        tied = [notice(k, publication=publication) for k in ("D", "B", "C", "A")]
        tied[1]["publication"] = dict(publication, local="2026-05-08T12:01")
        tied[3]["publication"] = dict(publication, local="2026-05-08T12:02")
        data = _request(*tied, q="road", limit=2)
        inserted = [notice("New", publication=dict(publication, local="2026-05-09T12:00"))]
        return dict(data, before_next=inserted if n == 19 else [])
    if n == 20:
        pages = [dict(page=4, text="Please quote installation charges separately."),
                 dict(page=5, text="Provide 8 copper elbows for each outlet.")]
        return _request(notice("A", "Plumbing works", documents=[
            dict(document="Bill-v1", role="BOQ", access="index_text", pages=pages)]),
            q='"copper elbows"')
    if n == 21:
        return dict(_request(notice("A", "Road repairs"), notice("B", "Steel supply")),
                    benchmark=dict(queries=["road", "bridge", "steel", "supply", "repairs", "roof"]))
    if n == 22:
        candidates = ["Canal lining", "Canal repairs", "Canal survey", "Canal widening",
                      "Office supplies near Canal Road", "Canal desilting"]
        return dict(_request(*(notice(chr(65 + i), title) for i, title in enumerate(candidates)),
                             q="canal", limit=5),
                    benchmark=dict(relevant=["A", "B", "C", "D", "F"]))
    if n == 23:
        known = [dict(tender_id=f"T{i}", reference=f"NIT-{i}") for i in range(101, 111)]
        docs = [notice(x["tender_id"], reference=x["reference"]) for x in known]
        docs[-1]["reference"] = None
        return dict(_request(*docs, limit=5), benchmark=dict(identifiers=known))
    if n == 24:
        return _request(notice("A", reference="NIT-117"), notice("B", reference="NIT-137"),
                        q="NIT-111", approximate=True)
    if n == 25:
        return _request(notice("A"), q="repairs", profile="r3")
    if n == 26:
        return _request(notice("A", labels=["civil", "electrical"]),
                        notice("A", lot="B", labels=["electrical"]), notice("B", labels=["road"]))
    raise ValueError("Unknown search example")
