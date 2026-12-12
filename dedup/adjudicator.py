"""Reversible alias decisions over bounded, independently resolved source histories."""

from identity.model import encode, key
from policy.model import fields, require, text
from .model import Candidates, pair, prepare, review
from .signals import compare


def _project(names, outcomes):
    """A connected component needs direct approval on every pair."""
    neighbors = {name: set() for name in names}
    for (left, right), status in outcomes.items():
        if status == "link":
            neighbors[left].add(right)
            neighbors[right].add(left)
    groups, ambiguous, seen = [], set(), set()
    for name in sorted(names):
        if name in seen:
            continue
        component, pending = set(), {name}
        while pending:
            current = pending.pop()
            component.add(current)
            pending.update(neighbors[current] - component)
        seen.update(component)
        ordered = sorted(component)
        if all(len(neighbors[k]) + 1 == len(component) for k in component):
            groups.append(ordered)
        else:
            ambiguous.update(component)
            groups.extend([[k] for k in ordered])
    groups.sort()
    return groups, ambiguous


def _watches(watches, groups):
    anchored = {name: group for group in groups for name in group}
    return {watch: anchored[anchor] for watch, anchor in watches.items()}


def _append(history, entry):
    record = dict(entry, id=key("decision", entry))
    history.append(record)
    return record


def decision_history(report, notices):
    """Read a pair in either direction and require the full predecessor chain."""
    names = list(pair(notices, report["sources"]))
    previous, chain = None, []
    for item in report["decisions"]:
        if item["pair"] != names:
            continue
        require("predecessor" in item and item["predecessor"] == previous,
                "Broken decision predecessor")
        require(item.get("id") == key("decision", {k: v for k, v in item.items() if k != "id"}),
                "Changed decision")
        previous = item["id"]
        chain.append(item)
    require(chain and any(c["pair"] == names and c["latest"] == previous
                          for c in report["comparisons"]), "Missing latest decision")
    return chain


def _initial(comparisons, sources, tolerance):
    states = {names: facts["outcome"] for names, facts in comparisons.items()}
    _, ambiguous = _project(sources, states)
    history, latest = [], {}
    hashes = {name: key("record", report["observations"]) for name, report in sources.items()}
    for names, row in comparisons.items():
        if row["outcome"] == "link" and names[0] in ambiguous:
            row.update(outcome="review", confidence="low")
            row["holds"].append("incomplete_pairwise_support")
            states[names] = "review"
        initial = dict(pair=list(names), kind="evaluate", outcome=row["outcome"],
                       predecessor=None, basis=key("basis", tolerance, row, [hashes[n] for n in names]))
        latest[names] = _append(history, initial)
    return states, history, latest


def _apply(panel, sources, active, comparisons):
    states, history, latest = _initial(comparisons, sources, panel["tolerance_days"])
    groups, _ = _project(sources, states)
    watches = panel.get("watches", {})
    mapping = _watches(watches, groups)
    last_at = None
    for action in panel.get("actions", []):
        fields(action, "pair kind predecessor operator at reason")
        names = pair(action["pair"], active)
        require(names in latest and action["predecessor"] == latest[names]["id"],
                "Stale or absent predecessor")
        clock = max(active[n]["metadata"]["processed_at"] for n in names)
        review(action, max(clock, last_at or clock))
        last_at = action["at"]
        require(len(text(action["reason"], "reason")) <= 512
                and action["reason"].isprintable(), "Invalid review reason")
        allowed = {"link": "reverse", "review": "reject", "reject": "repeat"}
        require(action["kind"] == allowed[states[names]], "Invalid review transition")
        states[names] = "reject"
        groups, ambiguous = _project(sources, states)
        after = _watches(watches, groups)
        changes = {k: dict(before=mapping[k], after=after[k]) for k in mapping if mapping[k] != after[k]}
        mapping = after
        latest[names] = _append(history, dict(action, pair=list(names), outcome="reject",
                                               watch_changes=changes))
        # A reversal breaks complete support for the entire component. Record
        # each resulting hold before validating any subsequent operator action.
        # Rejecting one held edge must never silently reactivate another.
        if ambiguous:
            for edge, status in states.items():
                if status == "link" and edge[0] in ambiguous:
                    states[edge] = "review"
                    comparisons[edge]["holds"].append("reversal_split_group")
                    split = dict(kind="split", pair=list(edge), outcome="review",
                                 predecessor=latest[edge]["id"], trigger=latest[names]["id"],
                                 at=action["at"])
                    latest[edge] = _append(history, split)
    queue = []
    for names, row in comparisons.items():
        final = states[names]
        row.update(latest=latest[names]["id"], effective=final)
        if final == "review":
            queue.append(list(names))
    return dict(groups=groups, watch_records=mapping, decisions=history, review_queue=queue)


def _measure(sample, active, comparisons):
    checked, errors = {}, 0
    for item in sample:
        fields(item, "pair correct operator at citation")
        names = pair(item["pair"], active)
        require(names not in checked and names in comparisons and
                comparisons[names]["effective"] == "link", "Duplicate or unlinked audit pair")
        review(item, max(active[n]["metadata"]["processed_at"] for n in names))
        require(type(item["correct"]) is bool and len(text(item["citation"], "citation")) <= 512
                and item["citation"].isprintable(), "Invalid audit finding")
        errors += int(not item["correct"])
        checked[names] = dict(item, decision=comparisons[names]["latest"])
    return dict(reviewed=len(checked), false_links=errors,
                percent=round(100 * errors / len(checked), 6) if checked else None,
                findings=list(checked.values()))


def adjudicate(value):
    """Run one local replay. This never commits changes to the identity ledger."""
    panel, reports, active = prepare(value)
    index = Candidates(active)
    requested = {pair(names, active) for names in panel.get("pairs", [])}
    candidates = index.pairs | requested
    require(len(candidates) <= 1024, "Too many candidate pairs")
    comparisons = {names: compare(names, active, index, panel, reports) for names in sorted(candidates)}
    projection = _apply(panel, reports, active, comparisons)
    audit = _measure(panel.get("sample", []), active, comparisons)
    warnings = [dict(notice=name, **warning) for name, report in reports.items()
                for warning in report["warnings"]]
    return dict(sources=reports, candidates={k: sorted(v) for k, v in index.peers.items()},
                tolerance_days=panel["tolerance_days"], comparisons=list(comparisons.values()),
                **projection, audit=audit, warnings=warnings, fetch_allowed=False,
                publication_allowed=False)


def verify_projection(panel, report):
    """Recompute the private projection before trusting a previously saved result."""
    expected = adjudicate(panel)
    require(report.get("groups") == expected["groups"], "Unauthorized alias grouping")
    require(encode(report) == encode(expected), "Decision differs from evidence")
