"""Fold a reviewed event chain into independent lot histories and a scoped view."""
from copy import deepcopy
import json

from identity import resolve
from identity.model import encode, key
from network.rules import identifier
from policy.model import fields, require
from provenance import parse_time
from rights.schema import canonical_origin
from .model import (FACTS, MAX_INPUT, amount, bounded, code, document, plain,
                    unit, validate_event, validate_facts)


def _parent(delivery):
    result = resolve(dict(deliveries=[delivery]))
    record, = result["observations"]
    facts, profile = record["fields"], record["profile"]
    require(record["kind"] in ("listing", "detail") and "reference" in facts,
            "Need an identified invitation")
    binding = dict(tender_id=record["tender_id"], reference=facts["reference"]["raw"],
                   source_key=profile["source_key"], selector=profile["selector"])
    return dict(scope=binding, title=facts["title"]["raw"], profile=profile,
                observation_id=record["observation_id"], evidence=record["metadata"],
                documents=[], extra={k: v for k, v in facts.items() if k.startswith("extra_")},
                financial_year=record["financial_year"], round=record["round"])


def scope(delivery):
    """Resolve a C031 delivery. Pin this scope independently on each issuer extract."""
    return _parent(delivery)["scope"]


def _revision_id(scope, entry, source):
    """Bind the exact extract to its receipt, including same-day issuer actions."""
    receipt = {k: source.get(k) for k in ("url", "sha256", "observed_at", "access")}
    content = {k: v for k, v in entry.items() if k != "revision_id"}
    return key("revision", scope, content, receipt)


def _entry(event, lot, row, before, after):
    seq = len(lot["history"]) + 1
    predecessor = lot["history"][-1]["event"] if seq > 1 else None
    entry = dict(lot_id=lot["lot_id"], revision=seq, event=event["id"],
                 issued_on=event["issued_on"], predecessor=predecessor,
                 citation=plain(row["citation"]), before=before, after=after)
    entry["revision_id"] = _revision_id(event["scope"], entry, event["evidence"])
    lot["history"].append(entry)
    lot.update(deepcopy(after))


def _add(row, event, lots):
    fields(row, "label citation", "sublots " + " ".join(FACTS))
    kind, local = unit(row["label"])
    require(local not in lots and len(lots) < 256, "Repeated or excessive lots")
    binding = event["scope"]
    lot_id = key("lot", binding["tender_id"], binding["source_key"], binding["selector"], kind, local)
    lot = dict(id=local, lot_id=lot_id, tender_id=binding["tender_id"], kind=kind,
               label=row["label"], history=[], sublots=[], documents=[], item_count=0)
    children = set()
    for child in bounded(row.get("sublots", []), "sublots", 64):
        name = code(child)
        require(name not in children, "Repeated sublot")
        children.add(name)
        lot["sublots"].append(dict(id=name, parent=lot_id, sublot_id=key("sub", lot_id, name)))
    initial = {k: row[k] for k in FACTS if k in row}
    initial.setdefault("status", "active")
    validate_facts(initial)
    lot.update(dict.fromkeys(FACTS))
    _entry(event, lot, row, {}, initial)
    lots[local] = lot
    return local


def _revise(row, event, lots):
    fields(row, "lot predecessor citation before after")
    lot = lots.get(code(row["lot"]))
    require(lot and lot["status"] == "active", "Unknown or withdrawn lot")
    require(lot["history"][-1]["event"] == row["predecessor"]
            and row["predecessor"] != event["id"], "Broken lot predecessor")
    before, after = row["before"], row["after"]
    validate_facts(after)
    require(after and isinstance(before, dict) and before.keys() == after.keys(),
            "Expected paired changes")
    for field, value in after.items():
        require(encode(lot[field]) == encode(before[field]) and lot[field] != value,
                "Stale or unchanged field")
    _entry(event, lot, row, before, after)


def _check_history(lot, scope, evidence):
    kind, local = unit(lot["label"])
    expected = key("lot", scope["tender_id"], scope["source_key"], scope["selector"], kind, local)
    require(lot["lot_id"] == expected and lot["tender_id"] == scope["tender_id"]
            and lot["kind"] == kind and lot["id"] == local, "Wrong lot identity")
    previous, state, seen = None, dict.fromkeys(FACTS), set()
    for n, change in enumerate(lot["history"], 1):
        require("predecessor" in change and change["predecessor"] == previous,
                "Broken lot predecessor")
        require(change["lot_id"] == lot["lot_id"] and change["revision"] == n
                and change["event"] not in seen, "Broken revision identity")
        source = evidence.get(change["event"])
        require(isinstance(source, dict) and source.get("issued_on") == change["issued_on"]
                and (not previous or evidence[previous]["issued_on"] <= change["issued_on"]),
                "Missing or out-of-order evidence")
        require(isinstance(source.get("targets"), list) and local in source["targets"],
                "Receipt does not apply to lot")
        require(change.get("revision_id") == _revision_id(scope, change, source),
                "Revision does not match receipt")
        before, after = change["before"], change["after"]
        validate_facts(after)
        require(after and (before.keys() == after.keys() if n > 1 else not before)
                and all(encode(state[k]) == encode(v) for k, v in before.items()),
                "Inconsistent historical value")
        state.update(after)
        previous = change["event"]
        seen.add(previous)
    require(seen and encode(state) == encode({k: lot[k] for k in FACTS}),
            "Inconsistent current value")


def history(report, lot):
    """Check the projection's revision bindings and return detached entries."""
    found = [r for r in report["lots"] if r["id"] == code(lot)]
    require(len(found) == 1, "Expected one lot")
    _check_history(found[0], report["parent"]["scope"], report["evidence"])
    return deepcopy(found[0]["history"])


def _manifest(values):
    ordered = [code(v) for v in bounded(values, "expected")]
    require(ordered and len(set(ordered)) == len(ordered), "Expected distinct package codes")
    return ordered


def _update_manifest(event, expected, targets, lots, parent):
    """A partial order can extend the register for its own additions only."""
    proposed = _manifest(event["expected"])
    if expected is not None and set(proposed) == set(expected):
        return expected
    if event["predecessor"] is not None and targets != set(lots).union(expected or ()):
        old = set(expected or ())
        extras = set(proposed) - old
        added = {i for i in targets if lots[i]["history"][0]["event"] == event["id"]}
        require(expected is not None and old < set(proposed) and extras <= added,
                "Scoped order cannot replace parent manifest")
        # Preserve the original register's order when a local supplement arrives.
        proposed = expected + [i for i in proposed if i in extras]
    parent["manifest_event"] = event["id"]
    return proposed


def _audit(expected, lots):
    if expected is None:
        return dict(complete=None, expected=None, missing=None, unexpected=None)
    missing = [i for i in expected if i not in lots]
    extra = [i for i in lots if i not in expected]
    return dict(complete=not (missing or extra), expected=expected, missing=missing,
                unexpected=extra)


def _totals(lots, parent, audit, warnings):
    active = [r for r in lots if r["status"] == "active"]
    known = [r["estimate"] for r in active if r["estimate"] is not None]
    parent_value = parent.get("estimate")
    # Never add parent and children. A changed scope makes the original ceiling
    # unsuitable for an active-lot total unless independently supported.
    changed = (len(active) != len(lots)
               or any(r["history"][0]["event"] != parent["event"]
                      or any("estimate" in e["after"] for e in r["history"][1:]) for r in lots))
    complete = audit["complete"] is True and len(known) == len(active) and bool(active)
    total, basis = None, None
    if parent_value is not None and not changed:
        if complete and sum(known) != parent_value:
            warnings.append(dict(code="estimate_conflict"))
        else:
            total, basis = parent_value, "invitation"
    elif complete:
        total, basis = sum(known), "active_lots"
    if changed and parent_value is not None:
        warnings.append(dict(code="historical_parent_estimate"))
    return dict(tenders=len({r["tender_id"] for r in lots}), lots=len(lots),
                active=len(active), items=sum(r["item_count"] for r in lots),
                estimate=total, basis=basis)


def _view(parent, lots, evidence, docs, options, expected, selected):
    warnings = []
    # Amendment documents were assigned to the named lots when issued.
    # Only the original invitation's shared documents can reach later additions.
    common = set(parent["documents"])
    for lot in lots.values():
        allowed = common.union(lot["documents"])
        lot["available_documents"] = [k for k in docs if k in allowed]
    if selected is not None:
        require(selected in lots, "Unknown lot selector")
        lots = {selected: lots[selected]}
        allowed = lots[selected]["available_documents"]
        docs = {k: docs[k] for k in allowed}
        # Scope the response itself, including its evidence, warnings and totals.
        parent = {k: v for k, v in parent.items() if k not in ("emd", "estimate", "manifest_event", "extra")}
        used = {v["event"] for v in docs.values()} | {parent["event"]}
        used.update(change["event"] for change in lots[selected]["history"])
        evidence = {
            k: dict({field: value for field, value in row.items() if field != "predecessor"},
                    targets=[i for i in row["targets"] if i == selected])
            for k, row in evidence.items() if k in used
        }
        options = None
    visible = list(lots.values())
    for lot in visible:
        _check_history(lot, parent["scope"], evidence)
        if lot["status"] == "withdrawn":
            warnings.append(dict(code="withdrawn", lot=lot["id"]))
        for name in ("estimate", "emd", "deadline", "opening", "title"):
            if lot[name] is None:
                warnings.append(dict(code="missing_field", lot=lot["id"], field=name))
            elif name in ("deadline", "opening"):
                reason = parse_time(lot[name])["reason"]
                if reason:
                    warnings.append(dict(code=reason, lot=lot["id"], field=name))
    if selected is None:
        audit = _audit(expected, lots)
        if not audit["complete"]:
            warnings.append(dict(code="no_manifest" if expected is None else "package_mismatch"))
        totals = _totals(visible, parent, audit, warnings)
        for option in options:
            option["all_active"] = all(lots[i]["status"] == "active" for i in option["lots"])
    else:
        audit, totals = None, None
    return dict(parent=parent, lots=visible, documents=list(docs.values()),
                evidence=evidence, selected=selected, combined=options, completeness=audit,
                totals=totals, currency="INR", warnings=warnings, fetch_allowed=False,
                publication_allowed=False, download_allowed=False)


def inspect(panel, *, through=None, select=None):
    """Inspect one private invitation. Optional cutoffs refer to issuer event IDs."""
    fields(panel, "delivery events", "select through")
    frozen = encode(panel).encode()
    require(len(frozen) <= MAX_INPUT, "Panel too large")
    panel = json.loads(frozen)
    for name, argument in (("select", select), ("through", through)):
        if name in panel:
            require(argument is None or argument == panel[name], "Conflicting view selectors")
            if name == "select":
                select = code(panel[name])
            else:
                identifier(panel[name])
                through = panel[name]
    if select is not None:
        code(select)
    if through is not None:
        identifier(through)
    parent = _parent(panel["delivery"])
    origin = canonical_origin(parent["profile"]["url"])
    events = bounded(panel["events"], "events", 128)
    require(events, "Missing invitation")
    evidence, lots, docs, links, options = {}, {}, {}, set(), []
    previous = expected = view = None
    for event in events:
        validate_event(event, parent["scope"], origin, previous)
        eid = event["id"]
        require(eid not in evidence, "Repeated event")
        evidence[eid] = dict(event["evidence"], issued_on=event["issued_on"],
                             predecessor=event["predecessor"])
        if previous is None:
            parent.update(event=eid, estimate=None, emd=None)
            for field in ("estimate", "emd"):
                if field in event:
                    parent[field] = amount(event[field])
        targets = set(_manifest(event["targets"])) if previous else None
        for row in bounded(event.get("add", []), "add"):
            added = _add(row, event, lots)
            if targets:
                require(added in targets, "Addition outside declared scope")
        require(lots, "Missing original lots")
        if targets is None:
            targets = set(lots)
        require(targets <= lots.keys(), "Unresolved event scope")
        evidence[eid]["targets"] = event.get("targets", list(lots))
        for row in bounded(event.get("revise", []), "revise"):
            _revise(row, event, lots)
            require(row["lot"] in targets, "Revision outside declared scope")
        for raw in bounded(event.get("documents", []), "documents", 512):
            doc = document(raw, origin, parent["scope"]["tender_id"], lots, eid)
            require(len(docs) < 512 and doc["id"] not in docs and doc["url"] not in links,
                    "Repeated or excessive document references")
            links.add(doc["url"])
            docs[doc["id"]] = doc
            target = doc["lot"]
            if target is None:
                require(targets == lots.keys(), "Shared document in a scoped change")
                if previous is None:
                    parent["documents"].append(doc["id"])
                else:
                    doc["scope_basis"] = "event_targets"
                    for local in targets:
                        lots[local]["documents"].append(doc["id"])
            else:
                require(target in targets, "Document outside declared scope")
                lots[target]["documents"].append(doc["id"])
                lots[target]["item_count"] += len(doc.get("items", []))
        for option in bounded(event.get("combined", []), "combined"):
            fields(option, "lots citation")
            members = _manifest(option["lots"])
            require(len(members) >= 2 and all(i in targets for i in members),
                    "Unresolved combined option")
            options.append(dict(lots=members, citation=plain(option["citation"]), event=eid))
        if "expected" in event:
            expected = _update_manifest(event, expected, targets, lots, parent)
        if eid == through:
            view = deepcopy((parent, lots, evidence, docs, options, expected))
        previous = event
    if through is not None:
        require(view, "Unknown cutoff event")
        return _view(*view, select)
    return _view(parent, lots, evidence, docs, options, expected, select)
