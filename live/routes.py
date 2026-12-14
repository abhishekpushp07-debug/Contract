"""In-memory route state for one worker.

A stopped route or host stays stopped until an operator reviews it. Nothing
here resumes a route or retries a request. Reading state changes nothing.
Health uses the register's refresh rules, so a failure never moves the success
clock or drops the last good capture. A failure dated at or before the last
success means the clock went back: the route stops as `clock_regressed` and
its health is left as it was.
"""
from copy import deepcopy
from datetime import datetime, timedelta

from register.engine import moment, summarize
from register.refresh import apply_failure


def _instant(value):
    return datetime.fromisoformat(value)


class RouteBook:
    def __init__(self, routes):
        self.state = {key: dict(status="active", last_attempt=None, last_success=None,
                                last_sha256=None, stopped=None, health=None) for key in routes}
        self.hosts = {}
        self.events = []

    def _record(self, route, at, event, **detail):
        self.events.append(dict(route=route, at=at, event=event, **detail))

    def _failed(self, route, at, status):
        """Record a failure in health. Return False, changing nothing, if the clock went back."""
        state = self.state[route]
        # A challenge page served with 200 records no HTTP failure status.
        code = status if status is not None and not 200 <= status < 300 else None
        failure = dict(at=at, result="failed", status=code)
        if state["last_success"] is None:
            state["health"] = summarize([failure], moment(at))
            return True
        if _instant(at) <= _instant(state["last_success"]):
            return False
        success = dict(at=state["last_success"], result="success", status=200, retainedCount=1)
        records = [dict(id=state["last_sha256"], checked=state["last_success"])]
        state["health"] = apply_failure(records, success, failure)
        return True

    def refusal(self, route, hosts, at, interval):
        """Return why a new attempt may not start, or None."""
        state = self.state[route]
        if state["status"] == "stopped":
            return "route_stopped"
        if any(host in self.hosts for host in hosts):
            return "host_stopped"
        last = state["last_attempt"]
        if last and _instant(at) < _instant(last) + timedelta(minutes=interval):
            return "interval"
        return None

    def start(self, route, at):
        self.state[route]["last_attempt"] = at
        self._record(route, at, "started")

    def succeed(self, route, at, digest):
        success = dict(at=at, result="success", status=200, retainedCount=1)
        self.state[route].update(last_success=at, last_sha256=digest,
                                 health=summarize([success], moment(at)))
        self._record(route, at, "succeeded")

    def fail(self, route, at, reason, status):
        if self._failed(route, at, status):
            self._record(route, at, "failed", reason=reason, http_status=status)
        else:
            self._halt(route, at, "clock_regressed", status, None)

    def stop(self, route, at, reason, status, host=None):
        """Stop a route. An access challenge also stops every route to its host."""
        if host is not None:
            self.hosts.setdefault(host, dict(at=at, reason=reason, http_status=status, route=route))
        self._halt(route, at, reason if self._failed(route, at, status) else "clock_regressed",
                   status, host)

    def _halt(self, route, at, reason, status, host):
        self.state[route].update(status="stopped",
                                 stopped=dict(at=at, reason=reason, http_status=status))
        self._record(route, at, "stopped", reason=reason, http_status=status, host=host)

    def snapshot(self):
        return deepcopy(dict(routes=self.state, hosts=self.hosts, events=self.events))
