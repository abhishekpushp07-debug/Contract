"""One URL-safety rule for the whole live layer (offline, standard library only).

* ``param_kind(name)`` classifies a query or path parameter name as "credential", "session" or
  "plain".
* ``canonical_url(url)`` returns the identity/citation form of a URL: https only, lower-case host
  without trailing dot or default port, no fragment, session parameters removed, remaining query
  items sorted. It RAISES ValueError for userinfo, a credential parameter or a non-https scheme.
  Apart from that it is lossless: only RFC 3986 normalisation is applied (percent-escapes of
  unreserved characters are decoded, the hex of every other escape is upper-cased). Reserved
  escapes (%2F, %3B, %3F, %25) and invalid escapes (%ZZ) are kept verbatim, so distinct
  resources never collapse into one URL.
* ``has_credentials(url)`` reports whether a URL carries userinfo or a credential parameter,
  without raising (a malformed URL reports False; ``canonical_url`` refuses it separately).

Credential detection is deliberately fail-closed: names such as ``page_token`` and ``sig_date``
are refused although they are harmless. A query value that is itself a URL carrying credentials
(a nested signed URL) makes the outer URL a credential, and a percent-encoded session or
credential path parameter is refused rather than rewritten. Never loosen this to avoid a false positive.
"""
import re
from urllib.parse import unquote, unquote_plus, urlsplit

# SHARED RULE v2 (identical in the B02-3 listing parser; unified at integration).
SESSION_NAMES = {"jsessionid", "phpsessid", "aspnetsessionid", "sessionid", "sessid", "cfid", "cftoken"}
CREDENTIAL_STEMS = {"token", "secret", "passw", "credential", "jwt", "bearer", "apikey", "accesskey",
                    "privatekey", "signature", "saml"}
CREDENTIAL_NAMES = {"key", "auth", "authorization", "sig", "pwd", "pass", "otp", "ticket", "csrf", "xsrf"}
CREDENTIAL_PARTS = {"key", "auth", "sig", "pwd", "pass", "otp", "ticket", "csrf", "xsrf"}
UNRESERVED = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
_ESCAPE = re.compile(r"%([0-9A-Fa-f]{2})")
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
_PATH_PARAM = re.compile(r";([^=;/?]*)=([^;/?]*)")


def param_kind(name):
    """Return "session", "credential" or "plain" for a parameter name (shared rule v2)."""
    if not isinstance(name, str):
        raise ValueError("Invalid parameter name")
    for _ in range(3):                                  # %2573essionToken -> %73essionToken -> sessionToken
        decoded = unquote(name)
        if decoded == name:
            break
        name = decoded
    pieces = [p for chunk in re.split(r"[^A-Za-z0-9]+", name) if chunk for p in _CAMEL.split(chunk)]
    parts = {p.lower() for p in pieces}                 # camelCase split happens before lower-casing
    n = re.sub(r"[^a-z0-9]", "", name.lower())
    if n in SESSION_NAMES or n.startswith("aspsessionid"):
        return "session"
    if (any(stem in n for stem in CREDENTIAL_STEMS) or n in CREDENTIAL_NAMES
            or parts & CREDENTIAL_PARTS or name.lower().startswith(("x-amz-", "x-goog-"))):
        return "credential"
    return "plain"


def _normalise(text):
    """RFC 3986 percent-escape normalisation; everything else is left byte for byte."""
    def fix(match):
        char = chr(int(match.group(1), 16))
        return char if char in UNRESERVED else "%" + match.group(1).upper()
    return _ESCAPE.sub(fix, text)


def _path_params(path):
    """(name, value) of every ``;name=value`` path parameter, also when %3B/%3D are encoded."""
    for _ in range(3):
        decoded = unquote(path)
        if decoded == path:
            break
        path = decoded
    return [(m.group(1), m.group(2)) for m in _PATH_PARAM.finditer(path)]


def _query_names(query):
    return [unquote_plus(item.split("=", 1)[0]) for item in query.split("&") if item]


def has_credentials(url):
    try:
        parts = urlsplit(url)
        if "@" in parts.netloc:
            return True
        names = _query_names(parts.query) + [n for n, _ in _path_params(parts.path)]
    except ValueError:
        return False
    return any(param_kind(n) == "credential" for n in names)


def canonical_url(url):
    if not (isinstance(url, str) and url and len(url) <= 2048 and url.isprintable()):
        raise ValueError("Invalid url")
    parts = urlsplit(url)
    if parts.scheme.lower() != "https" or not parts.hostname:
        raise ValueError("Invalid url")
    if "@" in parts.netloc:
        raise ValueError("Credential in url")
    try:
        port = parts.port
    except ValueError:
        raise ValueError("Invalid url") from None
    host = parts.hostname.lower().rstrip(".")
    if not host:
        raise ValueError("Invalid url")
    host = f"[{host}]" if ":" in host else host
    if port is not None and port != 443:
        host += f":{port}"
    literal = {m.group(1) for m in _PATH_PARAM.finditer(_normalise(parts.path))}
    for name, _ in _path_params(parts.path):
        kind = param_kind(name)
        if kind == "credential":
            raise ValueError("Credential in url")
        if kind == "session" and name not in literal:
            raise ValueError("Session in url")        # encoded: refuse, never rewrite (stays lossless)

    def strip_session(match):
        # ``sid`` is a session id only as a path parameter; in a query it is often a document id
        name = match.group(1)
        return "" if param_kind(name) == "session" or name.lower() == "sid" else match.group(0)

    path = _PATH_PARAM.sub(strip_session, _normalise(parts.path))
    items = []
    for item in parts.query.split("&"):
        if not item:
            continue
        name = unquote_plus(item.split("=", 1)[0])
        kind = param_kind(name)
        if kind == "credential":
            raise ValueError("Credential in url")
        value = unquote_plus(item.split("=", 1)[1]) if "=" in item else ""
        for _ in range(3):
            if value.lower().startswith(("http://", "https://")):
                break
            value = unquote_plus(value)
        if value.lower().startswith(("http://", "https://")) and has_credentials(value):
            raise ValueError("Credential in url")        # nested signed URL
        if kind == "plain":
            items.append((name, _normalise(item)))
    query = "&".join(item for _, item in sorted(items, key=lambda i: i[0]))   # stable: repeated keys keep order
    return f"https://{host}{path}" + (f"?{query}" if query else "")
