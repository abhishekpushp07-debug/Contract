"""Fictional recorder traffic. All times and references are local test data."""
from .evidence import alert_key


def clock(hm):
    return "2026-03-01T" + hm + ":00Z"


def run(hm="10:01", outcome="accepted", provider="X"):
    r = dict(at=clock(hm), outcome=outcome)
    if outcome == "accepted":
        r["provider_id"] = provider
    return r


def identity(intent, job):
    return alert_key(intent["tenant"], job["subscriber"], intent["channel"],
                     job["tender"], job["lot"], job["at"])


def receipt(intent, job, provider="X", result="delivered", hm="10:07"):
    return dict(key=identity(intent, job), attempt=1, at=clock(hm), result=result, provider_id=provider)


def fixture(n):
    job = dict(subscriber="R1", tender="T7", lot="G", at=clock("09:30"), version=3, evidence="Order3",
               kind="deadline", path="/orders/3", expires_at=clock("21:00"), runs=[run()],
               previous="2026-03-06T09:30:00Z", deadline="2026-03-06T10:30:00Z")
    route = dict(subscriber="R1", consent_at="2026-01-01T00:00:00Z")
    p = dict(offset=330, per_minute=10, retry_seconds=60, max_attempts=3, sms_limit=320, advance="normal")
    intent = dict(tenant="east", source="district-board", issuer="District Office", host="board.example",
                  access="public", transport="recorder", channel="email", as_of=clock("10:15"), policy=p,
                  subscriptions=[route], jobs=[job], receipts=[])
    if n == 1:
        job["runs"] = [run(outcome="unavailable"), run("10:02")]
    elif n == 3:
        job.update(temporary_link="https://board.example/orders/3?session=placeholder")
    elif n == 6:
        route["revoked_at"] = clock("10:00")
    elif n == 7:
        intent["channel"] = "sms"
        job["path"] = "/archive/" + "tender-record-" * 9 + "3"
    elif n == 8:
        p.update(digest="18:00", advance="urgent")
        job.update(previous=job["deadline"], deadline=job["previous"])
    elif n in (9, 23, 26):
        count = {9: 14, 23: 50, 26: 40}[n]
        if n != 9:
            p.update(per_minute=60)
        intent.update(jobs=[], subscriptions=[])
        for i in range(count):
            subscriber = "R" + str(i % 8 if n == 26 else i)
            if n != 26 or i < 8:
                intent["subscriptions"].append(dict(route, subscriber=subscriber))
            provider = f"PX{i}"
            item = dict(job, subscriber=subscriber, tender=f"T{i}" if n == 26 else "T7",
                        runs=[run(provider=provider)])
            intent["jobs"].append(item)
            if n == 23 and i < 10:
                intent["receipts"].append(receipt(intent, item, provider, "bounced"))
            elif n == 26:
                intent["receipts"].append(receipt(intent, item, provider))
        if n == 26:
            intent["spend_paise"] = 1200
    elif n == 11:
        job["runs"] = [run(outcome="unavailable")]
        intent["as_of"] = clock("10:01")
    elif n == 12:
        job["runs"] = [run(outcome="invalid_recipient"), run("10:02")]
    elif n in (13, 14):
        job["runs"] = [run(outcome="timeout_after_acceptance"), run("10:02")]
        if n == 14:
            intent["receipts"].append(receipt(intent, job))
    elif n == 15:
        job.update(expires_at=clock("10:06"), runs=[run(outcome="unavailable"), run("10:11")])
        p.update(retry_seconds=600)
    elif n == 16:
        job.update(kind="reminder", deadline=clock("10:00"))
        del job["previous"]
    elif n == 17:
        intent["updates"] = [dict(tender="T7", lot="G", at=clock("10:00"), version=4, evidence="Order4")]
    elif n == 18:
        correction = dict(job, at=clock("10:09"), kind="correction", original=identity(intent, job),
                          version=4, evidence="Order4", path="/orders/4", runs=[run("10:10", provider="Y")])
        job.update(previous="2026-03-06T08:30:00Z")
        intent["jobs"].append(correction)
        intent["receipts"].append(receipt(intent, job))
    elif n == 19:
        job.update(kind="outage", service="documents", evidence="Incident7", path="/services")
        del job["previous"], job["deadline"]
    elif n == 20:
        intent.update(as_of=clock("12:31"))
        p.update(digest="18:00")
        job.update(at=clock("12:29"), runs=[run("12:30")])
        intent["jobs"].append(dict(job, tender="T8", at=clock("12:30"), runs=[run("12:31", provider="Y")]))
    elif n == 22:
        intent["receipts"].append(receipt(intent, job))
    elif n == 25:
        intent["as_of"] = clock("12:31")
        p.update(digest="18:00", advance="urgent")
        route.update(revoked_at=clock("10:00"))
        job["runs"] = [run("12:30")]
        intent["jobs"].append(dict(job, tender="T8", previous=job["deadline"], deadline=job["previous"],
                                   runs=[run("10:02", provider="Y")]))
    elif n not in (2, 4, 5, 10, 21, 24):
        raise ValueError("Unknown example")
    return intent
