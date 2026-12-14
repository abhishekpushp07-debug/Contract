"""Classify one network audit. An access challenge stops the route and is never retried.

This module only reads the audit and the received bytes. It never solves,
bypasses or works around a challenge. The markers fail closed: a listing that
merely mentions one stops its route and host. An operator allow-marker per
route is deferred. A 429 stops the whole host on purpose, so the worker never
retries around a publisher's signal.
"""

CHALLENGES = frozenset({401, 403, 407, 429, 451})
REDIRECTS = frozenset({301, 302, 303, 307, 308})
# Fail closed: a page that mentions these is treated as a challenge, not content.
MARKERS = (b"captcha", b"session expired", b"session has expired", b"session timed out",
           b"session timeout")
# The network client refuses these destinations before contacting the hop's host.
DESTINATION = frozenset({
    "destination_review", "path", "redirect_limit", "redirect_loop", "downgrade", "scheme",
    "port", "ip_literal", "userinfo", "invalid_url", "invalid_path", "invalid_query",
    "url_length", "invalid_host", "location", "credential_scope",
})
# Destination, pinned-address or rights refusals. Each needs a fresh review.
POLICY = DESTINATION | {"permission", "address", "egress", "peer"}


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
    if audit["reason"] == "error":
        return "blocked", "error", None, None
    if audit["complete"]:
        if _challenge_page(kind, body):
            return "blocked", "access_challenge", code, host
        return "received", "received", code, host
    if audit["reason"] == "http_status" and code in CHALLENGES:
        return "blocked", "access_challenge", code, host
    if audit["reason"] in POLICY:
        # A refusal after a redirect response means the chain left its declared hops.
        redirected = code in REDIRECTS and audit["reason"] in DESTINATION
        reason = "unexpected_redirect" if redirected else audit["reason"]
        return "blocked", reason, code, host
    return "failed", audit["reason"], code, host
