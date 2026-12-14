"""B02 group 1 controls: publisher policy gate, read-only worker, redirect checks, stream caps and fallback."""
from copy import deepcopy

from network.policy import Blocked, parse, select
from rights import evaluate

from v3.b02.common import Rejected, sha256

URL_LIMIT = 2048
REDIRECTS = (301, 302, 303, 307, 308)
# Gate stage -> action understood by the existing rights evaluator.
STAGES = {"cadence": "listing", "access": "retrieve", "processing": "extract",
          "retention": "retain", "redistribution": "display_title"}


def _decide(terms, requests):
    report = evaluate(dict(terms, requests=requests))
    return {d["id"]: {"status": d["status"], "reason": d["reason"], "rules": d["active"]}
            for d in report["decisions"]}


def policy_gate(terms, field_scopes, request):
    """B02.01 Decide every stage against dated terms; unknown processing leaves the material unprocessed."""
    rid, at = request["resource"], request["at"]
    asks = []
    for stage, action in STAGES.items():
        ask = {"id": stage, "at": at, "resource": rid, "action": action}
        if action == "listing":
            ask["interval_minutes"] = request["interval_minutes"]
        asks.append(ask)
    for attachment in request.get("attachments", []):
        asks.append({"id": "attachment-" + attachment, "at": at, "resource": attachment, "action": "retrieve"})
    decisions = _decide(terms, asks)
    stopped = sorted(k for k, d in decisions.items() if d["status"] != "allow")
    wanted = list(request.get("fields", []))
    processed, held = [], wanted
    if decisions["access"]["status"] != "allow":
        material = "not-retrieved"
    elif decisions["processing"]["status"] != "allow":
        material = "unprocessed"
    else:
        permitted = set()
        for rule in decisions["processing"]["rules"]:
            permitted.update(field_scopes.get(rule, ()))
        processed = [f for f in wanted if f in permitted]
        held = [f for f in wanted if f not in permitted]
        material = "processed" if not held else "partly-processed"
        stopped += ["field:" + f for f in held]
    return {"resource": rid, "at": at, "decisions": decisions, "material": material,
            "processed_fields": processed, "held_fields": held, "stopped": stopped}


class Worker:
    """B02.02 Read-only worker: registered route IDs only, destination rechecked before every dispatch."""

    def __init__(self, routes, grants, transport):
        self._routes = dict(routes)
        self._grants = [dict(g) for g in grants]
        self._transport = transport
        self.wire = []

    def _target(self, url, previous=None):
        try:
            target = parse(url, URL_LIMIT, previous)
            select(self._grants, target)
        except Blocked as exc:
            raise Rejected(exc.reason, host=exc.host) from None
        return target

    def _send(self, target):
        url = target.origin + target.resource
        self._target(url)  # recheck the exact destination immediately before dispatch
        request = {"method": "GET", "url": url}
        self.wire.append(request)
        return self._transport(dict(request))

    def _route(self, route_id, caller_url=None):
        if route_id not in self._routes:
            raise Rejected("unknown-route", route=route_id)
        url = self._routes[route_id]
        if caller_url is not None and caller_url != url:
            raise Rejected("caller-url-conflict", route=route_id)
        return self._target(url)

    def fetch(self, route_id, caller_url=None):
        return self._send(self._route(route_id, caller_url))

    def fetch_link(self, route_id, href):
        """B02.02 Follow a link found on a registered page only if its resolved destination is approved."""
        return self._send(self._target(href, self._route(route_id)))

    def follow(self, route_id, max_hops=3):
        """B02.03 Manual redirects: each Location is resolved against the current URL and checked anew."""
        target, hops = self._route(route_id), []
        for hop in range(max_hops + 1):
            response = self._send(target)
            hops.append({"url": target.origin + target.resource, "status": response["status"]})
            if response["status"] not in REDIRECTS:
                status = "complete" if response["status"] == 200 else "http-error"
                body = response.get("body") or b""
                return {"route": route_id, "status": status, "hops": hops, "bytes": len(body),
                        "sha256": sha256(body)}
            location = response.get("location")
            try:
                target = self._target(location, target)
            except Rejected as exc:
                return {"route": route_id, "status": "blocked", "reason": exc.reason, "hop": hop + 1,
                        "location": location, "hops": hops}
        return {"route": route_id, "status": "blocked", "reason": "too-many-redirects", "hops": hops}


def meter(chunks, *, max_bytes, max_ms, stall_ms, declared_length=None):
    """B02.04 Count streamed bytes and elapsed time against hard caps and stop at the first breach."""
    kept, last = bytearray(), 0

    def stop(reason, at_ms):
        return {"status": "stopped", "reason": reason, "bytes": len(kept), "elapsed_ms": at_ms, "sha256": None}

    for data, at_ms in chunks:
        if at_ms - last > stall_ms:
            return stop("stalled", min(last + stall_ms, max_ms))
        if at_ms > max_ms:
            return stop("duration", max_ms)
        if len(kept) + len(data) > max_bytes:
            return stop("oversize", at_ms)
        kept += data
        last = at_ms
    if declared_length is not None and len(kept) != declared_length:
        return stop("short", last)
    return {"status": "complete", "reason": None, "bytes": len(kept), "elapsed_ms": last, "sha256": sha256(bytes(kept))}


class HostSlots:
    """B02.04 Per-host concurrency where routine jobs can never take the slots reserved for corrections."""

    def __init__(self, host, total, reserved):
        self.host, self.total, self.reserved = host, total, reserved
        self.held = {}

    def acquire(self, job, kind):
        if job in self.held:
            return "held"
        if len(self.held) >= self.total:
            return "host-full"
        routine = sum(1 for k in self.held.values() if k == "routine")
        if kind == "routine" and routine >= self.total - self.reserved:
            return "reserved-for-correction"
        self.held[job] = kind
        return "granted"

    def release(self, job):
        self.held.pop(job, None)


def block_route(board, route_id, at, terms, reason):
    """B02.05 Latch a refused route closed, keep its last success and queue permitted alternatives now."""
    board = deepcopy(board)
    route = board["routes"][route_id]
    route.update(state="blocked", blocked_at=at, blocked_reason=reason)
    target = route["target"]
    due = board["due"][target]
    alternatives = sorted(rid for rid, r in board["routes"].items()
                          if r["target"] == target and rid != route_id and r["state"] == "open")
    asks = [{"id": rid, "at": at, "resource": board["routes"][rid]["resource"], "action": "listing",
             "interval_minutes": board["routes"][rid]["interval_minutes"]} for rid in alternatives]
    decisions = _decide(terms, asks) if asks else {}
    for rid in alternatives:
        decision = decisions[rid]
        if decision["status"] == "allow":
            board["queue"].append({"route": rid, "target": target, "due": due, "immediate": due <= at,
                                   "replaces": route_id})
        else:
            board["reviews"].append({"route": rid, "target": target, "status": decision["status"],
                                     "reason": decision["reason"]})
    return board


def check_route(board, route_id, at, terms):
    """B02.05 Re-check a route's own listing permission; any refusal latches it and seeks a fallback."""
    route = board["routes"][route_id]
    ask = [{"id": route_id, "at": at, "resource": route["resource"], "action": "listing",
            "interval_minutes": route["interval_minutes"]}]
    decision = _decide(terms, ask)[route_id]
    if decision["status"] == "allow":
        return deepcopy(board)
    return block_route(board, route_id, at, terms, decision["reason"])


def guarded_retrieve(terms, plan, worker):
    """B02-1 Retrieval starts only after cadence and rights pass; every redirect is checked hop by hop."""
    asks = [{"id": "cadence", "at": plan["at"], "resource": plan["resource"], "action": "listing",
             "interval_minutes": plan["interval_minutes"]},
            {"id": "access", "at": plan["at"], "resource": plan["resource"], "action": "retrieve"}]
    decisions = _decide(terms, asks)
    for stage in ("cadence", "access"):
        if decisions[stage]["status"] != "allow":
            return {"status": "stopped", "stage": stage, "reason": decisions[stage]["reason"],
                    "requests": len(worker.wire)}
    out = worker.follow(plan["route"])
    if out["status"] != "complete":
        return {"status": "stopped", "stage": "redirect", "reason": out.get("reason", out["status"]),
                "requests": len(worker.wire), "hops": out["hops"]}
    return {"status": "retrieved", "stage": None, "reason": None, "requests": len(worker.wire),
            "hops": out["hops"], "sha256": out["sha256"]}
