"""Synthetic work on a shared exchange. All times and values are illustrative."""


def fixture(n):
    start = "2026-10-01T09:00:00Z"
    tomorrow = "2026-10-02T09:00:00Z"
    entry = "https://harbour.example/detail/7"
    detail = dict(buyer="harbour", source_id="exchange", tenant="north", kind="detail",
                  target="Jetty-7", entry=entry, request="notice", window=start,
                  expires="2026-10-04T09:00:00Z")
    listing = dict(detail, entry="https://harbour.example/open", target="open-1",
                   kind="listing", request="listing")
    attachment = dict(detail, kind="attachment", request="attachment", target="Schedule-7")
    revision = dict(detail, request="amendment", urgency="closing_revision", target="Correction-7")
    archive = dict(detail, urgency="archive", target="Archive-2")
    notice = dict(kind="notice", entry=entry, reference="Jetty-7-A")
    if n == 1:
        return dict(start=start, jobs=[listing, attachment])
    if n == 2:
        return dict(start=start, listings=[dict(listing, target=f"open-{i}") for i in range(1, 12)],
                    detail=detail, indexer="pages", reader="details", requested=11)
    if n == 3:
        return dict(start=start, job=dict(detail, kind="binary", target="Plan-160MiB",
                                          request="drawing"), other_pools=["listing", "detail", "attachment"])
    if n == 4:
        return dict(start=start, jobs=[detail, detail.copy()])
    if n == 5:
        return dict(start=start, jobs=[detail, dict(detail, tenant="south")])
    if n == 6:
        return dict(start=start, job=dict(attachment, transient_url="https://cache.example/get?file=7"))
    if n == 7:
        return dict(start=start, jobs=[detail, dict(detail, window=tomorrow)])
    if n == 8:
        return dict(start=start, job=revision, evidence=dict(kind="amendment", entry=entry, reference="Rev-2"))
    if n == 9:
        return dict(start=start, job=dict(detail, earliest="2026-10-01T10:00:00Z"),
                    check="2026-10-01T09:59:00Z")
    if n == 10:
        return dict(start=start, job=dict(detail, expires="2026-10-01T12:00:00Z"),
                    check="2026-10-01T12:00:01Z")
    if n == 11:
        return dict(start=start, job=detail, concurrent=10, next_window=tomorrow)
    if n == 12:
        return dict(start=start, job=detail, rediscovery="2026-10-01T09:05:00Z")
    if n == 13:
        return dict(start=start, job=detail, racers=["east", "west"], evidence=notice)
    if n == 14:
        return dict(start=start, job=detail, lease_seconds=60, heartbeat="2026-10-01T09:00:30Z",
                    check="2026-10-01T09:01:01Z")
    if n == 15:
        return dict(start=start, job=detail, lease_seconds=60, reclaim="2026-10-01T09:01:01Z",
                    original="west", replacement="east", evidence=notice)
    if n == 16:
        return dict(start=start, jobs=[dict(detail, target=f"Jetty-{i}") for i in range(1, 13)],
                    worker="reader", requested=500)
    if n == 17:
        return dict(start=start, job=detail, failures=["timeout", "offline", "unreadable"])
    if n == 18:
        return dict(start=start, jobs=[archive, revision])
    if n == 19:
        return dict(start=start, archive=archive, revision=revision,
                    arrivals=[f"2026-10-01T{h:02}:00:00Z" for h in range(9, 17)],
                    check="2026-10-01T18:00:00Z")
    if n == 20:
        return dict(start=start, jobs=[dict(listing, earliest="2026-10-01T09:00:00.000001Z"),
                                       dict(detail, earliest="2026-10-01T09:00:30Z"), archive],
                    bound_seconds=60, boundary="2026-10-01T09:01:00Z",
                    check="2026-10-01T09:01:00.000001Z")
    if n == 21:
        return dict(start=start, job=detail, transient="timeout", permanent="unavailable",
                    observed="2026-10-01T09:00:10Z", check="2026-10-01T09:01:01Z")
    if n == 22:
        return dict(start=start, job=detail, failure="offline", approval="Review-38",
                    approved_at="2026-10-01T09:05:00Z", evidence=notice)
    if n == 23:
        return dict(start=start, jobs=[detail, dict(detail, target="Jetty-8"), dict(detail, tenant="south")],
                    paused_at="2026-10-01T09:00:10Z", check="2026-10-01T09:00:20Z")
    if n == 24:
        return dict(start=start, jobs=[listing, dict(listing, target="open-2")] +
                    [dict(attachment, target=f"Schedule-{i}") for i in range(7, 12)])
    if n == 25:
        return dict(start=start, job=attachment, material="Lot 3, amended opening at 14:30 UTC.\n",
                    lease_seconds=10, restart="2026-10-01T09:00:10Z")
    if n == 26:
        return dict(start=start, jobs=[detail, attachment, dict(listing, expires="2026-10-01T09:01:00Z")],
                    evidence=notice, reason="unavailable", check="2026-10-01T09:01:00Z")
    raise ValueError("Unknown frontier case")
