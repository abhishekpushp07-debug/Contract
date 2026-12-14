"""R39 report form and intake safeguards: search-shell action, schema, URL screen, logs, dedup and inbox access."""
from copy import deepcopy
import json
import random
import re
from urllib.parse import parse_qsl, urlsplit

from v3.r39.core import Rejected, digest, norm, seconds

# R39.01 ---------------------------------------------------------------------------------------------------------
REPORT_ACTION = {"id": "report_missing", "label": "Report missing tender or department", "target": "#report-missing"}
TOOLBAR = ("watches", "sort", "layout")


def shell(state):
    """R39.01 Render the search shell: one toolbar shared by result lists, empty and failed states."""
    total = state.get("total", 0)
    if state.get("failed"):
        body = {"kind": "failure", "actions": ["retry"]}
    elif total == 0:
        body = {"kind": "empty", "actions": ["clear_filters", "check_coverage"]}
    else:
        body = {"kind": "results", "items": total}
    return {"toolbar": [*TOOLBAR, REPORT_ACTION["id"]], "body": body, "query": state.get("query", "")}


def visible_actions(view):
    """R39.01 Every action a visitor can see in a rendered shell (toolbar plus body)."""
    return list(view["toolbar"]) + list(view["body"].get("actions", []))


# R39.02 / R39.06 ------------------------------------------------------------------------------------------------
LIMITS = {"department": 160, "reference": 120, "url": 500, "state": 60, "district": 60, "description": 1000}
CREDENTIAL_NAME = re.compile(r"pass|pwd|login|user|otp|^pin$|token|secret|cookie|session|captcha|dsc", re.I)


def validate_report(form):
    """R39.02/06 Server-side schema: typed, bounded, trimmed fields; no credential fields; errors keyed by field."""
    if not isinstance(form, dict):
        raise Rejected("invalid_report", errors={"form": "expected_object"})
    errors, clean = {}, {}
    for name in form:
        if name not in LIMITS:
            key = name if isinstance(name, str) else "unlisted"
            errors[key] = "credential_field" if CREDENTIAL_NAME.search(key) else "unknown_field"
    for name, limit in LIMITS.items():
        value = form.get(name)
        if value is None:
            clean[name] = None
            continue
        if not isinstance(value, str):
            errors[name] = "expected_string"
            continue
        value = value.strip()
        if not value.isprintable():
            errors[name] = "control_character"
        elif len(value) > limit:
            errors[name] = "too_long"
        else:
            clean[name] = value or None
    if "url" not in errors and clean.get("url"):
        problem = url_problem(clean["url"])
        if problem:
            errors["url"] = problem
    if not errors and not (clean["department"] or clean["reference"]):
        errors["department"] = "department_or_reference_required"
    if errors:
        raise Rejected("invalid_report", errors=dict(sorted(errors.items())))
    return clean


# R39.07 ---------------------------------------------------------------------------------------------------------
SCHEMES = ("https", "http")
TOKEN_WORDS = {"token", "session", "sessid", "sid", "auth", "authkey", "apikey", "key", "sig", "signature", "pass",
               "password", "passwd", "pwd", "otp", "secret", "ticket", "jwt", "cookie", "code", "jsessionid",
               "phpsessid"}


def _tokenish(name):
    low = name.lower()
    return (any(w in TOKEN_WORDS for w in re.split(r"[^a-z0-9]+", low))
            or any(s in low for s in ("token", "session", "password", "secret")))


def url_problem(text):
    """R39.07 Parse (never fetch) a submitted link; return a refusal code or None. Never echoes the value."""
    try:
        parts = urlsplit(text)
        host = parts.hostname
        parts.port  # noqa: B018 - raises on a malformed port
    except ValueError:
        return "malformed_url"
    if parts.scheme.lower() not in SCHEMES:
        return "unsafe_scheme"
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        return "embedded_credentials"
    if not host or not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", host):
        return "malformed_url"
    if ";" in parts.path and _tokenish(parts.path.split(";", 1)[1].split("=", 1)[0]):
        return "token_parameter"
    for blob in (parts.query, parts.fragment):
        for name, _ in parse_qsl(blob, keep_blank_values=True):
            if _tokenish(name):
                return "token_parameter"
    return None


# R39.08 ---------------------------------------------------------------------------------------------------------
EVENTS = {"case_received": ("at", "case"), "duplicate_grouped": ("at", "case"), "rate_limited": ("at",),
          "validation_failed": ("at", "fields"), "access_denied": ("at",), "case_opened": ("at", "case")}
CASE_ID = re.compile(r"CASE-[0-9a-z]{16}")
EMAIL = re.compile(r"[^\s@\"]+@[^\s@\"]+\.[a-z]{2,}", re.I)
PHONE = re.compile(r"(?<![\w-])(?:\+?\d{1,3}[\s-]?)?\d{5}[\s-]?\d{5}(?![\w-])")


class OpsLog:
    """R39.08 Operational log: allowlisted event codes, opaque case IDs, schema field names and UTC timings only."""

    def __init__(self):
        self.lines = []

    def emit(self, event, **values):
        if event not in EVENTS:
            raise Rejected("event_not_allowlisted")
        if tuple(sorted(values)) != EVENTS[event]:
            raise Rejected("log_field_not_allowlisted", event=event)
        if "case" in values and not CASE_ID.fullmatch(values["case"]):
            raise Rejected("log_value_not_opaque", field="case")
        if "fields" in values and not set(values["fields"]) <= set(LIMITS) | {"unlisted", "form"}:
            raise Rejected("log_value_not_opaque", field="fields")
        self.lines.append(json.dumps({"event": event, **values}, sort_keys=True))

    def text(self):
        return "\n".join(self.lines)


def personal_hits(text, supplied=()):
    """R39.08 Find supplied personal strings, e-mail shapes or ten-digit phone shapes in a log blob."""
    hits = [s for s in supplied if s and s in text]
    return hits + EMAIL.findall(text) + PHONE.findall(text)


# R39.05 / R39.09 / R39.10 ---------------------------------------------------------------------------------------
ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"


def seeded_tokens(seed):
    """R39.05 Deterministic stand-in for a random source: 80-bit tokens from a fixed seed."""
    rng = random.Random(seed)
    return lambda: rng.getrandbits(80)


def fingerprint(clean):
    """R39.09 Normalised report fingerprint (case, spacing and Unicode form folded)."""
    return digest({k: norm(v) if v else None for k, v in sorted(clean.items())})


class CaseStore:
    """R39 Private intake store: unique opaque references, separate owner index, investigation queue."""

    def __init__(self, clock, token, *, log=None, acquisition=None, window=86400, rate=5, rate_window=3600,
                 retries=3):
        self.clock, self.token, self.log = clock, token, log if log is not None else OpsLog()
        self.cases, self.owners, self.fingerprints, self.repeats, self.grouped = {}, {}, {}, {}, {}
        self.queue = []  # investigation queue: case references only
        self.acquisition = acquisition if acquisition is not None else []  # collection queue intake never feeds
        self.window, self.rate, self.rate_window, self.retries = window, rate, rate_window, retries
        self.reviewers, self.entries, self.collisions, self.loads = set(), {}, 0, 0

    def _reference(self):
        for _ in range(self.retries):
            value, text = self.token(), ""
            for _ in range(16):
                value, rest = divmod(value, 32)
                text += ALPHABET[rest]
            ref = "CASE-" + text
            if ref not in self.cases:  # unique index on the reference
                return ref
            self.collisions += 1
        raise Rejected("reference_exhausted")

    def submit(self, session, form):
        """R39.02-09 Validate, group repeats, rate-limit queue entries and store a case under a fresh reference."""
        at = self.clock()
        try:
            clean = validate_report(form)
        except Rejected as exc:
            names = {f if f in LIMITS or f == "form" else "unlisted" for f in exc.detail["errors"]}
            self.log.emit("validation_failed", at=at, fields=sorted(names))
            raise
        fp = fingerprint(clean)
        first = self.fingerprints.get(fp)
        if first and _within(first["at"], at, self.window):
            mine = [r for r in first["refs"] if self.owners[r] == session]
            if mine:
                self.repeats[mine[0]] = self.repeats.get(mine[0], 0) + 1
                self.log.emit("duplicate_grouped", at=at, case=mine[0])
                return {"reference": mine[0], "status": "already_received"}
        recent = [t for t in self.entries.get(session, []) if _within(t, at, self.rate_window)]
        if len(recent) >= self.rate:
            self.log.emit("rate_limited", at=at)
            raise Rejected("rate_limited")
        ref = self._reference()
        stored = dict(clean)
        for name in ("url", "reference"):
            if stored[name]:
                stored[name] = {"text": stored[name], "verified": False}
        self.cases[ref] = {"reference": ref, "received_at": at, "report": stored, "fingerprint": fp}
        self.owners[ref] = session
        self.entries[session] = recent + [at]
        if first and _within(first["at"], at, self.window):
            first["refs"].append(ref)
            self.grouped[ref] = first["refs"][0]  # private link; the queue keeps one entry
            self.log.emit("duplicate_grouped", at=at, case=ref)
            return {"reference": ref, "status": "grouped"}
        self.fingerprints[fp] = {"at": at, "refs": [ref]}
        self.queue.append(ref)
        self.log.emit("case_received", at=at, case=ref)
        return {"reference": ref, "status": "received"}

    def open_case(self, session, ref):
        """R39.10 Check case-level access before loading; unknown and foreign references look the same."""
        at = self.clock()
        if not (session in self.reviewers or (isinstance(ref, str) and self.owners.get(ref) == session)):
            self.log.emit("access_denied", at=at)
            raise Rejected("not_available")
        self.loads += 1
        self.log.emit("case_opened", at=at, case=ref)
        return deepcopy(self.cases[ref])

    def snapshot(self):
        return {"cases": self.cases, "queue": self.queue, "acquisition": self.acquisition,
                "repeats": self.repeats, "grouped": self.grouped}


def _within(start, end, span):
    return 0 <= seconds(start, end) < span


# R39.04 ---------------------------------------------------------------------------------------------------------
def narrow(candidates, state=None, district=None):
    """R39.04 Filter candidate authorities by each supplied geographic clue independently (None = unknown)."""
    out = []
    for c in candidates:
        if state is not None and norm(c["state"]) != norm(state):
            continue
        if district is not None and norm(district) not in {norm(d) for d in c["districts"]}:
            continue
        out.append(c["id"])
    return out
