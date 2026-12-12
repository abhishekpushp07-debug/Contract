"""Original synthetic archive snapshots. All are also direct CLI inputs."""
from copy import deepcopy


START, END = "2026-07-01", "2026-07-05"


def notice(key, published=START, **extra):
    return dict(id=str(key), published=published, revision=1, kind="notice") | extra


def sample(pages, start=START, end=END, *, reported=None, repeat=True, **extras):
    if reported is None:
        reported = len({r["id"] for page in pages for r in page})
    seq = list(enumerate(pages, 1))
    if repeat:
        seq.append(deepcopy(seq[-1]))
    prefix = start + "-" + str(extras.get("first_id", "all"))
    attempts = [dict(page=i, rows=items, evidence=f"read-{prefix}-{j}", bytes=256)
                for j, (i, items) in enumerate(seq, 1)]
    return dict(start=start, end=end, reported=reported, page_count=len(pages), attempts=attempts, **extras)


def panel(*reads, **options):
    source = dict(buyer="pier", source_id="public-board", tenant="estuary")
    plan = dict(cutoff=START, end=END, as_of=END, retention_days=365,
                partition_days=4, byte_limit=64000) | options
    return dict(source=source, plan=plan, observations=list(reads))


def schedule(*changes):
    return dict(first_scan=END+"T00:00:00Z", interval_minutes=10, lookback_minutes=0,
                total_slots=3, live_slots=2, archive_workers=4, changes=list(changes))


def busy(length):
    pages = [[notice(f"lot-{i}")] for i in range(1, length+1)]
    pages[0] = [notice("bridge", deadline="2026-07-11T12:00:00Z")]
    p = panel(sample(pages))
    p["schedule"] = schedule(
        dict(visible_at=END+"T00:03:00Z", row=notice("lift", END+"T00:02:00Z")),
        dict(visible_at=END+"T00:06:00Z", changed_at=END+"T00:04:00Z",
             row=notice("bridge", kind="extension", revision=2, deadline="2026-07-17T12:00:00Z")))
    return p


def fixture(n):
    middle = "2026-07-03"
    pages = [[notice(i)] for i in range(1, 6)]
    if n == 1:
        return panel(sample([[notice("past", "2026-06-30"), notice("open")]], reported=1))
    if n == 2:
        return panel(sample([[notice("old", "2026-07-02"), notice("allowed", middle)]],
                            start=middle, end="2026-10-01", reported=1),
                     cutoff="2026-01-01", retention_days=90, end="2026-10-01",
                     as_of="2026-10-01", partition_days=90)
    if n == 3:
        return panel(end="2026-07-11", as_of="2026-07-11", partition_days=1)
    if n == 4:
        return panel(sample([[notice(10)], [notice(12)]], first_id=10),
                     sample([[notice(13), notice(15)]], first_id=13),
                     id_range=dict(first=10, after=16, step=3))
    if n in (5, 6):
        boundary = notice("edge", "2026-07-02" if n == 5 else "2026-07-03T00:00:00Z")
        return panel(sample([[notice("early"), boundary]], end=middle, reported=2 if n == 5 else 1),
                     sample([[deepcopy(boundary), notice("late", "2026-07-04")]], start=middle),
                     partition_days=2, overlap_days=int(n == 5), inclusive_midnight=n == 6)
    if n == 7:
        return busy(100)
    if n == 8:
        return busy(8)
    if n == 9:
        part = sample(pages)
        part["attempts"].insert(4, dict(deepcopy(part["attempts"][3]), restart=True, evidence="resume-4"))
        return panel(part)
    if n == 10:
        part = sample(pages, repeat=False)
        part["attempts"][-1]["crash"] = True
        return panel(part)
    if n == 11:
        part = sample([[notice("b"), notice("c")], [notice("d")]])
        part["attempts"].insert(1, dict(page=1, evidence="second-look", bytes=320,
                                       rows=[notice("a"), notice("b")]))
        return panel(part)
    if n == 12:
        part = sample([[notice("road")], [notice("track"), notice("shed")]])
        part["attempts"][-1]["rows"][-1] = notice("crane")
        return panel(part)
    if n == 13:
        part = sample(pages[:3], repeat=False)
        part["attempts"][1]["crash"] = True
        part["attempts"].pop()
        return panel(part)
    if n == 14:
        part = sample(pages)
        del part["attempts"][2]
        return panel(part)
    if n == 15:
        return panel(sample([[notice(i) for i in range(19)] + [notice(5)]], reported=20))
    if n == 16:
        p = panel(sample([[notice("retired"), notice("shared")]]))
        p["schedule"] = schedule(dict(visible_at=END+"T00:00:00Z",
                                      changed_at=END+"T00:00:00Z", row=notice("shared")))
        return p
    if n == 17:
        return panel(sample([[notice("month", "2026-07")]], end="2026-08-01"),
                     end="2026-08-01", as_of="2026-08-01", partition_days=31)
    if n == 18:
        p = panel(sample([[]]))
        change = dict(visible_at=END+"T00:07:00Z", row=notice("retro", "2026-07-04T18:00:00Z"))
        p["schedule"] = dict(schedule(change), lookback_minutes=1440)
        return p
    if n == 19:
        p = panel(sample([[notice("works", "2026-03-08")]], start="2026-03-01"),
                  cutoff="2026-03-01", partition_days=180)
        p["schedule"] = schedule(dict(visible_at=END+"T00:08:00Z", changed_at=END+"T00:02:00Z",
                                      row=notice("works", "2026-03-08", revision=2, kind="amendment")))
        return p
    if n == 20:
        return panel(sample(pages[:3]), byte_limit=400)
    if n == 21:
        return panel(dict(start=START, end=END, reported=4),
                     sample([[notice("deck"), notice("span")]], end=middle),
                     sample([[notice("paint", middle), notice("bolts", middle)]], start=middle), portal_cap=4)
    if n == 22:
        return panel(cutoff="2025-01-01", end="2026-01-01", as_of="2026-01-01",
                     unavailable=[dict(start="2025-01-01", end="2026-01-01")])
    if n == 23:
        p = panel()
        p["throughput"] = dict(backlog=100, completed=30, from_at="2026-07-05T06:00:00Z",
                               through_at="2026-07-05T07:30:00Z", processed_at="2026-07-05T09:00:00Z")
        return p
    if n == 24:
        part = sample([pages[0], pages[1] + pages[2]])
        part["attempts"][1:1] = [dict(deepcopy(part["attempts"][1]), crash=True, evidence="crash"),
                                  dict(deepcopy(part["attempts"][0]), evidence="recover")]
        return panel(part)
    if n == 25:
        return panel(sample([[notice("wharf", "2025-11-01")]], start="2025-10-01", end="2026-01-01"),
                     cutoff="2025-07-01", end="2026-01-01", as_of="2026-01-01", partition_days=92)
    if n == 26:
        return panel(sample(pages[:1], end=middle),
                     sample([[notice("pending", middle)]], start=middle, repeat=False), partition_days=2)
    raise ValueError("Unknown history case")
