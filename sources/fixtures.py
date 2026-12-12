"""Offline channel observations. All hosts, buyers and citations are invented."""


def _edge(key, buyer, publisher, role, url, source, *, kind="official",
          observed_at="2026-08-06T10:00:00Z", page=None, **fields):
    evidence = dict(kind=kind, source=source, observed_at=observed_at)
    if page is not None:
        evidence["page"] = page
    return dict(id=key, buyer=buyer, publisher=publisher, role=role,
                url=url, evidence=evidence, **fields)


def _panel(*edges, additions=None, buyers=None):
    editions = [dict(id="v1", edges=list(edges))]
    if additions:
        editions.append(dict(id="v2", previous="v1", edges=additions))
    if buyers is None:
        buyers = list(dict.fromkeys(e["buyer"] for e in edges))
    return dict(buyers=buyers, editions=editions)


def fixture(number):
    """Build a fresh discovery request, independent of all prior runs."""
    if type(number) is not int or not 1 <= number <= 26:
        raise ValueError("Unknown channel case")
    if number == 1:
        return _panel(
            _edge("gazette", "ports", "union-press", "notice", "https://press.example/current",
                  "Union circular 81", scope="central"),
            _edge("auction", "ports", "union-exchange", "submission", "https://offers.example/bid",
                  "Union purchasing guide", scope="central", page=5))
    if number == 2:
        return _panel(
            _edge("estuary", "delta", "delta-state", "notice", "https://delta.example/open",
                  "Delta register 27", scope="state", adapter="table-v3"),
            _edge("hills", "ridge", "ridge-state", "notice", "https://ridge.example/open",
                  "Ridge register 42", scope="state", adapter="table-v3"))
    if number == 3:
        return _panel(
            _edge("tracks", "freight", "rail-board", "notice", "https://rail.example/works",
                  "Rail procurement circular 6", scope="sector", sector="rail"),
            _edge("general", "freight", "union-press", "notice", "https://press.example/all",
                  "General circular 55", scope="central"))
    if number == 4:
        return _panel(_edge("bulletins", "grid-psu", "grid-psu", "notice",
                            "https://grid.example/notices", "Grid Ltd purchasing page", scope="buyer"))
    if number == 5:
        return _panel(
            _edge("district-live", "lake", "lake", "notice", "https://lake.example/current",
                  "Lake district daily index", scope="district"),
            _edge("district-past", "lake", "lake", "archive", "https://lake.example/past",
                  "Lake district past notices", scope="district",
                  relation="archive_of", related_to="district-live"))
    if number == 6:
        return _panel(
            _edge("river-board", "river", "river", "notice", "https://river.example/calls",
                  "River board invitation R09"),
            _edge("classified", "river", "morning-paper", "referral", "https://paper.example/r09",
                  "Morning edition advertisement 9", page=12, kind="third_party",
                  issuer="  नदी  परिषद / Works  Division  ",
                  relation="refers_to", related_to="river-board"))
    if number == 7:
        return _panel(_edge("monthly", "census", "census", "export",
                            "https://census.example/tenders.csv", "Release calendar 2026",
                            cadence="monthly"))
    if number == 8:
        return _panel(_edge("partner", "transit", "bulletin-service", "syndication",
                            "https://bulletin.example/transit", "Distribution licence schedule B",
                            kind="licensed", contract_id="TS-273"))
    if number == 9:
        return _panel(_edge("works-link", "roads", "roads", "notice",
                            "https://portal.example/roads/current", "Highways homepage link",
                            landing="https://roads.example/"))
    if number == 10:
        return _panel(_edge("invitations", "parks", "parks", "notice",
                            "https://parks.example/invitations", "Open calls index 13"))
    if number == 11:
        return _panel(
            _edge("calls", "grid", "grid", "notice", "https://grid.example/bids",
                  "Grid calls index"),
            _edge("changes", "grid", "grid", "amendment", "https://grid.example/addenda",
                  "Grid addenda tab"))
    if number == 12:
        return _panel(
            _edge("open", "canal", "canal", "notice", "https://canal.example/tenders",
                  "Canal open invitations"),
            _edge("results", "canal", "canal", "award", "https://canal.example/contracts",
                  "Canal awards register, contract C-46"))
    if number == 13:
        return _panel(
            _edge("tenders", "forest", "forest", "notice", "https://forest.example/live",
                  "Open forest tenders"),
            _edge("closed", "forest", "forest", "archive", "https://forest.example/expired",
                  "Closed tenders moved from live list", relation="archive_of", related_to="tenders"))
    if number == 14:
        return _panel(
            _edge("estimates", "docks", "docks", "notice", "https://docks.example/tenders",
                  "Dock works notice 16"),
            _edge("plans", "docks", "docks", "attachment", "https://files.docks.example/16.pdf",
                  "Approved file host in dock notice 16", relation="hosted_for", related_to="estimates"))
    if number == 15:
        return _panel(
            _edge("works", "falls", "falls", "notice", "https://falls.example/17.pdf",
                  "Falls district NIT 17", scope="district"),
            _edge("state-bids", "falls", "ridge-state", "submission", "https://ridge.example/bid",
                  "Falls district NIT 17", page=4, scope="state",
                  relation="instructions_for", related_to="works"))
    if number == 16:
        return _panel(
            _edge("original", "lab", "union-press", "notice", "https://press.example/61",
                  "Central posting 61", invitation="LAB-61"),
            _edge("copy", "lab", "lab", "mirror", "https://lab.example/news/61",
                  "Lab republication 61", invitation="LAB-61", relation="mirror_of",
                  related_to="original"))
    if number == 17:
        return _panel(
            _edge("coast", "beach", "coast-state", "notice", "https://coast.example/calls",
                  "Coast layout sample", scope="state", adapter="notice-grid-2"),
            _edge("plains", "farm", "plain-state", "notice", "https://plains.example/calls",
                  "Plains layout sample", scope="state", adapter="notice-grid-2"))
    if number == 18:
        return _panel(
            _edge("agency-a", "town", "drainage", "notice", "https://shared.example/tenders",
                  "Drainage account 33", tenant="water"),
            _edge("agency-b", "town", "lighting", "notice", "https://shared.example/tenders",
                  "Lighting account 82", tenant="power"))
    if number == 19:
        return _panel(_edge("tip", "library", "library", "notice",
                            "https://library.example/bids", "Trade blog issue 7", kind="third_party"))
    if number == 20:
        return _panel(
            _edge("board", "mill", "mill", "notice", "https://mill.example/orders",
                  "Mill board capture", observed_at="2026-08-06T00:14:35Z"),
            _edge("updates", "mill", "mill", "amendment", "https://mill.example/changes",
                  "Mill amendment capture", observed_at="2026-08-06T21:39:01Z"))
    if number == 21:
        return _panel(
            _edge("old", "sewer", "sewer", "notice", "https://old.example/open",
                  "Sewer board links in July", observed_at="2026-07-15T08:00:00Z"),
            additions=[_edge("successor", "sewer", "sewer", "notice", "https://new.example/open",
                             "Sewer board domain transfer", relation="redirects_from", related_to="old")])
    if number == 22:
        return _panel(
            _edge("legacy", "airport", "airport", "archive", "https://legacy.example/archive",
                  "Previous airport register", observed_at="2026-06-30T18:00:00Z"),
            additions=[_edge("replacement", "airport", "airport", "notice",
                             "https://airport.example/new", "Airport procurement cutover bulletin",
                             relation="migrates_from", related_to="legacy")])
    if number == 23:
        return _panel(
            _edge("catalogue", "foundry", "foundry", "notice", "https://foundry.example/list",
                  "Foundry public index"),
            _edge("upload", "works", "ridge-state", "submission", "https://ridge.example/upload",
                  "Works bid instructions", page=2),
            buyers=["foundry", "works", "textiles"])
    if number == 24:
        return _panel(
            _edge("known", "market", "market", "notice", "https://market.example/tenders",
                  "Market index"),
            additions=[_edge(key, "market", "market", "notice", "https://market.example/special",
                             citation, kind="third_party", review_on="2026-08-10", observed_at=when)
                       for key, citation, when in (
                           ("first", "Cooperative journal", "2026-08-11T09:00:00Z"),
                           ("repeat", "District digest", "2026-08-12T09:00:00Z"))])
    if number == 25:
        return _panel(
            _edge("listing", "crafts", "crafts", "notice", "https://crafts.example/list",
                  "Private supplier directory", kind="third_party", observed_at="2026-08-01T10:15:00Z"),
            additions=[_edge("confirmation", "crafts", "crafts", "notice",
                             "https://crafts.example/list", "Crafts board circular 52")])
    return _panel(
        _edge("calls", "university", "university", "notice", "https://uni.example/calls",
              "University bulletin 33", observed_at="2026-08-05T10:00:00Z"),
        additions=[_edge("awards", "university", "university", "award", "https://uni.example/awards",
                         "University awards ledger")])
