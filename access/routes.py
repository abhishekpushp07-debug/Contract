"""Local website and API handlers. Only a trusted resolver may supply policy facts."""

from dataclasses import dataclass
from hashlib import sha256
from html import escape
from http import HTTPStatus

from identity.model import encode
from policy.model import require
from .checks import array, bounded, code, keys
from .policy import RULES, authorize

LIMIT = 262144
GET = {"notice.read", "document.read", "invoice.read", "contact.export", "preference.read",
       "credential.read", "counts.export", "actions.inventory"}
WARNING = ("Offline snapshot only. Verify identity, time, permissions, issuer evidence and store "
           "completeness separately. No changes were committed.")


@dataclass(frozen=True)
class Response:
    status: int
    media: str
    body: bytes
    trace: dict  # Private. Never send the trace in a response.

    def headers(self):
        fields = [("Cache-Control", "private, no-store"), ("Content-Type", self.media),
                  ("Content-Length", str(len(self.body))), ("X-Content-Type-Options", "nosniff")]
        if self.media == "application/octet-stream":
            fields.append(("Content-Disposition", "attachment"))
        return fields


def _render(channel, status, payload, decision):
    if status == 200 and type(payload) is bytes:
        media, body = "application/octet-stream", payload
    else:
        text = encode(payload if status == 200 else dict(allowed=False))
        if channel == "website":
            media = "text/html; charset=utf-8"
            text = '<!doctype html><html lang="en"><title>Access</title><body><pre>' + escape(text) + '</pre></body></html>'
        else:
            media = "application/json"
        body = text.encode()
    route = dict(channel=channel, status=status,
                 file_bytes=len(body) if media == "application/octet-stream" else 0)
    return Response(status, media, body, dict(decision, route=route))


def controls(actor, operations):
    """Project the permitted controls. Hidden controls never replace server authorization."""
    bounded(operations)
    visible = []
    for request in array(operations, 32):
        keys(request, "action target")
        if authorize(actor, request["action"], request["target"])["allowed"]:
            visible.append(dict(action=request["action"], id=request["target"]["id"]))
    return visible


def handle(actor, method, path, target, read):
    """Route one exact request. Reader accepts a scoped key tuple and a byte limit."""
    require(type(path) is str and len(path) <= 320 and method in ("GET", "POST"), "Invalid request")
    parts = path.split("/")
    require(len(parts) == 7 and parts[0] == "" and parts[1] in ("website", "api"), "Unknown path")
    _, channel, tenant, source, kind, item, action = parts
    require(action in RULES and method == ("GET" if action in GET else "POST"), "Unknown operation")
    require(type(target) is dict and all(target.get(k) == code(v) for k, v in zip(
        ("tenant", "source", "kind", "id"), (tenant, source, kind, item))), "Wrong resource")
    decision = authorize(actor, action, target)
    if not decision["allowed"]:
        return _render(channel, 403, None, decision)
    effect = decision["effect"]
    if action == "document.read":
        key = (tenant, source, kind, item, effect["copy"])
        expected = target["details"]["sha256"]
        content = read(key, LIMIT + 1)
        if type(content) is not bytes or not 0 < len(content) <= LIMIT or sha256(content).hexdigest() != expected:
            return _render(channel, 409, None, decision)
        return _render(channel, 200, content, decision)
    # Explicitly project public responses. Neither the audit log nor internal state is a view.
    view = dict(allowed=True)
    if action == "invoice.read":
        view["invoice"] = effect
    elif action == "counts.export":
        view["counts"] = effect["counts"]
    elif action == "notice.read":
        view["notice"] = item
    elif action == "deletion.verify":
        view["propagated"] = effect["propagated"]
    elif action == "actions.inventory":
        view["actions"] = effect["actions"]
    return _render(channel, 200, view, decision)


def application(resolve, read, record):
    """Build a socket-free WSGI app. The host provides fresh trusted context on every call."""
    def app(environ, start_response):
        try:
            require(not environ.get("QUERY_STRING"), "Queries unsupported")
            actor, target = resolve(environ)
            response = handle(actor, environ.get("REQUEST_METHOD"), environ.get("PATH_INFO"), target, read)
            record(response.trace)
        except (ValueError, KeyError, OSError, TypeError, OverflowError, RecursionError):
            response = _render("api", 403, None, {})
        start_response(f"{response.status} {HTTPStatus(response.status).phrase}", response.headers())
        return [response.body]
    return app


def replay(panel):
    """Replay ordered independent snapshots, optionally through a route and an in-memory copy store."""
    bounded(panel)
    keys(panel, "requests", "copies")
    copies = {}
    for row in array(panel.get("copies", []), 16):
        keys(row, "tenant source kind id copy body")
        key = tuple(code(row[k]) for k in ("tenant", "source", "kind", "id", "copy"))
        require(key not in copies and type(row["body"]) is str, "Invalid offline copy")
        copies[key] = row

    requests, decisions = array(panel["requests"], 64), []
    require(requests, "Empty panel")
    for row in requests:
        keys(row, "actor target action", "route preview")
        actor, action, target = row["actor"], row["action"], row["target"]
        if "route" not in row:
            require("preview" not in row, "Preview requires a route")
            decisions.append(authorize(actor, action, target))
            continue
        route = row["route"]
        keys(route, "method path")
        require(type(route["path"]) is str and route["path"].rsplit("/", 1)[-1] == action, "Route mismatch")
        reads = []

        def read(key, limit):
            reads.append(list(key))
            return copies[key]["body"].encode()[:limit] if key in copies else None

        extra = {}
        if "preview" in row:
            require(row["preview"] is True, "Unexpected preview flag")
            extra["controls"] = controls(actor, [dict(action=action, target=target)])
        response = handle(actor, route["method"], route["path"], target, read)
        decisions.append(dict(response.trace, reads=reads, **extra))
    return dict(decisions=decisions, warning=WARNING)
