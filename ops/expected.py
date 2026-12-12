"""Independent expected reports. These values never read fixtures or call the engine."""


def _time(hm, day="05-02"):
    return f"2026-{day}T{hm}:00+05:30"


def _source(name):
    return dict(id=name, revision="A", retrieval="allowed", missing=[], help=None,
                roles=dict(steward="desk", maintainer="team", rights_reviewer="review", on_call="rota"),
                handover=dict(status="covered", gaps=[], backup=None,
                              pager=dict(recipient="rota", at=_time("08:00"), reached=True)),
                channels={
                    "discovery": dict(status="healthy", last_success_at=_time("11:54"), ttl_minutes=15,
                                      suppressed_until=None, intermittent=False),
                    "amendment": dict(status="healthy", last_success_at=_time("11:51"), ttl_minutes=20,
                                      suppressed_until=None, intermittent=False),
                    "document": dict(status="healthy", last_success_at=_time("11:47"), ttl_minutes=30,
                                     suppressed_until=None, intermittent=False),
                })


def _observation(i=1, at="11:48", code="timeout", issue="outage", source="hill", revision="A",
                 day="05-02", record="lot-8"):
    return dict(id=f"report-{i}", worker=f"worker-{i}", at=_time(at, day), code=code,
                issue=issue, record=record, source=source, revision=revision)


def _case(**changes):
    defaults = dict(id="outage", category="network", channel="document", host=None, owner="team",
                    sources=["hill"], observations=[_observation()], alerts=[dict(source="hill", recipient="rota")],
                    urgency="normal", status="open", missing_files=None, retrieval_blocked=False,
                    pending=["repair_connection", "replay_window", "verify", "reconcile_files"],
                    requests=[], retries=[], evidence=None, timeline=[dict(event="opened", at=_time("11:48"))],
                    recurrence=[])
    return {**defaults, **changes}


def _events(day="05-02"):
    return [dict(event=name, at=_time(hm, day)) for name, hm in (
        ("opened", "11:48"), ("acknowledged", "11:49"), ("repair_connection", "11:50"),
        ("replay_window", "11:52"), ("verify", "11:54"), ("restored", "11:54"))]


def expected(n):
    hill = _source("hill")
    sources = [hill]
    channels = hill["channels"]
    document = channels["document"]
    handover = hill["handover"]
    cases = []
    if n in (6, 9, 12, 13, 14, 15, 16, 19, 20, 21):
        document["status"] = "degraded"
    if n == 1:
        hill["roles"]["steward"] = None
        hill["missing"] = ["steward"]
        handover.update(status="unresolved", gaps=["missing_steward"])
    elif n == 2:
        hill["roles"]["maintainer"] = "replacement"
    elif n == 3:
        cases = [_case(id="complaint", category="rights", channel="discovery", owner="review",
                       observations=[_observation(code="complaint", issue="complaint")],
                       pending=["review_complaint", "verify"], retrieval_blocked=True)]
    elif n == 4:
        channels["amendment"]["status"] = "degraded"
        cases = [_case(channel="amendment", urgency="urgent", observations=[_observation(at="11:52")],
                       pending=["repair_connection", "replay_window", "verify"],
                       timeline=[dict(event="opened", at=_time("11:52"))])]
    elif n == 5:
        hill["help"] = dict(contact="desk-2", revised_on="2026-05-01")
    elif n == 6:
        cases = [_case(), _case(id="schema", category="parse", observations=[_observation(2, "11:49", "mapping", "schema")],
                                pending=["repair_mapping", "replay_window", "verify", "reconcile_files"],
                                timeline=[dict(event="opened", at=_time("11:49"))])]
    elif n in (7, 8, 10):
        channel = "amendment" if n == 8 else "discovery"
        last = _time("09:15" if n == 10 else "10:00")
        channels[channel].update(status="stale", last_success_at=last)
        opened = "2026-05-02T" + {7: "10:15:01", 8: "10:20:01", 10: "09:30:01"}[n] + "+05:30"
        issue = "monitor:hill:" + channel + ":" + opened
        cases = [_case(id=issue, category="freshness", channel=channel,
                       observations=[dict(at=opened, source="hill", issue=issue,
                                          code="stale", revision="A", last_success_at=last)],
                       pending=["check_schedule", "replay_window", "verify"],
                       timeline=[dict(event="opened", at=opened)])]
    elif n == 9:
        document["last_success_at"] = None
        cases = [_case(host="boq-store", owner="files-team",
                       observations=[_observation(), _observation(2, "11:49", "unavailable", record="lot-9")])]
    elif n == 11:
        for value in channels.values():
            value["status"] = "idle"
    elif n == 12:
        document["suppressed_until"] = _time("12:00")
        cases = [_case(alerts=[])]
    elif n == 13:
        cases = [_case(urgency="emergency")]
    elif n == 14:
        cases = [_case(observations=[_observation(), _observation(2, "11:49"), _observation(3, "11:50")])]
    elif n == 15:
        cases = [_case(pending=["replay_window", "verify", "reconcile_files"],
                       timeline=[dict(event="opened", at=_time("11:48")),
                                 dict(event="repair_connection", at=_time("11:50"))])]
    elif n == 16:
        hill["retrieval"] = "pending"
        cases = [_case(retrieval_blocked=True, requests=[dict(id="r1", responder="rota")])]
    elif n == 17:
        names = ["bay", "hill", "lake", "orchard", "vale"]
        sources = [_source(name) for name in names]
        for row in sources:
            row["channels"]["document"]["status"] = "degraded"
        cases = [_case(host="shared-cdn", owner="edge-team", sources=names,
                       observations=[_observation(i, source=name) for i, name in enumerate(names, 1)],
                       alerts=[dict(source=name, recipient="rota") for name in names])]
    elif n == 18:
        document.update(last_success_at=_time("11:51"), intermittent=True)
        cases = [_case(observations=[_observation(), _observation(2, "11:50")])]
    elif n == 19:
        cases = [_case(requests=[dict(id="r1", responder="rota"), dict(id="r2", responder="desk")],
                       retries=[dict(owner="team", requests=["r1", "r2"])])]
    elif n == 20:
        cases = [_case(evidence=dict(citation="register-3", summary="host-down",
                                     expires_at=_time("11:54"), reference=None))]
    elif n == 21:
        hill["revision"] = "C"
        cases = [_case(category="parse", observations=[_observation(code="mapping", revision="B")],
                       pending=["repair_mapping", "replay_window", "verify", "reconcile_files"])]
    elif n == 22:
        document["last_success_at"] = _time("11:53")
        cases = [_case(status="conditional", missing_files=["old-boq"],
                       pending=["reconcile_files"], timeline=_events()[:-1])]
    elif n == 23:
        document["last_success_at"] = _time("11:53")
        cases = [_case(status="restored", missing_files=[], alerts=[], pending=[], timeline=_events())]
    elif n == 24:
        channels["discovery"].update(status="degraded", intermittent=True)
        cases = [_case(id="prior", channel="discovery", status="restored", pending=[], alerts=[],
                       observations=[_observation(2, issue="prior", day="04-28")], timeline=_events("04-28")),
                 _case(channel="discovery", observations=[_observation(at="11:55")],
                       pending=["repair_connection", "replay_window", "verify"],
                       timeline=[dict(event="opened", at=_time("11:55"))], recurrence=["prior", "outage"])]
    elif n == 25:
        handover["pager"]["reached"] = False
        handover.update(status="unresolved", gaps=["pager_unreachable"])
    elif n == 26:
        handover.update(status="unresolved", gaps=["backup_unconfirmed"])
    else:
        raise ValueError("Unknown triage check")
    return dict(as_of=_time("11:55"), sources=sources, incidents=cases)
