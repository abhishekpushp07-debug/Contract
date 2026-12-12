"""Supported metadata for complete, identity-encoded, offline GET observations."""
from datetime import datetime, timedelta
from email.utils import format_datetime, parsedate_to_datetime
import re
from xml.parsers import expat

from policy.model import require

NEGOTIATION = {"accept", "accept-language", "accept-encoding"}
CONDITIONS = {"if-none-match", "if-modified-since"}
EXCEL_XML = "application/vnd.ms-excel"
MIMES = {"text/plain", "text/html", "application/pdf", EXCEL_XML}
MAX_BODY = 32 * 1024 * 1024


def utc(value):
    require(isinstance(value, str) and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value),
        "Expected UTC with seconds")
    return datetime.fromisoformat(value)


def stamp(value):
    return value.isoformat().replace("+00:00", "Z")


def _date(value):
    try:
        parsed = parsedate_to_datetime(value)
        require(value == format_datetime(parsed, usegmt=True), "Noncanonical HTTP date")
        return parsed
    except (ValueError, TypeError, OverflowError, IndexError):
        raise ValueError("Invalid HTTP date") from None


def headers(raw, allowed=None):
    require(isinstance(raw, dict) and len(raw) <= 100, "Expected header map")
    result = {}
    size = 0
    for name, value in raw.items():
        require(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9-]{1,100}", name)
                and isinstance(value, str) and re.fullmatch(r"[ -~\x80-\xff]{1,8192}", value)
                and value == value.strip(" "), "Invalid header")
        name = name.lower()
        size += len(name) + len(value)
        require(size <= 32768 and name not in result and (allowed is None or name in allowed),
                "Duplicate or unsupported header")
        result[name] = value
    return result


def _number(value):
    require(re.fullmatch(r"[0-9]{1,18}", value), "Invalid decimal header")
    return int(value)


def directives(response):
    """Reject ambiguous directives, including quoted strings with embedded commas."""
    result = {}
    if "cache-control" in response:
        for part in response["cache-control"].split(","):
            name, sep, value = part.strip().partition("=")
            name = name.strip().lower()
            value = value.strip()
            require(re.fullmatch(r"[a-z0-9-]+", name) and name not in result
                    and (not sep or re.fullmatch(r'[A-Za-z0-9._-]+|"[^"]*"', value)),
                    "Ambiguous Cache-Control")
            result[name] = value.strip('"')
    return result


def storable(response, rules):
    if {"no-store", "private"}.intersection(rules) or "set-cookie" in response:
        return False
    if "vary" in response:
        fields = [item.strip().lower() for item in response["vary"].split(",")]
        if not NEGOTIATION.issuperset(fields):
            return False
    return True


def metadata(response, rules, now, prior=None):
    """Merge a verified 304 into the current metadata. A 200 always starts fresh."""
    old = prior or {}
    require("transfer-encoding" not in response and "content-range" not in response
            and response.get("content-encoding", "identity").lower() == "identity",
            "Unsupported framing")
    tag = response.get("etag", old.get("etag"))
    if tag is not None:
        require(re.fullmatch(r'(?:W/)?"[!#-~\x80-\xff]*"', tag), "Malformed entity tag")
    modified = response.get("last-modified", old.get("last_modified"))
    server = response.get("date")
    clock = _date(server) if server else now
    if modified:
        require(_date(modified) <= min(clock, now), "Inconsistent Last-Modified")
    vary = old.get("vary", [])
    if "vary" in response:
        vary = sorted(set(item.strip().lower() for item in response["vary"].split(",")))
    mime = response.get("content-type", old.get("mime", "")).partition(";")[0].strip().lower()
    length = _number(response["content-length"]) if "content-length" in response else None
    if prior:
        require(tag == prior["etag"] and modified == prior["last_modified"]
                and vary == prior["vary"] and mime == prior["mime"]
                and (length is None or length == prior["size"]), "Conflicting 304 metadata")
    else:
        require(length is not None, "Missing representation length")

    # The server may shorten the local deadline. A future Date never moves its origin.
    max_age = old.get("max_age")
    if "cache-control" in response:
        ages = [_number(rules[k]) for k in ("max-age", "s-maxage") if k in rules]
        max_age = min(ages, default=None)
        if "no-cache" in rules:
            max_age = 0
    expires = response.get("expires", old.get("expires"))
    if expires:
        _date(expires)
    age = max(_number(response.get("age", "0")), int((now - clock).total_seconds()))
    return dict(etag=tag, last_modified=modified, vary=vary, server_date=server,
                mime=mime, size=length, max_age=max_age, age=age, expires=expires)


def deadlines(meta, now, full_at, ceiling, interval):
    lifetime = ceiling
    if meta["max_age"] is not None:
        lifetime = min(lifetime, meta["max_age"])
    elif meta["expires"]:
        origin = _date(meta["server_date"]) if meta["server_date"] else now
        lifetime = min(lifetime, int((_date(meta["expires"]) - origin).total_seconds()))
    remaining = max(0, lifetime - meta["age"])
    full_due = full_at + timedelta(seconds=interval)
    return dict(fresh_until=stamp(min(now + timedelta(seconds=remaining), full_due)),
                full_due=stamp(full_due))


def _workbook(body):
    """Recognize SpreadsheetML 2003 without retaining a tree or evaluating cells."""
    ns = "urn:schemas-microsoft-com:office:spreadsheet}"
    path = []
    table = False

    def declaration(version, encoding, standalone):
        require(version == "1.0" and (encoding is None or encoding.lower() == "utf-8"),
                "Expected UTF-8 XML 1.0")

    def doctype(*args):
        raise ValueError("Unsupported DTD")

    def start(tag, attrs):
        nonlocal table
        require(len(path) < 64, "Excessive XML depth")
        if not path:
            require(tag == ns + "Workbook", "Expected SpreadsheetML")
        if len(path) == 1 and tag == ns + "Worksheet":
            require(attrs.get(ns + "Name", "").strip(), "Missing sheet name")
        if len(path) == 2 and path[-1] == ns + "Worksheet" and tag == ns + "Table":
            table = True
        path.append(tag)

    parser = expat.ParserCreate("utf-8", "}")
    parser.XmlDeclHandler = declaration
    parser.StartDoctypeDeclHandler = doctype
    parser.StartElementHandler = start
    parser.EndElementHandler = lambda tag: path.pop()
    try:
        parser.Parse(body, True)
        return table
    except (expat.ExpatError, ValueError):
        return False


def content_class(body):
    """Conservative class check, independent of the advertised type."""
    if re.match(rb"%PDF-(?:1\.[0-7]|2\.0)[\r\n]", body) and body.rstrip().endswith(b"%%EOF"):
        return "application/pdf"
    try:
        text = body.decode("utf-8-sig").strip()
    except UnicodeDecodeError:
        return None
    if not text or any(ord(c) < 32 and c not in "\n\r\t" for c in text):
        return None
    if re.match(r"<(?:!doctype\s+html|html|head|body|title|p|div|table)\b", text, re.I):
        return "text/html"
    if text.startswith("<") and "urn:schemas-microsoft-com:office:spreadsheet" in text and _workbook(body):
        return EXCEL_XML
    if not text.startswith(("<", "%PDF")):
        return "text/plain"
    return None
