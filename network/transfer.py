"""Bounded, single-use HTTP/1.1 GET. No cookie jar, proxies or automatic redirects."""
import asyncio
from contextlib import nullcontext
import re

from .boundary import dial
from .policy import Blocked, parse, select


class Budget:
    def __init__(self, limits, clock):
        self.limits = limits
        self.clock = clock
        self.end = clock() + limits["total_ms"] / 1000

    def check(self):
        if self.clock() >= self.end:
            raise Blocked("total_timeout")

    async def wait(self, phase, operation, *args, on_late=None):
        self.check()
        until = self.clock() + self.limits[phase + "_ms"] / 1000
        cutoff = min(until, self.end)
        reason = "total_timeout" if cutoff == self.end else phase + "_timeout"
        timer = asyncio.timeout(cutoff - self.clock())
        try:
            async with timer:
                result = await operation(*args)
        except TimeoutError:
            # A resolver or stream may have an earlier independent timeout.
            if timer.expired() or self.clock() >= cutoff:
                raise Blocked(reason) from None
            raise Blocked(phase + "_timeout") from None
        # Buffered reads and test clocks can advance without yielding to the timer.
        if self.clock() >= cutoff:
            if on_late:
                on_late(result)
            raise Blocked(reason)
        return result


async def _line(reader, budget):
    try:
        line = await budget.wait("read", reader.readline)
    except ValueError:
        raise Blocked("headers") from None
    if len(line) > 8192 or not line.endswith(b"\r\n"):
        raise Blocked("headers")
    return line[:-2]


async def _response(reader, budget, attempt):
    status = await _line(reader, budget)
    if not re.fullmatch(rb"HTTP/1\.[01] [1-5][0-9]{2}( [ -~]*)?", status):
        raise Blocked("status")
    code = attempt["status"] = int(status[9:12])
    headers = {}
    available = 32768
    for _ in range(100):
        line = await _line(reader, budget)
        if not line:
            break
        available -= len(line) + 2
        if available < 0 or not re.fullmatch(rb"[a-zA-Z0-9-]+:[ \t!-~]*", line):
            raise Blocked("headers")
        key, value = line.decode("ascii").split(":", 1)
        key = key.lower()
        if key in ("location", "content-length", "transfer-encoding", "content-encoding"):
            if key in headers:
                raise Blocked("headers")
            headers[key] = value.strip()
    else:
        raise Blocked("headers")
    if code in {301, 302, 303, 307, 308}:
        if not headers.get("location"):
            raise Blocked("location")
        return headers["location"], None
    if code != 200:
        raise Blocked("http_status")
    # Only materialize a complete, identity-encoded, fixed-length file.
    length = headers.get("content-length", "")
    if ("transfer-encoding" in headers or headers.get("content-encoding", "").lower()
            not in ("", "identity") or not re.fullmatch(r"[0-9]{1,18}", length)):
        raise Blocked("framing")
    size = int(length)
    if not 0 < size <= budget.limits["body_bytes"]:
        raise Blocked("body_size")
    body = bytearray()
    while len(body) < size:
        data = await budget.wait("read", reader.read, min(65536, size - len(body)))
        if not data:
            raise Blocked("incomplete")
        body.extend(data)
    return None, bytes(body)


async def transfer(url, policy, authorize, budget, resolver, connect, audit, credential=None, guard=nullcontext):
    """Internal loop. The public client selects the permission and transport adapters."""
    visited = set()
    previous = None
    while True:
        budget.check()
        target = parse(url, policy["limits"]["url_bytes"], previous)
        if target in visited:
            raise Blocked("redirect_loop")
        visited.add(target)
        grant = select(policy["grants"], target)
        if previous and target.origin != previous.origin:
            credential = None
        if credential and (target.port != 443 or credential.origin != target.origin):
            raise Blocked("credential_scope")
        with guard(target):
            authorize(target)
        reader, writer, address = await budget.wait(
            "connect", dial, target, grant, resolver, connect, guard,
            on_late=lambda opened: opened[1].transport.abort())
        try:
            head = (f"GET {target.resource} HTTP/1.1\r\nHost: {target.host}\r\n"
                    f"User-Agent: {policy['agent']}\r\nAccept-Encoding: identity\r\nConnection: close\r\n")
            if credential:
                head += f"Authorization: Bearer {credential.token}\r\n"
            # Serialize policy withdrawal with the last check and synchronous
            # write. No database lock is held while awaiting network operations.
            with guard(target):
                permission = authorize(target)
                budget.check()
                writer.write((head + "\r\n").encode("ascii"))
            attempt = dict(url=target.redacted, address=address, grant=grant["id"],
                           permission=permission, authenticated=credential is not None)
            audit["requests"].append(attempt)
            audit["effective_url"] = target.redacted
            await budget.wait("read", writer.drain)
            url, body = await _response(reader, budget, attempt)
        finally:
            # Close every hop immediately, even if the peer stalls on shutdown.
            writer.transport.abort()
        budget.check()
        if body is not None:
            return body
        if len(visited) > policy["limits"]["redirects"]:
            raise Blocked("redirect_limit")
        previous = target
