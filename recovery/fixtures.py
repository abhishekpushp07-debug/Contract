"""Fictional reviewed schedules and manifests for one board on a reserved domain."""
from copy import deepcopy
from urllib.parse import urlsplit

from blobs.fixtures import manifest, SCOPE
from dispatch import alert_key
from identity.model import encode, key
from locators.fixtures import example, materialize, DIRECTORY
from manifest.fixtures import REF
from revisions.fixtures import notice, amend, receipt
from revisions.model import digest
from transfers import binding


MIDNIGHT = "2026-04-08T00:00:00Z"
LATER = "2026-04-08T01:00:00Z"
VERIFIED = "2026-04-08T02:20:00Z"


def bill(ref, filename, at, captured, units):
    """Retain the full locator, verified transfer and per-reference rights."""
    body = f"%PDF-1.7\nBOQ. Handrails {units} metres\n%%EOF".encode()
    m = manifest(ref, body, at=at, captured_at=captured)
    spec = example()
    spec["as_of"] = "2026-04-07T12:00:00Z"
    spec["history"][0]["anchors"][0]["href"] = "docs/" + filename
    url = DIRECTORY + "docs/" + filename
    spec["public_paths"][-1] = url
    locator = materialize(spec)
    bind = binding(locator, 1)
    src = m["source"]
    src.update(url=url)
    src["transfer"].update(locator=locator)
    src["transfer"]["grant"].update(binding=bind)
    src["transfer"]["steps"][0].update(binding=bind)
    src["policy"].update(binding=bind, transfer_id=key("transfer", bind, src["digest"], captured, None))
    for rule in src["policy"]["snapshots"][0]["rules"]:
        rule.update({"class": "boq", "path": urlsplit(url).path})
    return m


def requests(first_url, next_url):
    original = notice(REF, lot="1", mode="current")
    original["watches"][0].update(channel="email", watcher="S9")
    base, = original["panel"]["invitation"]["events"]
    base["expected"] = ["1", "2"]
    for i, lot in enumerate(base["add"], 1):
        lot.update(label=f"Group {i}", title=f"Span {i}", citation=f"Row {i}")
    base["documents"][0].update(lot="1", url=first_url)
    base["evidence"] = receipt(REF, encode(base["add"]), base["evidence"]["observed_at"])
    later = amend(original, "p2 | 4 | deadline | 2026-05-10T14:00 | 2026-05-17T14:00",
                  f"p2 | 8 | boq | v1 | v2 | {next_url}")
    later["panel"].update(known_at=LATER, as_of="2026-04-08T06:30")
    return original, later


def register(queues):
    return [dict(source=q["source"], grant=q["grant"], tenant=q["tenant"], buyer=q["buyer"],
                 max_per_minute=q["budget"], expires="2026-04-30T00:00:00Z",
                 committed=q["verified"], approved=True) for q in queues]


def panel():
    """Complete synthetic checkpoint. Use distinct watcher IDs in additional jobs."""
    reference = REF
    original = bill("H1", "boq.pdf", "2026-04-07T23:45:00Z", "2026-04-07T23:30:00Z", 10)
    revision = bill("H2", "next.pdf", LATER, "2026-04-08T00:40:00Z", 14)
    first, update = requests(original["source"]["url"], revision["source"]["url"])
    backup = dict(scope=dict(SCOPE), at=MIDNIGHT, key_ref="version-8",
                  requests=[first], files=[original])
    prev = "2026-05-10T08:30:00Z"
    change = "2026-05-17T08:30:00Z"
    job = dict(subscriber="S9", tender=reference, lot="1", version=1, kind="reminder",
               path=f"/east/{reference}.txt", evidence="notice", deadline=prev,
               at=first["panel"]["known_at"], expires_at=prev,
               runs=[dict(at="2026-04-07T23:49:00Z", outcome="timeout_after_acceptance")])
    fresh = dict(job, kind="deadline", at=LATER, version=2, evidence="extension",
                 path="/east/extension.txt", previous=prev, deadline=change, expires_at=change, runs=[])
    k, new = [alert_key("east", "S9", "email", reference, "1", j["at"]) for j in (job, fresh)]
    route = dict(subscriber="S9", consent_at="2026-03-01T10:00:00Z")
    accepted = dict(key=k, provider_id="X", attempt=1, at="2026-04-07T23:50:00Z", result="accepted")
    intent = dict(tenant="east", source="board", issuer="District Board", host="board.example",
                  channel="email", access="public", transport="recorder", as_of=VERIFIED,
                  policy=dict(offset=330, per_minute=3, retry_seconds=60, max_attempts=3,
                              advance="normal", sms_limit=160),
                  subscriptions=[route], jobs=[job, fresh], receipts=[accepted])
    audit = [dict(key=k, provider_ids=["X"]), dict(key=new, provider_ids=[])]
    links = [dict(request=rec["id"], deadline=due, file=m["source"]["id"],
                  boq_sha256=m["source"]["digest"], request_sha256=digest(rec))
             for rec, due, m in [(first, "2026-05-10T14:00", original), (update, "2026-05-17T14:00", revision)]]
    tail = dict(for_marker=digest(backup), wal=[update], newer=[revision], links=links,
                deletions=[], dispatch=intent, transport_audit=audit, through=VERIFIED)
    clock = dict(outage="2026-04-08T00:18:00Z", requested="2026-04-08T00:18:00Z",
                 boot="2026-04-08T00:20:00Z", copied="2026-04-08T00:35:00Z",
                 parsed="2026-04-08T01:00:00Z", attachments="2026-04-08T02:08:00Z",
                 verified=VERIFIED)
    ops = dict(clock=clock, targets=dict(metadata=30, attachments=120, discovery=60),
               weekly_full=["2026-04-01T00:00:00Z", MIDNIGHT], weeks=2,
               available=["kms", "objects", "database"], primary="duty", alternate="reserve",
               on_duty=["duty", "reserve"], steps=[],
               registry_at="2026-04-08T00:36:00Z", worker_at="2026-04-08T00:38:00Z",
               queues=[dict(source="board", tenant="east", buyer="canal", grant="policy-7",
                            authorized=True, budget=2, verified=4, attempted=5, cursor_valid=True)],
               regions=dict(original="A", alternate="B", disabled=[], prefer="A",
                            lease_until="2026-04-08T00:40:00Z", replica_sha256=digest(backup)))
    tail["registry"] = register(ops["queues"])
    return dict(scope=dict(SCOPE), backup=backup, marker_sha256=digest(backup), tail=tail,
                tail_sha256=digest(tail), operations=ops,
                key_trials=[dict(key_ref="version-8", plaintext_sha256=digest(backup))])


def repin(p):
    marker = digest(p["backup"])
    p["marker_sha256"] = p["tail"]["for_marker"] = marker
    p["operations"]["regions"]["replica_sha256"] = marker
    p["key_trials"][-1]["plaintext_sha256"] = marker
    p["tail_sha256"] = digest(p["tail"])
    return p


def fixture(n):
    if type(n) is not int or not 1 <= n <= 26:
        raise ValueError("Unknown recovery rehearsal")
    p = panel()
    ops, tail = p["operations"], p["tail"]
    if n == 1:
        ops["targets"]["metadata"] = 10
    elif n == 3:
        ops["targets"]["discovery"] = 30
    elif n == 4:
        p["marker_sha256"] = None
    elif n == 5:
        p["key_trials"].insert(0, dict(key_ref="version-7", plaintext_sha256=None))
    elif n == 6:
        # The independent register still names H1. Only H2 is present on disk.
        p["backup"]["files"].clear()
        return repin(p)
    elif n == 9:
        ops["worker_at"] = "2026-04-08T00:21:00Z"
        ops["queues"][0].update(grant="stale-1")
    elif n == 11:
        tail["wal"].append(deepcopy(tail["wal"][0]))
    elif n == 13:
        queue = ops["queues"][0]
        ops["queues"] += [dict(queue, source=f"works-{i}", grant=f"authority-{i}", budget=1 + i % 4)
                          for i in range(1, 20)]
        tail["registry"] = register(ops["queues"])
    elif n == 15:
        accept = tail["dispatch"]["receipts"][0]
        tail["dispatch"]["receipts"].append(dict(accept, result="delivered", at="2026-04-07T23:54:00Z"))
    elif n in (16, 20, 25):
        ops["regions"].update(prefer="B", disabled=["A"] if n == 16 else [])
        if n == 20:
            ops["regions"]["replica_sha256"] = "b" * 64
    elif n == 17:
        ops["clock"].update(requested="2026-04-08T09:10:00Z", boot="2026-04-08T09:14:00Z",
                            copied="2026-04-08T09:30:00Z", parsed="2026-04-08T09:48:00Z",
                            attachments="2026-04-08T09:55:00Z", verified="2026-04-08T10:05:00Z")
        ops.update(registry_at="2026-04-08T09:32:00Z", worker_at="2026-04-08T09:33:00Z")
        tail["dispatch"]["as_of"] = tail["through"] = ops["clock"]["verified"]
    elif n == 19:
        ops["weekly_full"].pop(0)
    elif n == 21:
        ops["steps"].append(dict(action="replace_expired_route_key", actor="duty",
                                 at="2026-04-08T00:48:00Z", expired="route-2", replacement="route-3"))
    elif n == 22:
        ops["on_duty"] = ["reserve"]
    elif n == 23:
        tail["deletions"].append(dict(subscriber="S9", at="2026-04-08T00:47:00Z"))
    elif n == 26:
        tail["links"][-1]["boq_sha256"] = "a" * 64
        ops["queues"][0]["cursor_valid"] = False
    p["tail_sha256"] = digest(tail)
    return p
