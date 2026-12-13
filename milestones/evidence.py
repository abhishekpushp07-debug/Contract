"""Reconstruct source, approval, observation and commit evidence for one invitation."""
from hashlib import sha256

from conflicts import resolve
from conflicts.resolution import RANK
from identity.model import encode
from linking import parent_key, resolve_parent
from linking.evidence import invitation
from lots.model import bounded, plain
from network.rules import identifier
from policy.model import fields, require
from validators.metadata import utc

from .readings import ZONES, parse


def register(event):
    fields(event, "invitation orders as_of known_at", "timezone sources claims reminder_minutes")
    if "reminder_minutes" in event:
        lead = event["reminder_minutes"]
        require(type(lead) is int and 0 <= lead <= 60 * 24 * 365, "Invalid reminder interval")
    notice = event["invitation"]
    require(len(notice["events"]) == 1, "Supply the founding notice only")
    parent = invitation(notice)
    require(parent["available_at"] <= event["known_at"]
            and parent["last_issue"] <= event["as_of"][:10], "Unavailable founding notice")
    panel = dict(invitation=notice, policy="v2", orders=[], as_of=event["as_of"],
                 known_at=event["known_at"], sources=event.get("sources", []),
                 claims=event.get("claims", []))
    if "timezone" in event:
        require(event["timezone"]["name"] in ZONES, "Unsupported portal time zone")
        panel["timezone"] = event["timezone"]
    for source in bounded(panel["sources"], "secondary sources", 64):
        require(source["role"] in ("official_mirror", "portal_listing")
                and source["mandate"] == ["deadline"]
                and all(source[name] == parent["profile"][name]
                        for name in ("buyer", "selector", "tenant")), "Outside comparison scope")
    for claim in bounded(panel["claims"], "comparisons", 128):
        require(claim["field"] == "deadline", "Only submission comparisons are supported")
    report = resolve(panel)
    require(all("opening" not in lot["fields"] for lot in report["lots"].values()),
            "A generic opening needs a cover-specific label")
    return parent, report


def commit_digest(notice, order):
    """Bind an external persistence receipt to the reviewed amendment and parent."""
    value = [parent_key(notice), order["amendment"], order["review"]]
    return sha256(encode(value).encode()).hexdigest()


def _approved(item, order, event):
    review = item["review"]
    fields(review, "by citation body_sha256 at signed")
    identifier(review["by"])
    plain(review["citation"], 512)
    require(type(review["signed"]) is bool and review["body_sha256"] == order["body_sha256"]
            and utc(review["at"]) >= utc(order["decided_at"]), "Detached review")
    commit = item.get("commit")
    if "commit" in item:
        fields(commit, "id at sha256")
        identifier(commit["id"])
        require(utc(commit["at"]) >= utc(review["at"]) and
                commit["sha256"] == commit_digest(event["invitation"], item), "Invalid commit receipt")
    return commit if commit and commit["at"] <= event["known_at"] else None


def _record(receipts, binding, capture):
    """Every view of one tenant's capture must agree on the original bytes."""
    position = binding["tenant"], binding["selector"], capture["url"], capture["observed_at"]
    require(receipts.setdefault(position, capture["sha256"]) == capture["sha256"],
            "Conflicting register captures")


def collect(event, parent):
    """A dated register can also report undated proposals. Never date those by arrival."""
    accepted, receipts, commits = {}, {}, {}
    _record(receipts, parent["profile"], parent["observation"])
    _record(receipts, parent["profile"], parent["issue"])
    sources = {source["id"]: source for source in event.get("sources", [])}
    for claim in event.get("claims", []):
        if claim["processed_at"] <= event["known_at"]:
            _record(receipts, sources[claim["source"]], claim["receipt"])
    deferred = 0
    for item in bounded(event["orders"], "amendments", 32):
        fields(item, "amendment review", "feed commit")
        feed = item.get("feed", "primary")
        identifier(feed)
        order = resolve_parent(item["amendment"], [event["invitation"]])
        require(order["status"] == "linked" and "deadline" not in order and len(order["parents"]) == 1
                and order["identity"]["source_key"] == parent["scope"]["source_key"],
                "Require an exact, same-source schedule order")
        fields(order["payload"], "changes")
        rows = bounded(order["payload"]["changes"], "milestone changes", 12)
        require(rows and len(rows) * len(order["links"]) <= 64, "Invalid schedule size")
        commit = _approved(item, order, event)
        source = order["source"]
        # C062 has already checked every current and prior C061 page.
        for scan in item["amendment"]["discovery"]["scans"]:
            for page in scan.get("previous", []) + scan["current"]:
                _record(receipts, page["request"], page["capture"])
        if item["review"]["at"] > event["known_at"] or order["issued_on"] > event["as_of"][:10]:
            deferred += 1
            continue
        native = order["identity"]["native"]
        identifier(native)
        require(native != event["invitation"]["events"][0]["id"], "Order reuses founding ID")
        if commit:
            require(commits.setdefault(commit["id"], native) == native, "Reused commit ID")
        if native in accepted:
            previous = accepted[native]
            require(previous["digest"] == commit_digest(event["invitation"], item)
                    and previous["commit"] == commit, "Conflicting amendment copies")
            previous["feeds"] = sorted(set(previous["feeds"] + [feed]))
            continue
        kind = "signed_amendment" if item["review"]["signed"] else "issuer_notice"
        details = dict(native=native, digest=commit_digest(event["invitation"], item),
                       feeds=[feed], review=item["review"], commit=commit,
                       role=kind, rank=RANK[kind], citation=order["citation"],
                       body_sha256=order["body_sha256"], issued_on=order["issued_on"],
                       source=source, links=order["links"], event_id=order["event_id"],
                       discovered_at=order["discovered_at"], decided_at=order["decided_at"],
                       warnings=order["warnings"] + order["discovery_warnings"],
                       document_review=order["observation"]["board"]["review"])
        details["changes"] = [parse(row, dict(order=native, row=i, sha256=order["body_sha256"]),
                                    event.get("timezone")) for i, row in enumerate(rows, start=1)]
        accepted[native] = details
    return accepted, deferred
