"""Classify one network audit. An access challenge stops the route and is never retried.

This module only reads the audit and the received bytes. It never solves,
bypasses or works around a challenge.
"""

CHALLENGES = frozenset({401, 403, 407, 429, 451})
# Fail closed: a page that mentions these is treated as a challenge, not content.
MARKERS = (b"captcha", b"session expired", b"session has expired", b"session timed out",
           b"session timeout")
# Destination or rights refusals by the network client. They need a fresh review.
POLICY = frozenset({
    "destination_review", "path", "permission", "redirect_limit", "redirect_loop", "downgrade",
    "scheme", "port", "ip_literal", "userinfo", "invalid_url", "invalid_path", "invalid_query",
    "url_length", "invalid_host", "location", "credential_scope", "address", "egress", "peer",
})


def _challenge_page(kind, body):
    # A file is checked only when it looks like markup rather than a document.
    if kind == "document" and not body.lstrip()[:1] == b"<":
        return False
    lowered = body.lower()
    return any(marker in lowered for marker in MARKERS)


def classify(audit, kind, body):
    """Return (status, reason, http_status, host of the last request or None)."""
    last = audit["requests"][-1] if audit["requests"] else {}
    code = last.get("status")
    host = last["url"].split("/")[2] if last else None
    if audit["complete"]:
        if _challenge_page(kind, body):
            return "blocked", "access_challenge", code, host
        return "received", "received", code, host
    if audit["reason"] == "http_status" and code in CHALLENGES:
        return "blocked", "access_challenge", code, host
    if audit["reason"] in POLICY:
        return "blocked", audit["reason"], code, host
    return "failed", audit["reason"], code, host
