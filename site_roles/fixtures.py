"""Invented invitation extracts, addresses, jurisdictions and review citations."""
from base64 import b64encode
from hashlib import sha256

from detail.fixtures import table
from identity.fixtures import delivery
from identity.model import encode
from lots import scope


def region(key, kind, label, parent=None, **extra):
    row = dict(key=key, kind=kind, label=label, parent=parent, start="2020-01-01",
               verified=True, evidence=f"Sample atlas, {key}")
    if kind == "district":
        row["state_code"] = parent
    return dict(row, **extra)


def feature(kind, label, target, **extra):
    row = dict(kind=kind, label=label, target=target, start="2025-05-01", verified=True,
               evidence=f"Illustrative {kind} register, {label}")
    return dict(row, **extra)


def unit(local="01", *, sites=None, title=None, **extra):
    source = "NIT" if "nit_clause" in extra else "Works schedule"
    row = dict(label="Lot " + local, citation=f"{source}, row {local}")
    if sites:
        row["worksites"] = sites
    if title:
        row["title"] = title
    if extra:
        row["extra"] = extra
    return row


def panel(*units):
    notice = delivery(title="Facility improvements", reference="CIV/043", portal_id="VX-58")
    source = dict(url="https://board.example/east/schedule.txt", access="official_link_only",
                  sha256=sha256(encode(units).encode()).hexdigest(), observed_at="2026-04-03T11:00:00Z")
    issue = dict(id="issue", scope=scope(notice), predecessor=None, issued_on="2026-04-01",
                 add=list(units), evidence=source)
    regions = [region("BR", "state", "Bihar"), region("DB", "district", "Darbhanga", "BR",
                                                     hi="दरभंगा"),
               region("GY", "district", "Gaya", "BR"), region("PT", "district", "Patna", "BR"),
               region("PAT", "city", "Patna", "PT"), region("EC", "district", "East Champaran", "BR"),
               region("MOT", "city", "Motihari", "EC"), region("DL", "ut", "Delhi"),
               region("ND", "district", "Central district", "DL"),
               region("NEW", "city", "New Delhi", "ND")]
    return dict(invitation=dict(delivery=notice, events=[issue]),
                directory=dict(release="illustrative", snapshot="2026-03-01",
                               source="Sample gazette", regions=regions))


def web_detail(request, location):
    link = dict(request["invitation"]["delivery"]["profile"], url="https://board.example/east/58")
    route = {k: v for k, v in link.items() if k != "evidence"}
    identity = dict(candidates=[dict(route, display_name="Sample board")], links=[link])
    body = table([("Reference", "CIV/043"), ("Lot", "01"), ("Issue Date", "1 April 2026"),
                  ("Work Location", location)], title="Facility improvements", official_id="VX-58")
    source = request["invitation"]["events"][0]["scope"]
    capture = dict(source_key=source["source_key"], url=link["url"], mime="text/html",
                   body_b64=b64encode(body.encode()).decode(), observed_at="2026-04-03T12:00:00Z",
                   fetched_at="2026-04-03T12:00:02Z", processed_at="2026-04-03T12:00:04Z")
    return dict(request=dict({k: v for k, v in route.items() if k != "url"},
                             operation="detail", official_id="VX-58"), identity=identity, capture=capture)


def fixture(n):
    if n == 1:
        data = panel(unit())
        data["details"] = [web_detail(data, "Darbhanga")]
        return data
    if n == 2:
        return panel(unit(consignee_address="District Gaya"))
    if n == 3:
        return dict(panel(unit(nit_clause="Clause 1: Worksite: Benipur Road")),
                    features=[feature("road", "Benipur Road", "DB")])
    if n == 4:
        return panel(unit(buyer_office="Delhi"))
    if n == 5:
        return panel(unit(meeting_venue="City Patna"))
    if n == 6:
        return panel(unit(submission_address="Motihari"))
    if n in (7, 25):
        data = panel(unit(sites=["Darbhanga House, New Delhi"], title="Fire alarm replacement"))
        data["features"] = [feature("building", "Darbhanga House", "NEW")]
        if n == 25:
            data["query"] = dict(role="worksite", place="DB")
        return data
    if n == 8:
        return dict(panel(unit(station_code="P7"), unit("02", railway_station_code="P7")),
                    features=[feature("station", "P7", "PAT")])
    if n == 9:
        data = panel(unit(sites=["Darbhanga Airport"], buyer_office="Kolkata"))
        data["directory"]["regions"].extend([
            region("WB", "state", "West Bengal"), region("KK", "district", "Metro", "WB"),
            region("KOL", "city", "Kolkata", "KK"), region("DAR", "city", "Darbhanga", "DB")])
        return dict(data, features=[feature("airport", "Darbhanga Airport", "DAR")])
    if n == 10:
        return panel(unit(sites=["District Patna"]), unit("02", sites=["City Patna"]))
    if n == 11:
        data = panel(unit(sites=["Ward 04, Municipality Nadi"]))
        for name, key in (("Nadi", "AN"), ("Riverbank", "AR")):
            data["directory"]["regions"].extend([region(key, "municipality", name, "GY"),
                                                  region(key + "4", "ward", "04", key)])
        return data
    if n == 12:
        return dict(panel(unit(sites=["Block Meadow, District Gaya"]),
                          unit("02", sites=["Block Meadow, District Darbhanga"])),
                    features=[feature("block", "Meadow", "GY")])
    if n == 13:
        return panel(unit(sites=["दरभंगा"]))
    if n == 14:
        data = panel(unit(sites=["City Darbahnga, District Darbhanga"]))
        data["directory"]["regions"].append(region("DAR", "city", "Darbhanga", "DB",
                                                    aliases=["Darbahnga"]))
        return data
    if n == 15:
        return dict(panel(unit(work_district="Gaya")),
                    lgd=[dict(code="0091007", target="GY", start="2026-03-01", end="2026-06-30",
                              approved=True, evidence="Illustrative LGD review 4")])
    if n == 16:
        data = panel(unit(sites=["Bridgeport"]))
        data["directory"].update(snapshot="2026-08-01")
        data["directory"]["regions"].extend([
            region("BPT", "city", "Bridgeport", "DB", end="2026-04-30"),
            region("BPT", "city", "Bridgeport", "GY", start="2026-05-01")])
        return data
    if n == 17:
        return panel(unit(sites=["Bihar"]))
    if n == 18:
        route = "Block Meadow, District Gaya -> Block Hill, District Darbhanga"
        return dict(panel(unit(road_corridor=route)), features=[
            feature("block", "Meadow", "GY"), feature("block", "Hill", "DB")])
    if n == 19:
        data = panel(unit(delivery_states="Bihar; Bengal"))
        data["directory"]["regions"].append(region("WB", "state", "West Bengal", aliases=["Bengal"]))
        return dict(data, query=dict(role="delivery"))
    if n == 20:
        return panel(unit(title="Statewide repairs", sites=["State Bihar"]))
    if n == 21:
        return panel(unit(title="Bridge repairs at City Patna", nit_clause="Clause 3: Worksite: Motihari"))
    if n == 22:
        return dict(panel(unit(contact_address="City Patna")), query=dict(role="worksite", place="PAT"))
    if n == 23:
        return dict(panel(unit(sites=["Motihari"], consignee_address="City Patna",
                               submission_address="City Patna")), query=dict(role="delivery"))
    if n == 24:
        return panel(unit(work_district="Gaya", nit_clause="Clause 8: Worksite: District Darbhanga"))
    if n == 26:
        data = panel(*(unit(str(i), sites=["City Patna" if i % 2 else "Motihari"]) for i in range(1, 21)))
        data["adjudications"] = [
            dict(lot=str(i), city=("PAT" if i % 2 else "MOT") if i <= 18 else "NEW",
                 citation=f"Site review sheet, row {i}") for i in range(1, 21)]
        return data
    raise ValueError("Unknown example")
