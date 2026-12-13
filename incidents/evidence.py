"""Validate the route, clocks and recorded attempts once per incident."""
from policy.model import fields, require, rows
from telemetry import observe_source_run
from telemetry.evidence import BINDING, BOUNDARY, SUCCESS, bounded, elapsed, match, token


def failed(job):
    """An unchanged response neither signals a failure nor proves a fresh parse."""
    return not job["ok"] and job["outcome"] != "not_modified"


class Evidence:
    def __init__(self, panel):
        bounded(panel)
        fields(panel, "incident monitor review",
               "owner alert_at repair checks manifests projection snapshots canary amendments "
               "alerts correction trend sample history")
        self.incident = token(panel["incident"])
        monitor = panel["monitor"]
        fields(monitor, "identity access jobs adapter_version normalization_version now")
        self.health = observe_source_run(monitor)
        self.monitor = monitor
        self.now = monitor["now"]
        self.start = monitor["identity"]["links"][0]["evidence"]["observed_at"]
        self.binding = {k: self.health["scope"][k] for k in BINDING.split()}
        self.panel = panel
        self.review = panel["review"]
        self.scoped(self.review, "retrieval since until citation")
        token(self.review["citation"])
        state = self.review["retrieval"]
        require(state in ("allowed", "unknown", "pending", "withdrawn", "blocked"), "Bad retrieval review")
        elapsed(self.review["since"], self.now)
        require(elapsed(self.review["since"], self.review["until"]) > 0, "Empty review window")
        self.events = {}
        self.last_boundary = None
        previous = {}
        for event in self.health["events"]:
            ev = event["evidence"]
            at = ev["observed_at"] if ev else event["attempted_at"]
            ready = ev["processed_at"] if ev else at
            # Do not sequence overlapping jobs or backdate fresh observations.
            elapsed(event["attempted_at"], at)
            require(previous.get(event["feed"], "") < event["attempted_at"], "Overlapping checks")
            previous[event["feed"]] = ready
            if event["outcome"] in BOUNDARY:
                self.last_boundary = max(self.last_boundary or ready, ready)
            self.events[event["trace_id"]] = dict(
                trace_id=event["trace_id"], feed=event["feed"], status=event["status"],
                outcome=event["outcome"], attempted_at=event["attempted_at"], at=at, ready=ready,
                sha256=ev["sha256"] if ev else None, rows=event["rows"], ok=event["outcome"] in SUCCESS)
        # A dated review can supersede a denial only after the last boundary
        # finished processing. It cannot retroactively accept earlier checks.
        self.boundary = self.last_boundary is not None and not (
            self.in_window(self.now) and self.review["since"] > self.last_boundary)
        self.permitted = self.in_window(self.now) and not self.boundary

    def in_window(self, at):
        return (self.review["retrieval"] == "allowed"
                and self.review["since"] <= at < self.review["until"])

    def scoped(self, record, required, optional=""):
        fields(record, BINDING + " " + required, optional)
        match(record, self.binding)

    def items(self, name, limit):
        items = rows(self.panel.get(name, []), name)
        require(len(items) <= limit, "Too many records")
        return items

    def observed(self, at):
        elapsed(self.start, at)
        elapsed(at, self.now)
        return at

    def job(self, trace, feed=None):
        job = self.events.get(token(trace))
        require(job and (feed is None or feed == job["feed"]), "Trace outside expected feed")
        return job


def distinct(values, limit):
    ids = [token(item) for item in rows(values, "IDs")]
    require(len(set(ids)) == len(ids) and 0 < len(ids) <= limit, "Missing, repeated or excessive IDs")
    return ids
