"""GePNIC organisation registry and tender store.

State is plain dicts, changed only by pure functions that return a new dict (or raise Refused
and change nothing). Files are sealed: canonical JSON with a kind and a sha256, written
atomically. A file that does not verify is refused, never reset. Instants are UTC strings.
"""
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import tempfile

from live import gepnic as g


class Corrupt(ValueError):
    """A state file that is not exactly what this module wrote."""


class Refused(ValueError):
    """An input that must not change state."""


def canon(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode()


def utc(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _seal(kind, data):
    digest = sha256(canon({"kind": kind, "data": data})).hexdigest()
    return canon({"data": data, "kind": kind, "sha256": digest})


def load(path, kind):
    """The data of a sealed file; {} when there is no file yet; Corrupt for anything else."""
    try:
        raw = Path(path).read_bytes()
    except FileNotFoundError:
        return {}
    try:
        doc = json.loads(raw)
        if not (isinstance(doc, dict) and isinstance(doc.get("data"), dict)
                and canon(doc) == raw and _seal(kind, doc["data"]) == raw):
            raise ValueError("seal does not verify")
    except (ValueError, RecursionError):
        raise Corrupt(f"{Path(path).name} is corrupted or was changed; refusing to reset it") from None
    return doc["data"]


def save(path, kind, data):
    """Write atomically (temp file in the same directory, then os.replace). False if unchanged."""
    path, raw = Path(path), _seal(kind, data)
    if path.exists() and path.read_bytes() == raw:
        return False
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return True


def _copy(state):
    return json.loads(canon(state))


_SHA = re.compile(r"[0-9a-f]{64}")


def _verified(outcome):
    """The outcome must be a real one whose rows carry its own provenance; else Refused."""
    if not isinstance(outcome, g.Outcome) or not _SHA.fullmatch(outcome.body_sha256):
        raise Refused("not an outcome with a body digest")
    for row in outcome.rows:
        if (row.source_key, row.tenant, row.route, row.body_sha256) != (
                outcome.source_key, outcome.tenant, outcome.route, outcome.body_sha256):
            raise Refused("a row's provenance does not match its outcome")


# L03.01 Organisation registry: {portal code: {top-level organisation: {first_seen, last_seen}}}.

def record_org(registry, outcome, now):
    """Learn an organisation only from a verified tender detail's orgChain, or refresh one that
    is already recorded from its own orgwise page. Anything else raises Refused, unchanged."""
    _verified(outcome)
    if outcome.coverage == "unknown":
        raise Refused("an unknown outcome proves nothing")
    code, orgs = outcome.tenant, _copy(registry)
    if outcome.scope == "detail" and len(outcome.rows) == 1 and outcome.rows[0].org_chain:
        org = outcome.rows[0].org_chain[0]
        if not g._org(org):
            raise Refused("organisation name is malformed")
    elif outcome.scope == "page" and dict(outcome.params).get("org") in registry.get(code, {}):
        org = dict(outcome.params)["org"]
    else:
        raise Refused(f"a {outcome.scope} is not a source of organisation names")
    seen = orgs.setdefault(code, {}).setdefault(org, {"first_seen": now, "last_seen": now})
    seen["last_seen"] = max(seen["last_seen"], now)
    return orgs


def coverage(registry, code):
    n = len(registry.get(code, {}))
    return (f"{n} organisation{'' if n == 1 else 's'} known so far for {code}; the portal's own "
            "organisation list is captcha-gated and not used")


# L03.04 Tender store: {portal code: {tenderId: entry}}, one entry per tender.
#
# An entry keeps the latest fields per route scope ("detail", "page") so two routes that word a
# field differently never fight each other, plus first_seen, last_seen, last_changed, the sha256
# of the response each scope's fields came from, the digests they replaced, and not_listed_since.

FIELDS = ("work_item_id", "tender_id", "reference", "title", "published", "closing", "opening",
          "org_chain", "status", "stage")


def put(store, outcome, now):
    """Fold a detail or page outcome in. A row whose provenance does not match its outcome
    refuses the whole outcome. Unknown, empty and slice outcomes write nothing."""
    _verified(outcome)
    if outcome.coverage != "rows" or outcome.scope not in ("detail", "page"):
        return store
    tenants, scope = _copy(store), outcome.scope
    entries = tenants.setdefault(outcome.tenant, {})
    for row in outcome.rows:
        if row.tender_id is None:
            continue
        fields = {k: list(v) if k == "org_chain" else v for k in FIELDS
                  if (v := getattr(row, k)) is not None}
        entry = entries.setdefault(row.tender_id, {
            "first_seen": now, "last_seen": now, "last_changed": now, "digest": {}, "fields": {},
            "previous": [], "not_listed_since": None})
        if entry["fields"].get(scope) != fields:
            if scope in entry["digest"]:  # a first sight of a scope is not a change
                entry["previous"].append(entry["digest"][scope])
                entry["last_changed"] = max(entry["last_changed"], now)
            entry["fields"][scope], entry["digest"][scope] = fields, outcome.body_sha256
        entry["last_seen"], entry["not_listed_since"] = max(entry["last_seen"], now), None
    return tenants


def org_of(entry):
    return next((f["org_chain"][0] for f in entry["fields"].values() if f.get("org_chain")), None)


def work_items(store, code):
    return {f["work_item_id"] for e in store.get(code, {}).values() for f in e["fields"].values()}


def reconcile(store, listing, now):
    """Mark tenders of this organisation that a COMPLETE listing no longer shows as
    not_listed_since. An incomplete listing implies nothing. Nothing is ever deleted."""
    if not (isinstance(listing, g.Listing) and listing.complete):
        return store
    tenants = _copy(store)
    listed = {row.tender_id for row in listing.rows}
    for tender_id, entry in tenants.get(listing.tenant, {}).items():
        if org_of(entry) == listing.org and tender_id not in listed and entry["not_listed_since"] is None:
            entry["not_listed_since"] = now
    return tenants
