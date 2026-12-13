"""Check issuer orders, including evidence for future actions and secondary reports."""
from hashlib import sha256
import json
import re

from adapter.cli import _unique
from amendments.captures import snapshot
from lifecycle.window import instant
from linking import parent_key, resolve_parent
from lots import inspect
from lots.model import bounded, code, plain
from network.rules import identifier
from policy.model import fields, require
from rounds import trace
from rounds.orders import collect
from validators.metadata import utc


def _classify(action):
    if action == "Bid opening postponed":
        return "postponed", "opening", None
    for pattern in (r"Bidder (\S+) withdraws offer", r"Supplier (\S+) withdraws during evaluation"):
        match = re.fullmatch(pattern, action)
        if match:
            return "bidder_withdrawal", "bidder", code(match[1])
    match = re.fullmatch(r"Corrigendum (\S+) hereby cancelled", action)
    if match:
        return "revision_revoked", "amendment", code(match[1])
    if action == "Administrative withdrawal of entire NIT":
        return "withdrawn", "tender", None
    if action == "Cancel entire NIT":
        return "cancelled", "tender", None
    if action.startswith("Cancel only "):
        return "cancelled", "lot", None  # C036 verifies the unit label and exact code.
    if action.startswith("Revoke cancellation "):
        return "reinstated", "cancellation", action.removeprefix("Revoke cancellation ")
    raise ValueError("Unsupported notice wording")


def _register_facts(row):
    return {name: row[name] for name in ("published_at", "title", "required", "label", "manifest", "channel")}


def _audit(report, known_at, as_of):
    require(report["status"] == "linked" and len(report["parents"]) == 1
            and "alias" not in report["parents"][0] and "deadline" not in report,
            "Expected one linked issuer order")
    require(report["decided_at"] <= known_at, "Future assessment")
    payload = report["payload"]
    fields(payload, "action effective_at", "case reason")
    if "case" in payload:
        identifier(payload["case"])
    reason = payload.get("reason")
    if "reason" in payload:
        fields(reason, "excerpt page")
        plain(reason["excerpt"], 256)
        require(type(reason["page"]) is int and 1 <= reason["page"] <= 100000, "Invalid reason page")
    action = plain(payload["action"], 256)
    kind, subject, target = _classify(action)
    when = instant(payload["effective_at"], "issuer_local", allow_day=True)
    link = report["links"][0]
    parent = report["candidates"][link["parent"]]
    require(parent["last_issue"] <= report["issued_on"] <= when, "Out-of-order notice")
    obs = report["observation"]
    native = report["identity"]["native"]
    identifier(native)
    header, = [field for field in obs["fields"] if field["name"] == "amendment"]
    anchor, = header["links"]
    evidence = dict(order_anchor=anchor, id=report["id"], event=report["event_id"], identity=report["identity"],
                    source=report["source"], citation=report["citation"], register=_register_facts(obs),
                    body_sha256=report["body_sha256"], listing=obs["board"]["listing"],
                    assessments=[step["id"] for step in report["history"]],
                    links=report["links"], warnings=report["warnings"],
                    discovery_warnings=report["discovery_warnings"], review=obs["board"]["review"])
    return dict(order=native, case=payload.get("case"), subject=subject, target=target, kind=kind,
                action=action, lots=sorted(item["lot"] for item in report["links"]),
                issued_on=report["issued_on"], effective_at=payload["effective_at"],
                published_at=obs["published_at"], visible_at=obs["visible_at"],
                observed_at=obs["first_seen"], decided_at=report["decided_at"],
                pending=when > as_of, reason=reason, evidence=evidence, echoes=[])


def _transcript(event, parent):
    """Construct the exact C036 text locally. Retain the original C062 hashes separately."""
    headers = [("Order", event["order"]), ("Buyer", parent["profile"]["buyer"]),
               ("Reference", parent["reference"]), ("Year", parent["financial_year"]),
               ("Round", parent["round"]), ("Issued", event["issued_on"]),
               ("Effective", event["effective_at"]), ("Action", event["action"]),
               ("Published", event["published_at"])]
    if event["reason"]:
        headers.append(("Reason", event["reason"]["excerpt"]))
    text = "\n".join(label + ": " + value for label, value in headers if value is not None)
    link = event["evidence"]["order_anchor"]["url"]
    receipt = dict(url=link, observed_at=event["observed_at"], access="official_link_only",
                   sha256=sha256(text.encode()).hexdigest())
    return dict(text=text, receipt=receipt, processed_at=event["decided_at"], scope=parent["scope"])


def _collapse(observations):
    """Keep every new receipt, but only one action per unchanged issuer order."""
    ordered = sorted(observations.values(), key=lambda event: event["observed_at"])
    first = ordered[0]
    if len(ordered) > 1:
        evidence = first["evidence"]
        repeated = []
        for other in ordered[1:]:
            candidate = other["evidence"]
            require(all(candidate[k] == evidence[k] for k in
                        ("event", "identity", "body_sha256", "order_anchor", "register", "links"))
                    and candidate["source"]["url"] == evidence["source"]["url"]
                    and other["visible_at"] == first["visible_at"], "Conflicting order ID")
            repeated.append(dict(source=candidate["source"], listing=candidate["listing"],
                                 assessments=candidate["assessments"], decided_at=other["decided_at"]))
        evidence["repeat_receipts"] = repeated
    return first


def bind(panel):
    """Resolve every amendment independently before reducing any lot."""
    known_at = panel["known_at"]
    utc(known_at)
    cutoff = instant(panel["as_of"], "issuer_local")
    candidates = bounded(panel["candidates"], "invitations", 16)
    orders = bounded(panel["orders"], "orders", 16)
    require(orders and candidates and len(candidates) * len(orders) <= 64, "Invalid evidence volume")
    observations, parents, captures = {}, {}, {}
    for amendment in orders:
        report = resolve_parent(amendment, candidates)
        event = _audit(report, known_at, cutoff)
        current = event["evidence"]["source"]
        capture = current["url"], current["observed_at"]
        require(captures.setdefault(capture, current["sha256"]) == current["sha256"],
                "Contradictory capture")
        seen = observations.setdefault(event["order"], {})
        require(seen.setdefault(event["observed_at"], event) == event, "Conflicting order ID")
        name = report["links"][0]["parent"]
        parents[name] = report["candidates"][name]
    events = {name: _collapse(rows) for name, rows in observations.items()}
    require(len(parents) == 1, "Orders span invitations")
    parent, = parents.values()
    original, = [item for item in candidates if parent_key(item) == parent["parent"]]
    require(parent["last_issue"] <= cutoff, "Future register")
    for amendment in original["events"][1:]:
        # A revised register may update deadlines. C036 still owns the original
        # roster, document bindings and terminal actions for this round.
        fields(amendment, "id scope issued_on predecessor evidence targets revise")
        require(amendment["revise"] and all(set(r["after"]) == {"deadline"}
                for r in amendment["revise"]), "Unsupported register revision")
    tree = inspect(original)
    history = sorted(events.values(), key=lambda e: (
        instant(e["effective_at"], "issuer_local", allow_day=True), e["kind"] == "reinstated", e["order"]))
    require(not events.keys() & tree["evidence"].keys(), "Order ID collides with register")
    for event in history:
        if event["kind"] == "revision_revoked":
            require(event["target"] not in events, "Use a scoped reversal for another lifecycle order")
    transcripts = [_transcript(e, parent) for e in history if e["kind"] in
                   ("cancelled", "withdrawn", "reinstated")]
    founding = dict(original, events=original["events"][:1])
    result = trace(dict(invitations=[founding], orders=transcripts, known_at=known_at, as_of=panel["as_of"]))
    projected, = result["rounds"]
    # A notice whose effect is pending still needs a complete target match,
    # including a real prior cancellation for a prospective revocation.
    tender = parent["scope"]["tender_id"]
    all_orders = collect(transcripts, {tender: tree}, known_at, "9999-12-31T23:59:59")[tender]
    for order in all_orders:
        event = events[order["id"]]
        require(event["lots"] == sorted(order["lots"]), "Notice scope disagrees with linked lots")
        event["transcript_sha256"] = order["observations"][0]["receipt"]["sha256"]
        if order["kind"] == "revoked":
            prior = events[event["target"]]
            event["subject"] = prior["subject"]
    return parent, tree, projected["lots"], history, result["warnings"]


def corroborate(panel, parent, history):
    events = {e["order"]: e for e in history}
    known = utc(panel["known_at"])
    seen = set()
    for echo in bounded(panel.get("echoes", []), "syndications", 32):
        fields(echo, "order capture citation")
        plain(echo["citation"])
        event = events[echo["order"]]
        observation, = snapshot("corrections", [echo["capture"]], known)[0]["pages"]
        row, = observation["rows"]
        identity, issuer = row["identity"], event["evidence"]["identity"]
        key = event["order"], identity["source_key"]
        require(all(identity[k] == issuer[k] for k in ("buyer", "tenant", "selector", "native", "tender", "lot"))
                and identity["source_id"] != issuer["source_id"] and identity["origin"] != issuer["origin"]
                and row["published_at"] and _register_facts(row) == event["evidence"]["register"]
                and row["body_sha256"] == event["evidence"]["body_sha256"] and key not in seen,
                "Unbound syndication")
        seen.add(key)
        event["echoes"].append(dict(source=observation["source"], reference=row["reference"],
                                    citation=echo["citation"], body_sha256=row["body_sha256"]))
    listings = []
    for capture in bounded(panel.get("listings", []), "listings", 32):
        page, = snapshot("notices", [capture], known)[0]["pages"]
        row, = page["rows"]
        ident = row["identity"]
        body = json.loads(row["body"], object_pairs_hook=_unique)
        require(ident["source_key"] == parent["scope"]["source_key"]
                and ident["origin"] == history[0]["evidence"]["identity"]["origin"]
                and ident["tender"] == parent["reference"] and ident["lot"] in parent["lots"]
                and ident["native"] is None and body == dict(parent=parent["parent"], status="Active"),
                "Unbound active listing")
        listings.append(dict(source=page["source"], reference=row["reference"],
                             lot=ident["lot"], status=body["status"]))
    return listings
