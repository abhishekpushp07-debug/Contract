"""Review saved destinations. No DNS, transport, cookie or session support."""
from base64 import b64decode, b64encode
from datetime import datetime, timezone
from hashlib import sha256
import re
from urllib.parse import unquote_plus

from identity.model import key
from lots.model import bounded, plain
from network.policy import Blocked, parse, select
from policy.model import fields, require
from validators.metadata import stamp, utc


def expiry(anchor):
    if "expires" not in anchor:
        return None
    value = anchor["expires"]
    require(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-](?:0\d|1[0-3]):[0-5]\d", value,
                         re.ASCII) and not value.endswith("-00:00"), "Expected local time and offset")
    time = datetime.fromisoformat(value)
    return dict(declared=value, offset=value[-6:], utc=stamp(time.astimezone(timezone.utc)))


def _query(raw, lot, private):
    """Only an exact canonical lot parameter can be reproduced."""
    has_lot = hidden = session = False
    require(raw.count("&") < 16, "Excessive query fields")
    for pair in raw.split("&") if raw else ():
        name, eq, value = pair.partition("=")
        require(eq and value and re.fullmatch("[A-Za-z0-9._~-]+", name)
                and re.fullmatch("[A-Za-z0-9._~%+/=-]+", value), "Unsupported query")
        if name.lower() == "lot":
            require(name == "lot" and value == lot and not has_lot, "Conflicting lot")
            has_lot = True
        else:
            hidden = True
            session |= name.lower() in ("session", "sessionid", "sid", "jsessionid", "phpsessid")
            private.update((value, unquote_plus(value, errors="strict")))
            require(len(private) <= 256, "Excessive transient data")
    return has_lot, hidden, session


def route(anchor, redirects, base, scope, policy, disclosure, private, controlled):
    """Validate every hop, preserving only separately reviewed public paths."""
    limits, grants = policy["limits"], policy["grants"]
    require(len(redirects) <= limits["redirects"], "Redirect budget exceeded")
    target, chain, seen = base, [], set()
    session = "session" in anchor
    temporary = "once" in anchor or "expires" in anchor
    redacted = False
    initial = denial = None
    for index, step in enumerate([dict(location=anchor["href"], status=None), *redirects]):
        fields(step, "location status")
        status = step["status"]
        if index:
            require(type(status) is int and status in (301, 302, 303, 307, 308)
                    and not denial and not session, "Invalid continuation")
        target = parse(step["location"], limits["url_bytes"], target)
        full = target.origin + target.resource
        require(full not in seen, "Redirect loop")
        seen.add(full)
        if not index:
            initial = full
        has_lot, hidden, bound = _query(target.query, scope["lot"], private)
        session |= bound
        temporary |= hidden
        redacted |= hidden
        grant = None
        try:
            grant = select(grants, target)["id"]
        except Blocked as error:
            denial = error.reason
        public = target.origin + target.path
        if scope["access"] == "reviewed_copy" and public in controlled:
            denial = "controlled_resource"
        visible = not (temporary or session or denial) and public in disclosure
        chain.append(dict(status=status, grant=grant, denied=denial,
                          url=public + ("?lot=" + scope["lot"] if has_lot else "") if visible else None,
                          lot=scope["lot"] if has_lot else None, query_redacted=hidden))
    if scope["role"] == "external":
        kind = "external_reference"
    elif session:
        kind = "session_bound"
    elif temporary:
        kind = "expiring"
    elif all(row["url"] for row in chain):
        kind = "static"
    else:
        kind = "unknown"
    # The public reference is the source coordinate, never a signed URL.
    return initial, full, dict(kind=kind, hops=chain, denial=denial, query_redacted=redacted,
                               url=chain[0]["url"] if kind == "static" else None)


def _copy(receipt, limit):
    fields(receipt, "length sha256 body_b64 complete format")
    size = receipt["length"]
    require(type(size) is int and 0 < size <= min(limit, 524288)
            and receipt["complete"] is True and isinstance(receipt["body_b64"], str)
            and len(receipt["body_b64"]) == 4 * ((size + 2) // 3), "Incomplete file")
    body = b64decode(receipt["body_b64"], validate=True)
    digest = sha256(body).hexdigest()
    require(len(body) == size and b64encode(body).decode() == receipt["body_b64"]
            and digest == receipt["sha256"], "Corrupt receipt")
    # Conservative envelopes for an independently inspected file.
    if receipt["format"] == "pdf":
        require(body.startswith(b"%PDF-") and body.rstrip().endswith(b"%%EOF"), "Missing PDF")
    else:
        require(receipt["format"] == "csv" and "," in body.decode("utf-8")
                and b"<" not in body and b"\x00" not in body, "Expected text table")
    return dict(length=size, sha256=digest, format=receipt["format"])


def assess(anchor, ordinal, probe, page, base, scope, policy, disclosure, private, as_of, controlled):
    """A probe represents a single local observation bound to the saved page."""
    if probe is not None:
        fields(probe, "ordinal page_sha256 start_sha256 end_sha256 at redirects outcome citation",
               "copy")
    redirects = bounded(probe["redirects"], "redirects", 3) if probe else []
    initial, final, result = route(anchor, redirects, base, scope, policy, disclosure, private, controlled)
    kind, expiration = result["kind"], expiry(anchor)
    verified = checked = receipt = None
    if kind == "external_reference":
        state = "external"
    elif result["denial"]:
        state = "blocked"
    elif kind == "session_bound" or scope["access"] == "restricted":
        state = "restricted"
    elif scope["access"] != "reviewed_copy":
        state = "link_only" if scope["access"] == "official_link_only" else "unknown_access"
    elif kind == "unknown":
        state = "unreviewed_route"
    else:
        state = "unverified"
    if probe:
        when = probe["at"]
        utc(when)
        require(state == "unverified" and page["observed_at"] <= when <= as_of
                and probe["page_sha256"] == page["sha256"]
                and probe["start_sha256"] == sha256(initial.encode()).hexdigest()
                and probe["end_sha256"] == sha256(final.encode()).hexdigest()
                and (not expiration or when < expiration["utc"]), "Unbound or stale observation")
        outcome = probe["outcome"]
        require(outcome in ("file", "failed", "sign_in")
                and ("copy" in probe) == (outcome == "file"), "Conflicting observation")
        checked = dict(at=when, outcome=outcome, citation=key("review", plain(probe["citation"])))
        if outcome == "file":
            receipt = _copy(probe["copy"], policy["limits"]["body_bytes"])
            verified = when
            state = "verified"
        else:
            state = "restricted" if outcome == "sign_in" else "failed"
    # If any step is temporary or a review cannot establish a public route,
    # withhold the entire chain, including a nominally static first hop.
    if kind != "static" or state not in ("verified", "unverified"):
        result["url"] = None
        for hop in result["hops"]:
            hop["url"] = None
    result["one_time"] = "once" in anchor
    coordinate = dict(page_id=page["page_id"], anchor=ordinal)
    result.update(evidence=coordinate, text=anchor["text"], label=anchor["label"],
                  expiry=expiration, state=state, check=checked, receipt=receipt,
                  verified_at=verified, automatic_retrieval=False)
    return initial, result
