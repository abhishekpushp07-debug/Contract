"""Invented registry editions, evidence references and notices for offline checks."""


def buyer(key, name, **extra):
    return dict(id=key, name=name, evidence=f"charters/{key}", **extra)


def office(key, name, parent, **extra):
    return dict(id=key, name=name, buyer_id=parent, evidence=f"orders/{key}", **extra)


def notice(key, name, **extra):
    return dict(id=key, printed_name=name, source=f"notices/{key}", **extra)


def registry(buyers, offices, observations=None, **extra):
    if observations is None:
        observations = [notice(o["id"], o["name"], office_id=o["id"]) for o in offices]
    return dict(legal_buyers=buyers, offices=offices, observations=observations, **extra)


def _titles(number):
    def title(name, language, key, **dates):
        return dict(buyer_id="water", name=name, language=language,
                    evidence=f"seals/{key}", **dates)

    titles = []
    english = "Example Water Department"
    hindi = "  आदर्श नगर  जल संसाधन विभाग  "
    if number in (10, 12):
        titles.append(title(hindi, "hi", "hindi"))
        notices = [notice("hi", hindi, office_id="desk", official_name=hindi)]
        if number == 12:
            titles.append(title(english, "en", "english"))
            notices.append(notice("en", english, office_id="desk",
                                  official_name="EXAMPLE  WATER DEPARTMENT"))
    else:
        old = "Example Irrigation Department"
        titles.append(title(old, "en", "old", valid_to="2026-04-01"))
        titles.append(title(english, "en", "new", valid_from="2026-04-01"))
        notices = [notice("march", old, office_id="desk", official_name=old,
                          notice_date="2026-03-31"),
                   notice("april", english, office_id="desk", official_name=english,
                          notice_date="2026-04-01")]
    return registry([buyer("water", english)], [office("desk", "Contracts", "water")],
                    notices, official_names=titles)


def fixture(number):
    """Return a fresh edition. Case 24 deliberately contains a cycle."""
    if number == 3:
        return registry([buyer("town", "Example Municipality", category="local_body")],
                        [office("desk", "Contracts", "town")],
                        [notice("sale", "Government Buyer", office_id="desk")])
    if number == 4:
        return registry([buyer("ministry", "Example Ministry", category="ministry"),
                         buyer("dept", "Works Department", parent_id="ministry")],
                        [office("wing", "Engineering Wing", "dept")])
    if number in (5, 24):
        group = buyer("group", "Example Power Group", category="psu")
        buyers = [group, buyer("grid", "Example Grid Ltd", parent_id="group", registration_id="G1"),
                  buyer("solar", "Example Solar Ltd", parent_id="group", registration_id="S2")]
        offices = [office("lines", "Works", "grid"), office("cells", "Works", "solar")]
        if number == 24:
            # An unobserved loop invalidates even the unrelated, valid notice.
            buyers.insert(0, buyer("hydro", "Example Hydro Ltd"))
            group["parent_id"] = "grid"
            offices = [office("dam", "Works", "hydro")]
        return registry(buyers, offices)
    if number in (6, 26):
        panel = registry([buyer("roads", "Example Highways")],
                         [office("r1", "Road Division No. 1", "roads"),
                          office("r2", "Road Division No. 2", "roads")])
        if number == 26:
            panel["reports"] = ["coverage"]
            panel["observations"].append(notice("repeat", "Road Division No. 1", office_id="r1"))
        return panel
    if number == 7:
        return registry([buyer("district", "Example District Administration", category="district")],
                        [office("poll", "District Election Office", "district")],
                        [notice("quotation", "District Election Office", office_id="poll")])
    if number == 8:
        return registry([buyer("lake", "Lake Nagar Panchayat", category="local_body",
                               subtype="nagar_panchayat"),
                         buyer("hill", "Hill Municipal Corporation", category="local_body",
                               subtype="municipal_corporation")],
                        [office("park", "Parks", "lake"), office("market", "Markets", "hill")])
    if number in (9, 11, 20):
        buyers = [buyer("pool", "Pool Water Resources"), buyer("peak", "Peak Water Resources")]
        offices = [office("east", "Eastern Division", "pool"),
                   office("west", "Western Division", "peak")]
        if number == 9:
            accounts = [dict(tenant=tenant, code="12", office_id=key, evidence=f"feeds/{tenant}")
                        for tenant, key in (("red", "east"), ("blue", "west"))]
            notices = [notice(tenant, "Water", portal_tenant=tenant, portal_code="12")
                       for tenant in ("red", "blue")]
            return registry(buyers, offices, notices, portal_accounts=accounts)
        aliases = [dict(abbreviation="WRD", state=state, office_id=key, evidence=f"abr/{key}")
                   for state, key in (("A", "east"), ("B" if number == 11 else "A", "west"))]
        notices = [notice("one", "WRD", abbreviation="WRD", state="A")]
        if number == 11:
            notices += [notice("two", "WRD", abbreviation="WRD", state="B"),
                        notice("none", "WRD", abbreviation="WRD")]
        return registry(buyers, offices, notices, abbreviations=aliases)
    if number in (10, 12, 13):
        return _titles(number)
    if number == 14:
        return registry([buyer("old", "Example River Board"), buyer("up", "Upper River Board"),
                         buyer("down", "Lower River Board")],
                        [office("works", "River Works", "old")],
                        [notice("bid", "Example River Board", office_id="works",
                                notice_date="2025-10-18")],
                        successors=[dict(buyer_id="old", successor_id=key, effective_on="2026-01-01",
                                         evidence="orders/split") for key in ("up", "down")])
    if number == 15:
        ids = ("north", "south", "central")
        return registry([buyer("rail", "Example Railway")],
                        [office(key, key.title() + " Division", "rail") for key in ids],
                        [notice("open", "Rail", portal_tenant="red", portal_code="42"),
                         notice("signed", "Rail", portal_tenant="red", portal_code="42",
                                office_id="south")],
                        portal_accounts=[dict(tenant="red", code="42", office_id=key,
                                              evidence=f"accounts/{key}") for key in ids])
    if number in (16, 19):
        details = dict(raw_unit="  नगर परिषद / निर्माण  विभाग / शाखा  ") if number == 16 else dict(page=2)
        return registry([buyer("city", "Example Council")], [office("works", "Works", "city")],
                        [notice("call", "Works", office_id="works", **details)])
    if number in (17, 18):
        roles = (dict(agent_id="agency", beneficiary_id="city") if number == 17
                 else dict(owner_id="city", executor_id="agency"))
        return registry([buyer("city", "Example Municipality"), buyer("agency", "Purchasing Agency")],
                        [office("desk", "Contracts", "agency")],
                        [notice("works", "Purchasing Agency", office_id="desk", **roles)])
    if number in (21, 22):
        pair = [buyer("a", "Example Land Board"), buyer("b", "Example Lands Board")]
        if number == 21:
            pair[0]["registration_id"], pair[1]["registration_id"] = "R1", "R2"
        return registry(pair, [office("one", "Sales", "a"), office("two", "Sales", "b")],
                        merge_proposals=[dict(id="M", left_id="a", right_id="b", evidence="file/M")])
    if number == 23:
        return registry([buyer("canal", "Example Canal Board", deactivated_on="2026-05-01")],
                        [office("dam", "Dam Division", "canal", deactivated_on="2026-05-01")],
                        [notice("award", "Dam Division", office_id="dam", notice_date="2026-04-30"),
                         notice("later", "Dam Division", office_id="dam", notice_date="2026-05-01")])
    if number == 25:
        return registry([buyer("arc", "Example District")], [office("d1", "Division 1", "arc")],
                        [notice(key, "Division 4", office_id="d4") for key in ("n1", "n2", "n3")],
                        reports=["reconciliation"])
    raise ValueError("Unknown buyer case")
