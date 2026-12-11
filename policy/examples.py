"""Synthetic, offline input panels for the original 26 cases. No acceptance logic."""

from copy import deepcopy


def stamp(day, time="09:00"):
    return f"2026-{day}T{time}:00+05:30"


def buyer(key="roads", jurisdiction="state/Bihar", kind="department", **extra):
    return dict(id=key, jurisdiction=jurisdiction, kind=kind, **extra)


def source(key="portal", owner="roads", **extra):
    return dict(id=key, buyer=owner, checked_at=stamp("07-29"), **extra)


def notice(key="N1", category="works", **extra):
    record = dict(id=key, source="portal", procurement=key, category=category,
                  visibility="public", event="invitation", published_at=stamp("07-07"),
                  observed_at=stamp("07-07", "09:14"))
    record.update(extra)
    return record


def fixture(number):
    """A fresh input dictionary. Synthetic timestamps use India Standard Time."""
    policy = dict(id="v1", start=stamp("07-01", "00:00"), end=stamp("08-01", "00:00"))
    request = dict(revisions=[policy], authorities=[buyer()], sources=[source()],
                   observations=[notice()])
    records = request["observations"]
    if number == 1:
        records.append(notice("draft", visibility="draft"))
    elif number == 2:
        records[:] = [notice("purchase", "goods", sectors=["vehicles"]),
                      notice("sale", "disposal", sectors=["vehicles"])]
    elif number == 3:
        records[:] = [notice("road"), notice("laptop", "goods"), notice("cleaning", "services")]
    elif number == 4:
        records[0].update(prepared_at=stamp("07-06"), processed_at=stamp("07-08"))
    elif number == 5:
        records[0]["lots"] = ["L1", "L2", "L3", "L4"]
    elif number == 6:
        records.extend(notice(key, event="amendment", procurement="N1", amendment=key)
                       for key in ("A1", "A2"))
    elif number == 7:
        records[:] = [notice("old", published_at=stamp("06-30"))]
    elif number == 8:
        records[0]["languages"] = ["hi", "hi", "en"]
    elif number == 9:
        request["authorities"] = [buyer("railways", "centre", "ministry"),
                                  buyer("east", "centre", parent="railways"),
                                  buyer("west", "centre", parent="railways")]
        request["sources"] = [source(owner="east")]
    elif number == 10:
        request["authorities"] = [buyer(aliases=["PWD Division 1"]),
                                  buyer(aliases=["PWD Division 1", "Roads I"])]
    elif number == 11:
        request["authorities"].append(buyer("city", "ut/Chandigarh", "municipality"))
        request["sources"].append(source("council", "city"))
    elif number == 12:
        request["authorities"] = [buyer("patna", kind="municipality")]
        request["sources"] = [source("archive", "patna")]
        records.clear()
    elif number == 13:
        request["authorities"] = [buyer("steel", "centre", "psu", offices=["Plant A", "Plant B"])]
        request["sources"] = [source(owner="steel")]
    elif number == 14:
        records[0].update(schemes=["Road scheme"],
                          roles=["centre/sponsor", "state/Bihar/implementer"])
    elif number == 15:
        records[0]["visibility"] = "private"
        request["sample"] = reference(records)
    elif number == 16:
        records[0]["files"] = [
            dict(id="NIT", official_url="https://issuer.invalid/nit", accessible=True,
                 reuse="mirror", receipt="hash-1", grant="file-grant"),
            dict(id="BOQ", official_url="https://issuer.invalid/boq", accessible=True),
            dict(id="annex", official_url="https://issuer.invalid/annex", accessible=False)]
    elif number == 17:
        records[0]["processed_at"] = stamp("07-07", "10:00")
    elif number == 18:
        request["authorities"] = [buyer(kind="municipality")]
        records.clear()
    elif number == 19:
        request["sources"] = [source(target_minutes=15), source("feed", target_minutes=60)]
    elif number == 20:
        records[0]["files"] = [dict(id="NIT", official_url="https://issuer.invalid/nit",
                                    accessible=True, reuse="link_only")]
    elif number in (21, 26):
        policy.update(owner="Panel steward", reviewer="Sample reviewer", reviewed_sources=["portal"],
                      population_evidence="Synthetic roster 7", review_evidence="Test receipt 7")
        del policy["owner" if number == 21 else "review_evidence"]
        request["sample"] = reference(records)
    elif number == 22:
        request["revisions"].append(dict(policy, id="v2", exclude=[]))
        policy["exclude"] = ["disposal"]
        records.append(notice("sale", "disposal"))
    elif number == 23:
        request["sources"] = [dict(id="district", buyer="roads")]
        records.clear()
    elif number == 24:
        population = [notice(f"N{i:02}") for i in range(1, 21)]
        records[:] = population[:18]
        request["sample"] = reference(population)
    elif number == 25:
        request["sources"].append(source("district"))
        records[0]["lots"] = ["road-A", "road-B"]
        records.append(dict(deepcopy(records[0]), id="copy", source="district"))
    else:
        raise ValueError("Unknown Phase 1 case")
    return request


def reference(records):
    keys = ("source", "procurement", "category", "visibility", "published_at")
    return dict(evidence="Independent synthetic register",
                members=[{key: row[key] for key in keys} for row in records])
