"""Bound each response and keep host capacity in reserve for correction checks.

The network client enforces the byte and time limits of each response. It
refuses a declared length above body_bytes before reading the body, cancels a
stalled read after read_ms and stops the whole call, all hops included, at
total_ms. This module picks those limits per kind, lets a profile lower them
and adds a backstop deadline around the call. Host capacity counts this
worker's concurrent requests. Ordinary work never takes the slots reserved for
critical correction checks. Cross-process budgets stay with budget/.
"""
from policy.model import fields, require


MIB = 1024 * 1024
DEFAULTS = {
    "listing": dict(connect_ms=5000, read_ms=5000, total_ms=30000, body_bytes=2 * MIB),
    "correction": dict(connect_ms=5000, read_ms=5000, total_ms=15000, body_bytes=2 * MIB),
    "detail": dict(connect_ms=5000, read_ms=5000, total_ms=30000, body_bytes=2 * MIB),
    "document": dict(connect_ms=5000, read_ms=10000, total_ms=120000, body_bytes=32 * MIB),
}
CRITICAL = frozenset({"correction"})
CAPACITY = dict(slots=2, reserved=1)
GRACE_SECONDS = 1


def check_limits(overrides):
    """A profile may only lower a kind's default limits."""
    fields(overrides, "", " ".join(DEFAULTS))
    for kind, values in overrides.items():
        fields(values, "", " ".join(DEFAULTS[kind]))
        for name, value in values.items():
            require(type(value) is int and 0 < value <= DEFAULTS[kind][name],
                    "Limits may only be lowered")
    return overrides


def check_hosts(settings, allowed):
    """Capacity per allowlisted host. Some capacity always remains for ordinary work."""
    fields(settings, "", " ".join(allowed))
    for values in settings.values():
        fields(values, "slots reserved")
        slots, reserved = values["slots"], values["reserved"]
        require(type(slots) is int and type(reserved) is int and 0 <= reserved < slots <= 16,
                "Expected 0 <= reserved < slots <= 16")
    return settings


def response_limits(kind, overrides):
    return dict(DEFAULTS[kind], **overrides.get(kind, {}))


def deadline(limits):
    """Seconds before the backstop cancels a call the network client failed to stop."""
    return limits["total_ms"] / 1000 + GRACE_SECONDS


class HostCapacity:
    """Concurrent requests per host for one worker on one event loop."""

    def __init__(self, hosts, settings):
        self.settings = {host: dict(settings.get(host, CAPACITY)) for host in hosts}
        self.busy = dict.fromkeys(hosts, 0)

    def acquire(self, hosts, kind):
        """Take one slot on every host of a route, or none. Return whether it did."""
        for host in hosts:
            require(host in self.settings, "Host outside the allowlist")
            setting = self.settings[host]
            ceiling = setting["slots"] - (0 if kind in CRITICAL else setting["reserved"])
            if self.busy[host] >= ceiling:
                return False
        for host in hosts:
            self.busy[host] += 1
        return True

    def release(self, hosts):
        for host in hosts:
            require(self.busy[host] > 0, "Capacity released twice")
            self.busy[host] -= 1
