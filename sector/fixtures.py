"""Small invented register transcriptions for offline checks only."""
from base64 import b64encode
import csv
from io import StringIO

from sources.onboarding import evaluate


def csv_body(rows):
    stream = StringIO(newline="")
    header = list(dict.fromkeys(key for row in rows for key in row))
    writer = csv.DictWriter(stream, fieldnames=header, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return b64encode(stream.getvalue().encode()).decode()


def page(family, channel, buyer, tenant, *rows):
    url = f"https://{family}.example/{channel}/{tenant}"
    scope = dict(buyer=buyer, tenant=tenant, source_id=f"{family}-{channel}", selector=tenant)
    citation = dict(kind="official", source=f"Synthetic {family} directory, {channel}",
                    observed_at="2026-04-03T08:00:00Z")
    identity = dict(candidates=[dict(scope, url=url, display_name=f"{buyer} notices")],
                    links=[dict(scope, url=url, evidence=citation)])
    content = [dict({"Tender No": number, "Work Description": work, "Tenant": tenant}, **extras)
               for number, work, extras in rows]
    capture = dict(source_key=evaluate(identity)["profiles"][0]["source_key"], url=url,
                   mime="text/csv", body_b64=csv_body(content),
                   observed_at="2026-04-04T08:00:00Z", fetched_at="2026-04-04T08:00:01Z",
                   processed_at="2026-04-04T08:00:03Z")
    return dict(identity=identity, request=dict(scope, operation="listing"), capture=capture,
                family=family, channel=channel, access="public")


def _rail(*rows):
    office = {"Zone": "East Central Railway", "Zone Code": "ECR", "Buyer Division": "Samastipur",
              "Unit Code": "007", "Notice Type": "NIT"}
    return page("railway", "ireps", "rail-board", "east",
                *((number, work, dict(office, **extras)) for number, work, extras in rows))


def fixture(n):
    if n in (1, 2, 3, 4, 5, 6, 7, 20, 21, 24):
        title = {
            6: "Canopy repairs at station SPJ under ECR",
            7: "Track renewal from station SPJ to station DBG",
            24: "Drainage at station SPJ, station DBG and station SKI",
        }.get(n, "Level crossing renewal")
        details = {"Category": "Railway works / Track maintenance"} if n == 20 else {}
        rail = _rail(("SPJ/ENG/004/26", title, details))
        panel = dict(pages=[rail])
        if n == 21:
            panel["lookup"] = dict(source_key=rail["capture"]["source_key"], raw_id="SPJ/ENG/004/26")
        return panel
    if n == 8:
        return dict(pages=[_rail(("A-01", "Retired stock", {"Transaction": "Scrap Sale"}),
                                 ("B-01", "Office fans", {"Transaction": "Purchase Tender"}))])
    if n in (9, 10, 11):
        parent = {"PSU": "Sample Minerals"}
        unit = dict(parent, Plant="OSCOM")
        first = ("P/01", "Pump spares", unit)
        other = ("P/02", "New motor", dict(parent, Plant="River Plant"))
        supplier = ("psu", "unit", "minerals", "coast")
        if n == 9:
            return dict(pages=[page("psu", "hq", "minerals", "central", ("H/1", "Office", parent)),
                               page(*supplier, first)])
        if n == 10:
            return dict(pages=[page(*supplier, first, other)])
        gem = page("gem", "bids", "minerals", "stores", ("GEM/2026/B/00028", "Pump spares", {}))
        unit.update({"GeM Bid": "GEM/2026/B/00028", "GeM Source Key": gem["capture"]["source_key"]})
        return dict(pages=[page(*supplier, first), gem])
    if n in (12, 13):
        central = page("airport", "aai", "airports", "east", (
            "AAI/01", "Roof repair", {"Office": "Eastern HQ", "Airport": "Darbhanga"}))
        local = page("airport", "airport", "airports", "riverside", (
            "RS/02", "Access road", {"Office": "Darbhanga", "Airport": "Riverside"}))
        panel = dict(pages=[central, local])
        if n == 13:
            panel["worksite"] = dict(kind="airport", value="Darbhanga")
        return panel
    if n in (14, 15):
        state = page("roads", "state", "roads", "bihar", ("S-10", "City roads", {"State": "Bihar"}))
        roads = [
            ("RR/08", "Paving", {"State": "Bihar", "Scheme": "Rural Roads", "Package": package})
            for package in ("BR-01", "BR-02")
        ]
        scheme = page("roads", "scheme", "roads", "bihar", *roads)
        if n == 14:
            return dict(pages=[state, scheme])
        return dict(pages=[scheme], lookup=dict(source_key=scheme["capture"]["source_key"],
                                                 raw_id="RR/08", package="BR-01"))
    if n in (16, 17, 18, 19, 22, 23, 25):
        authority = {"Notice Type": "NIT", "Issuing Agency": "Sample Bridges Authority"}
        authority.update({
            18: {"Notice Type": "Short advertisement", "Document Reference": "SBD"},
            19: {"Submission Portal": "https://bids.example/submit"},
            22: {"Status": "Commercial   Open"},
            23: {"Ministry": "Sample Ministry of Works"},
            25: {"Drawing List": "https://plans.example/bridge/index"},
        }.get(n, {}))
        notices = [("BA/004", "New walkway", authority)]
        if n == 22:
            notices.append(("BA/005", "Footbridge", {"Status": "Technically Open"}))
        board = page("infrastructure", "notices", "bridges", "delta", *notices)
        if n == 17:
            outcome = page("infrastructure", "results", "bridges", "delta",
                           ("AW/8", "New walkway", {"NIT Source Key": board["capture"]["source_key"],
                                                    "NIT No": "BA/004", "Award": "Sample Contractor"}))
            return dict(pages=[board, outcome])
        return dict(pages=[board])
    if n == 26:
        return dict(pages=[page("other", "notices", "museums", "west", ("M-007", "Gallery", {}))])
    raise ValueError("Unknown example")
