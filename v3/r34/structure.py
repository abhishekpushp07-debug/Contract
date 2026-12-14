"""R34 Group 4 (rule structure): obligation strength, AND/OR trees, lot scope, annexure edges and conflicts."""
from itertools import product
import re

from v3.r34.conditions import strength
from v3.r34.core import Rejected
from v3.r34.experience import branches

AMEND = re.compile(r"\bClause (?P<clause>[0-9]+(?:\.[0-9]+)*) is replaced for (?P<scope>all lots|Lot (?P<lot>[A-Z0-9]+) only)"
                   r" by:\s*(?P<text>.+)$", re.I)
CLAUSE_REF = re.compile(r"\bclause (?P<n>[0-9]+(?:\.[0-9]+)*)\b", re.I)
HOLD = re.compile(r"\bshall hold (?P<body>.+?)\.$", re.I)


def obligations(packet):
    """R34.16 Obligation strength on every clause node with the exact modal phrase that supports it."""
    out = {}
    for n in packet.numbers():
        section = packet.clause(n)
        if not section["modalities"]:
            out[n] = {"clause": n, "strength": "unstated", "phrase": None, "optional": None}
            continue
        modal = section["modalities"][0]
        start, end = modal["range"]
        phrase = section["raw"][start:end]
        level = strength(phrase)
        out[n] = {"clause": n, "strength": level, "phrase": phrase, "reader_meaning": modal["meaning"],
                  "optional": level not in ("mandatory", "prohibited"), "source": packet.cite(n)}
    return out


def _leaf(text):
    return {"leaf": re.sub(r"^(?:an?|the)\s+", "", " ".join(text.split()), flags=re.I)}


def tree(packet, n):
    """R34.17 'X or Y, and Z' parses as AND(OR(X, Y), Z); an uncommaed mix of 'and' and 'or' is refused."""
    m = HOLD.search(packet.text(n))
    if not m:
        raise Rejected("no_holding_requirement", clause=n)
    items = []
    for part in re.split(r",\s*and\s+", m["body"]):
        if re.search(r"\s+and\s+", part) and re.search(r"\s+or\s+", part):
            raise Rejected("ambiguous_grouping", clause=n)
        options = [_leaf(o) for o in re.split(r"\s+or\s+", part)]
        items.append(options[0] if len(options) == 1 else {"op": "OR", "items": options})
    return {"id": f"str.tree:{n}", "op": "AND", "items": items, "source": packet.cite(n)}


def leaves(node):
    return [node["leaf"]] if "leaf" in node else [x for item in node["items"] for x in leaves(item)]


def evaluate(node, held):
    if "leaf" in node:
        return node["leaf"] in held
    values = [evaluate(item, held) for item in node["items"]]
    return all(values) if node["op"] == "AND" else any(values)


def missing(node, held):
    """R34.17 Leaves still needed: every failed AND child; an OR that failed needs one of its options."""
    if evaluate(node, held):
        return []
    if "leaf" in node:
        return [node["leaf"]]
    if node["op"] == "OR":
        return [" or ".join(leaves(node))]
    return [x for item in node["items"] for x in missing(item, held)]


def truth_table(node):
    names = leaves(node)
    return [{"held": [n for n, bit in zip(names, bits) if bit], "value": evaluate(node, {n for n, bit in zip(names, bits) if bit})}
            for bits in product((False, True), repeat=len(names))]


def effective(lots, base, clause, revisions):
    """R34.18 Effective rule per lot, clause and revision; lots outside an amendment's scope keep earlier text."""
    source = base.cite(clause)
    rules = {lot: {"lot": lot, "clause": clause, "revision": 0, "branches": branches(base.text(clause), clause),
                   "source": source} for lot in lots}
    for revision, packet in revisions:
        for n in packet.numbers():
            m = AMEND.search(packet.text(n))
            if not m or m["clause"] != clause:
                continue
            scope = list(lots) if m["scope"].casefold() == "all lots" else [m["lot"]]
            if set(scope) - set(lots):
                raise Rejected("lot_not_in_tender", lots=sorted(set(scope) - set(lots)))
            for lot in scope:
                rules[lot] = {"lot": lot, "clause": clause, "revision": revision,
                              "branches": branches(m["text"], clause), "source": packet.cite(n)}
    return rules


def references(packet):
    """R34.19 Annexure and clause edges per document version; a missing target makes every dependant unresolved."""
    numbers = set(packet.numbers())
    pages = {s["id"]: s["citations"][0]["locator"]["page"] for s in packet.sections}
    graph = {}
    for n in packet.numbers():
        section = packet.clause(n)
        edges = [{"kind": "attachment", "label": ref["label"], "target": ref["section_id"],
                  "page": pages.get(ref["section_id"]), "file": packet.sha, "from": n} for ref in section["references"]]
        edges += [{"kind": "clause", "label": f"clause {m['n']}", "target": m["n"] if m["n"] in numbers else None,
                   "page": None, "file": packet.sha, "from": n}
                  for m in CLAUSE_REF.finditer(packet.text(n)) if m["n"] != n]
        graph[n] = edges
    status = {}

    def resolve(n, trail):
        if n in status:
            return status[n]
        if n in trail:
            return {"state": "unresolved", "path": [*trail, n], "reason": "cycle"}
        result = {"state": "resolved", "path": [], "reason": None}
        for edge in graph[n]:
            if edge["target"] is None:
                result = {"state": "unresolved", "path": [n, edge["label"]], "reason": "missing_target"}
                break
            if edge["kind"] == "clause":
                sub = resolve(edge["target"], [*trail, n])
                if sub["state"] != "resolved":
                    result = {"state": "unresolved", "path": [n, *sub["path"]], "reason": sub["reason"]}
                    break
        status[n] = result
        return result

    return {"edges": graph, "status": {n: resolve(n, []) for n in packet.numbers()}}


def entry(criterion, lot, period, rule_amount, source, supersedes=None):
    return {"criterion": criterion, "lot": lot, "period": period, "amount": rule_amount, "source": source,
            "document": source["document"], "supersedes": supersedes}


def publish(entries):
    """R34.20 One definitive value per criterion, lot and period, or a withheld conflict citing every source."""
    groups = {}
    for e in entries:
        groups.setdefault((e["criterion"], e["lot"], e["period"]), []).append(e)
    out = []
    for (criterion, lot, period), group in sorted(groups.items()):
        superseded = {e["supersedes"] for e in group if e["supersedes"]}
        live = [e for e in group if e["document"] not in superseded]
        cites = [{"document": e["document"], "clause": e["source"]["clause"], "token": e["amount"]["token"]} for e in live]
        values = {e["amount"]["decimal"] for e in live}
        if len(values) == 1:
            out.append({"criterion": criterion, "lot": lot, "period": period, "state": "published",
                        "value": live[0]["amount"]["token"], "citations": cites})
        else:
            out.append({"criterion": criterion, "lot": lot, "period": period, "state": "conflict", "value": None,
                        "reason": "inconsistent_thresholds_without_supersession", "citations": cites})
    return out
