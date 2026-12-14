"""R36 group 4: issue versus observation clocks, issuer sequence, supersession, conflicts, effective chain."""
import heapq

from v3.r36.core import Queue, Rejected, day_of, normal_date


def ingest(correction, observed_at, rules):
    """R36.16 Keep the publisher's issue time at its own precision beside an independent observation clock."""
    issued = normal_date(correction["issued"], rules)
    lag = (day_of(observed_at) - day_of(issued["value"])).days
    if lag < 0:
        raise Rejected("observed_before_issue", correction=correction["id"])
    return {"id": correction["id"], "tender": correction["tender"], "seq": correction["seq"],
            "issued": {"value": issued["value"], "precision": issued["precision"], "raw": correction["issued"]},
            "observed_at": observed_at, "lag_days": lag}


def ordered(records):
    """R36.16 Issuer order (sequence, then issue value) never depends on observation time."""
    return [r["id"] for r in sorted(records, key=lambda r: (r["tender"], r["seq"], r["issued"]["value"]))]


class Sequencer:
    """R36.17 Apply a tender's amendments in issuer sequence, holding everything after a gap."""

    def __init__(self):
        self.applied = {}
        self.held = {}

    def receive(self, amendment):
        tender, seq = amendment["tender"], amendment["seq"]
        applied = self.applied.setdefault(tender, [])
        held = self.held.setdefault(tender, {})
        if seq <= len(applied) or seq in held:
            return []
        held[seq] = amendment
        released = []
        while len(applied) + 1 in held:
            applied.append(held.pop(len(applied) + 1)["id"])
            released.append(applied[-1])
        return released

    def gaps(self, tender):
        held = self.held.get(tender, {})
        top = max(held, default=0)
        return [n for n in range(len(self.applied.get(tender, [])) + 1, top) if n not in held]


def supersede(correction, extensions, graph):
    """R36.18 A correcting order gets a supersedes edge to the prior extension of the same tender."""
    target = extensions.get(correction["supersedes"])
    if target is None:
        raise Rejected("superseded_unknown", correction=correction["id"])
    if target["tender"] != correction["tender"]:
        raise Rejected("supersedes_other_tender", correction=correction["id"], target=target["id"])
    edge = {"from": correction["id"], "to": target["id"], "tender": correction["tender"],
            "superseded_clause": target["clause"], "current_clause": correction["clause"]}
    if edge not in graph:
        graph.append(edge)
    return edge


def latest(orders, rules, queue=None):
    """R36.19 Select the latest revision only when issuer numbering and issue dates agree."""
    queue = queue if queue is not None else Queue()
    dated = sorted(((o["seq"], normal_date(o["issued"], rules)["value"], o["id"]) for o in orders))
    conflicts = [[a[2], b[2]] for i, a in enumerate(dated) for b in dated[i + 1:] if b[1] < a[1]]
    for pair in conflicts:
        queue.add("order_conflict", pair, tender=orders[0]["tender"], pair=pair, status="manual_review")
    return {"tender": orders[0]["tender"], "latest": None if conflicts else dated[-1][2], "conflicts": conflicts}


def effective_chain(records):
    """R36.20 Topologically order verified supersession links and fold clause patches in issuer order."""
    verified = {r["id"]: r for r in records if r["verified"] is True}
    indegree = {rid: 0 for rid in verified}
    children = {rid: [] for rid in verified}
    for r in verified.values():
        parent = r["supersedes"]
        if parent is None:
            continue
        if parent not in verified:
            raise Rejected("supersedes_unverified", record=r["id"])
        if verified[parent]["seq"] >= r["seq"]:
            raise Rejected("supersession_against_sequence", record=r["id"])
        children[parent].append(r["id"])
        indegree[r["id"]] += 1
    ready = [(verified[rid]["seq"], rid) for rid, n in indegree.items() if n == 0]
    heapq.heapify(ready)
    chain, state = [], {}
    while ready:
        _, rid = heapq.heappop(ready)
        state.update(verified[rid]["patch"])
        chain.append({"id": rid, "effective": dict(sorted(state.items()))})
        for child in children[rid]:
            indegree[child] -= 1
            if indegree[child] == 0:
                heapq.heappush(ready, (verified[child]["seq"], child))
    if len(chain) != len(verified):
        raise Rejected("supersession_cycle")
    return chain
