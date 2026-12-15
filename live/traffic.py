"""B04.06-10: a pure, deterministic traffic budget. No network, no sleeps; the clock is injected.

Budgets are keyed by HOST and reset at IST midnight; stored instants are UTC strings. A page that does not fit
waits in `outstanding` (never dropped, never counted as released). Portals on one host get weighted shares of it.
Each class (discovery, amendment, archive) has a reserved share; the archive class reserves nothing and may only
spend what is left once every other class's unused reservation is set aside, so it can never borrow from them.
Like live/gepnic_run.py, a host keeps a minimum gap between requests and honours a capped Retry-After.
"""
from copy import deepcopy
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
CLASSES = ("amendment", "discovery", "archive")  # drain priority: urgent corrections first
RESERVED = ("discovery", "amendment")
GAP = 8.0  # seconds between requests to one host (as gepnic_run.SPACING)
BACKOFF_CAP = 300.0


def utc(seconds):
    return datetime.fromtimestamp(int(seconds), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ist_day(seconds):
    """The IST calendar day (budget day) of an epoch second."""
    return datetime.fromtimestamp(seconds, IST).date().isoformat()


def _count(value, what, low=0):
    if type(value) is not int or value < low:
        raise ValueError(f"Invalid {what}: need an integer of at least {low}")
    return value


class Ledger:
    """hosts: {host: {daily, reserve: {discovery, amendment}}}; portals: {portal: (host, weight)}."""

    def __init__(self, hosts, portals, clock, gap=GAP):
        self.clock, self.gap, self.hosts, self.portals = clock, gap, {}, {}
        for host, row in hosts.items():
            daily = _count(row["daily"], "daily ceiling", 1)
            reserve = dict(row.get("reserve", {}))
            if set(reserve) - set(RESERVED):
                raise ValueError("Invalid reserve: only discovery and amendment reserve; archive takes the rest")
            reserve = {c: _count(reserve.get(c, 0), f"{c} reserve") for c in RESERVED}
            if sum(reserve.values()) > daily:
                raise ValueError("Invalid reserve: reserves exceed the daily ceiling")
            self.hosts[host] = dict(daily=daily, reserve=reserve)
        for portal, (host, weight) in portals.items():
            if host not in self.hosts:
                raise ValueError(f"Unknown host for portal {portal}")
            self.portals[portal] = (host, _count(weight, "portal weight", 1))
        self.state = dict(day=None, used={}, released=[], outstanding=[], last={}, until={})

    def snapshot(self):
        return deepcopy(self.state)

    def cap(self, portal):
        """A portal's share of its host's daily ceiling: weight over the host's total weight."""
        host, weight = self.portals[portal]
        total = sum(w for h, w in self.portals.values() if h == host)
        return self.hosts[host]["daily"] * weight // total

    def submit(self, page, portal, cls):
        """Queue a page. A page already queued or released is ignored, so a replay changes nothing."""
        if portal not in self.portals or cls not in CLASSES or not isinstance(page, str) or not page:
            raise ValueError("Rejected page: unknown portal or class, or no page id")
        st = self.state
        if page in st["released"] or any(o["page"] == page for o in st["outstanding"]):
            return False
        st["outstanding"].append(dict(page=page, portal=portal, cls=cls))
        return True

    def backoff(self, host, retry_after):
        """Hold a host for a Retry-After (capped); a later hold never shortens an earlier one."""
        if host not in self.hosts or type(retry_after) not in (int, float) or retry_after < 0:
            raise ValueError("Rejected back-off: unknown host or negative wait")
        until = self.clock() + min(BACKOFF_CAP, float(retry_after))
        self.state["until"][host] = max(self.state["until"].get(host, 0.0), until)

    def _used(self, host):
        return self.state["used"].setdefault(host, dict(total=0, classes={}, portals={}))

    def _fits(self, item, now):
        host = self.portals[item["portal"]][0]
        cfg, used = self.hosts[host], self._used(host)
        if now < self.state["until"].get(host, 0.0) or now < self.state["last"].get(host, -1e18) + self.gap:
            return False
        if used["portals"].get(item["portal"], 0) >= self.cap(item["portal"]):
            return False
        held = sum(max(0, cfg["reserve"][c] - used["classes"].get(c, 0)) for c in RESERVED if c != item["cls"])
        return used["total"] + held < cfg["daily"]

    def drain(self):
        """Release every queued page that fits now, in class then arrival order. The rest stay outstanding."""
        now, st = self.clock(), self.state
        if st["day"] != ist_day(now):
            st.update(day=ist_day(now), used={})  # IST midnight: the day's counts reset
        order = sorted(st["outstanding"], key=lambda o: CLASSES.index(o["cls"]))  # stable: arrival order within
        out = []
        for item in order:
            if not self._fits(item, now):
                continue
            host, used = self.portals[item["portal"]][0], self._used(self.portals[item["portal"]][0])
            used["total"] += 1
            used["classes"][item["cls"]] = used["classes"].get(item["cls"], 0) + 1
            used["portals"][item["portal"]] = used["portals"].get(item["portal"], 0) + 1
            st["last"][host] = now
            st["released"].append(item["page"])
            out.append(dict(item, host=host, at=utc(now)))
        st["outstanding"] = [o for o in st["outstanding"] if o["page"] not in st["released"]]
        return out


def plan_detail_fetches(source, permits, change_list, known):
    """B04.08: with a permitted change list, fetch details only for notices it marks new or changed.
    change_list and known map notice id to version; without permission every known notice is fetched singly."""
    if source not in permits or type(permits[source]) is not bool:
        raise ValueError("Unknown source or a permission that is not true or false")
    if not isinstance(change_list, dict) or not isinstance(known, dict):
        raise ValueError("A change list and the known notices must each map a notice id to a version")
    if not permits[source]:
        return dict(mode="individual", requests=len(known), fetch=sorted(known), skipped=[])
    fetch = sorted(n for n, version in change_list.items() if known.get(n) != version)
    return dict(mode="change_list", requests=1 + len(fetch), fetch=fetch,
                skipped=sorted(n for n in change_list if n not in fetch))


def checks_in_final_day(slow=900, fast=300, hours=24, fast_hours=2):
    """B04.09: checks in a tender's final day: (24-2) h at 15 min = 88, plus 2 h at 5 min = 24, so 112."""
    for interval in (slow, fast):
        if _count(interval, "interval", 1) and 3600 % interval:
            raise ValueError("An interval must divide an hour")
    if not 0 < fast_hours < hours:
        raise ValueError("The final stretch must be inside the day")
    return dict(slow=(hours - fast_hours) * 3600 // slow, fast=fast_hours * 3600 // fast,
                total=(hours - fast_hours) * 3600 // slow + fast_hours * 3600 // fast)


def plan_final_day(ceiling, tenders, extra_pages=0):
    """Requests one host would take for `tenders` final days; paging adds `extra_pages` per check. Checks are
    never dropped: a plan over the ceiling is flagged `over_budget` with its excess."""
    _count(ceiling, "host ceiling", 1)
    _count(tenders, "tender count", 1)
    _count(extra_pages, "extra pages")
    checks = checks_in_final_day()["total"] * tenders
    requests = checks * (1 + extra_pages)
    return dict(checks=checks, requests=requests, ceiling=ceiling, over_budget=requests > ceiling,
                excess=max(0, requests - ceiling))
