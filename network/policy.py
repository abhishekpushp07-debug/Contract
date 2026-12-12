"""Parse once, then use the same origin and path for review and dispatch."""
from dataclasses import dataclass, field
from ipaddress import ip_address
import re
from urllib.parse import urljoin, urlsplit

from rights.schema import canonical_origin


class Blocked(Exception):
    """Only fixed reason codes and validated hostnames may reach the audit."""

    def __init__(self, reason, host=None):
        super().__init__(reason)
        self.reason = reason
        self.host = host


@dataclass(frozen=True)
class Target:
    origin: str
    host: str
    path: str
    query: str = field(repr=False)

    @property
    def port(self):
        return 443 if self.origin.startswith("https://") else 80

    @property
    def resource(self):
        return self.path + ("?" + self.query if self.query else "")

    @property
    def redacted(self):
        return self.origin + self.path + ("?[redacted]" if self.query else "")


def _locator(raw, limit):
    if not isinstance(raw, str) or not raw:
        raise Blocked("invalid_url")
    if len(raw) > limit:
        raise Blocked("url_length")
    # Reject characters that parsers might remove before splitting an authority.
    if not re.fullmatch(r"[!-~]+", raw) or "\\" in raw or "#" in raw:
        raise Blocked("invalid_url")
    try:
        parts = urlsplit(raw)
    except ValueError:
        raise Blocked("invalid_url") from None
    if "?" in raw and not parts.query:
        raise Blocked("invalid_query")
    if "@" in parts.netloc:
        raise Blocked("userinfo")
    return parts


def _path(path):
    if (not re.fullmatch(r"[A-Za-z0-9._~/-]*", path) or "//" in path
            or {".", ".."}.intersection(path.split("/"))):
        raise Blocked("invalid_path")


def parse(raw, limit, previous=None):
    """Also check an unjoined Location before urljoin can erase ambiguities."""
    parts = _locator(raw, limit)
    if parts.scheme and parts.scheme not in {"https", "http"}:
        raise Blocked("scheme")
    if previous is not None:
        if (parts.scheme and not parts.netloc) or raw.startswith("///"):
            raise Blocked("invalid_url")
        _path(parts.path)
        raw = urljoin(previous.origin + previous.resource, raw)
        parts = _locator(raw, limit)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise Blocked("scheme")
    if previous and previous.port == 443 and parts.scheme == "http":
        raise Blocked("downgrade")
    host = parts.hostname
    try:
        ip_address(host)
    except ValueError:
        pass
    else:
        raise Blocked("ip_literal")
    try:
        canonical_origin("https://" + host)
    except ValueError:
        raise Blocked("invalid_host") from None
    default = 443 if parts.scheme == "https" else 80
    if parts.netloc.lower() not in (host, f"{host}:{default}"):
        raise Blocked("port", host)
    path = parts.path or "/"
    _path(path)
    if re.search(r"%(?![\da-fA-F]{2})", parts.query):
        raise Blocked("invalid_query")
    target = Target(f"{parts.scheme}://{host}", host, path, parts.query)
    if len(target.origin + target.resource) > limit:
        raise Blocked("url_length")
    return target


def select(grants, target):
    origin = [row for row in grants if row["origin"] == target.origin]
    if not origin:
        raise Blocked("destination_review", target.host)
    matches = [row for row in origin if target.path == row["path"] or
               (row["path"].endswith("/") and target.path.startswith(row["path"]))]
    if not matches:
        raise Blocked("path", target.host)
    return max(matches, key=lambda row: len(row["path"]))
