"""Shared limits for a whole tree, including nested files."""

from budget.model import fields, number

CEILINGS = dict(members=100, expanded_bytes=4 * 1024 * 1024, depth=2,
                canvas=16_000_000, pages=256, preview_bytes=4096)


class Hold(ValueError):
    def __init__(self, reason, state="malformed"):
        super().__init__(reason)
        self.reason = reason
        self.state = state


def check(ok, reason, state="malformed"):
    if not ok:
        raise Hold(reason, state)


class Budget:
    def __init__(self, limits):
        fields(limits, "", " ".join(CEILINGS))
        self.limits = {k: number(limits.get(k, v), v) for k, v in CEILINGS.items()}
        self.used = dict(members=0, expanded_bytes=0, pages=0)

    def remaining(self, resource):
        return self.limits[resource] - self.used[resource]

    def charge(self, resource, amount):
        check(0 <= amount <= self.remaining(resource), resource + "_limit", "oversized")
        self.used[resource] += amount
