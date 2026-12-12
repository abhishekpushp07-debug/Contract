"""Synthetic data for offline exercises. All notices and citations are fictitious."""
from datetime import date, timedelta

from sources.onboarding import evaluate
from .evidence import digest


DAY = "2026-03-31"
SCOPE = dict(buyer="port", source_id="wharf", tenant="upper", selector="public-works")
ROUTE = dict(SCOPE, url="https://harbor.example/register")
CITATION = dict(kind="official", source="Synthetic directory, works desk",
                observed_at="2026-03-01T12:00:00Z")
IDENTITY = dict(candidates=[dict(ROUTE, display_name="Port projects")],
                links=[dict(ROUTE, evidence=CITATION)])
SOURCE_KEY = evaluate(IDENTITY)["profiles"][0]["source_key"]


def row(key, day=DAY, time="08:00:00"):
    return dict(id=key, title="Inspection " + key, issued=f"{day}T{time}Z")


def batch(count, day=DAY, offset=0):
    return [row(f"N{i:04}", day) for i in range(offset, offset + count)]


def capture(data, total=None, *, at=1, **changes):
    body = dict(access="public", start=DAY, through=DAY, partition_by="issue_date",
                snapshot="bulletin-4", status="all", order="newest",
                total=len(data) if total is None else total, cap="none", base=1,
                size=50, number=1, terminal=True, mode="number",
                token=None, next_token=None, rows=data)
    body.update(changes)
    clock = f"2026-04-11T10:00:{at:02}Z"
    return dict(source_key=SOURCE_KEY, url=ROUTE["url"], observed_at=clock,
                fetched_at=clock, processed_at=clock, sha256=digest(body), body=body)


def listing(groups, *, total=None, at=1, **options):
    if total is None:
        total = sum(len(group) for group in groups)
    return [capture(group, total, number=index + 1, terminal=index == len(groups) - 1,
                    at=at + index, **options) for index, group in enumerate(groups)]


def panel(window, **options):
    return dict(identity=IDENTITY, request=dict(SCOPE, operation="listing"),
                window=window, **options)


def partitioned(days=3, each=2, limit=5):
    """Each daily child is an independent query within the same source snapshot."""
    start = date.fromisoformat("2026-03-29")
    labels = [(start + timedelta(days=i)).isoformat() for i in range(days)]
    groups = [batch(each, day, i * each) for i, day in enumerate(labels)]
    newest = [entry for group in reversed(groups) for entry in group]
    parent = capture(newest[:limit], len(newest), start=labels[0], through=labels[-1],
                     size=limit, cap=limit)
    children = [[capture(group, start=label, through=label, size=limit, cap=limit, at=i + 2)]
                for i, (group, label) in enumerate(zip(groups, labels))]
    return panel([parent], partitions=children)


def _cursor(reset):
    first = capture([row("A")], 3, mode="cursor", next_token="continuation-A", terminal=False)
    second = capture([row("A" if reset else "B")], 3, at=2, mode="cursor",
                     number=1 if reset else 2, token="continuation-A", terminal=False,
                     next_token="continuation-B" if reset else "continuation-A")
    return panel([first, second])


def _insertion():
    a, b, c, d = [row(key) for key in ("A", "B", "C", "D-004")]
    new = row("X", time="10:00:00")
    original = listing([[a, b], [c, d]], size=2, snapshot="old")
    nominal = [capture([a, b], 4, size=2, terminal=False, at=3, snapshot="old"),
               capture([b, c], 5, size=2, terminal=False, at=4, number=2)]
    refresh = listing([[new, a], [b, c], [d]], size=2, at=5)
    return panel(refresh, previous=[original, nominal])


def fixture(n):
    a, b, c, d = [row(key) for key in "ABCD"]
    if n == 1:
        return panel([capture([a, b], base=0, number=0)])
    if n == 2:
        return panel([capture(batch(37), size=50)])
    if n == 3:
        return panel([capture(batch(100), "100+", size=100)])
    if n == 4:
        sample = partitioned(2, 100, 200)
        return panel(sample["window"])
    if n == 5:
        return panel([capture([row("B", time="10:00:00"), a])])
    if n == 6:
        return panel([capture([a, b])])
    if n == 7:
        return panel(listing([[a, b], [a, b]], total=2, size=2))
    if n == 8:
        return panel([capture([a, b, c, d])])
    if n == 9:
        return panel(listing([[a], [b], [b], [b]], total=2, size=1))
    if n == 10:
        return panel(listing([[a], [], [b]], size=1))
    if n in (11, 12):
        return _cursor(reset=n == 12)
    if n == 13:
        return panel([capture([a], 5, cap=1, start="2026-03-30")])
    if n == 14:
        return partitioned()
    if n == 15:
        return panel(listing([batch(10), batch(10, offset=10)], size=10))
    if n == 16:
        first, middle = "2026-03-29", "2026-03-30"
        x, y = row("X", first), row("Y", middle)
        return panel([capture([a, b, y, x], cap=4, start=first)], partitions=[
            [capture([y, x], cap=4, start=first, through=middle, at=2)],
            [capture([a, b, y], cap=4, start=middle, at=3)]])
    if n == 17:
        april = "2026-04-01"
        next_day = row("April", april, "00:00:00")
        return panel([capture([next_day, a], through=april, cap=2)], partitions=[
            [capture([a], cap=2, at=2)],
            [capture([next_day], start=april, through=april, cap=2, at=3)]])
    if n == 18:
        return panel([capture(batch(47), 50)])
    if n == 19:
        interrupted = [capture([a, b], 3, terminal=False, snapshot="old", size=2)]
        return panel([capture([a, c], at=2, size=2)], previous=[interrupted])
    if n == 20:
        return _insertion()
    if n == 21:
        return panel([capture([row("A", time="12:00:00"), row("B", time="11:00:00")],
                              4, size=2, terminal=False),
                      capture([row("C", time="06:00:00"), row("D", time="07:00:00")],
                              4, number=2, size=2, at=2, order="oldest")])
    if n == 22:
        return panel([capture([a], 2, status="all", terminal=False),
                      capture([b], 2, status="open", number=2, at=2)])
    if n == 23:
        return panel(listing([[a, b], [c, d], [row("E")]], size=2))
    if n == 24:
        group = listing([[a], [b], [c]], size=1)
        tests = listing([[a], [b], [c]], at=4, size=1)
        return panel(group[:2], checkpoint=dict(page=3, tests=tests[:2]))
    if n == 25:
        return panel([capture(batch(100), 101, size=100, cap=100)])
    if n == 26:
        sample = partitioned()
        sample["partitions"][1] = [capture(batch(2, "2026-03-30", 2), "2+", at=3, cap=5,
                                          start="2026-03-30", through="2026-03-30")]
        return sample
    raise ValueError("Unknown case")
