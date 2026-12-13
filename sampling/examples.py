"""Fictional directory and observations on reserved hosts for offline exercises."""
from datetime import datetime, timedelta, timezone

from .design import IST, digest, freeze

FIRST = datetime(2026, 1, 25, tzinfo=IST)


def utc(clock):
    return clock.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def source(identifier="road", *, family="NIC", state="Bihar", level="state", district=None,
           monthly=20, language="en", medium="html", archive=False, prior="available", permission="reviewed"):
    return dict(id=identifier, family=family, state=state, level=level, district=district,
                buyers=[identifier + " office"], route="https://" + identifier + ".example/notices",
                reference="scope-" + identifier, language=language, format=medium, monthly=monthly,
                prior_availability=prior, archive=archive, permission=permission, reviewed_on="2026-01-01",
                since="2026-01-02" if permission == "reviewed" else None, until=None)


def design(*sources, days=1, sample=1, reserve=0):
    directory = dict(kind="synthetic", tenant="demo", edition="D1", origin="official_directory",
                     reference="manual-directory", sources=list(sources))
    window = dict(start=utc(FIRST), end=utc(FIRST + timedelta(days=days)),
                  holidays=["2026-01-26"] if days >= 2 else [])
    allocation = [dict(source=s["id"], ordinary=dict(sample=sample, reserve=reserve),
                       heavy_days=[], heavy=dict(sample=0, reserve=0))
                  for s in sources if s["permission"] == "reviewed"]
    return dict(directory=directory, window=window, allocation=allocation, precision=None,
                frozen_at="2026-01-18T08:00:00Z", drawn_at="2026-01-19T03:30:00Z")


def observe(frame, n):
    record = dict(unit="road@2026-01-25", frame_sha256=frame["frame_sha256"])
    if n == 17:
        return dict(record, outage=dict(reference="interruption-15", start=utc(FIRST),
                                       end=utc(FIRST + timedelta(days=1))))
    count = {18: 10, 19: 10, 21: 3}.get(n, 1)
    entries = [dict(id=f"R-{i % 8}", published_at=utc(FIRST + timedelta(hours=3, minutes=i)),
                    closed_at="2026-01-25T02:00:00Z" if n == 9 else None) for i in range(count)]
    record["snapshot"] = dict(route="https://road.example/notices", captured_at="2026-01-26T02:00:00Z",
                              reference="bulletin-25", page_count=3 if n == 16 else 1,
                              pages=[dict(number=1, entries=entries)], zero_confirmed=False)
    record["snapshot_sha256"] = digest(record)
    record["reviews"] = [dict(reviewer="reader-a", count=min(count, 8))]
    record["resolution"] = None
    if n in (18, 19):
        record["reviews"].append(dict(reviewer="reader-b", count=10))
    if n == 19:
        record["resolution"] = dict(by="reader-c", count=8, rationale="Two duplicate revisions of R-0 and R-1")
    return record


def fixture(n):
    seed = 181
    d = design(source())
    if n in (1, 8):
        d = design(source(), days=2, sample=2)
    elif n == 2:
        d = design(source("cppp", level="central", state="India"),
                   source("gem", family="GeM", level="central", state="India"), days=6)
    elif n == 3:
        d = design(source("br"), source("kl", family="State Gateway", state="Kerala"))
    elif n == 4:
        d = design(*(source("archive" + str(i), level="district", district=name, archive=True)
                     for i, name in enumerate(["Gaya", "Araria", "Patna", "Jamui", "Kaimur"])))
    elif n == 5:
        d = design(source("circle", monthly=1), days=30)
    elif n == 6:
        d = design(source("office", language="hi", medium="scan"))
    elif n == 7:
        d = design(source(), days=8, sample=2)
        d["allocation"][0].update(heavy_days=["2026-01-27", "2026-01-30"], heavy=dict(sample=2, reserve=0))
    elif n == 9:
        d = design(source(archive=True))
    elif n == 12:
        d = design(source(), days=10, sample=3)
    elif n == 13:
        d = design(source(), source("quiet", monthly=0), source("down", prior="unavailable", monthly=None))
    elif n == 20:
        d = design(source(), days=4)
    elif n == 22:
        d["precision"] = dict(confidence=95, prevalence_bp=5000, margin_bp=500, effect_percent=150)
    elif n == 23:
        d = design(source(), days=30, sample=16, reserve=10)
    elif n == 25:
        d = design(source(), source("restricted", permission="denied"))
    elif n == 26:
        d = design(*(source(s.lower(), state=s) for s in ["Bihar", "Kerala", "Odisha", "Punjab", "Sikkim"]))
        for plan in d["allocation"][3:]:
            plan["ordinary"]["sample"] = 0
    frame = freeze(d, seed)
    request = dict(frame=frame, seed=seed)
    if n in (9, 10, 15, 16, 17, 18, 19, 21):
        request["observations"] = [observe(frame, n)]
    if n in (14, 23):
        request["reviewer"] = "enumerator"
    if n == 24:
        request["proposed_ids"] = ["road@2026-01-25"] * 2
    return request
