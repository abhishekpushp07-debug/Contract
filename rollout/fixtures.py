"""Small, synthetic registers for exercising the ranking service."""

from copy import deepcopy


def _notices(count, prefix="N"):
    return [dict(id=f"{prefix}{n:02}") for n in range(1, count + 1)]


def _source(count, name="oak", prefix="N", region="east"):
    return dict(id=name, region=region, citation=f"{name} tender book", cost=2, cadence_days=1,
                rights=dict(collect=True, mirror=True, citation=f"{name} review"),
                notices=_notices(count, prefix))


def _snapshot(*candidates, known=0):
    register = dict(id="central", buyers=[], citation="Central catalogue", notices=_notices(known))
    return dict(id="a", predecessor=None, as_of="2026-01-15", baseline=[register],
                candidates=list(candidates))


def _incidents(*dates):
    return [dict(id=str(index), date=when) for index, when in enumerate(dates)]


def _archive(end):
    return dict(start="2026-01-01", end=end, citation="Archive index " + end)


def _backlog():
    district = _source(3, "district", "D")
    district["archive"] = _archive("2026-01-15")
    mirror = _source(1, "municipality")
    mirror["notices"] *= 200
    first = _snapshot(mirror, _source(1, "coast", "C"), district, known=1)
    second = dict(deepcopy(first), id="b", predecessor="a", as_of="2026-01-16")
    second["candidates"][2]["cadence_days"] = 4
    third = dict(deepcopy(second), id="c", predecessor="b", as_of="2026-01-17")
    third["candidates"][2]["rights"].update(mirror=False, citation="Updated review")
    return dict(revisions=[first, second, third], read="a")


def fixture(n):
    source = _source(1)
    row = _snapshot(source)
    feed = row["baseline"][0]
    if n == 1:
        source["notices"] = _notices(10) + _notices(1)
        feed["notices"] = _notices(2)
    elif n == 2:
        source["notices"] = _notices(10)
        feed["notices"] = _notices(6) + _notices(4, "B")
    elif n in (3, 20):
        feed["notices"] = _notices(1)
        events = [dict(id="R1", kind="extension"), dict(id="R2", kind="extension")]
        source["notices"][0]["amendments"] = events + [events[0]]
    elif n == 4:
        source["notices"] = [dict(item, lots=["A", "B", "C", "D"]) for item in _notices(10)]
    elif n == 5:
        source["notices"][0]["documents"] = [dict(id=f"F{i}", accessible=i < 9) for i in range(12)]
    elif n == 6:
        source["notices"] = _notices(10)
        for item in source["notices"][:7]:
            item["district"] = "Upper Vale"
    elif n == 7:
        source["maintenance"] = dict(since="2025-12-17", changes=[],
                                     repairs=_incidents("2025-12-19", "2026-01-01", "2026-01-08"))
    elif n == 8:
        source["maintenance"] = dict(since="2025-12-19", repairs=[],
                                     changes=_incidents("2025-12-19", "2025-12-26", "2026-01-02", "2026-01-09"))
    elif n == 9:
        del source["rights"]
    elif n == 10:
        source["archive"] = _archive("2026-01-15")
        later = dict(deepcopy(row), id="b", predecessor="a", as_of="2026-02-15")
        later["candidates"][0]["archive"] = _archive("2026-02-15")
        return dict(revisions=[row, later], read="a")
    elif n == 11:
        source["notices"] = [dict(id="A", languages=["en", "hi"]), dict(id="B", languages=["hi"])]
    elif n == 12:
        source["requests"] = [dict(id=f"r{i}", vertical="bridges", citation=f"ledger {i}") for i in (2, 3, 1)]
    elif n in (13, 14):
        target = dict(id="roads", kind="state", state="Hills")
        row["targets"] = [target]
        source["notices"][0]["buyer"] = "roads"
        if n == 14:
            row["targets"].append(dict(id="town", kind="urban", state="Hills"))
            feed["buyers"] = ["roads"]
            source["notices"][0]["buyer"] = "town"
    elif n == 15:
        source["notices"] = [dict(item, sector="water" if i < 80 else "roads")
                             for i, item in enumerate(_notices(100))]
    elif n == 16:
        feed["notices"] = _notices(20)
        source["notices"] = _notices(20) * 10 + _notices(8, "D")
    elif n == 17:
        feed["notices"] = _notices(4)
        source["notices"] = _notices(5)
    elif n in (18, 22):
        count = 20 if n == 18 else 10
        source["pilot"] = dict(validated=n == 22, target_percent=90)
        source["notices"] = [dict(item, boq=i < 8 or n == 18) for i, item in enumerate(_notices(count))]
    elif n == 19:
        source["national"] = True
        source["notices"] = [dict(item, buyer=f"B{i % 12:02}") for i, item in enumerate(_notices(24))]
    elif n == 21:
        row["candidates"].append(_source(2, "pine", "B"))
        for item in row["candidates"]:
            item["dependencies"] = ["host-review"]
    elif n == 23:
        row = _snapshot(_source(1, "bay", "B", "north"), _source(2, "elm", "E"),
                        _source(3, "fir", "F"), _source(4, "ash", "A"))
        row["regions"] = ["east", "north", "west"]
    elif n in (24, 25):
        source["defer"] = dict(reason="No indexed archive  beyond current notices", review_on="2026-01-15")
    elif n == 26:
        return _backlog()
    else:
        raise ValueError("Unknown example")
    return dict(revisions=[row])
