"""B06 group 4 (lifecycle sources): namespaced IDs, linked auction stages, conditional extensions, issuer cancellations and corrigenda."""
import re

from v3.b06.common import Rejected, gem_kind


def _proc(bid):
    return "PROC:" + bid


# ---------------------------------------------------------------- B06.16
def index_identifiers(records):
    """B06.16 Index every GeM number under its namespace; an RA joins a procurement only by an evidenced parent link."""
    bids = {r["number"] for r in records if gem_kind(r["number"]) == "bid"}
    index = {}
    for r in records:
        space = gem_kind(r["number"])
        if space == "bid":
            proc = _proc(r["number"])
        elif r.get("parent_bid") in bids and r.get("link_evidence"):
            proc = _proc(r["parent_bid"])
        else:
            proc = None
        index[r["number"]] = {"namespace": space, "procurement": proc}
    return index


def search(index, query):
    """B06.16 A full number finds its own entry; a bare numeric suffix lists every namespace that carries it."""
    if query in index:
        return {"query": query, "hits": [query], "procurement": index[query]["procurement"]}
    hits = sorted(n for n in index if n.rsplit("/", 1)[1] == query)
    procs = sorted({index[h]["procurement"] for h in hits if index[h]["procurement"]})
    return {"query": query, "hits": hits, "procurement": procs[0] if len(procs) == 1 else None,
            "ambiguous": len(procs) > 1}


def procurement_numbers(index, proc):
    return sorted(n for n, v in index.items() if v["procurement"] == proc)


# ---------------------------------------------------------------- B06.17
def lifecycle_stages(records):
    """B06.17 An RA adds a stage only through an explicit parent bid link; unlinked auctions are held apart."""
    bids = sorted(r["number"] for r in records if gem_kind(r["number"]) == "bid")
    stages = {b: [{"stage": "bid", "number": b}] for b in bids}
    held = []
    for r in sorted(records, key=lambda x: x["number"]):
        if gem_kind(r["number"]) != "reverse_auction":
            continue
        parent = r.get("parent_bid")
        if parent in stages and r.get("link_evidence"):
            stages[parent].append({"stage": "reverse_auction", "number": r["number"]})
        else:
            held.append({"number": r["number"], "reason": "no-parent-link" if not parent else "unknown-parent"})
    return {"invitations": bids, "unique_invitations": len(bids), "stages": stages, "held": held}


# ---------------------------------------------------------------- B06.18
def effective_deadline(bid, close, clause, signals=(), revisions=()):
    """B06.18 Keep an auto-extension clause as a condition; move the deadline only on a dated marketplace revision."""
    gem_kind(bid)
    met = [s for s in signals if s["bid"] == bid and s[clause["metric"]] < clause["below"]]
    live = sorted((r for r in revisions if r["bid"] == bid and r["source"] == "marketplace"
                   and r["kind"] == clause["kind"] and r.get("posted_at")), key=lambda r: r["posted_at"])
    if live:
        last = live[-1]
        return {"bid": bid, "deadline": last["closes_at"], "previous": close, "condition": "activated",
                "revision": last["rev_id"], "posted_at": last["posted_at"], "clause": clause["text"]}
    return {"bid": bid, "deadline": close, "previous": None,
            "condition": "met-awaiting-revision" if met else "dormant", "revision": None, "posted_at": None,
            "clause": clause["text"]}


# ---------------------------------------------------------------- B06.19
def issuer_cancellation(bid, board, snapshots=()):
    """B06.19 Attach an issuer's cancellation by the full printed GeM number; marketplace state is a separate field."""
    gem_kind(bid)
    hits = [n for n in board if n["printed_ref"] == bid and n["action"] == "cancelled"]
    unmatched = sorted(n["notice_id"] for n in board if n["action"] == "cancelled" and not _full(n["printed_ref"]))
    issuer = None
    if hits:
        n = hits[0]
        issuer = {"state": "cancelled", "issuer": n["issuer"], "notice": n["notice_id"], "published_at": n["published_at"]}
    snaps = sorted((s for s in snapshots if s["bid"] == bid), key=lambda s: s["as_of"])
    if not snaps:
        market = {"state": "unchecked"}
    else:
        s = snaps[-1]
        market = {"state": s["status"], "as_of": s["as_of"], "observed_at": s["observed_at"]}
        if issuer and s["status"] != "cancelled":
            market["relation"] = ("predates-issuer-cancellation" if s["as_of"] < issuer["published_at"]
                                  else "contradicts-issuer-cancellation")
    display = "cancelled-by-issuer" if issuer else (market["state"] if market["state"] != "unchecked" else "unknown")
    review = bool(issuer and market.get("relation") == "contradicts-issuer-cancellation")
    return {"bid": bid, "issuer": issuer, "marketplace": market, "display": display, "review": review,
            "unmatched_cancellations": unmatched}


def _full(ref):
    try:
        gem_kind(ref)
        return True
    except Rejected:
        return False


# ---------------------------------------------------------------- B06.20
_BIDLINE = re.compile(r"^Bid No:\s*(\S+)$")
_CLAUSE = re.compile(r"^Clause ([0-9.]+):\s*(\w+)\s*=\s*(\S+)$")


def read_corrigendum(lines):
    bid = next((m.group(1) for m in map(_BIDLINE.match, lines) if m), None)
    changes = [{"clause": m.group(1), "field": m.group(2), "value": m.group(3)} for m in map(_CLAUSE.match, lines) if m]
    return bid, changes


def apply_corrigenda(bids, rows):
    """B06.20 Read each attachment's own bid number and clause before applying it; a mismatch changes nothing."""
    terms = {b: dict(v) for b, v in bids.items()}
    applied, rejected = [], []
    for row in rows:
        named, changes = read_corrigendum(row["lines"])
        if named != row["listed_under"]:
            rejected.append({"listed_under": row["listed_under"], "filename": row["filename"],
                             "reason": "corrigendum-names-other-bid", "names": named})
            continue
        for c in changes:
            if c["field"] not in terms[named]:
                raise Rejected("unknown-field", bid=named, field=c["field"])
            value = int(c["value"]) if isinstance(terms[named][c["field"]], int) else c["value"]
            applied.append({"bid": named, "clause": c["clause"], "field": c["field"],
                            "before": terms[named][c["field"]], "after": value, "filename": row["filename"]})
            terms[named][c["field"]] = value
    return {"terms": terms, "applied": applied, "rejected": rejected}
