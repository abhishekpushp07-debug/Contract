"""Observation records for fetched public-tender responses (B02.06 - B02.10).

Everything is offline and pure: a capture envelope goes in, a record comes out. The ledger
commits only after every check passed, so a rejected input changes nothing.

Capture envelope (B02-2 fields; this differs from the nic/README.md capture example):
required ``source_key``, ``url``, ``mime``, ``body_b64``, ``observed_at``, ``fetched_at``,
``processed_at`` and ``truncated``; optional ``sha256``, ``etag``, ``last_modified``,
``content_length``, ``completeness_marker``, ``content_encoding`` and ``wire_length``.
``http_status`` is a separate ``ingest`` argument and ``permission`` a required keyword.

* ``body_b64`` is the CONTENT-DECODED body (gzip etc. already removed). ``content_encoding``
  (str) and ``wire_length`` (int) are informational. ``content_length``, when given, is compared
  to the DECODED length, and ``completeness_marker`` (str, UTF-8) is matched against the end of
  the DECODED body (trailing whitespace ignored).
* ``truncated`` is REQUIRED (bool): did the stream end cleanly? Missing or non-bool is refused.

A capture moves the "last complete" pointer only when http_status is 200, truncated is False,
the body is non-empty and the length or the marker was verified. A clean 200 with neither
fact is "unverified": recorded, never superseding. Partial, unverified, too_large and
not_modified (HTTP 304) captures are recorded under their own keys and never move the pointer.
Only evidence that could move the pointer (complete, or not_modified against an existing
pointer) touches clocks and identity; every other status is recorded against its document only.
Identity: a document is (source, canonical url); the original publication is resolved at READ
time through stored child -> parent edges (depth <= 32). Only ``relink`` changes edges.

Time clocks: ``observed_at``/``fetched_at``/``processed_at`` are strict UTC ``...Z`` instants.
A publisher time is only what the issuer said; it is never taken from a fetch.
Observation keys use the Asia/Kolkata calendar day; stored instants stay UTC.
"""
import base64
import binascii
from copy import deepcopy
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
import re
from zoneinfo import ZoneInfo

from live.urls import canonical_url
from objects.evidence import checksum, object_key

TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
ISSUER_INSTANT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:Z|[+-][0-9]{2}:[0-9]{2})")
ISSUER_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
ETAG = re.compile(r'(?:W/)?"[\x21\x23-\x7e]{0,254}"')
PUB = re.compile("pub:[0-9a-f]{32}")
PERMISSIONS = ("retain", "link_only", "none")
RANK = {"none": 0, "link_only": 1, "retain": 2}
MAX_BODY = 8 * 1024 * 1024
MAX_RAW = 2 * MAX_BODY * 4 // 3 + 8
MAX_TEXT = 1024 * 1024
MAX_CHAIN = 32
IST = ZoneInfo("Asia/Kolkata")
CAPTURE_FIELDS = {"source_key", "url", "mime", "body_b64", "sha256", "observed_at", "fetched_at",
                  "processed_at", "etag", "last_modified", "content_length", "truncated",
                  "completeness_marker", "content_encoding", "wire_length"}
REQUIRED = ("source_key", "url", "mime", "body_b64", "observed_at", "fetched_at", "processed_at",
            "truncated")



def _need(ok, message):
    if not ok:
        raise ValueError(message)


def _text(value, name, limit=2048):
    _need(isinstance(value, str) and value and len(value) <= limit and value.isprintable(),
          f"Invalid {name}")
    return value


# ---- B02.06: three separate clocks -------------------------------------------------------

def _time(value, name):
    _need(isinstance(value, str) and TIME.fullmatch(value), f"Invalid {name}")
    try:
        datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        raise ValueError(f"Invalid {name}") from None
    return value


def ist_day(instant):
    """Asia/Kolkata calendar day of a UTC ``...Z`` instant."""
    moment = datetime.strptime(_time(instant, "instant"), "%Y-%m-%dT%H:%M:%SZ")
    return moment.replace(tzinfo=timezone.utc).astimezone(IST).date().isoformat()


def resolve_publisher(raw, observed_at):
    """Normalise an issuer time to {value, precision, reason}. Never uses a fetch time."""
    if raw is None:
        return dict(value=None, precision=None, reason=None)
    _need(isinstance(raw, str), "Invalid publisher_time")
    if ISSUER_DATE.fullmatch(raw):
        try:
            datetime.strptime(raw, "%Y-%m-%d")
        except ValueError:
            raise ValueError("Invalid publisher_time") from None
        value, precision, late = raw, "date", raw > ist_day(observed_at)
    else:
        _need(ISSUER_INSTANT.fullmatch(raw), "Invalid publisher_time")
        try:
            moment = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            raise ValueError("Invalid publisher_time") from None
        value = moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        precision, late = "instant", value > observed_at
    if late:
        return dict(value=None, precision=None, reason="publisher_after_observation")
    return dict(value=value, precision=precision, reason=None)


def record_times(capture, publisher_time=None):
    observed = _time(capture.get("observed_at"), "observed_at")
    fetched = _time(capture.get("fetched_at"), "fetched_at")
    processed = _time(capture.get("processed_at"), "processed_at")
    _need(observed <= fetched <= processed, "Clocks out of order")
    return dict(publisher_time=resolve_publisher(publisher_time, observed), first_observed_at=observed,
                fetched_at=fetched, processed_at=processed, first_searchable_at=None)


def _publisher_ok(publisher, first):
    value = publisher["value"]
    if value is None:
        return True
    return value <= (ist_day(first) if publisher["precision"] == "date" else first)


def combine_publisher(old, new):
    """Combine two issuer-time claims; a date refined by an instant of the same IST day upgrades.

    Returns the combined claim, or None when the two disagree.
    """
    a, b = old["value"], new["value"]
    if a is None or b is None:
        if a is not None:
            return old
        if b is not None:
            return new
        return dict(old, reason=old["reason"] or new["reason"])
    if a == b:
        return old
    pair = {old["precision"]: old, new["precision"]: new}
    if set(pair) == {"date", "instant"} and ist_day(pair["instant"]["value"]) == pair["date"]["value"]:
        return pair["instant"]
    return None


def merge_times(prior, new):
    """Fold a later sighting into a document's clocks, or raise without side effects."""
    if prior is None:
        return deepcopy(new)
    publisher = combine_publisher(prior["publisher_time"], new["publisher_time"])
    _need(publisher is not None, "Conflicting publisher time")
    first = min(prior["first_observed_at"], new["first_observed_at"])
    _need(_publisher_ok(publisher, first), "Publisher time is after the observation")
    return dict(prior, publisher_time=deepcopy(publisher), first_observed_at=first)


# ---- B02.07: status and allowed validators -----------------------------------------------

def validators(capture):
    """Only ETag and Last-Modified are accepted, and only in a well-formed shape."""
    found = {}
    etag, modified = capture.get("etag"), capture.get("last_modified")
    if etag is not None:
        _need(isinstance(etag, str) and ETAG.fullmatch(etag), "Invalid etag")
        found["etag"] = etag
    if modified is not None:
        _need(isinstance(modified, str) and modified.isascii() and len(modified) <= 64, "Invalid last_modified")
        try:
            moment = parsedate_to_datetime(modified)
        except (TypeError, ValueError, IndexError):
            moment = None
        _need(moment is not None and moment.tzinfo is not None
              and moment.utcoffset().total_seconds() == 0, "Invalid last_modified")
        found["last_modified"] = modified
    return found


def completeness(capture, body, http_status):
    """Return (state, reasons); state is "complete", "unverified" or "partial".

    Only "complete" may move the last-complete pointer.
    """
    _need(type(http_status) is int and 100 <= http_status <= 599, "Invalid http_status")
    truncated = capture.get("truncated")
    _need(isinstance(truncated, bool), "truncated is required")
    length, marker = capture.get("content_length"), capture.get("completeness_marker")
    _need(length is None or (type(length) is int and length >= 0), "Invalid content_length")
    _need(marker is None or (isinstance(marker, str) and marker), "Invalid completeness_marker")
    reasons = []
    if http_status != 200:
        reasons.append("not_a_full_response")
    if truncated:
        reasons.append("truncated")
    if not body:
        reasons.append("empty_body")
    if length is not None and length != len(body):
        reasons.append("content_length_mismatch")
    if marker is not None and not body.rstrip().endswith(marker.encode("utf-8")):
        reasons.append("missing_completeness_marker")
    if reasons:
        return "partial", reasons
    if length is None and marker is None:
        return "unverified", ["no_length_or_marker"]
    return "complete", []


# ---- B02.08: digest of the raw response, before any parser sees it -----------------------

def decode_body(capture):
    raw = capture.get("body_b64")
    _need(isinstance(raw, str) and len(raw) <= MAX_RAW, "Invalid body_b64")
    try:
        body = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("Invalid body_b64") from None
    _need(base64.b64encode(body).decode() == raw, "Invalid body_b64")
    return body


def _digest(capture, body):
    digest = checksum(body)
    claimed = capture.get("sha256")
    _need(claimed is None or claimed == digest, "sha256 does not match the response")
    return object_key("sha256:" + digest)


def response_digest(capture):
    """Digest of the exact response bytes. Nothing parsed or derived takes part."""
    return _digest(capture, decode_body(capture))


# ---- B02.09: private evidence only as far as permitted -----------------------------------

def retain_evidence(capture, digest, permission, extracted_text=None):
    """Return what may be kept. link_only keeps a citation and never bytes or text."""
    _need(permission in PERMISSIONS, "Unknown permission")
    _need(extracted_text is None or isinstance(extracted_text, str), "Invalid extracted_text")
    if extracted_text is not None:
        try:
            _need(len(extracted_text.encode("utf-8")) <= MAX_TEXT, "extracted_text too large")
        except UnicodeEncodeError:
            raise ValueError("Invalid extracted_text") from None
    mime = _text(capture["mime"], "mime", 255)
    url = canonical_url(capture["url"])
    if permission == "none":
        return None
    evidence = dict(permission=permission,
                    citation=dict(source_key=capture["source_key"], url=url, mime=mime, digest=digest,
                                  observed_at=capture["observed_at"]),
                    body_b64=None, extracted_text=None)
    if permission == "retain":
        evidence["body_b64"] = capture["body_b64"]
        evidence["extracted_text"] = extracted_text
    return evidence


def narrow_evidence(evidence, permission):
    """Filter stored evidence through the CURRENT permission (revocation); never widens."""
    _need(permission in PERMISSIONS, "Unknown permission")
    if evidence is None or permission == "none":
        return None
    if permission == "link_only":
        return dict(evidence, permission="link_only", body_b64=None, extracted_text=None)
    return evidence


# ---- B02.10: dated key and upstream publication chain ------------------------------------

def publication_id(source_key, url):
    """Stable document id (source plus canonical url); chain members are such ids."""
    return "pub:" + sha256(f"{source_key}\0{canonical_url(url)}".encode()).hexdigest()[:32]


def _chain(chain):
    _need(isinstance(chain, (list, tuple)) and len(chain) <= MAX_CHAIN, "Invalid publication chain")
    for link in chain:
        _need(isinstance(link, str) and PUB.fullmatch(link), "Invalid publication chain")
    _need(len(set(chain)) == len(chain), "Invalid publication chain")
    return list(chain)


def observation_key(document, observed_at, digest, status="complete"):
    """Different IST days, bytes or statuses give different keys; a replay gives the same key.

    The key depends only on the stable document id, never on the chain.
    """
    _need(isinstance(document, str) and PUB.fullmatch(document), "Invalid document")
    day = ist_day(observed_at)
    return f"obs:{day}:" + sha256(f"{document}\0{day}\0{status}\0{digest}".encode()).hexdigest()[:32]


def _walk(edges, node):
    """Ancestors of node, nearest first; raises on a cycle or on more than MAX_CHAIN edges."""
    seen, found = {node}, []
    while node in edges:
        node = edges[node]
        _need(node not in seen, "Publication chain cycle")
        seen.add(node)
        found.append(node)
        _need(len(found) <= MAX_CHAIN, "Publication chain too deep")
    return found


def _link(parents, document, chain, replace):
    """Return a copy of the child -> parent edges with the chain applied, or raise."""
    edges = dict(parents)
    pairs = [(chain[i + 1], chain[i]) for i in range(len(chain) - 1)]
    if chain:
        pairs.append((document, chain[-1]))
    for child, parent in pairs:
        _need(child != parent, "Publication chain cycle")
        if child in edges and edges[child] != parent:
            _need(replace and child == document, "Conflicting publication chain; use relink")
        edges[child] = parent
    for node in edges:
        _walk(edges, node)          # any cycle, or any resolved depth over 32, refuses everything
    return edges


# ---- ledger ------------------------------------------------------------------------------

_MISSING = object()


class ObservationLedger:
    def __init__(self):
        self.observations = {}      # observation key -> record
        self.documents = {}         # document id -> clocks (set only by pointer-capable evidence)
        self.last_complete = {}     # (source_key, canonical url) -> observation key
        self.last_complete_at = {}  # same key -> observed_at of the capture that set the pointer
        self.parents = {}           # child document id -> parent document id

    def dump(self):
        return deepcopy(dict(observations=self.observations, documents=self.documents,
                             last_complete=sorted(self.last_complete.items()),
                             last_complete_at=sorted(self.last_complete_at.items()),
                             parents=sorted(self.parents.items())))

    def validators_for(self, source_key, url):
        key = self.last_complete.get((source_key, canonical_url(url)))
        if key is None:
            return {}
        record = self.observations[key]
        return {name: record[name] for name in ("etag", "last_modified") if record[name] is not None}

    # -- identity, resolved at read time --------------------------------------------------

    def chain_of(self, document):
        """Stored ancestors, root first (the same shape as a publication chain)."""
        return _walk(self.parents, document)[::-1]

    def root_of(self, document):
        up = _walk(self.parents, document)
        return up[-1] if up else document

    def publication_clocks(self, root):
        """Fold the clocks of every document whose resolved root is ``root``."""
        members = sorted(d for d in self.documents if self.root_of(d) == root)
        _need(members, "Unknown publication")
        publisher, conflict = dict(value=None, precision=None, reason=None), False
        for doc in members:
            merged = combine_publisher(publisher, self.documents[doc]["publisher_time"])
            if merged is None:
                conflict = True
            else:
                publisher = merged
        first = min(self.documents[d]["first_observed_at"] for d in members)
        if conflict:
            publisher = dict(value=None, precision=None, reason="conflicting_publisher_time")
        elif not _publisher_ok(publisher, first):
            publisher = dict(value=None, precision=None, reason="publisher_after_observation")
        searchable = [self.documents[d]["first_searchable_at"] for d in members
                      if self.documents[d]["first_searchable_at"]]
        return dict(publisher_time=publisher, documents=members,
                    first_observed_at=first,
                    first_searchable_at=min(searchable) if searchable else None)

    def relink(self, source_key, url, chain):
        """Explicitly add or change a document's upstream chain (never remove it).

        Records and clocks stay as they are. A document only ever seen as unverified has no
        clocks by design: unverified evidence cannot establish identity, so it cannot be relinked.
        """
        document = publication_id(source_key, url)
        _need(document in self.documents, "Unknown document")
        chain = _chain(chain)
        _need(chain, "relink needs a non-empty chain")
        edges = _link({k: v for k, v in self.parents.items() if k != document}, document, chain, True)
        self.parents = edges
        return self.root_of(document)

    # -- clocks learned later -------------------------------------------------------------

    def attach_publisher_time(self, document, value):
        """Apply an issuer time learned after ingest. Sets only a null value; idempotent."""
        clocks = self.documents.get(document)
        _need(clocks is not None, "Unknown document")
        resolved = resolve_publisher(value, clocks["first_observed_at"])
        current = clocks["publisher_time"]
        if resolved["value"] is None:
            if resolved["reason"] and current["value"] is None:
                clocks["publisher_time"] = resolved
            return clocks["publisher_time"]
        merged = combine_publisher(current, resolved)
        _need(merged is not None, "Conflicting publisher time")
        clocks["publisher_time"] = deepcopy(merged)
        return merged

    def mark_searchable(self, document, at):
        """Set the third clock once; it can never precede the first observation."""
        clocks = self.documents.get(document)
        _need(clocks is not None, "Unknown document")
        _time(at, "first_searchable_at")
        _need(at >= clocks["first_observed_at"], "Searchable before observed")
        if clocks["first_searchable_at"] is None:
            clocks["first_searchable_at"] = at
        return clocks["first_searchable_at"]

    def _advance(self, slot, key, observed_at):
        at = self.last_complete_at.get(slot)
        if at is None or at <= observed_at:
            self.last_complete[slot] = key
            self.last_complete_at[slot] = observed_at

    def ingest(self, capture, http_status, *, permission=_MISSING, extracted_text=None,
               publisher_time=None, publication_chain=()):
        _need(permission is not _MISSING, "permission is required")
        _need(isinstance(capture, dict) and set(REQUIRED) <= set(capture) <= CAPTURE_FIELDS,
              "Invalid capture")
        body = decode_body(capture)
        digest = _digest(capture, body)                      # before any other check
        source = _text(capture["source_key"], "source_key", 256)
        url = canonical_url(capture["url"])
        _text(capture["mime"], "mime", 255)
        _need(permission in PERMISSIONS, "Unknown permission")
        evidence = retain_evidence(capture, digest, permission, extracted_text)
        checked = validators(capture)
        encoding, wire = capture.get("content_encoding"), capture.get("wire_length")
        _need(encoding is None or (isinstance(encoding, str) and encoding.isprintable()
                                   and 0 < len(encoding) <= 32), "Invalid content_encoding")
        _need(wire is None or (type(wire) is int and wire >= 0), "Invalid wire_length")
        times = record_times(capture, publisher_time)
        chain = _chain(publication_chain)
        slot = (source, url)
        document = publication_id(source, url)
        # status
        _need(type(http_status) is int and 100 <= http_status <= 599, "Invalid http_status")
        _need(isinstance(capture["truncated"], bool), "truncated is required")
        refers_to = None
        if len(body) > MAX_BODY:
            status, reasons = "too_large", ["too_large"]
        elif http_status == 304:
            if body or capture["truncated"]:
                status = "partial"
                reasons = ["unexpected_304_body" if body else "truncated"]
            else:
                refers_to = self.last_complete.get(slot)
                status, reasons = (("not_modified", []) if refers_to
                                   else ("unverified", ["no_prior_complete"]))
        else:
            status, reasons = completeness(capture, body, http_status)
        identity = status in ("complete", "not_modified")
        key = observation_key(document, capture["observed_at"],
                              digest if refers_to is None else refers_to, status)
        merged, parents = None, self.parents
        if identity:
            # only evidence that can move the pointer may touch clocks and edges
            if chain:
                if document in self.documents:
                    # the chain asserts only its own edges, each of which must already be stored
                    asserted = [(chain[i + 1], chain[i]) for i in range(len(chain) - 1)]
                    asserted.append((document, chain[-1]))
                    _need(all(self.parents.get(c) == p for c, p in asserted),
                          "Conflicting publication chain; use relink")
                else:
                    parents = _link(self.parents, document, chain, False)
            merged = merge_times(self.documents.get(document), times)
        stored = self.observations.get(key)
        # commit: nothing below can raise
        for record in self.observations.values():            # revocation, per document
            if record["document_id"] == document:
                record["evidence"] = narrow_evidence(record["evidence"], permission)
        if identity:
            self.parents = parents
            self.documents[document] = merged
        if stored is not None:
            if status == "complete":
                self._advance(slot, key, capture["observed_at"])
            return dict(deepcopy(stored), publication_id=self.root_of(document), replayed=True)
        keep = evidence if status in ("complete", "unverified") and http_status != 304 else None
        record = dict(key=key, document_id=document, source_key=source, url=url,
                      http_status=http_status, status=status, reasons=reasons, refers_to=refers_to,
                      digest=digest, etag=checked.get("etag"), last_modified=checked.get("last_modified"),
                      content_encoding=encoding, wire_length=wire,
                      observed_at=capture["observed_at"], fetched_at=capture["fetched_at"],
                      processed_at=capture["processed_at"], evidence=keep)
        self.observations[key] = record
        if status == "complete":
            self._advance(slot, key, capture["observed_at"])
        return dict(deepcopy(record), publication_id=self.root_of(document), replayed=False)
