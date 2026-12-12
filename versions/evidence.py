"""Join issuer detail anchors, scoped objects, independent grants and lot corrections."""
from datetime import datetime, timedelta
from hashlib import sha256
import re

from amendment import apply, changes_for
from budget.model import digest, fields, number
from identity.model import key
from locators import resolve
from lots.model import plain
from objects import reconcile
from policy.model import require
from rights import evaluate
from validators.metadata import utc, stamp
from .changes import inspect


def review_digest(row):
    """Tie an offline review to the complete private capture and exact policy."""
    return digest(dict(source=row["source"], review=row["review"]))


def _scope(report):
    return {k: report["scope"][k] for k in ("source_key", "profile_id", "tender_id",
            "lot_id", "lot", "role", "document_id", "file_id")}


def record_id(source):
    return key("record", _scope(resolve(source["transfer"]["locator"])))


def _rights(source, receipt, now):
    capture = stamp(datetime.fromisoformat(receipt["captured_at"]).replace(microsecond=0))
    target = dict(id=source["id"], url=source["url"], owner=receipt["buyer"], captured_at=capture)
    target["class"] = receipt["scope"]["role"]
    queries = [dict(id=kind + suffix, resource=source["id"], at=at, action=kind)
               for kind in ("metadata", "retain", "extract", "link")
               for suffix, at in (("_capture", capture), ("_current", now))]
    decisions = evaluate(dict(resources=[target], requests=queries,
                              snapshots=source["policy"]["snapshots"]))["decisions"]
    allowed = {q["action"] for q in decisions} - {q["action"] for q in decisions if q["status"] != "allow"}
    require({"retain", "metadata"} <= allowed, "No current metadata history")
    return allowed


def _check_claim(review, event, page):
    claim = review.get("assertion")
    if "assertion" not in review:
        require(not page["amendment"] or review["authority"] == "mirror", "Missing order assertion")
        return
    fields(claim, "label sequence predecessor", "amendment")
    match = re.fullmatch(r"[Rv]([1-9][0-9]{0,5})", event["text"])
    require(review["authority"] == "official" and match and event["text"] == claim["label"]
            and number(claim["sequence"], 999999) == int(match[1])
            and claim.get("amendment") == page["amendment"], "Unsupported assertion")
    if "amendment" in claim:
        require(plain(claim["amendment"]) and claim["predecessor"], "Missing amendment link")
    if claim["predecessor"] is not None:
        require(re.fullmatch(r"[Rv][1-9][0-9]{0,5}", claim["predecessor"]), "Invalid predecessor")


def _source(row, receipt, route, now):
    source, review = row["source"], row["review"]
    fields(review, "authority citation processed_at", "assertion")
    require(review["authority"] in ("official", "mirror") and plain(review["citation"], 256)
            and datetime.fromisoformat(receipt["captured_at"]) <= utc(review["processed_at"]) <= utc(now)
            and utc(now) < utc(source["transfer"]["grant"]["expires"])
            and receipt["kind"] == "original" and receipt["bytes"] <= 524288
            and receipt["claimed_mime"] == receipt["transfer_mime"]
            and receipt["scope"] == route["scope"], "Invalid provenance")
    allowed = _rights(source, receipt, now)
    page = route["pages"][-1]
    point = dict(page_id=page["page_id"], anchor=source["transfer"]["anchor"])
    event, = [e for e in route["events"] if e["evidence"] == point]
    require(source["url"] == event["url"], "Unbound locator")
    _check_claim(review, event, page)
    info = inspect(source, route["scope"]["role"], "extract" in allowed)
    provenance = {k: receipt[k] for k in ("buyer", "tenant", "source_id", "transfer_id",
                  "binding", "digest", "captured_at", "name", "policy_sha256", "transfer_grant")}
    return dict(**provenance, ref=source["id"], coordinate=point, page_sha256=page["sha256"],
                revision_id=route["scope"]["revision_id"], url=source["url"] if "link" in allowed else None,
                url_sha256=sha256(source["url"].encode()).hexdigest(), printed_name=event["label"],
                text=event["text"], authority=review["authority"], review_sha256=row["review_sha256"],
                citation=review["citation"], processed_at=review["processed_at"],
                assertion=review.get("assertion"), inspection=info, rights=receipt["rights"])


def load(rows, reads, now):
    """Only matching, approved public requests can reach the deferred delivery buffer."""
    sources, bindings, routes = {}, {}, {}
    for row in rows:
        fields(row, "source review review_sha256")
        require(review_digest(row) == row["review_sha256"], "Stale review")
        source = row["source"]
        ref = source["id"]
        require(ref not in sources, "Repeated reference")
        require(len(source["transfer"]["steps"]) == 1, "Separate transfer receipts required")
        sources[ref] = source
        routes[ref] = resolve(source["transfer"]["locator"])
        bindings[ref] = key("record", _scope(routes[ref]))
    steps = [dict(at=now, op="acquire", refs=[ref]) for ref in sources]
    for request in reads:
        fields(request, "ref record_id digest")
        ref = request["ref"]
        source = sources[ref]
        require(request["record_id"] == bindings[ref] and request["digest"] == source["digest"],
                "Download outside record")
        steps.append(dict(op="download", ref=ref, binding=source["policy"]["binding"],
                          audience="public", at=now))
    deliveries = []
    ledger = reconcile(dict(sources=list(sources.values()), steps=steps, grace_seconds=60, ttl_seconds=60),
                       deliver=lambda ref, body: deliveries.append((ref, body)))
    receipts = {item["id"]: item for item in ledger["ledger"]}
    require(len(receipts) == len(rows), "Incomplete evidence ledger")
    groups = {}
    for row in rows:
        ref = row["source"]["id"]
        anchor = _source(row, receipts[ref], routes[ref], now)
        record = groups.setdefault(bindings[ref], dict(record_id=bindings[ref],
                                   scope=_scope(routes[ref]), observations=[]))
        record["observations"].append(anchor)
    downloads = [dict(r, allowed=a["allowed"], reason=a["reason"], bytes=a["bytes"],
                      grant=a["grant_version"], cache_control=a["cache_control"])
                 for r, a in zip(reads, ledger["audit"], strict=True)]
    return list(groups.values()), downloads, deliveries


def _named_revision(record, label, url):
    # The C035 URL must be observed on this exact logical attachment. An
    # alternate corroborates a claim only when its full assertion and bytes
    # agree. Never let a mirror, sibling or matching filename fill a gap.
    candidates = [o for o in record["observations"] if o["authority"] == "official"
                  and o["assertion"] and o["assertion"]["label"] == label]
    identities = {(o["digest"], digest(o["assertion"])) for o in candidates}
    target = sha256(url.encode()).hexdigest()
    matches = [o for o in candidates if o["url_sha256"] == target]
    require(len(identities) == 1 and matches, "Missing or ambiguous BOQ revision")
    # Repeat captures at the named URL retain separate evidence. Choose a
    # stable citation only after confirming the issuer and content agree.
    return min(matches, key=lambda o: (datetime.fromisoformat(o["captured_at"]), o["ref"]))


def amendments(panel, records):
    """Bind each applied order once, retaining all corroborating observations."""
    claims = {}
    for record in records:
        for item in record["observations"]:
            claim = item["assertion"]
            if claim and claim.get("amendment"):
                claims.setdefault((record["record_id"], claim["label"]), []).append((record, item))
    if "orders" not in panel:
        require(not claims, "Missing orders")
        return set()
    orders = panel["orders"]
    require(orders["known_at"] == panel["as_of"], "Different knowledge clock")
    projection = apply(orders)
    local_now = (utc(panel["as_of"]) + timedelta(hours=5, minutes=30)).replace(tzinfo=None)
    require(datetime.fromisoformat(orders["as_of"]) == local_now, "Different effective clock")
    require(claims and not projection["review_required"]
            and len(claims) == len(projection["candidates"]) == len(orders["rows"]),
            "Unresolved or unrelated orders")
    used, named = set(), set()
    for group in claims.values():
        record, item = group[0]
        scope, claim = record["scope"], item["assertion"]
        event, = [c for c in projection["candidates"] if c["status"] == "applied"
                  and c["lot_id"] == scope["lot_id"] and c["native"] == claim["amendment"]
                  and c["scope"]["source_key"] == scope["source_key"]
                  and c["scope"]["tender_id"] == scope["tender_id"]]
        changes = changes_for(projection, scope["tender_id"], scope["lot"])
        change, = [c for c in changes if c["field"] == "boq" and c["event"] == event["id"]]
        require(scope["role"] == "boq" and event["id"] not in used
                and change["before"] == claim["predecessor"] and change["after"] == claim["label"],
                "Detached amendment")
        tree, = [r["tree"] for r in projection["invitations"]
                 if r["tree"]["parent"]["scope"]["tender_id"] == scope["tender_id"]]
        earlier, = [d for d in tree["documents"] if d["lot"] == scope["lot"]
                    and d["role"] == "boq" and d["id"] == change["before"]]
        prior = _named_revision(record, change["before"], earlier["url"])
        current = _named_revision(record, change["after"], change["url"])
        require(all(event["processed_at"] <= o["processed_at"] for _, o in group),
                "Order unknown at review")
        used.add(event["id"])
        named.update((prior["ref"], current["ref"]))
        current["amendment"] = dict(id=event["native"], event=event["id"], effective_on=event["effective_on"],
                                    evidence=change["evidence"], before=change["before"], after=change["after"])
    return named
