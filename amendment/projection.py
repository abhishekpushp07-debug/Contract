"""Apply single-lot orders to original invitations without widening their scope."""
from collections import defaultdict
import json

from identity.model import encode, MAX_INPUT
from lifecycle import project_window
from lifecycle.window import instant
from lots import inspect, history
from lots.model import bounded, code, plain, unit
from policy.model import fields, require
from rights.schema import canonical_origin
from validators.metadata import utc

from .extract import discover, KINDS, LABELS, target_label


def _register(item):
    fields(item, "delivery events", "aliases")
    require(len(bounded(item["events"], "originals", 1)) == 1, "Supply one founding event")
    base = dict(delivery=item["delivery"], events=item["events"])
    tree = inspect(base)
    original, = base["events"]
    require("revise" not in original, "Supply the original lot values")
    parent = tree["parent"]
    profile = parent["profile"]
    binding = {k: profile[k] for k in ("source_key", "tenant", "selector")}
    known = max(parent["evidence"]["processed_at"], profile["evidence"]["observed_at"],
                original["evidence"]["observed_at"])
    labels = defaultdict(set)
    codes = set()
    for lot in tree["lots"]:
        local = lot["id"]
        labels[unit(lot["label"])].add(local)
        codes.add(local)
        for field in ("deadline", "opening"):
            if lot[field] is not None:
                instant(lot[field], "issuer_local")
        selection = (lot["extra"] or {}).get("current_boq")
        if selection:
            require(any(d["role"] == "boq" and d["id"] == selection and d["lot"] == local
                        for d in tree["documents"]), "Unbound initial BOQ")
    aliases = bounded(item.get("aliases", []), "aliases", 256)
    for alias in aliases:
        fields(alias, "label lot citation")
        plain(alias["citation"])
        require(code(alias["lot"]) in codes, "Unbound alias")
        labels[target_label(alias["label"])].add(alias["lot"])
    return dict(base=base, tree=tree, labels=labels, aliases=aliases, binding=binding, known=known,
                buyer=profile["buyer"], scope=parent["scope"], issued=original["issued_on"])


def _resolve(candidate, registers):
    references = [reg for reg in registers if reg["scope"]["reference"] == candidate["reference"]]
    reasons = candidate["review"]
    candidate["reference_matches"] = len(references)
    if not candidate["buyer"]:
        reasons.append("issuer_required")
        return
    doc = candidate["document"]
    matches = [reg for reg in references if reg["buyer"] == candidate["buyer"]
               and reg["binding"] == doc["binding"]
               and reg["scope"]["tender_id"] == doc.get("tender_id")]
    if len(matches) != 1:
        reasons.append("unresolved_invitation")
        return
    reg, = matches
    candidate["scope"] = reg["scope"]
    label = candidate["target"]
    targets = reg["labels"].get(target_label(label), set()) if label else set()
    if len(targets) != 1:
        reasons.append("ambiguous_lot" if targets else "unresolved_lot")
        return
    local, = targets
    lot, = [row for row in reg["tree"]["lots"] if row["id"] == local]
    candidate.update(lot=local, lot_id=lot["lot_id"])
    if lot["status"] != "active":
        reasons.append("withdrawn_lot")
    require(candidate["issued_on"] >= reg["issued"], "Order predates invitation")


def _ordered(orders, original):
    """Follow lot predecessors before breaking independent ties across lots."""
    heads, children = {}, {}
    for row in orders:
        edge = row["lot"], row["predecessor"]
        require(edge not in children, "Competing lot orders")
        children[edge] = row
        heads[row["lot"]] = original
    ordered = []
    while children:
        ready = [children[(k, v)] for k, v in heads.items() if (k, v) in children]
        require(ready, "Missing, cyclic or cross-lot predecessor")
        row = min(ready, key=lambda r: (r["issued_on"], r["id"]))
        del children[(row["lot"], row["predecessor"])]
        heads[row["lot"]] = row["id"]
        ordered.append(row)
    return ordered


def _summary(change):
    label = LABELS[change["field"]]
    prefix = "INR " if change["field"] == "emd" else ""
    return f'{label} changed from {prefix}{change["before"]} to {prefix}{change["after"]}.'


def _event(order, parent, state, previous, sources):
    eid, local = order["id"], order["lot"]
    receipt = order["document"]["receipt"]
    before, after, documents = {}, {}, []
    for clause in order["clauses"]:
        name, old, new = clause["field"], clause["before"], clause["after"]
        if name == "boq":
            prior = (state["extra"] or {}).get("current_boq")
        else:
            prior = state[name]
        require(prior == old, "Stale prior " + name)
        if old == new:
            continue
        if name in ("deadline", "opening"):
            require(instant(old, "issuer_local") != instant(new, "issuer_local"),
                    "Precision-only change")
        if order["supersedes"]:
            require(sources[name] == order["supersedes"] != parent["event"],
                    "Invalid field supersession")
        citation = f'p{clause["page"]}, {clause["clause"]}'
        change = dict(clause, event=eid, prior_event=sources[name], lot_id=order["lot_id"],
                      evidence=dict(receipt, citation=citation, line=clause["line"]))
        order["changes"].append(change)
        order["summary"].append(_summary(change))
        sources[name] = eid
        if name == "boq":
            documents.append(dict(id=new, role="boq", lot=local, url=clause["url"],
                                  citation=citation, access="official_link_only"))
            before["extra"] = state["extra"]
            after["extra"] = dict(state["extra"], current_boq=new)
        else:
            before[name], after[name] = old, new
    require(after, "No changed fields")
    state.update(after)
    citation = " / ".join(c["evidence"]["citation"] for c in order["changes"])
    revised = dict(lot=local, predecessor=order["predecessor"], before=before,
                   after=after, citation=citation)
    return dict(id=eid, scope=order["scope"], predecessor=previous, targets=[local],
                issued_on=order["issued_on"], evidence=receipt, documents=documents, revise=[revised])


def _window(tree, local, by_id, base_known, as_of, known_at):
    events = []
    for change in history(tree, local):
        if "deadline" not in change["after"]:
            continue
        eid = change["event"]
        source = tree["evidence"][eid]
        evidence = dict(source_key=tree["parent"]["scope"]["source_key"],
                        url=source["url"], sha256=source["sha256"])
        effective, processed = change["issued_on"], base_known
        if events:
            order = by_id[eid]
            clause, = [v for v in order["changes"] if v["field"] == "deadline"]
            evidence["page"] = clause["page"]
            effective, processed = order["effective_on"], order["processed_at"]
        event = dict(id=eid, effective_at=effective, observed_at=source["observed_at"],
                     processed_at=processed, evidence=evidence, deadline=change["after"]["deadline"])
        if events:
            event.update(predecessor=events[-1]["id"], previous_deadline=change["before"]["deadline"])
        events.append(event)
    return project_window(events, as_of=as_of, known_at=known_at, clock="issuer_local")


def _project(reg, orders, as_of, known_at):
    tree = reg["tree"]
    parent = tree["parent"]
    original = parent["event"]
    state = {lot["id"]: dict(lot) for lot in tree["lots"]}
    sources = {k: {name: original for name in LABELS} for k in state}
    by_id = {row["id"]: row for row in orders}
    prior_sequence = {}
    events = list(reg["base"]["events"])
    for order in _ordered(orders, original):
        local = order["lot"]
        prior = by_id.get(order["predecessor"])
        if prior:
            require(order["effective_on"] >= prior["effective_on"] and
                    order["issued_on"] >= prior["issued_on"], "Reversed order dates")
        if order["sequence"] is not None:
            require(order["sequence"] > prior_sequence.get(local, 0), "Reversed sequence")
            prior_sequence[local] = order["sequence"]
        event = _event(order, parent, state[local], events[-1]["id"], sources[local])
        events.append(event)
        order["status"] = "applied"
    current = inspect(dict(reg["base"], events=events)) if orders else tree
    windows = {}
    for lot in current["lots"]:
        local = lot["id"]
        windows[local] = _window(current, local, by_id, reg["known"], as_of, known_at)
        require(windows[local]["deadline"] == lot["deadline"], "Window and history disagree")
        values = dict(lot, boq=(lot["extra"] or {}).get("current_boq"))
        sources[local] = {name: eid for name, eid in sources[local].items() if values[name] is not None}
    return dict(tree=current, aliases=reg["aliases"], windows=windows, current_sources=sources)


def changes_for(report, tender_id, lot):
    """Return the ordered, cited changes for one exact tender and lot."""
    found = [v for v in report["invitations"]
             if v["tree"]["parent"]["scope"]["tender_id"] == tender_id]
    require(len(found) == 1, "Unresolved invitation")
    invitation, = found
    tree = invitation["tree"]
    scope = tree["parent"]["scope"]
    revisions = history(tree, lot)
    changes = []
    first = revisions[0]["after"]
    state = dict(first)
    sources = {name: revisions[0]["event"] for name in LABELS}
    profile = tree["parent"]["profile"]
    binding = {k: profile[k] for k in ("source_key", "tenant", "selector")}
    origins = {encode(binding): canonical_origin(profile["url"])}
    for revision in revisions[1:]:
        rows = [c for c in report["candidates"] if c["id"] == revision["event"]]
        require(len(rows) == 1, "Unresolved correction")
        row, = rows
        require(row["scope"] == scope and row["lot"] == lot and row["lot_id"] == revision["lot_id"]
                and row["status"] == "applied", "Correction scope mismatch")
        source = {k: row[k] for k in ("id", "listing", "document", "processed_at") if k in row}
        parsed = discover(source, origins)
        require(parsed and not parsed["review"] and parsed["document"].get("tender_id") == tender_id
                and parsed["buyer"] == profile["buyer"] and parsed["reference"] == scope["reference"]
                and parsed["predecessor"] == revision["predecessor"]
                and parsed["issued_on"] == revision["issued_on"], "Detached correction")
        label = target_label(parsed["target"])
        targets = {v["id"] for v in tree["lots"] if unit(v["label"]) == label}
        targets.update(a["lot"] for a in invitation["aliases"] if target_label(a["label"]) == label)
        require(targets == {lot}, "Changed target binding")
        parsed.update(lot=lot, lot_id=revision["lot_id"], scope=scope)
        replay = _event(parsed, tree["parent"], state, None, sources)
        extracted, = replay["revise"]
        require(all(revision[k] == extracted[k] for k in ("citation", "before", "after"))
                and encode(parsed["changes"]) == encode(row["changes"]), "Altered change")
        receipt = tree["evidence"][revision["event"]]
        require(all(receipt[k] == v for k, v in replay["evidence"].items()),
                "Correction receipt mismatch")
        changes.extend(parsed["changes"])
    return json.loads(encode(changes))


def _discover_rows(entries, origins, known_at):
    """Check immutable order evidence across all known rows before resolving scope."""
    seen, known = {}, []
    for entry in bounded(entries, "rows", 127):
        require(isinstance(entry, dict), "Expected board observation")
        if utc(entry.get("processed_at")) > utc(known_at):
            continue
        row = discover(entry, origins)
        eid = entry["id"]
        if eid in seen:
            require(seen[eid] == entry, "Conflicting observation ID")
            continue
        seen[eid] = entry
        known.append(row)

    # A source file contains one reviewed order. New local IDs, new target
    # IDs and mirror URLs cannot turn that file into independent evidence.
    digests, captures, board, numbered = set(), set(), {}, {}
    result = []
    for row in sorted(known, key=lambda r: (r["processed_at"], r["id"])):
        if "document" in row:
            receipt = row["document"]["receipt"]
            capture = (receipt["url"], receipt["observed_at"])
            require(receipt["sha256"] not in digests, "Reused issuer document")
            require(capture not in captures, "Conflicting issuer document receipts")
            digests.add(receipt["sha256"])
            captures.add(capture)
        if "listing" in row:
            listing = row["listing"]
            location = listing.get("row_number", listing["row"])
            page = (encode(listing["binding"]), encode(listing["receipt"]))
            indexed = "row_number" in listing
            require(numbered.setdefault(page, indexed) == indexed, "Mixed board row addressing")
            key = (page, location)
            if key in board:
                prior = board[key]
                require(prior["listing"] == listing and prior.get("document") == row.get("document"),
                        "Conflicting evidence for one board row")
                prior.setdefault("duplicate_observations", []).append(
                    dict(id=row["id"], processed_at=row["processed_at"]))
                continue
            board[key] = row
        result.append(row)
    # Routine rows also occupy a physical position. Check all board evidence
    # before restricting the projection to amendment candidates.
    return [row for row in result if row["kind"] in KINDS]


def apply(panel):
    """Rebuild approved original invitations and the eligible amendment chains."""
    fields(panel, "invitations rows known_at as_of")
    frozen = encode(panel).encode()
    require(len(frozen) <= MAX_INPUT, "Panel too large")
    panel = json.loads(frozen)
    known_at, as_of = panel["known_at"], panel["as_of"]
    utc(known_at)
    cutoff = instant(as_of, "issuer_local")
    origins, registers, ids = {}, [], set()
    items = bounded(panel["invitations"], "invitations", 16)
    require(items, "Missing invitations")
    for item in items:
        reg = _register(item)
        tender = reg["scope"]["tender_id"]
        require(tender not in ids, "Repeated invitation")
        ids.add(tender)
        origin = canonical_origin(reg["tree"]["parent"]["profile"]["url"])
        require(origins.setdefault(encode(reg["binding"]), origin) == origin, "Ambiguous origin")
        if reg["known"] <= known_at and reg["issued"] <= cutoff:
            registers.append(reg)
    candidates, applied, native = [], defaultdict(list), set()
    for row in _discover_rows(panel["rows"], origins, known_at):
        eid = row["id"]
        if "document" in row:
            dates = [row["effective_on"], row.get("listing", {}).get("effective_on", row["effective_on"])]
            if row["issued_on"] > cutoff or min(dates) > cutoff:
                continue
            _resolve(row, registers)
        row["status"] = "review"
        if not row["review"]:
            tender = row["scope"]["tender_id"]
            if row["native"]:
                key = (tender, row["kind"], row["native"])
                require(key not in native, "Repeated amendment reference")
                native.add(key)
            require(all(eid != r["tree"]["parent"]["event"] for r in registers),
                    "Order ID collides with invitation")
            if row["kind"] == "Clarification":
                row["status"] = "clarification"
            else:
                applied[tender].append(row)
        candidates.append(row)
    invitations = [_project(reg, applied[reg["scope"]["tender_id"]], as_of, known_at)
                   for reg in registers]
    candidates.sort(key=lambda c: (c.get("issued_on", ""), c["id"]))
    warnings = [dict(event=row["id"], code=k) for row in candidates for k in row["review"]]
    if not invitations:
        warnings.append(dict(code="no_visible_invitation"))
    return dict(as_of=as_of, known_at=known_at, invitations=invitations, candidates=candidates,
                warnings=warnings, review_required=bool(warnings), publication_allowed=False,
                fetch_allowed=False, download_allowed=False)
