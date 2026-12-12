"""Rebuild a private register, leaving the original lot tree unchanged."""
import json

from identity.model import encode, MAX_INPUT
from lifecycle import project_window
from lifecycle.window import instant
from lots import inspect
from lots.model import bounded
from policy.model import fields, require
from validators.metadata import utc

from .orders import collect
from .lineage import link


def _prepare(panel):
    fields(panel, "invitations orders known_at as_of", "sightings")
    frozen = encode(panel).encode()
    require(len(frozen) <= MAX_INPUT, "Oversized register")
    panel = json.loads(frozen)
    known_at = panel["known_at"]
    utc(known_at)
    cutoff = instant(panel["as_of"], "issuer_local")
    invitations = bounded(panel["invitations"], "invitations", 16)
    require(invitations, "Expected original invitations")
    trees, originals, observations = {}, {}, set()
    for item in invitations:
        fields(item, "delivery events")
        require(len(bounded(item["events"], "originals", 1)) == 1, "Expected one founding event")
        tree = inspect(item)
        require(tree["completeness"]["complete"], "Expected the complete lot manifest")
        parent = tree["parent"]
        scope = parent["scope"]
        tender = scope["tender_id"]
        require(tender not in trees and parent["observation_id"] not in observations,
                "Repeated invitation or founding observation")
        observations.add(parent["observation_id"])
        trees[tender] = tree
        source = tree["evidence"][parent["event"]]
        available = max(parent["profile"]["evidence"]["observed_at"],
                        parent["evidence"]["processed_at"], source["observed_at"])
        if available > known_at or source["issued_on"] > cutoff:
            continue
        originals[tender] = dict(
            id=parent["event"], kind="published", scope=scope, round=parent["round"],
            effective_at=source["issued_on"], lots=source["targets"],
            available_at=available, observation_id=parent["observation_id"])
    orders = collect(panel["orders"], trees, known_at, cutoff)
    require(orders.keys() <= originals.keys(), "Order lacks a visible original invitation")
    return [dict(tender_id=tender, round=originals[tender]["round"], register=trees[tender],
                 timeline=[originals[tender], *orders[tender]]) for tender in sorted(originals)]


def _window(lot, tree, original, as_of, known_at):
    events = []
    if lot["deadline"] is not None:
        receipt = tree["evidence"][original["id"]]
        citation = dict(source_key=original["scope"]["source_key"], url=receipt["url"],
                        sha256=receipt["sha256"])
        events.append(dict(id=original["id"], effective_at=original["effective_at"],
                           observed_at=receipt["observed_at"], processed_at=original["available_at"],
                           evidence=citation, deadline=lot["deadline"]))
    return project_window(events, as_of=as_of, known_at=known_at, clock="issuer_local")


def _project(prepared, as_of, known_at, sightings=None):
    rounds, warnings = [], []
    for entry in prepared:
        tree = entry["register"]
        original, *orders = entry["timeline"]
        lots = {}
        for lot in tree["lots"]:
            code = lot["id"]
            schedule = _window(lot, tree, original, as_of, known_at)
            relevant = [event for event in orders if code in event["lots"]]
            reversed_ids = {e["reverses"] for e in relevant if e["kind"] == "revoked"}
            terminal = {e["kind"] for e in relevant
                        if e["kind"] != "revoked" and e["id"] not in reversed_ids}
            if lot["status"] == "withdrawn":
                status = "withdrawn"
            elif len(terminal) > 1:
                status = "conflict"
                warnings.append(dict(code="opposed_orders", tender_id=entry["tender_id"], lot=code))
            elif terminal:
                status, = terminal
            else:
                status = schedule["status"] if schedule["deadline"] else "published"
            lots[code] = dict(lot_id=lot["lot_id"], status=status, active=status == "open",
                              schedule=schedule, timeline=[original["id"], *[e["id"] for e in relevant]],
                              review_required=status in ("conflict", "published"))
            if status == "published":
                warnings.append(dict(code="no_deadline", tender_id=entry["tender_id"], lot=code))
        rounds.append(dict(entry, lots=lots))
    if not rounds:
        warnings.append(dict(code="no_visible_invitation"))
    report = dict(as_of=as_of, known_at=known_at, rounds=rounds, warnings=warnings,
                  review_required=bool(warnings), fetch_allowed=False, download_allowed=False,
                  publication_allowed=False)
    return link(report, sightings)


def trace(panel):
    """Project only effective orders backed by evidence available at the knowledge cutoff."""
    prepared = _prepare(panel)
    return _project(prepared, panel["as_of"], panel["known_at"],
                    bounded(panel.get("sightings", []), "sightings", 128))
