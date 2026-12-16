"""GePNIC organisation registry and tender store.

State is plain dicts, changed only by pure functions that return a new dict (or raise Refused
and change nothing). Files are sealed: canonical JSON with a kind and a sha256, written
atomically. A file that does not verify is refused, never reset. Instants are UTC strings. A detail's
L10.03 values (estimate, emd, fee, processing: whole rupees; emd_exempt: a flag) are stored with it when
read; an entry written before L10.03 simply lacks them and loads unchanged. L10.30: an entry last seen more than
30 days ago whose closing is that old too (or unknown) is pruned when a run saves, so the store stops growing.
"""
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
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


_STAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
_SHA = re.compile(r"[0-9a-f]{64}")
KEEP = 5  # previous digests kept per entry


def _need(condition):
    if not condition:
        raise ValueError("content does not fit its kind")


def _stamp(value):
    return isinstance(value, str) and _STAMP.fullmatch(value) is not None


def _num(value):
    return type(value) in (int, float) and math.isfinite(value)


def _validate(kind, data):
    """Sealed does not mean sane: every file must also fit its kind, or it is Corrupt."""
    for code, inner in data.items():
        if kind == "hosts":
            _need(isinstance(code, str) and isinstance(inner, dict) and {"last", "until", "strikes"} <= set(inner) <= {"last", "until", "strikes", "delay"}
                  and all(_num(v) for k, v in inner.items() if k != "strikes") and type(inner["strikes"]) is int)
            continue
        if kind == "portals":
            _need(code in ("origins", "start") and (type(inner) is int if code == "start" else isinstance(inner, dict)))
            _need(code == "start" or all(g._is(c, g._CODE) and isinstance(o, str) for c, o in inner.items()))
            continue
        _need(g._is(code, g._CODE) and isinstance(inner, dict))
        if kind == "cursor":
            _need(set(inner) == {"idx", "listing"} and type(inner["idx"]) is int and inner["idx"] >= 0
                  and (inner["listing"] is None or isinstance(inner["listing"], dict)))
        for key, item in inner.items():
            if kind == "registry":  # stamps are only compared as text here, never parsed: shape is enough
                _need(g._org(key) and isinstance(item, dict) and set(item) == {"first_seen", "last_seen"}
                      and all(map(_stamp, item.values())))
            elif kind == "store":
                _need(g._is(key, g._TENDER_ID) and isinstance(item, dict) and _entry(item))
            elif kind == "seeds":  # L07.01 {portal code: {seed: last try}}; a try is parsed, so it must be a real date
                _need(g._org(key) and _stamp(item))
                datetime.strptime(item, "%Y-%m-%dT%H:%M:%SZ")  # ValueError (so Corrupt) for 0000-00-00 or 31 Feb
            elif kind == "misses":  # L10.05 {portal code: {tender id: last missed detail}}; parsed like a seed try
                _need(g._is(key, g._TENDER_ID) and _stamp(item))
                datetime.strptime(item, "%Y-%m-%dT%H:%M:%SZ")


def _doc_text_ok(value, empty=False):
    return (isinstance(value, str) and (empty or value != "") and len(value) <= g.DOC_TEXT and value == " ".join(value.split())
            and not g._BAD.search(value))


def _documents_ok(value):
    """L10.23 A stored list of 1..DOC_LIMIT [kind, description, name, size] entries: kind and name non-empty, description
    possibly empty, each clean one-spaced text of at most DOC_TEXT characters; size None or a finite number >= 0."""
    def one(doc):
        return (isinstance(doc, list) and len(doc) == 4 and _doc_text_ok(doc[0]) and _doc_text_ok(doc[1], True)
                and _doc_text_ok(doc[2]) and (doc[3] is None or g._doc_size(doc[3]) is not None and type(doc[3]) in (int, float)))
    return isinstance(value, list) and 1 <= len(value) <= g.DOC_LIMIT and all(map(one, value))


def _kind(key, value):
    """A stored field is text, except the L10.03 values: whole rupees (bool is not a number) and
    the exemption flag. Entries written before L10.03 simply lack them. L10.12: a PIN code is six digits,
    a location at most g.LOCATION_LIMIT characters of one-spaced text, and worksite_read is only ever True;
    entries written before L10.12 lack all three."""
    if key == "emd_exempt":
        return type(value) is bool
    if key in ("worksite_read", "documents_blocked"):
        return value is True
    if key == "detail_version":
        return type(value) is int and 1 <= value <= g.DETAIL_VERSION
    if key == "documents":
        return _documents_ok(value)
    if key == "pincode":
        return isinstance(value, str) and g._PIN.fullmatch(value) is not None
    if key == "tender_category":
        return value in g.CATEGORIES
    if key in ("tender_type", "payment_mode", "contractor_class"):
        return (isinstance(value, str) and 0 < len(value) <= g.TERMS_LIMIT and value == " ".join(value.split())
                and not g._BAD.search(value))
    if key in ("covers", "work_days", "bid_validity_days", "corrigenda"):
        low, high = {"covers": (1, g.MAX_COVERS), "corrigenda": (0, g.MAX_CORRIGENDA)}.get(key, (1, g.MAX_DAYS))
        return type(value) is int and low <= value <= high
    if key == "prebid_meeting":
        return _stamp(value)
    if key in CLASSIFICATION:
        return (isinstance(value, str) and 0 < len(value) <= g.CLASS_LIMIT and value == " ".join(value.split())
                and not g._BAD.search(value))
    if key == "location":
        return (isinstance(value, str) and 0 < len(value) <= g.LOCATION_LIMIT and value == " ".join(value.split())
                and not g._BAD.search(value))
    if key in RUPEES:
        return type(value) is int and 0 <= value <= g.MAX_RUPEES
    return isinstance(value, str)


def _entry(item):
    scopes = ("detail", "page")
    _need(set(item) == {"first_seen", "last_seen", "last_changed", "digest", "fields", "previous", "not_listed_since"})
    _need(all(map(_stamp, (item["first_seen"], item["last_seen"], item["last_changed"])))
          and (item["not_listed_since"] is None or _stamp(item["not_listed_since"])))
    fields, digest, previous = item["fields"], item["digest"], item["previous"]
    _need(isinstance(fields, dict) and set(fields) <= set(scopes) and set(digest) == set(fields)
          and all(isinstance(v, str) and _SHA.fullmatch(v) for v in digest.values()))
    _need(isinstance(previous, list) and len(previous) <= KEEP
          and all(isinstance(v, str) and _SHA.fullmatch(v) for v in previous))
    for f in fields.values():
        _need(isinstance(f, dict) and set(f) <= set(FIELDS) and g._is(f.get("work_item_id"), g._WORK_ITEM)
              and all(_kind(k, v) for k, v in f.items() if k != "org_chain"))
        _need("org_chain" not in f or (isinstance(f["org_chain"], list) and f["org_chain"]
                                      and all(isinstance(v, str) for v in f["org_chain"])))
    return True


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
        _validate(kind, doc["data"])
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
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
    code = outcome.tenant
    if outcome.scope == "detail" and len(outcome.rows) == 1 and outcome.rows[0].org_chain:
        org = outcome.rows[0].org_chain[0]
        if not g._org(org):
            raise Refused("organisation name is malformed")
    elif outcome.scope == "page" and dict(outcome.params).get("org") in registry.get(code, {}):
        org = dict(outcome.params)["org"]
    else:
        raise Refused(f"a {outcome.scope} is not a source of organisation names")
    orgs = dict(registry)
    orgs[code] = dict(orgs.get(code, {}))
    seen = dict(orgs[code].get(org, {"first_seen": now, "last_seen": now}))
    seen["last_seen"] = max(seen["last_seen"], now)
    orgs[code][org] = seen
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
          "org_chain", "status", "stage", "estimate", "emd", "emd_exempt", "fee", "processing",
          "pincode", "location", "worksite_read",  # L10.12 these three, detail scope only
          "documents", "documents_blocked", "detail_version",  # L10.23 these three, detail scope only
          "tender_category", "product_category", "contract_form",  # L10.31 these three, detail scope only
          "tender_type", "covers", "payment_mode", "work_days", "bid_validity_days", "contractor_class",
          "prebid_meeting", "corrigenda")  # L10.35 these eight, detail scope only
RUPEES = ("estimate", "emd", "fee", "processing")  # L10.03: whole rupees, detail scope only


WORKSITE = ("pincode", "location", "worksite_read")  # L10.12


DOCUMENTS = ("documents", "documents_blocked", "detail_version")  # L10.23
CLASSIFICATION = ("tender_category", "product_category", "contract_form")  # L10.31
TERMS = ("tender_type", "covers", "payment_mode", "work_days", "bid_validity_days", "contractor_class",
         "prebid_meeting", "corrigenda")  # L10.35


def _worksite_only(old, new):
    """L10.12/L10.23/L10.31/L10.35 A detail stored before this reader's version, read again: it gains only the fields its version
    adds (the worksite fields when it has no worksite_read, the document fields, the classification fields and the terms fields). That is the first sight of those fields,
    not a change of the tender, so `previous` and `last_changed` stay as they were."""
    if old is None or old.get("detail_version", 0) >= g.DETAIL_VERSION or new.get("detail_version") != g.DETAIL_VERSION:
        return False
    skip = DOCUMENTS + CLASSIFICATION + TERMS + (() if "worksite_read" in old else WORKSITE)
    return {k: v for k, v in old.items() if k not in skip} == {k: v for k, v in new.items() if k not in skip}


def put(store, outcome, now):
    """Fold a detail or page outcome in. A row whose provenance does not match its outcome
    refuses the whole outcome. Unknown, empty and slice outcomes write nothing."""
    _verified(outcome)
    if outcome.coverage != "rows" or outcome.scope not in ("detail", "page"):
        return store
    scope = outcome.scope
    tenants = dict(store)
    entries = tenants[outcome.tenant] = dict(store.get(outcome.tenant, {}))
    for row in outcome.rows:
        if row.tender_id is None:
            continue
        fields = {k: [list(d) for d in v] if k == "documents" else list(v) if k == "org_chain" else v for k in FIELDS
                  if (v := getattr(row, k)) is not None}
        entry = _copy(entries[row.tender_id]) if row.tender_id in entries else {
            "first_seen": now, "last_seen": now, "last_changed": now, "digest": {}, "fields": {},
            "previous": [], "not_listed_since": None}
        entries[row.tender_id] = entry
        old = entry["fields"].get(scope)
        if old != fields:
            if scope in entry["digest"] and not _worksite_only(old, fields):  # a first sight of a scope is not a change
                entry["previous"] = (entry["previous"] + [entry["digest"][scope]])[-KEEP:]
                entry["last_changed"] = max(entry["last_changed"], now)
            entry["fields"][scope], entry["digest"][scope] = fields, outcome.body_sha256
        entry["last_seen"], entry["not_listed_since"] = max(entry["last_seen"], now), None
    return tenants


def org_of(entry):
    """The top-level organisation: the listing's own (page) scope first, else the detail's."""
    for scope in ("page", "detail"):
        chain = entry["fields"].get(scope, {}).get("org_chain")
        if chain:
            return chain[0]
    return None


def work_items(store, code):
    return {f["work_item_id"] for e in store.get(code, {}).values() for f in e["fields"].values()}


def reconcile(store, listing, now):
    """Mark tenders of this organisation that a COMPLETE listing no longer shows as
    not_listed_since. An incomplete listing implies nothing and nothing is deleted here (L10.30 prune does that)."""
    if not (isinstance(listing, g.Listing) and listing.complete):
        return store
    tenants = dict(store)
    entries = tenants[listing.tenant] = dict(store.get(listing.tenant, {}))
    listed = {row.tender_id for row in listing.rows}
    for tender_id, entry in store.get(listing.tenant, {}).items():
        if org_of(entry) == listing.org and tender_id not in listed and entry["not_listed_since"] is None:
            entries[tender_id] = entry | {"not_listed_since": now}
    return tenants


# L10.30 Expired tenders leave the store, so it stops growing with every run. An entry goes once it was last
# seen more than PRUNE_AFTER ago and no closing it carries (the listing's or the detail's) is within that window
# or later. A tender still listed keeps a fresh last_seen, so it stays; one whose closing lies ahead stays even
# when its portal went unvisited for weeks. A portal's most recently seen entries always stay, so its freshness
# (the newest last_seen, which the exporter reports) is exactly what it was: a dead fetcher still shows as stale.

PRUNE_AFTER = 30 * 86400


def expired(entry, cutoff):
    """True when the entry was last seen before `cutoff` (a store stamp) and every closing it carries that is a
    store stamp lies before it too. Stamps compare as text, as everywhere here."""
    closings = [f["closing"] for f in entry["fields"].values() if _stamp(f.get("closing"))]
    return entry["last_seen"] < cutoff and all(c < cutoff for c in closings)


def prune(store, now, after=PRUNE_AFTER):
    """(store, {portal code: sorted dropped tender ids}) with the expired entries dropped, except each portal's most
    recently seen ones; the input is unchanged. `now` is a store stamp; the cut-off is `after` seconds earlier.
    Nothing expired: the same store comes back."""
    cutoff = utc(datetime.strptime(now, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp() - after)
    newest = {code: max((e["last_seen"] for e in entries.values()), default=None) for code, entries in store.items()}
    dropped = {code: sorted(t for t, e in entries.items() if e["last_seen"] != newest[code] and expired(e, cutoff))
               for code, entries in store.items()}
    dropped = {code: ids for code, ids in dropped.items() if ids}
    if not dropped:
        return store, {}
    tenants = dict(store)
    for code, ids in dropped.items():
        gone = set(ids)
        tenants[code] = {t: e for t, e in store[code].items() if t not in gone}
    return tenants, dropped
