"""Process a bounded recording in order. Decisions precede every simulated action."""
from contextlib import ExitStack
from hashlib import sha256
from time import monotonic
import re

from . import page


def blank(job, reason):
    return dict(id=job["id"], source_key=job["source_key"], status="blocked", reason=reason,
                requests=0, processed=[], trace=[], frames=[], rows=[], count=None, details="restricted",
                controls={}, consent=None)


class Session:
    """One reviewed GET and one independent renderer. A stop is terminal."""

    def __init__(self, job, rule):
        self.job = job
        self.rule = rule
        self.out = blank(job, "unavailable")
        self.out.update(route=rule["url"], revision=rule["revision"], requests=1,
                        status="incomplete", reason="missing-landmark")
        limits = rule.get("limits", {})
        self.requests = limits.get("requests", 16)
        self.memory = limits.get("memory_bytes", 8 * 1024**2)
        self.timeout = limits.get("timeout_ms", 3000)
        self.loaded = 0
        self.browser = None

    def stop(self, status, reason):
        self.out.update(status=status, reason=reason, details="restricted")
        return True

    def permission(self, event):
        self.out["trace"].append("permission-withheld")

    def resource(self, event):
        if self.out["requests"] >= self.requests:
            return self.stop("terminated", "request-budget")
        self.out["requests"] += 1
        if event["method"] != "GET":
            return self.stop("blocked", "unsafe-method")
        permitted = event["url"] in self.rule.get("assets", [])
        self.out["trace"].append("asset-read" if permitted else "resource-blocked")

    def access(self, prompt):
        if prompt in ("challenge", "sign-in"):
            return self.stop("paused", prompt)
        if prompt == "essential" and self.rule.get("consent") == "essential":
            self.out["consent"] = "essential"
        elif prompt == "dismiss" and self.rule.get("dismiss_notice", False):
            self.out["trace"].append("notice-dismissed")
        elif prompt:
            return self.stop("paused", "unapproved-dialog")

    def admit(self, state):
        return state == "ready"

    def document(self, event):
        data = event["html"].encode()
        self.loaded += len(data)
        if self.loaded > self.memory:
            raise MemoryError
        main = page.parse(event["html"])
        observation = dict(at_ms=event["at_ms"], sha256=sha256(data).hexdigest())
        self.out["frames"].append(observation)
        if not page.active(main):
            observation["state"] = "hidden"
            return self.stop("incomplete", "hidden")
        prompt = page.boundary(main)
        if self.access(prompt):
            observation["state"] = "blocked"
            return True
        if self.browser:
            original = main
            main = self.browser.render(main, prompt, self.memory)
        if monotonic() >= self.deadline:
            observation["state"] = "timeout"
            return self.stop("incomplete", "timeout")
        state, records = page.listing(main)
        observation["state"] = state
        if self.out["count"] is not None:
            # A scope admits at most one complete snapshot. Never merge a later page.
            return self.stop("partial", "replacement")
        if not self.admit(state):
            self.out["reason"] = state
            return False
        controls = page.selections(main)
        if self.browser and controls != page.selections(original):
            return self.stop("incomplete", "selection-mismatch")
        missing = [c for c in self.job.get("controls", []) if c not in controls]
        if missing:
            self.out["unsupported"] = missing
            return self.stop("incomplete", "unsupported-control")
        locale = main.get("lang", "")
        if not re.fullmatch(r"[a-z]{2}(?:-[A-Z]{2})?", locale) or controls.get("locale", locale) != locale:
            return self.stop("incomplete", "locale-mismatch")
        rows = page.extract(records, self.rule.get("links", []))
        if monotonic() >= self.deadline:
            return self.stop("incomplete", "timeout")
        if not rows:
            return self.stop("incomplete", "no-visible-rows")
        self.out.update(controls=controls, locale=locale, rows=rows, count=len(rows),
                        status="complete", reason="landmark", admitted_at_ms=event["at_ms"],
                        details="links-only" if any(r["href"] for r in rows) else "restricted")

    def event(self, event):
        kind = event["kind"]
        if kind == "request":
            return self.resource(event)
        if kind == "document":
            return self.document(event)
        if kind == "memory" and event["bytes"] > self.memory:
            raise MemoryError
        if kind == "permission":
            self.permission(event)
        if kind == "trace":
            # Allow only the fact of redaction. Drop even unknown header names.
            self.out["trace"].append("headers-discarded")
        if kind == "download":
            self.out["trace"].append("download-blocked")
        if kind in ("focus", "click"):
            if event["name"] != "view":
                return self.stop("blocked", "submission" if event["name"] in
                                 ("submit", "submit-bid") else "unknown-control")
            self.out["trace"].append("view")

    def run(self, browser=False):
        try:
            with ExitStack() as stack:
                if browser:
                    from .browser import local_browser
                    self.browser = stack.enter_context(local_browser(self.timeout))
                self.deadline = monotonic() + self.timeout / 1000
                for event in self.job["events"]:
                    if event["at_ms"] >= self.timeout or monotonic() >= self.deadline:
                        self.stop("incomplete", "timeout")
                        break
                    self.out["processed"].append(event["kind"])
                    if self.event(event):
                        break
                else:
                    if self.out["reason"] == "partial":
                        self.stop("partial", "missing-final-marker")
                    elif self.out["reason"] in ("waiting", "missing-landmark"):
                        self.stop("incomplete", "timeout")
        except MemoryError:
            self.stop("terminated", "memory-budget")
        return self.out
