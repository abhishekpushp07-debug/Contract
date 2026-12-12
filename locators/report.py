"""Replay approved attachment sections and offline verification history."""
import json
from xml.etree.ElementTree import ParseError

from identity.model import MAX_INPUT, encode, key
from lots.model import bounded, code
from manifest import discover
from network.policy import Blocked, parse, select
from network.rules import review
from policy.model import fields, require
from validators.metadata import utc
from .pages import read_page
from .routes import assess


def _scope(panel):
    requested = code(panel["lot"])
    require(isinstance(panel["manifest"], dict), "Missing checklist")
    checklist = dict(panel["manifest"])
    require(checklist.pop("select", requested) == requested, "Conflicting lot selection")
    # Keep explicit restrictions on a resource visible across lot boundaries.
    manifest = discover(checklist)
    lot, = [row for row in manifest["lots"] if row["lot"] == requested]
    matches = [d for d in manifest["documents"] if d["document_id"] == panel["document_id"]
               and d["lot_id"] == lot["lot_id"]]
    require(lot["status"] == "active" and len(matches) == 1, "Unknown or inactive lot document")
    doc = matches[0]
    require(doc["revision_id"] == panel["revision_id"] and doc["role"] and doc["url"]
            and not doc["superseded_by"], "Missing current record")
    sources = [manifest["sources"][r["evidence"]["source_id"]] for r in doc["references"]]
    entries = {s["url"] for s in sources if s["kind"] == "detail"}
    require(entries == {panel["entry"]}, "Ambiguous issuer detail page")
    earliest = max(s["observed_at"] for s in sources)
    if doc["review"]:
        earliest = max(earliest, doc["review"]["observed_at"])
    if doc["last_attempt"]:
        earliest = max(earliest, doc["last_attempt"]["at"])
    scope = {k: doc[k] for k in ("lot", "lot_id", "document_id", "revision_id", "role", "access")}
    scope.update(source_key=manifest["identity"]["source_key"], tender_id=manifest["scope"]["tender_id"],
                 profile_id=key("profile", manifest["identity"]))
    return scope, manifest, doc, earliest


def _policy(panel, scope):
    bounded(panel["policy"]["grants"], "grants", 128)
    policy = review(panel["policy"])
    require(policy["source"] == scope["source_key"], "Different policy source")
    disclosure = set()
    for url in bounded(panel["public_paths"], "reviewed paths", 128):
        target = parse(url, policy["limits"]["url_bytes"])
        require(target.port == 443 and not target.query and url == target.origin + target.path,
                "Expected a canonical public path")
        select(policy["grants"], target)
        disclosure.add(url)
    require(panel["entry"] in disclosure, "Unreviewed entry")
    return policy, disclosure


def _health(record, at):
    expired = record["expiry"] is not None and record["expiry"]["utc"] <= at
    state = record["state"]
    if state in ("restricted", "blocked", "external", "link_only", "unknown_access"):
        return state
    if expired:
        return "expired"
    if state == "failed":
        return state
    if record["one_time"] and state == "verified":
        return "spent"
    if record["kind"] == "expiring" and not record["expiry"]:
        return "unknown_expiry"
    return "live" if state == "verified" else state


def _version(versions, current):
    receipt = current["receipt"]
    if not receipt:
        return
    previous = versions[-1] if versions else None
    if not previous or previous["sha256"] != receipt["sha256"]:
        versions.append(dict(**receipt, first_verified=current["verified_at"],
                             evidence=current["evidence"], version=len(versions) + 1,
                             predecessor=previous["version"] if previous else None))
    current["version"] = versions[-1]["version"]


def _history(panel, scope, manifest, doc, earliest, policy, disclosure):
    # Raw targets are private in-memory keys only. Public locator numbers follow
    # first appearance and have meaning only within this exact replay.
    controlled = {item["url"] for item in manifest["documents"] if item["url"]
                  and (item["access"] in ("official_link_only", "restricted")
                       or item["role"] == "external")}
    pages, events, versions, refreshes = [], [], [], []
    locators, latest, active, private = {}, {}, set(), set()
    native = None
    as_of = panel["as_of"]
    utc(as_of)
    last = None
    for item in bounded(panel["history"], "history", 32):
        fields(item, "detail probes")
        page, base, anchors = read_page(item["detail"], manifest, doc, panel["entry"],
                                        policy, disclosure)
        at = page["observed_at"]
        require(earliest <= at and (not last or last < at)
                and page["processed_at"] <= as_of, "Inconsistent history")
        last = at
        page["sequence"] = len(pages) + 1
        page["predecessor"] = pages[-1]["page_id"] if pages else None
        pages.append(page)
        probes = {}
        for probe in bounded(item["probes"], "probes", len(anchors)):
            ordinal = probe["ordinal"]
            require(type(ordinal) is int and 1 <= ordinal <= len(anchors) and ordinal not in probes,
                    "Ambiguous observation")
            probes[ordinal] = probe
        expired = sorted(i for i in active if _health(latest[i], at) == "expired")
        prior_hashes = {latest[i]["last_sha256"] for i in expired if latest[i]["last_sha256"]}
        present, observations = set(), []
        for ordinal, anchor in enumerate(anchors, 1):
            if native is None:
                native = anchor["file"]
                scope["file_id"] = key("file", scope["document_id"], scope["role"], native)
            require(anchor["file"] == native, "Different issuer file")
            initial, record = assess(anchor, ordinal, probes.get(ordinal), page, base, scope,
                                     policy, disclosure, private, as_of, controlled)
            number = locators.setdefault(initial, len(locators) + 1)
            require(number not in present, "Duplicate mirror")
            present.add(number)
            prior = latest.get(number)
            if prior:
                require(prior["expiry"] == record["expiry"]
                        and prior["one_time"] == record["one_time"]
                        and not (prior["one_time"] and prior["last_verified"] and record["check"]),
                        "Conflicting lifetime")
            success = record["verified_at"]
            record.update(locator=number, document_id=doc["document_id"], file_id=scope["file_id"],
                          predecessor=prior["evidence"] if prior else None,
                          first_seen=prior["first_seen"] if prior else at,
                          last_verified=success or (prior and prior["last_verified"]),
                          last_sha256=record["receipt"]["sha256"] if success
                          else (prior and prior["last_sha256"]))
            if record["check"]:
                last = max(last, record["check"]["at"])
            observations.append(record)
        require(native, "No initial anchor")
        for number in sorted(active - present):
            prior = latest[number]
            events.append(dict(state="removed", locator=number, evidence=dict(page_id=page["page_id"]),
                               predecessor=prior["evidence"], document_id=doc["document_id"]))
        verified = sorted((r for r in observations if r["verified_at"]), key=lambda r: r["verified_at"])
        seen_at = {}
        for record in verified:
            require(seen_at.setdefault(record["verified_at"], record["last_sha256"])
                    == record["last_sha256"], "Ambiguous simultaneous files")
            _version(versions, record)
        for record in observations:
            latest[record["locator"]] = record
            events.append(record)
        require(len(events) <= 512, "Excessive attachment history")
        if expired:
            recovered = [r["locator"] for r in verified if r["last_sha256"] in prior_hashes
                         and _health(r, r["verified_at"]) == "live" and r["locator"] not in expired]
            refreshes.append(dict(via=page["entry"], evidence=page["page_id"], expired=expired,
                                  matching=recovered, recovered=bool(recovered), cursor=page["sequence"]))
        active = present
    require(pages, "Missing detail history")
    health, warnings = [], []
    for number, record in latest.items():
        state = _health(record, as_of) if number in active else "removed"
        health.append(dict(locator=number, state=state, first_seen=record["first_seen"],
                           last_verified=record["last_verified"], last_anchor=record["evidence"]))
        if state != "live":
            warnings.append(dict(locator=number, code=state))
    live = [h["locator"] for h in health if h["state"] == "live"]
    current = {h["state"] for h in health if h["state"] != "removed"}
    access_state = ("verified" if live else "removed" if not current else
                    next(iter(current)) if len(current) == 1 else "unavailable")
    last_page = pages[-1]
    report = dict(scope=scope, policy_id=key("policy", policy), as_of=as_of, pages=pages,
                  events=events, versions=versions, refreshes=refreshes, health=health,
                  warnings=warnings, live=live, access_state=access_state,
                  cursor=dict(sequence=len(pages), page_id=last_page["page_id"]),
                  landing=dict(url=last_page["entry"], evidence=last_page["page_id"]),
                  fetch_allowed=False, download_allowed=False, publication_allowed=False)
    # Reject echoes in public metadata too, including encoded echoes. Short
    # strings may independently recur in dates or hashes, so inspect labels.
    public = encode(report)
    labels = [r[field] for r in events if "text" in r for field in ("text", "label")]
    for value in private:
        require(value and (value not in public if len(value) >= 4
                           else not any(value in label for label in labels)), "Private link echo")
    return report


def resolve(panel):
    """Construct one document history. All caller errors have a fixed diagnostic."""
    try:
        raw = encode(panel).encode()
        require(len(raw) <= MAX_INPUT, "Input too large")
        panel = json.loads(raw)
        fields(panel, "manifest lot document_id revision_id entry policy public_paths as_of history")
        scope, manifest, doc, earliest = _scope(panel)
        policy, disclosure = _policy(panel, scope)
        return _history(panel, scope, manifest, doc, earliest, policy, disclosure)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError,
            Blocked, ParseError, RecursionError, OSError, AssertionError):
        pass
    # Do not retain an exception context containing raw caller text.
    raise ValueError("Invalid locator evidence")


def validate(panel, decision):
    """Check a proposed report against a fresh, scoped reconstruction."""
    expected = resolve(panel)
    if not isinstance(decision, dict) or set(decision) != set(expected):
        raise ValueError("Incorrect report fields")

    def compare(left, right, path):
        if type(left) is not type(right):
            raise ValueError("Incorrect " + path)
        if isinstance(left, dict):
            for field, value in left.items():
                child = path + "." + field
                if field not in right:
                    raise ValueError("Incorrect " + child)
                compare(value, right[field], child)
            if len(left) != len(right):
                raise ValueError("Incorrect " + path)
        elif isinstance(left, list) and len(left) == len(right):
            for i, (a, b) in enumerate(zip(left, right)):
                compare(a, b, path + "." + str(i))
        elif left != right:
            raise ValueError("Incorrect " + path)

    for name, value in expected.items():
        compare(value, decision[name], name)
    return True
