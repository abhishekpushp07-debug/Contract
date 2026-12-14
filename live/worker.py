"""Isolated, read-only retrieval worker for one reviewed source.

A job names a route from the reviewed profile, never a URL. The worker checks
the publisher policy gate, then the route's destination against the source's
exact HTTPS allowlist. During retrieval it checks every hop again at the
resolver and connector seams, independently of the network client. It sends
GET requests only, never a credential or cookie, writes no files and keeps an
in-memory journal. The caller injects the resolver, connector and clock. There
are no defaults for them, so nothing here can reach a network by accident.

Two clocks: the network client rechecks publisher permission for each hop at
the system clock and cannot take an injected one. `system_clock` (real UTC by
default, the only default here) is therefore compared with `clock` before each
attempt. A difference above 120 seconds refuses the attempt as `clock_skew`,
with no request and no state change.

Any exception from the injected resolver or connector ends the attempt as
blocked with reason "error". Only the exception type name is recorded.

`snapshot()` returns the route stops, cadence clocks, journal and events as
plain JSON data. A worker built with `restore=` that data keeps every stop,
interval and journaled outcome across a restart; see live/state.py.
"""
import asyncio
from copy import deepcopy
from datetime import datetime, timezone

from network.client import retrieve
from network.policy import Blocked
from network.rules import identifier
from policy.model import fields, require

from .gate import admissible, combine, decide, hold
from .limits import HostCapacity, deadline, response_limits
from .outcomes import classify
from .profile import load
from .redirects import follows, scope
from .routes import RouteBook
from . import state


class _Seams:
    """Recheck each hop at the resolver and connector, before any traffic."""

    def __init__(self, grants, resolver, connect):
        self.pins = {}
        for grant in grants:
            self.pins.setdefault(grant["origin"].split("/")[2], set()).update(grant["addresses"])
        self._resolver, self._connect = resolver, connect

    async def resolve(self, host, port):
        if port != 443 or host not in self.pins:
            raise Blocked("destination_review", host)
        return await self._resolver(host, port)

    async def connect(self, address, port, **options):
        host = options.get("server_hostname")
        if (port != 443 or host not in self.pins or address not in self.pins[host]
                or options.get("ssl") is None):
            raise Blocked("destination_review")
        return await self._connect(address, port, **options)


SKEW_SECONDS = 120


def _system_now():
    return datetime.now(timezone.utc)


def _aware(clock):
    moment = clock()
    require(isinstance(moment, datetime) and moment.utcoffset() is not None,
            "Expected an aware clock")
    return moment.astimezone(timezone.utc)


class Worker:
    """One reviewed source. Construct again for each new profile revision."""

    def __init__(self, profile, *, resolver, connect, clock, system_clock=_system_now,
                 restore=None):
        require(callable(resolver) and callable(connect) and callable(clock)
                and callable(system_clock), "Inject a resolver, connector and clock")
        self.profile = load(profile)
        self._resolver, self._connect, self._clock = resolver, connect, clock
        self._system_clock = system_clock
        self.routes = RouteBook(self.profile["routes"])
        self.capacity = HostCapacity(self.profile["hosts"], self.profile["capacity"])
        self.journal = {}
        if restore is not None:
            self.routes, self.journal = state.restore(self.profile, restore)

    def snapshot(self):
        """Plain JSON data with sorted keys for restore= after a restart."""
        return state.dump(self.profile, self.routes, self.journal)

    async def run(self, job):
        """Return (outcome, body). A journaled job replays without a new request.

        When a blocked route prompts an alternative check, the body is the alternative's.
        """
        fields(job, "key route")
        identifier(job["key"])
        require(job["route"] in self.profile["routes"], "Unknown route")
        entry = self.journal.get(job["key"])
        if entry is not None:
            require(entry["route"] == job["route"], "Conflicting job replay")
            return deepcopy(entry), None
        outcome, body = await self._attempt(job["key"], job["route"])
        if outcome["status"] == "blocked":
            outcome["alternative"], body = await self._alternative(job["key"], job["route"],
                                                                   outcome["skipped"])
        if outcome["status"] not in ("refused", "deferred"):
            self.journal[job["key"]] = deepcopy(outcome)
        return outcome, body

    async def _alternative(self, key, name, skipped):
        """Check the first permitted alternative now. It never cascades further.

        A refused or deferred alternative sends nothing and changes no state.
        Returns (alternative outcome or None, its body or None).
        """
        for other in self.profile["routes"][name]["alternatives"]:
            result, body = await self._attempt(key, other)
            if result["status"] not in ("refused", "deferred"):
                return result, body
            skipped.append(dict(route=other, reason=result["reason"]))
        return None, None

    def _decide(self, url, route, at):
        """Decide a redirect hop. A URL outside the catalogue yields None."""
        resource = self.profile["locations"].get(url)
        if resource is None:
            return None
        return decide(self.profile["panel"], resource, route["kind"], at, route["interval_minutes"])

    async def _attempt(self, key, name):
        route = self.profile["routes"][name]
        now = _aware(self._clock)
        at = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        outcome = dict(job=key, route=name, kind=route["kind"], at=at, status="refused",
                       reason=None, http_status=None, network=None, error=None, gate=None,
                       requests=[], material=None, alternative=None, skipped=[])
        if abs((now - _aware(self._system_clock)).total_seconds()) > SKEW_SECONDS:
            return dict(outcome, reason="clock_skew"), None
        reason = self.routes.refusal(name, route["hosts"], at, route["interval_minutes"])
        if reason:
            return dict(outcome, reason=reason), None
        decision = decide(self.profile["panel"], route["resource"], route["kind"], at,
                          route["interval_minutes"])
        outcome["gate"] = {k: v["status"] for k, v in decision["decisions"].items()}
        if not decision["retrieval"]:
            return dict(outcome, reason=decision["refusal"]), None
        policy = self.profile["policy"]
        limits = response_limits(route["kind"], self.profile["limits"])
        try:
            scoped = scope(dict(policy, limits=dict(policy["limits"], **limits)),
                           self.profile["panel"], route["urls"])
        except Blocked as exc:
            return dict(outcome, reason=exc.reason), None
        acquired = False
        try:
            if not self.capacity.acquire(route["hosts"], route["kind"]):
                return dict(outcome, status="deferred", reason="capacity"), None
            acquired = True
            seams = _Seams(scoped["policy"]["grants"], self._resolver, self._connect)
            self.routes.start(name, at)
            async with asyncio.timeout(deadline(limits)):
                audit, body = await retrieve(route["url"], scoped["policy"], scoped["panel"],
                                             credential=None, resolver=seams.resolve,
                                             connect=seams.connect)
        except TimeoutError:
            # Backstop only. The network client normally stops first.
            audit, body = dict(complete=False, reason="stalled", requests=[]), None
        except Exception as exc:
            # Never record the message: it may carry caller or resolver data.
            audit, body = dict(complete=False, reason="error", requests=[]), None
            outcome["error"] = type(exc).__name__
        finally:
            if acquired:
                self.capacity.release(route["hosts"])
        status, reason, code, host = classify(audit, route["kind"], body)
        if status == "received" and not follows(audit, scoped["urls"]):
            status, reason, body = "blocked", "unexpected_redirect", None
        if status == "received":
            # The bytes carry the strictest rights of every resource that served them.
            hops = [self._decide(r["url"], route, at) for r in audit["requests"][1:]]
            combined = combine([decision, *hops])
            if not admissible(combined):
                status, reason, body = "blocked", combined["refusal"], None
        outcome.update(status=status, reason=reason, http_status=code,
                       network=None if audit["complete"] else audit["reason"],
                       requests=[dict(url=r["url"], grant=scoped["entries"][r["grant"]],
                                      status=r.get("status")) for r in audit["requests"]])
        if status == "received":
            outcome["material"] = hold(combined, body)
            self.routes.succeed(name, at, outcome["material"]["sha256"])
            return outcome, body
        if status == "blocked":
            self.routes.stop(name, at, reason, code, host if reason == "access_challenge" else None)
        else:
            self.routes.fail(name, at, reason, code)
        return outcome, None
