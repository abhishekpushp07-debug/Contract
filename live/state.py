"""Save one worker's state and restore it after a restart.

A snapshot is plain JSON data with sorted keys: each route's state (its stop,
last attempt, which is also the cadence clock, and last success), the stopped
hosts, the job journal and the event log. Restoring checks every field against
the worker's own reviewed profile and refuses anything malformed with
ValueError. The saved clocks and stops must also agree with the saved event
log, so a damaged or foreign snapshot cannot resume a stopped route or host or
shorten an interval. Snapshots carry no signature: a forgery consistent in
every field is not detected here. Host capacity is not saved: no request
survives a restart.
"""
from datetime import datetime
import json
import re

from network.rules import identifier
from policy.model import fields, require

from .routes import RouteBook


FORMAT = "contract-live-worker"
VERSION = 1
FINAL = ("received", "blocked", "failed")
OUTCOME = ("job route kind at status reason http_status network error gate requests material "
           "alternative skipped")
MATERIAL = "resources kind received_at sha256 size uses retain retain_until state held"
EVENTS = {"started": "", "succeeded": "", "failed": "reason http_status",
          "stopped": "reason http_status host"}
_STAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
_DIGEST = re.compile(r"[0-9a-f]{64}")
_WORD = re.compile(r"[a-z][a-z0-9_]{0,63}")
_TYPE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,127}")


def _plain(data):
    return json.loads(json.dumps(data, sort_keys=True, allow_nan=False))


def dump(profile, book, journal):
    """Return the worker state as plain JSON data with sorted keys."""
    return _plain(dict(book.snapshot(), format=FORMAT, version=VERSION, source=profile["source"],
                       revision=profile["policy"]["revision"], journal=journal))


def restore(profile, saved):
    """Return (RouteBook, journal) from a snapshot of this source. Malformed input raises."""
    try:
        data = _plain(saved)
        require(data == saved, "Snapshot is not plain JSON data")
        return _restore(profile, data)
    except (TypeError, KeyError, AttributeError, IndexError, RecursionError) as exc:
        raise ValueError("Malformed snapshot") from exc


def _restore(profile, data):
    fields(data, "format version source revision routes hosts journal events")
    require(data["format"] == FORMAT and data["version"] == VERSION, "Unknown snapshot format")
    require(data["source"] == profile["source"], "Snapshot of another source")
    identifier(data["revision"])
    routes, allowed = profile["routes"], profile["hosts"]
    book = RouteBook(routes)
    _mapping(data["routes"])
    for name, state in data["routes"].items():
        require(name in routes, "Unknown route in snapshot")
        _route(state)
        book.state[name] = state
    _mapping(data["hosts"])
    for host, record in data["hosts"].items():
        require(host in allowed, "Unknown host in snapshot")
        fields(record, "at reason http_status route")
        _stop(record)
        require(record["route"] in routes and book.state[record["route"]]["status"] == "stopped",
                "A host stop needs its route stop")
    book.hosts = data["hosts"]
    require(isinstance(data["events"], list), "Expected an event list")
    for event in data["events"]:
        _event(event, routes, allowed)
    book.events = data["events"]
    _history(book)
    _mapping(data["journal"])
    for key, outcome in data["journal"].items():
        identifier(key)
        _outcome(outcome, key, routes, nested=False)
    return book, data["journal"]


def _history(book):
    """The saved clocks and stops must agree with the event log they came from."""
    latest = {}
    for event in book.events:
        latest.setdefault(event["route"], {})[event["event"]] = event
    for name, state in book.state.items():
        seen = latest.get(name, {})
        require(state["last_attempt"] == seen.get("started", {}).get("at"),
                "Cadence clock differs from the event log")
        require(state["last_success"] == seen.get("succeeded", {}).get("at"),
                "Last success differs from the event log")
        stop = seen.get("stopped")
        require(state["stopped"] == (stop and dict(at=stop["at"], reason=stop["reason"],
                                                   http_status=stop["http_status"])),
                "Route stop differs from the event log")
    # A host stop keeps the challenge as its reason, even when its route stop says clock_regressed.
    stops = [dict(at=e["at"], http_status=e["http_status"], route=e["route"], host=e["host"])
             for e in book.events if e["event"] == "stopped" and e["host"] is not None]
    require({stop["host"] for stop in stops} == book.hosts.keys(),
            "Host stops differ from the event log")
    for host, record in book.hosts.items():
        first = next(stop for stop in stops if stop["host"] == host)
        require(dict(at=record["at"], http_status=record["http_status"], route=record["route"],
                     host=host) == first, "Host stop differs from the event log")


def _mapping(value):
    require(isinstance(value, dict), "Expected a JSON object")


def _stamp(value):
    require(isinstance(value, str) and _STAMP.fullmatch(value), "Expected a UTC timestamp")
    datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")


def _optional(check, value):
    if value is not None:
        check(value)


def _word(value):
    require(isinstance(value, str) and _WORD.fullmatch(value), "Expected a reason word")


def _code(value):
    require(value is None or type(value) is int and 100 <= value <= 599, "Expected an HTTP status")


def _stop(record):
    _stamp(record["at"])
    _word(record["reason"])
    _code(record["http_status"])


def _route(state):
    fields(state, "status last_attempt last_success last_sha256 stopped health")
    require(state["status"] in ("active", "stopped"), "Unknown route status")
    _optional(_stamp, state["last_attempt"])
    _optional(_stamp, state["last_success"])
    require((state["last_success"] is None) == (state["last_sha256"] is None),
            "A last success needs its digest")
    _optional(lambda digest: require(isinstance(digest, str) and _DIGEST.fullmatch(digest),
                                     "Expected a SHA-256 digest"), state["last_sha256"])
    require(state["last_success"] is None or state["last_attempt"] is not None,
            "A last success needs a last attempt")
    require((state["status"] == "stopped") == (state["stopped"] is not None),
            "A stopped route needs its stop record")
    if state["stopped"] is not None:
        fields(state["stopped"], "at reason http_status")
        _stop(state["stopped"])
    _health(state)


def _health(state):
    """Health must be what the route book derives from the saved clocks."""
    health = state["health"]
    if health is None:
        return
    _mapping(health)
    require(health.get("result") in ("success", "failed"), "Unknown health result")
    probe = RouteBook(["probe"])
    if state["last_success"] is not None:
        probe.succeed("probe", state["last_success"], state["last_sha256"])
    if health["result"] == "failed":
        _stamp(health.get("lastAttempt"))
        _code(health.get("httpStatus"))
        probe.fail("probe", health["lastAttempt"], "failed", health["httpStatus"])
    require(probe.state["probe"]["health"] == health, "Health does not match the route clocks")


def _event(event, routes, allowed):
    _mapping(event)
    require(event.get("event") in EVENTS, "Unknown event")
    fields(event, "route at event " + EVENTS[event["event"]])
    require(event["route"] in routes, "Unknown route in event")
    _stamp(event["at"])
    if event["event"] in ("failed", "stopped"):
        _word(event["reason"])
        _code(event["http_status"])
    if event["event"] == "stopped":
        require(event["host"] is None or event["host"] in allowed, "Unknown host in event")


def _outcome(outcome, key, routes, nested):
    fields(outcome, OUTCOME)
    require(outcome["job"] == key, "Journal entry of another job")
    require(outcome["route"] in routes, "Unknown route in journal")
    route = routes[outcome["route"]]
    require(outcome["kind"] == route["kind"], "Journal kind differs from its route")
    _stamp(outcome["at"])
    require(outcome["status"] in FINAL, "Only final outcomes are journaled")
    _word(outcome["reason"])
    _code(outcome["http_status"])
    _optional(_word, outcome["network"])
    _optional(lambda name: require(isinstance(name, str) and _TYPE.fullmatch(name),
                                   "Expected an exception type name"), outcome["error"])
    _mapping(outcome["gate"])
    require(all(isinstance(v, str) for v in outcome["gate"].values()), "Expected gate statuses")
    require(isinstance(outcome["requests"], list), "Expected a request list")
    for request in outcome["requests"]:
        fields(request, "url grant status")
        require(isinstance(request["url"], str) and request["url"].startswith("https://"),
                "Expected an HTTPS request")
        identifier(request["grant"])
        _code(request["status"])
    if outcome["status"] == "received":
        fields(outcome["material"], MATERIAL)
        require(isinstance(outcome["material"]["sha256"], str)
                and _DIGEST.fullmatch(outcome["material"]["sha256"]), "Expected a digest")
    else:
        require(outcome["material"] is None, "Only received outcomes carry material")
    require(isinstance(outcome["skipped"], list), "Expected a skipped list")
    alternatives = [] if nested else route["alternatives"]
    for skipped in outcome["skipped"]:
        fields(skipped, "route reason")
        require(skipped["route"] in alternatives, "Skipped route is not an alternative")
        _word(skipped["reason"])
    alternative = outcome["alternative"]
    if alternative is not None:
        require(not nested and outcome["status"] == "blocked", "Unexpected alternative")
        _outcome(alternative, key, routes, nested=True)
        require(alternative["route"] in alternatives, "Alternative is not authorised")
