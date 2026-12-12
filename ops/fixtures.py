"""Small synthetic source snapshots with local role and observation IDs."""

from .ownership import CHANNELS


def _at(time):
    return "2026-05-02T" + time + ":00+05:30"


def _poll(n, time, code="ok"):
    return dict(id=n, at=_at(time), code=code)


def _failure(n=1, code="timeout", time="11:48", issue="outage"):
    return dict(_poll(f"report-{n}", time, code), issue=issue, worker=f"worker-{n}", record="lot-8",
                revision="A")


def _source(name):
    return dict(id=name, revision="A", retrieval="allowed",
                roles=dict(steward="desk", maintainer="team", rights_reviewer="review", on_call="rota"),
                pager=dict(recipient="rota", at=_at("08:00"), reached=True),
                channels={channel: dict(ttl_minutes=ttl, observations=[_poll(f"{name}-{channel}", time)])
                          for channel, ttl, time in zip(CHANNELS, (15, 20, 30), ("11:54", "11:51", "11:47"))})


def _finish():
    return dict(verify=_at("11:54"), replay_window=_at("11:52"),
                acknowledged=_at("11:49"), repair_connection=_at("11:50"))


def fixture(n):
    source = _source("hill")
    panel = dict(as_of=_at("11:55"), sources=[source])
    channels = source["channels"]
    listing = channels["discovery"]
    amendments = channels["amendment"]
    files = channels["document"]
    if n == 1:
        source["roles"].pop("steward")
    elif n == 2:
        source["transfer"] = dict(maintainer="replacement", reachable=True)
    elif n == 3:
        listing["observations"].append(_failure(code="complaint", issue="complaint"))
    elif n == 4:
        amendments["observations"].append(_failure(time="11:52"))
        panel["issues"] = dict(outage=dict(urgent=True))
    elif n == 5:
        source["help"] = dict(contact="desk-2", revised_on="2026-05-01")
    elif n == 6:
        files["observations"].extend([_failure(), _failure(2, "mapping", "11:49", "schema")])
    elif n in (7, 8, 10):
        target = amendments if n == 8 else listing
        target["observations"][0]["at"] = _at("10:00" if n != 10 else "09:15")
    elif n == 9:
        panel["hosts"] = {"boq-store": "files-team"}
        files.update(host="boq-store", observations=[_failure(), dict(_failure(2, "unavailable", "11:49"),
                                                                     record="lot-9")])
    elif n == 11:
        for data in channels.values():
            data["observations"][0]["code"] = "empty"
    elif n == 12:
        files["maintenance"] = dict(start=_at("11:40"), end=_at("12:00"))
        files["observations"].append(_failure())
    elif n == 13:
        files["observations"].append(_failure())
        panel["issues"] = dict(outage=dict(due_at=_at("15:00")))
    elif n == 14:
        files["observations"].extend([_failure(3, time="11:50"), _failure(), _failure(2, time="11:49")])
    elif n == 15:
        files["observations"].append(_failure())
        panel["issues"] = dict(outage=dict(actions=dict(repair_connection=_at("11:50"))))
    elif n in (16, 19):
        files["observations"].append(_failure())
        retries = [dict(id="r1", responder="rota")]
        if n == 16:
            source["retrieval"] = "pending"
        else:
            retries.append(dict(id="r2", responder="desk"))
        panel["issues"] = dict(outage=dict(retries=retries))
    elif n == 17:
        panel["hosts"] = {"shared-cdn": "edge-team"}
        panel["sources"] = [_source(name) for name in ("bay", "hill", "lake", "orchard", "vale")]
        for i, tenant in enumerate(panel["sources"], 1):
            channel = tenant["channels"]["document"]
            channel["host"] = "shared-cdn"
            channel["observations"].append(_failure(i))
    elif n == 18:
        files["observations"].extend([_failure(), _poll("retry", "11:49"), _failure(2, time="11:50"),
                                      _poll("latest", "11:51")])
    elif n == 20:
        files["observations"].append(_failure())
        panel["issues"] = dict(outage=dict(evidence=dict(citation="register-3", summary="host-down",
                                                         reference="trace-3", expires_at=_at("11:54"))))
    elif n == 21:
        source["revision"] = "C"
        files["observations"].append(dict(_failure(code="mapping"), revision="B"))
    elif n in (22, 23):
        files["observations"].extend([_failure(), _poll("recheck", "11:53")])
        panel["issues"] = dict(outage=dict(actions=_finish(), missing_files=["old-boq"] if n == 22 else []))
    elif n == 24:
        earlier = "2026-04-28T11:"
        listing["tracking_since"] = _at("11:54")
        listing["observations"].extend([dict(_failure(2, issue="prior"), at=earlier + "48:00+05:30"),
                                        dict(_poll("prior-ok", "11:53"), at=earlier + "53:00+05:30"),
                                        _failure(time="11:55")])
        panel["issues"] = dict(prior=dict(actions={k: v.replace("05-02", "04-28") for k, v in _finish().items()}))
    elif n == 25:
        source["pager"]["reached"] = False
    elif n == 26:
        source["leave"] = True
    else:
        raise ValueError("Unknown triage check")
    return panel
