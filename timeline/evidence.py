"""Bind private captures to one issuer and lot register before projecting status."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json

from awards import classify_outcome
from cancellations import apply_cancellation
from conflicts.resolution import RANK
from identity.cli import _unique
from identity.model import encode
from lifecycle.window import instant
from lots.model import bounded, plain
from milestones import apply_schedule_change
from network.rules import identifier
from policy.model import fields, require
from rights.schema import canonical_origin
from validators.metadata import stamp, utc


IST = timezone(timedelta(minutes=330))


def local(at):
    return utc(at).astimezone(IST).replace(tzinfo=None).isoformat()


def _absolute(value):
    civil = datetime.fromisoformat(instant(value, "issuer_local", allow_day=True))
    return stamp(civil.replace(tzinfo=IST).astimezone(timezone.utc))


def _body(capture):
    fields(capture, "scope url sha256 observed_at fetched_at processed_at body")
    url = capture["url"]
    require(len(url) <= 2048 and url[len(canonical_origin(url)):].strip("/"), "Missing source path")
    body = capture["body"].encode()
    require(len(body) <= 65536 and sha256(body).hexdigest() == capture["sha256"], "Bad capture")
    data = json.loads(body, object_pairs_hook=_unique)
    require(isinstance(data, dict), "Expected a register row")
    observed, fetched, processed = (utc(capture[k]) for k in ("observed_at", "fetched_at", "processed_at"))
    require(max(observed, fetched) <= processed, "Event processed before collection")
    utc(data["effective_at"])
    if "published_at" in data:
        require(utc(data["published_at"]) <= min(observed, fetched), "Unobserved publication")
    return data


def _statement(capture, row, parent, issuer, lots):
    kind = row["kind"]
    extra = {"active": "", "close": "", "opening": "", "incomplete": "", "revised": "",
             "award_copy": "", "reopen": "predecessor deadline",
             "adjudicate": "operator contested winner page"}
    require(kind in extra, "Unsupported declaration")
    fields(row, "id scope buyer tenant source_id role lot effective_at kind assertion citation " +
           extra[kind], "published_at extra" + (" proposed_status" if kind == "opening" else ""))
    require(row["scope"] == parent and row["lot"] in lots and
            all(row[k] == issuer[k] for k in ("buyer", "tenant")), "Unrelated statement")
    identifier(row["id"])
    identifier(row["source_id"])
    plain(row["assertion"], 2048)
    plain(row["citation"])
    details = row.get("extra", {})
    require(isinstance(details, dict) and len(details) <= 16, "Unexpected extra fields")
    for key, value in details.items():
        identifier(key)
        plain(value)
    same = canonical_origin(capture["url"]) == canonical_origin(issuer["url"])
    role = row["role"]
    require(same == (row["source_id"] == issuer["source_id"]), "Publisher mismatch")
    if role == "official_mirror":
        require(not same and kind in ("active", "award_copy"), "Ineligible mirror")
    elif role in ("issuer_detail", "portal_listing"):
        require(same and kind == "active", "Ineligible listing")
    else:
        require(same and role == "issuer_notice" and kind != "award_copy", "Untrusted issuer")
    if "proposed_status" in row:
        require(row["proposed_status"] == "awarded", "Unsupported proposed transition")
    if kind == "reopen":
        identifier(row["predecessor"])
        require(utc(row["deadline"]) > utc(row["effective_at"]), "Invalid renewed window")
    if kind == "adjudicate":
        identifier(row["operator"])
        targets = bounded(row["contested"], "contested notices", 32)
        require(type(row["page"]) is int and 1 <= row["page"] <= 100000
                and row["winner"] in targets and len(set(targets)) == len(targets) >= 2,
                "Missing adjudication evidence")
        for target in targets:
            identifier(target)
    evidence = {k: v for k, v in capture.items() if k != "body"}
    return dict(row, lots=[row["lot"]], evidence=evidence, rank=RANK[role],
                observed_at=capture["observed_at"], available_at=capture["processed_at"])


def _schedules(report, times):
    rows, deadlines = {}, {}
    for lot, result in report["lots"].items():
        slot = result["submission_close"]
        require(slot["state"] in ("resolved", "absent") and not slot["pending"],
                "Incomplete submission chain")
        prior = None
        for change in slot["history"]:
            if "cell" not in change:
                deadlines[lot] = change
                continue
            key = change["order"]
            source = report["orders"][key]
            when, citation = times[source["body_sha256"]]
            require(change["delta_seconds"] and change["delta_seconds"] > 0
                    and len(source["changes"]) == 1 and change["reading"]["utc"]
                    and source["issued_on"] <= local(when)[:10] and (not prior or prior < when),
                    "Expected a timed extension in predecessor order")
            prior = when
            rows[key] = dict(id=key, kind="extend", role=source["role"], rank=source["rank"],
                             effective_at=when, observed_at=source["source"]["observed_at"],
                             available_at=source["review"]["at"], evidence=source,
                             assertion=change["cell"], effective_citation=citation,
                             deadline=change["reading"]["utc"], citation=source["citation"],
                             lots=sorted(link["lot"] for link in source["links"]))
    require(len(rows) == len(times), "Unmatched submission change")
    return deadlines, list(rows.values())


def _orders(report):
    for entry in report["audit"]:
        require(entry["kind"] in ("cancelled", "withdrawn"), "Expected terminal issuer order")
        proof = entry["evidence"]
        yield dict(id=entry["order"], kind=entry["kind"], role="issuer_notice",
                   rank=RANK["issuer_notice"], lots=entry["lots"], assertion=entry["action"],
                   effective_at=_absolute(entry["effective_at"]), civil_effective_at=entry["effective_at"],
                   precision={10: "day", 16: "minute", 19: "second"}[len(entry["effective_at"])],
                   published_at=entry["published_at"], issued_on=entry["issued_on"],
                   reason=entry["reason"], citation=proof["citation"], evidence=proof,
                   observed_at=entry["observed_at"], available_at=entry["decided_at"])


def collect(events, as_of, known):
    """Only evidence available by the knowledge cutoff can enter a projection."""
    notice, zone = events["invitation"], events["timezone"]
    require(zone["name"] == "Asia/Kolkata" and utc(zone["evidence"]["observed_at"]) <= utc(known),
            "Missing reviewed issuer clock")
    scope = notice["events"][0]["scope"]
    schedules, results, orders, statements = [], [], [], []
    times, receipts = {}, {}

    def remember(receipt):
        key = (receipt["url"], receipt["observed_at"])
        require(receipts.setdefault(key, receipt["sha256"]) == receipt["sha256"],
                "Contradictory capture in one tenant")

    remember(notice["events"][0]["evidence"])
    deferred = 0
    deliveries = set()
    for item in bounded(events["records"], "records", 128):
        digest = sha256(encode(item).encode()).digest()
        if digest in deliveries:
            continue
        deliveries.add(digest)
        kind = item["type"]
        if kind in ("statement", "result"):
            fields(item, "type capture")
            capture = item["capture"]
            row = _body(capture)
            require(capture["scope"] == scope, "Wrong invitation")
            if capture["processed_at"] > known or (kind == "result" and row["effective_at"] > as_of):
                deferred += 1
                continue
            remember(capture)
            if kind == "result":
                results.append(capture)
            else:
                statements.append((capture, row))
        else:
            require(kind in ("schedule", "cancellation"), "Unknown record type")
            fields(item, "type order" + (" effective_at citation" if kind == "schedule" else ""))
            order = item["order"]
            amendment = order
            if kind == "schedule":
                fields(order, "amendment review")
                amendment = order["amendment"]
                utc(item["effective_at"])
                plain(item["citation"])
                available = order["review"]["at"]
            else:
                available = order["discovery"]["as_of"]
            fields(amendment, "discovery id body_sha256")
            if utc(available) > utc(known):
                deferred += 1
                continue
            if kind == "schedule":
                key = amendment["body_sha256"]
                require(key not in times, "Duplicate schedule")
                times[key] = item["effective_at"], item["citation"]
                schedules.append(order)
            else:
                orders.append(order)

    # C063 invokes C037 v2 for the founding register. Use the reviewed clock for
    # every date. A change may be issued already but take effect later in the day.
    view = local(as_of)
    schedule = apply_schedule_change(dict(invitation=notice, timezone=zone, orders=schedules,
                                          as_of=max(view, local(known)), known_at=known))
    deadlines, changes = _schedules(schedule, times)
    issuer_warnings = schedule["register_warnings"] + schedule["warnings"]
    if orders:
        terminal = apply_cancellation(dict(candidates=[notice], orders=orders, as_of=view, known_at=known))
        require(terminal["scope"] == scope and terminal["parent"] == schedule["parent"],
                "Different cancellation parent")
        changes.extend(_orders(terminal))
        issuer_warnings += terminal["warnings"]
    for amendment in orders + [item["amendment"] for item in schedules]:
        for scan in amendment["discovery"]["scans"]:
            for page in scan.get("previous", []) + scan["current"]:
                remember(page["capture"])
    for change in changes:
        proof = change["evidence"]
        require(all(link["scope"] == scope for link in proof["links"]) and
                proof["source"]["source_key"] == scope["source_key"], "Order outside source")
        remember(proof["source"])
        review = proof["review"] if "order_anchor" in proof else proof["document_review"]
        for warning in review:
            issuer_warnings.append(dict(event=change["id"], code=warning))
        issuer_warnings.extend(proof["warnings"] + proof.get("discovery_warnings", []))

    # The C033 roster is the sole deadline register. No parallel C034 deadline.
    outcome = classify_outcome(dict(invitation=notice, actions=[], results=results,
                                    as_of=as_of, known_at=known))
    require(scope == schedule["scope"] == outcome["scope"]
            and schedule["lots"].keys() == outcome["lots"].keys(), "Unequal issuer rosters")
    posting, *awards = outcome["timeline"]
    utc(posting["effective_at"])
    require("deadline" not in posting, "Use the lot register for deadlines")
    require(notice["events"][0]["issued_on"] <= view[:10], "Register not yet issued")
    remember(dict(posting["evidence"], observed_at=posting["observed_at"]))
    history = [dict(posting, kind="publish", role="issuer_notice", rank=RANK["issuer_notice"],
                    available_at=posting["processed_at"])]
    for event in awards:
        require(event["kind"] in ("formal_award", "loa", "provisional_ranking", "pending", "unknown"),
                "Submit only initial outcome declarations")
        proof = event["evidence"]
        history.append(dict(event, instrument=event["kind"],
                            kind="award" if event["kind"] in ("formal_award", "loa") else "result",
                            role="issuer_notice", rank=RANK["issuer_notice"],
                            observed_at=proof["observed_at"], available_at=proof["processed_at"]))
    history.extend(changes)
    history.extend(_statement(capture, row, scope, outcome["issuer"], outcome["lots"])
                   for capture, row in statements)
    require(len({r["id"] for r in history}) == len(history), "Reused logical event ID")
    earliest = posting["effective_at"]
    for item in history:
        require(earliest <= item["effective_at"] and item["available_at"] <= known
                and (item["kind"] == "publish" or
                     local(item["effective_at"])[:10] >= notice["events"][0]["issued_on"]),
                "Event outside invitation or knowledge interval")
    history.sort(key=lambda r: (r["effective_at"], r["kind"] != "publish", r["id"]))
    for item in history:
        item["pending"] = item["effective_at"] > as_of
    sources = dict(issuer=outcome["issuer"], scope=scope, parent=schedule["parent"],
                   timezone=zone, evidence=outcome["lot_evidence"], register_policy=schedule["policy"],
                   invitation_sha256=sha256(encode(notice).encode()).hexdigest(),
                   deferred=deferred, source_warnings=sorted(issuer_warnings + outcome["warnings"], key=encode))
    return sources, outcome["lots"], deadlines, history
