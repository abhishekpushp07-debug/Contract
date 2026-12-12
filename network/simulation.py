"""Run the transfer loop with scripted answers and in-memory streams only."""
import asyncio
import socket
import ssl

from policy.model import fields, require, rows
from .client import Credential, _run


def _text(value):
    require(isinstance(value, str) and value.isascii() and value.isprintable(), "Expected ASCII")
    return value


def _url(value, signed):
    require(isinstance(value, str) and type(signed) is bool, "Invalid synthetic locator")
    return value + ("?signature=SYNTHETIC-QUERY-MARKER" if signed else "")


def _delay(value):
    require(type(value) is int and 0 <= value <= 600000, "Invalid elapsed time")
    return value


def _validate(step):
    fields(step, "", "status location signed connect_ms tls_error chunks")
    status = step.get("status", 200)
    require(type(status) is int and 100 <= status <= 599, "Invalid response status")
    require(type(step.get("tls_error", False)) is bool, "Invalid TLS outcome")
    _delay(step.get("connect_ms", 0))
    if "location" in step:
        _url(_text(step["location"]), step.get("signed", False))
    else:
        require("signed" not in step, "Missing Location")
    for chunk in rows(step.get("chunks", []), "chunks"):
        fields(chunk, "data", "ms")
        _delay(chunk.get("ms", 0))
        require(_text(chunk["data"]), "Empty body fragment")


class _Stream:
    def __init__(self, script, peer, tls, step):
        self.script, self.peer, self.tls = script, peer, tls
        self.transport = self
        self.chunks = [(row.get("ms", 0), row["data"].encode())
                       for row in step.get("chunks", [])]
        size = sum(len(data) for _, data in self.chunks)
        headers = [f"HTTP/1.1 {step.get('status', 200)} Synthetic", f"Content-Length: {size}"]
        if "location" in step:
            headers.append("Location: " + _url(step["location"], step.get("signed", False)))
        self.lines = iter((line + "\r\n").encode() for line in [*headers, ""])

    def get_extra_info(self, key):
        return {"peername": self.peer, "ssl_object": self.tls}.get(key)

    def abort(self):
        self.script.closed += 1

    def close(self):
        self.abort()

    def write(self, request):
        first, *headers = request.decode("ascii").split("\r\n")
        require(first.startswith("GET ") and first.endswith(" HTTP/1.1"), "Expected GET")
        fields = dict(line.split(": ", 1) for line in headers if line)
        self.script.wire.append(dict(host=fields["Host"], agent=fields["User-Agent"],
                                     authenticated="Authorization" in fields,
                                     query="?" in first))

    async def drain(self):
        pass

    async def readline(self):
        return next(self.lines, b"")

    async def read(self, length):
        delay, data = self.chunks.pop(0)
        self.script.ms += delay
        if len(data) > length:
            self.chunks.insert(0, (0, data[length:]))
        return data[:length]


class _Script:
    def __init__(self, trial):
        self.dns = trial["dns"]
        self.steps = iter(trial["steps"])
        self.ms = self.closed = 0
        self.wire, self.lookups, self.connections = [], [], []

    async def resolve(self, host, port):
        self.lookups.append(host)
        if host not in self.dns:
            raise socket.gaierror()
        return self.dns[host]

    async def connect(self, ip, port, **options):
        step = next(self.steps, None)
        require(step is not None, "Missing simulated connection")
        tls = options.get("ssl")
        verified = bool(tls and tls.check_hostname and tls.verify_mode == ssl.CERT_REQUIRED)
        self.connections.append(dict(ip=ip, port=port, verified_tls=verified,
                                     server_name=options.get("server_hostname")))
        self.ms += step.get("connect_ms", 0)
        if step.get("tls_error"):
            raise ssl.SSLCertVerificationError("Synthetic certificate failure")
        stream = _Stream(self, (ip, port), tls, step)
        return stream, stream


def decide(trial):
    """Rehearse network rules only. Synthetic permission cannot start a collector."""
    fields(trial, "policy url dns steps", "signed credential_origin")
    require(isinstance(trial["dns"], dict), "Missing DNS table")
    for host, addresses in trial["dns"].items():
        _text(host)
        for address in rows(addresses, "addresses"):
            _text(address)
    for step in rows(trial["steps"], "steps"):
        _validate(step)
    script = _Script(trial)
    url = _url(trial["url"], trial.get("signed", False))
    credential = None
    if "credential_origin" in trial:
        credential = Credential(_text(trial["credential_origin"]), "SYNTHETIC-BEARER-MARKER")
    audit, body = asyncio.run(_run(
        url, trial["policy"], lambda target: "simulated", lambda: script.ms / 1000,
        script.resolve, script.connect, credential))
    return dict(audit, mode="simulation", wire=script.wire, lookups=script.lookups,
                connections=script.connections, closed=script.closed, elapsed_ms=script.ms,
                received_bytes=len(body) if body is not None else 0)
