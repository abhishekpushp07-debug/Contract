"""Small, fictional gazetteer releases and notice fragments for offline replay."""

from copy import deepcopy

ROOT = "state:11"
R = ROOT + "/district:R"
S = ROOT + "/district:S"
V = ROOT + "/village:20"
SCOPE = dict(tenant="demonstration", source="atlas")


def _unit(key, name, parent=None, start="2020-01-01", **extra):
    return dict(key=key, name=name, parent=parent, start=start, evidence="table-1",
                verified=True, **extra)


def _edition(rows, label="A", status="validated", month="07"):
    return dict(**SCOPE, id=label, status=status, evidence="release-" + label,
                published=f"2025-{month}-01", downloaded=f"2025-{month}-14", records=deepcopy(rows))


def _name(form, text, evidence):
    return dict(form=form, text=text, evidence=evidence)


def _claim(raw, kind=None, date="2025-06-01", **extra):
    return dict(raw=raw, kind=kind, date=date, evidence="notice-page-2", **extra)


def fixture(number):
    state = _unit(ROOT, "Northland")
    district = _unit(R, "River", ROOT)
    second = _unit(S, "Stone", ROOT)
    rows, claims = [state, district], []
    release, editions, options = "A", [], {}
    old = "2025-03-31"
    change = "2025-04-01"

    if number == 1:
        state["short"] = "NL"
        rows = [state, _unit("ut:12", "North Lake", short="NL")]
    elif number == 2:
        rows = [state, _unit(ROOT + "/district:101", "Green Bank", ROOT),
                _unit("state:22", "Eastland"),
                _unit("state:22/district:101", "Red Bank", "state:22")]
        claims = [_claim("Green Bank", "district"), _claim("Red Bank", "district")]
    elif number == 3:
        rows += [_unit(ROOT + "/subdistrict:6", "Pier", R)]
        claims = [_claim("Pier", "subdistrict")]
    elif number == 4:
        rows += [_unit(V, "Field", R), _unit(ROOT + "/city:20", "Field", R)]
        claims = [_claim("Field", "village"), _claim("Field", "city")]
    elif number == 5:
        hub = ROOT + "/agglomeration:H"
        rows += [_unit(hub, "River Metro", R), _unit(ROOT + "/municipality:1", "Bank", hub),
                 _unit(ROOT + "/municipality:2", "Port", hub)]
        claims = [_claim("Bank", parent=hub), _claim("Port", parent=hub)]
    elif number == 6:
        claims = [_claim("River", "district")]
    elif number == 7:
        rows += [second, _unit(V, "Islet", R, end=old), _unit(V, "Islet", S, start=change)]
        claims = [_claim("Islet", date=old), _claim("Islet", date=change)]
    elif number == 8:
        rows = [state, _unit(R, "D_old", ROOT, end=old), _unit(R, "D_new", ROOT, start=change)]
        claims = [_claim("D_old", date=old), _claim("D_new", date=change)]
    elif number == 9:
        rows += [_unit(V, "Navapur", R, names=[_name("historical", "Nawapur", "map-1909")])]
        claims = [_claim("Nawapur"), _claim("Navapur")]
    elif number == 10:
        district.update(name="Farid", names=[_name("hi", "फ़रीद", "hindi-list")])
        claims = [_claim("फ़रीद", "district")]
    elif number == 11:
        district.update(name="Darbhanga", names=[
            _name("transliteration", "Darbhanga", "table-latin-1"),
            _name("transliteration", "Darbhanga", "table-latin-2"),
            _name("transliteration", "Darbhāngā", "table-latin-3")])
        claims = [_claim("Darbhanga", "district")]
    elif number == 12:
        successor = ROOT + "/village:9"
        rows += [_unit(ROOT + "/village:7", "Jetty", R, end=old, successors=[successor]),
                 _unit(successor, "Jetty", R, start=change)]
        claims = [_claim("Jetty", date=old), _claim("Jetty", date=change)]
    elif number in (13, 23):
        rows += [second, _unit(V, "Rampur", R), _unit(ROOT + "/village:21", "Rampur", S)]
        if number == 13:
            rows += [_unit(ROOT + "/district:T", "Coast", ROOT),
                     _unit(ROOT + "/village:22", "Rampur", ROOT + "/district:T")]
        claims = [_claim("Rampur", "village")]
        if number == 23:
            claims += [_claim("Rampur", "village", district="River"),
                       _claim("Rampur", "village", district="Stone")]
    elif number == 14:
        rows += [_unit(ROOT + "/block:B", "Bell", R), _unit(ROOT + "/municipality:M", "Bell", R)]
        claims = [_claim("Bell"), _claim("Bell", "block"), _claim("Bell", "municipality")]
    elif number == 15:
        rows += [_unit(ROOT + "/city:C", "River", R)]
        claims = [_claim("River", "district")]
        claims[0]["evidence"] = "notice-boundary"
    elif number in (16, 17):
        rows += [_unit(V, "Islet", ROOT + "/district:D9" if number == 16 else None)]
        claims = [_claim("Islet", "village")]
    elif number == 18:
        rows += [_unit(ROOT + "/block:11", "Low Bank", R), _unit(ROOT + "/town:11", "High Bank", R)]
        claims = [_claim("Low Bank"), _claim("High Bank")]
    elif number == 19:
        editions = [_edition(rows)]
        rows += [_unit(ROOT + "/subdivision:E", "Eastern Division", R),
                 _unit(ROOT + "/subdivision:W", "Western Division", R)]
    elif number == 20:
        old_body = ROOT + "/municipality:M"
        bodies = [ROOT + "/municipality:M1", ROOT + "/municipality:M2"]
        ward = ROOT + "/ward:W"
        rows += [_unit(old_body, "Lakeside", R), _unit(ward, "Harbour", old_body)]
        editions = [_edition(rows)]
        rows[-2].update(end=old, successors=bodies)
        rows[-1]["end"] = old
        rows += [_unit(bodies[0], "East Lake", R, start=change),
                 _unit(bodies[1], "West Lake", R, start=change),
                 _unit(ward, "Harbour", bodies[1], start=change)]
        claims = [_claim("Harbour", "ward", date=old), _claim("Harbour", "ward", date=change)]
    elif number == 21:
        editions = [_edition(rows)]
        district["name"] = "Corrected River"
        options["pin"] = "A"
        claims = [_claim("River", "district")]
    elif number == 22:
        district["name"] = "Darbhanga"
        rows += [_unit(ROOT + "/city:3", "Darbhanga", R), _unit(V, "Darwan", R),
                 _unit(ROOT + "/town:2", "Darpur", R, end=old)]
        claims = [_claim("Dar", mode="suggest")]
    elif number == 24:
        release = "r5"
        rows += [_unit(V, "Field", R)]
        claims = [_claim("Field", "village", parent=R)]
    elif number == 25:
        rows += [_unit(ROOT + "/city:C", "Port", R)]
        claims = [_claim("River", "district")]
    elif number == 26:
        release = "r6"
        editions = [_edition(rows, release)]
        district["names"] = [_name("historical", "River Street 12", "faulty-table")]
        editions.append(_edition(rows, "r7", "withdrawn", "08"))
        options["pin"] = "r6"
        claims = [_claim("  River Street 12  ", "district"), _claim("River", "district")]
    else:
        raise ValueError("Unknown example")

    if not editions:
        editions.append(_edition(rows, release))
    elif number != 26:
        editions.append(_edition(rows, "B", month="08"))
    for i, claim in enumerate(claims):
        claim["id"] = f"site-{i}"
    return dict(**SCOPE, releases=editions, queries=claims, **options)
