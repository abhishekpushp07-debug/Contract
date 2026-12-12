"""Public collector adapter. The operator CLI has no route to this transport."""
import asyncio
from contextlib import nullcontext
from dataclasses import dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
import re
import ssl
import time

import rights
from policy.model import fields, require

from .boundary import resolve
from .policy import Blocked
from .rules import digest, review
from .transfer import Budget, transfer


@dataclass(frozen=True)
class Credential:
    origin: str
    token: str = field(repr=False)

    def __post_init__(self):
        require(isinstance(self.token, str) and len(self.token) <= 2048
                and re.fullmatch(r"[A-Za-z0-9._~+/-]+=*", self.token), "Invalid token")


async def _run(url, policy, authorize, clock, resolver, connect, credential, guard=nullcontext):
    policy = review(policy)
    require(credential is None or isinstance(credential, Credential), "Expected scoped credential")
    budget = Budget(policy["limits"], clock)
    audit = dict(source=policy["source"], revision=policy["revision"], policy_sha256=digest(policy),
                 requests=[], effective_url=None, complete=False)
    try:
        body = await transfer(url, policy, authorize, budget, resolver, connect, audit, credential, guard)
    except Blocked as exc:
        audit["reason"] = exc.reason
        if exc.host:
            audit["denied_host"] = exc.host
    except ssl.SSLError:
        audit["reason"] = "tls"
    except OSError:
        audit["reason"] = "connection"
    else:
        audit.update(complete=True, reason="received", size=len(body), sha256=sha256(body).hexdigest())
        return audit, body
    return audit, None


def _permission(panel, target):
    # The rights evaluator covers only exact, static HTTPS resources.
    # Never silently promote an HTTP locator or drop its query to get a grant.
    if target.port != 443 or target.query:
        raise Blocked("permission")
    # C005 validates unique, canonical static URLs, including bare origins.
    aliases = {target.origin + target.path}
    if target.path == "/":
        aliases.add(target.origin)
    matches = [item for item in panel["resources"] if item["url"] in aliases]
    if len(matches) != 1:
        raise Blocked("permission")
    resource, = matches
    request = dict(id="egress", action="retrieve", resource=resource["id"],
                   at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    verdict, = rights.evaluate(dict(panel, requests=[request]))["decisions"]
    if verdict["status"] != "allow" or not verdict["schedule"]:
        raise Blocked("permission")
    return dict(snapshot=verdict["snapshot"], rules=verdict["active"])


async def retrieve(url, policy, panel, *, credential=None, resolver=resolve, connect=asyncio.open_connection):
    """Return (private audit, complete bytes or None). Requires verified operator inputs."""
    return await _retrieve(url, policy, panel, credential, resolver, connect, nullcontext)


async def _retrieve(url, policy, panel, credential, resolver, connect, guard):
    fields(panel, "resources snapshots")
    rights.evaluate(dict(panel, requests=[]))
    return await _run(url, policy, lambda target: _permission(panel, target), time.monotonic,
                      resolver, connect, credential, guard)
