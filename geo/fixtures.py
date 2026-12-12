"""Synthetic administrative histories and observations for offline checks.

Names may resemble real places. Codes, dates, borders and evidence references
are invented for these tests and must never populate a live directory.
"""

from copy import deepcopy


JUNE = "2026-06-30"
JULY = "2026-07-01"


def region(key, kind, label, parent=None, *, verified=True, **fields):
    row = dict(key=key, kind=kind, label=label, start="2020-01-01", parent=parent,
               verified=verified)
    if verified:
        row["evidence"] = f"sample-register/{key}"
    if kind == "district":
        row["state_code"] = parent
    row.update(fields)
    return row


def district(key, label, parent="BR", **fields):
    return region(key, "district", label, parent, **fields)


def assertion(observation, raw, kind=None, *, date=JULY, **fields):
    row = dict(id=observation, raw=raw, date=date, source=f"sample-notice/{observation}", **fields)
    if kind:
        row["kind"] = kind
    return row


def _revision(first):
    revised = deepcopy(first)
    revised.update(release="july", snapshot=JULY, source="sample-register/july")
    return revised


def fixture(number):
    """Return a new request suitable for geo resolve --input."""
    regions = [region("BR", "state", "Bihar")]
    changes = []
    release = dict(release="july", snapshot=JULY, source="sample-register/july",
                   regions=regions, changes=changes)
    panel = dict(releases=[release], as_of=JULY)
    if number in (8, 24, 25):
        release.update(release="june", snapshot="2026-06-01", source="sample-register/june")

    if number in (1, 16):
        kind = "city" if number == 1 else "town"
        regions += [
            region("JH", "state", "Jharkhand"),
            district("D1", "West Hills"), district("D2", "East Hills", "JH"),
            region("T1", kind, "Rampur", "D1"), region("T2", kind, "Rampur", "D2"),
        ]
        if number == 1:
            panel["assertions"] = [assertion("a", "Rampur", kind, parent="BR"),
                                   assertion("b", "Rampur", kind, parent="JH")]
        else:
            panel["assertions"] = [assertion("a", "Rampur", kind)]

    elif number == 2:
        regions[:] = [region("CH", "ut", "Chandigarh"), district("D1", "Chandigarh", "CH")]
        panel["assertions"] = [assertion("a", "Chandigarh", "ut"),
                               assertion("b", "Chandigarh", "district")]

    elif number == 3:
        regions.append(region("IN", "national", "India"))
        panel["assertions"] = [assertion("rate-contract", "", nationwide=True)]

    elif number == 4:
        regions += [region("JH", "state", "Jharkhand"), district("D1", "Gaya", state_code="JH")]

    elif number in (5, 18):
        regions += [district("D1", "Gaya"), region("M1", "municipality", "Gaya", "D1")]
        panel["assertions"] = [assertion("a", "Gaya", "district")]
        if number == 5:
            panel["assertions"].append(assertion("b", "Gaya", "municipality"))

    elif number in (6, 7):
        regions.append(district("D1", "Darbhanga", aliases=["दरभंगा", "Darbhangā"]))
        second = "दरभंगा" if number == 6 else "Darbhangā"
        panel["assertions"] = [assertion("a", "Darbhanga"), assertion("b", second)]

    elif number in (8, 24):
        regions.append(district("D1", "North Bank"))
        panel = historical_district()
        panel["releases"].append(release)
        if number == 8:
            del panel["notices"]
            panel.update(as_of=JUNE, assertions=[assertion("a", "North Bank", date=JUNE)])
        else:
            panel["compare"] = "june"

    elif number in (9, 10):
        regions += [district("D1", "Gaya"),
                    region("OLD", "municipality", "Old Council", "D1", end=JUNE),
                    region("NEW", "municipality", "New Council", "D1", start=JULY)]
        label = "New Council" if number == 9 else "Old Council"
        panel["assertions"] = [assertion("before", label, date=JUNE),
                               assertion("after", label, date=JULY)]

    elif number in (11, 13):
        regions += [district("OLD", "Lake District", end=JUNE),
                    district("N", "Lake North", start=JULY),
                    district("S", "Lake South", start=JULY)]
        changes.extend(dict(before="OLD", after=key, date=JULY) for key in ("N", "S"))
        panel["lineage"] = ["N", "S", "OLD"]
        if number == 13:
            panel["assertions"] = [assertion("historic", "Lake District", date=JUNE),
                                   assertion("new", "Lake North", date=JULY)]

    elif number == 12:
        regions += [district("D1", "Gaya"),
                    region("M1", "municipality", "Old Council", "D1", end=JUNE),
                    region("W1", "ward", "River Ward", "D1", start=JULY)]
        changes.append(dict(before="M1", after="W1", date=JULY))
        panel["lineage"] = ["M1", "W1"]

    elif number == 14:
        regions += [district("D1", "West Hills"),
                    region("A", "town", "Spring", "D1", end=JUNE),
                    region("B", "town", "Grove", "D1", end=JUNE),
                    region("M", "municipality", "Spring Grove", "D1", start=JULY)]
        changes.extend(dict(before=key, after="M", date=JULY) for key in ("A", "B"))
        for name, town in (("East Ward", "A"), ("West Ward", "B")):
            regions.append(region("W" + town, "ward", name, town, end=JUNE))
            regions.append(region("W" + town, "ward", name, "M", start=JULY))
        panel["lineage"] = ["M"]
        panel["assertions"] = [assertion("first", "East Ward", date=JUNE),
                               assertion("second", "West Ward", date=JUNE),
                               assertion("current", "East Ward")]

    elif number == 15:
        regions += [district("D1", "West Hills"),
                    region("T1", "town", "Old Ferry", "D1", end=JUNE),
                    region("T1", "town", "River Port", "D1", start=JULY)]
        panel["assertions"] = [assertion("original", "Old Ferry", date=JUNE),
                               assertion("past-name", "Old Ferry"),
                               assertion("present-name", "River Port"),
                               assertion("historic-search", "River Port", date=JUNE)]

    elif number == 17:
        regions += [district("D1", "West Hills"), region("T1", "town", "Rampur", "D1")]
        panel["assertions"] = [assertion("a", "  Rammpur  ", "town", key="T1")]

    elif number in (19, 21, 22):
        regions += [district("D1", "Patna"), district("D2", "Gaya"),
                    region("C1", "city", "Patna", "D1"), region("C2", "city", "Gaya", "D2")]
        if number == 19:
            panel["notices"] = {"roads": [assertion("portal", "Patna", "district", role="district"),
                                          assertion("text", "Gaya", "city", role="worksite")]}
        elif number == 21:
            panel["notices"] = {"roads": [assertion("office", "Patna", "city", role="issuer"),
                                          assertion("scope", "Bihar", "state", role="responsibility")]}
        else:
            regions.append(region("DL", "ut", "Delhi"))
            panel["notices"] = {
                "bridge": [assertion("office", "Delhi", "ut", role="issuer"),
                           assertion("site", "Gaya", "city", role="worksite")],
                "station": [assertion("office", "Gaya", "city", role="issuer"),
                            assertion("site", "Delhi", "ut", role="worksite")],
            }
            panel["worksite_filter"] = "C2"

    elif number == 20:
        regions.append(district("D1", "Gaya"))
        panel["assertions"] = [assertion("a", "Unknown Hamlet")]

    elif number == 23:
        regions.append(district("D1", "West Hills", "D1", state_code="BR"))

    elif number == 25:
        # Fifty regions including the parent. Test removal and addition of a spelling,
        # and a large set of unrelated, stable assertions that can be reused.
        regions.extend(district(f"D{i:02}", f"Area {i:02}") for i in range(1, 50))
        regions[1]["aliases"] = ["Old Spelling"]
        revised = _revision(release)
        revised["regions"][1]["aliases"] = ["New Spelling"]
        panel["releases"].append(revised)
        panel["compare"] = "june"
        panel["assertions"] = [assertion("removed", "Old Spelling"),
                               assertion("added", "New Spelling")]
        panel["assertions"].extend(assertion(f"a{i:02}", f"Area {i:02}") for i in range(2, 50))

    elif number == 26:
        names = ["Patna", "Darbhanga", "Gaya", "Saharsa", "Nalanda"]
        regions.extend(district(f"D{i}", name, verified=i <= 2) for i, name in enumerate(names, 1))
        panel["coverage"] = "district"

    else:
        raise ValueError("Unknown Phase 2 case")
    return panel


def historical_district():
    """A notice predating the district's change of name."""
    rows = [region("BR", "state", "Bihar"),
            district("D1", "North Bank", end=JUNE),
            district("D1", "River Bend", start=JULY)]
    release = dict(release="july", snapshot=JULY, source="sample-register/july", regions=rows)
    return dict(releases=[release], as_of=JULY,
                notices={"N-17": [assertion("site", "North Bank", "district", date=JUNE)]},
                assertions=[assertion("old-name", "North Bank", "district", date=JUNE),
                            assertion("search", "River Bend", "district", date=JUNE),
                            assertion("current", "River Bend", "district")])
