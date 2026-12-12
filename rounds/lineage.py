"""Resolve cited reissues within a single issuer channel and exact lot scope."""
from collections import defaultdict
from copy import deepcopy
import re

from identity.model import key, prepare
from lifecycle.window import effective_key, instant
from lots import history as lot_history
from policy.model import require
from rights.schema import canonical_origin


def _parent(row):
    return row["register"]["parent"]


def _authority(parent):
    profile = parent["profile"]
    return {name: profile[name] for name in ("buyer", "source_id", "tenant", "source_key", "selector")}


def _candidate(parent):
    if "extra_predecessor" in parent["extra"]:
        return True
    marker = " ".join((parent["round"] or "").casefold().split())
    return bool(re.fullmatch(
        r"(?:[2-9]|ii|iii|iv|(?:second|third|fourth|2nd|3rd|4th|[2-9]|ii|iii|iv) (?:call|round)|"
        r"(?:(?:second|third|fourth|2nd|3rd|4th) )?re[- ]?(?:tender|invitation))", marker))


def _citation(parent):
    evidence = parent["evidence"]
    return dict(observation_id=parent["observation_id"], source_key=parent["scope"]["source_key"],
                url=evidence["url"], sha256=evidence["sha256"])


def _eligible(old, new):
    return (_authority(old) == _authority(new)
            and canonical_origin(old["profile"]["url"]) == canonical_origin(new["profile"]["url"]))


def _possible(old, new):
    # These are review hints only. Shared words cannot authorize a link.
    def words(row):
        return set(re.findall(r"\w+", _parent(row)["title"].casefold()))
    left, right = words(old), words(new)
    return (left == right or len(left & right) >= 2) and bool(old["lots"].keys() & new["lots"].keys())


def _claim(row):
    fact = _parent(row)["extra"].get("extra_predecessor")
    if not fact:
        return None
    raw = fact["raw"]
    pieces = raw.split(" | ")
    require(len(pieces) == 4 and pieces[0].startswith("Replaces "), "Malformed predecessor clause")
    reference, previous, year, labels = pieces
    reference = reference.removeprefix("Replaces ")
    require(all(p and p == p.strip() for p in (reference, previous, year)), "Incomplete prior identity")
    targets = labels.split(", ")
    require(len(set(targets)) == len(targets) and
            sorted(targets) == sorted(lot["label"] for lot in row["register"]["lots"]),
            "Reissue must cite exactly its own registered work units")
    return reference, previous, year, targets


def _terminal_before(old, code, issued):
    state = old["lots"][code]
    if state["status"] not in ("elapsed", "cancelled", "withdrawn"):
        return False
    # The current declaration can postdate the replacement. The original
    # window independently establishes expiry at the earlier issue day.
    deadline = state["schedule"]["deadline"]
    if deadline is not None and instant(deadline, "issuer_local")[:10] < issued:
        return True
    events = [e for e in old["timeline"][1:] if code in e["lots"]]
    reversed_ids = {e["reverses"] for e in events if e["kind"] == "revoked"}
    if not events:
        return state["status"] == "withdrawn"
    return any(e["kind"] == state["status"] and e["id"] not in reversed_ids
               and effective_key(e, "issuer_local")[:10] < issued for e in events)


def _edge(old, new):
    prior, current = _parent(old), _parent(new)
    claim = _claim(new)
    require(claim and current["round"] and current["financial_year"], "Unqualified replacement")
    reference, previous, year, labels = claim
    require(previous != current["round"], "Replacement repeats previous round")
    issued = new["timeline"][0]["effective_at"]
    require(_eligible(prior, current) and old["timeline"][0]["effective_at"] < issued
            and (reference, previous, year) == (prior["scope"]["reference"], prior["round"],
                                                prior["financial_year"]),
            "Predecessor identity mismatch")
    codes = []
    for label in labels:
        found = [lot["id"] for lot in old["register"]["lots"] if lot["label"] == label]
        require(len(found) == 1 and _terminal_before(old, found[0], issued),
                "Predecessor lot missing, disputed or still active at replacement")
        codes.append(found[0])
    return dict(predecessor=old["tender_id"], replacement=new["tender_id"], lots=sorted(codes),
                citation=deepcopy(current["extra"]["extra_predecessor"]),
                source=_citation(current))


def _sightings(items, rows, known_at):
    """Secondary listings corroborate the issuer's exact clause. They cannot supply it."""
    results = defaultdict(dict)
    if not items:
        return results
    seen = {r["register"]["parent"]["observation_id"]: None for r in rows.values()}
    for item in prepare(dict(deliveries=items)):
        metadata, profile = item["metadata"], item["profile"]
        if max(metadata["processed_at"], profile["evidence"]["observed_at"]) > known_at:
            continue
        oid = item["observation_id"]
        require(seen.setdefault(oid, item) == item, "Reused observation ID")
        raw = {k: value["raw"] for k, value in item["fields"].items()}
        require(item["kind"] in ("listing", "detail") and not item["approval"] and
                raw.keys() == {"title", "reference", "round", "financial_year", "extra_predecessor"},
                "Expected an independently cited replacement sighting")
        matches = []
        for tender, row in rows.items():
            parent = _parent(row)
            fact = parent["extra"].get("extra_predecessor")
            if (row["predecessor"] and fact and fact["raw"] == raw["extra_predecessor"]
                    and raw["reference"] == parent["scope"]["reference"]
                    and raw["title"] == parent["title"] and item["round"] == parent["round"]
                    and item["financial_year"] == parent["financial_year"]
                    and profile["buyer"] == parent["profile"]["buyer"]):
                matches.append(tender)
        require(len(matches) == 1, "Unconfirmed replacement sighting")
        results[matches[0]][oid] = dict(observation_id=oid, profile=profile, metadata=metadata,
                                       fields=item["fields"])
    return results


def _manifest(row, superseded):
    result = []
    selected = {lot["id"]: (lot["extra"] or {}).get("current_boq")
                for lot in row["register"]["lots"]}
    for doc in row["register"]["documents"]:
        applicable = [k for k, lot in row["lots"].items()
                      if lot["active"] and doc["lot"] in (k, None)]
        label = row["round"] or _parent(row)["scope"]["reference"]
        current = bool(applicable) and doc["url"] not in superseded
        if doc["role"] == "boq" and selected[doc["lot"]]:
            current = current and doc["id"] == selected[doc["lot"]]
        result.append(dict(id=doc["id"], url=doc["url"], role=doc["role"], lot=doc["lot"],
                           label=f'{doc["role"].upper()} · {label} · {doc["id"]}',
                           current=current, citation=doc["citation"]))
    return result


def _older_urls(row, rows):
    urls, seen = set(), set()
    while row.get("predecessor"):
        previous = row["predecessor"]["predecessor"]
        require(previous in rows and previous not in seen, "Broken ancestry")
        seen.add(previous)
        row = rows[previous]
        urls.update(d["url"] for d in row["register"]["documents"])
    return urls


def link(report, sightings):
    """Add navigation and watch decisions only when the panel contains a reissue."""
    rounds = report["rounds"]
    if not sightings and not any(_candidate(_parent(row)) for row in rounds):
        return report
    rows = {row["tender_id"]: row for row in rounds}
    report.update(review_queue=[], watch_events=[])
    occupied = set()
    for row in rounds:
        parent = _parent(row)
        row.update(authority=_authority(parent), predecessor=None, replacements=[],
                   reference=dict(raw=parent["scope"]["reference"], source=_citation(parent)))
    for tender, row in rows.items():
        parent = _parent(row)
        if not _candidate(parent):
            continue
        issued = row["timeline"][0]["effective_at"]
        prior = [old for old in rounds if _eligible(_parent(old), parent)
                 and old["timeline"][0]["effective_at"] < issued]
        claim = _claim(row)
        row["candidate"] = dict(wording=row["round"], source=_citation(parent))
        if not claim:
            hints = [old["tender_id"] for old in prior if _possible(old, row)]
            row["candidate"]["status"] = "uncertain"
            report["review_required"] = True
            report["review_queue"].append(dict(tender_id=tender, candidates=hints,
                                               reason="missing_predecessor_citation"))
            continue
        matches = [old for old in prior
                   if (_parent(old)["scope"]["reference"], old["round"],
                       _parent(old)["financial_year"]) == claim[:3]]
        require(len(matches) == 1, "Unknown or ambiguous cited predecessor")
        old, = matches
        edge = _edge(old, row)
        for code in edge["lots"]:
            binding = old["tender_id"], code
            require(binding not in occupied, "Competing direct replacements")
            occupied.add(binding)
        row["predecessor"] = edge
        row["candidate"]["status"] = "confirmed"
        old["replacements"].append(deepcopy(edge))
    mirrors = _sightings(sightings, rows, report["known_at"])
    report["open"] = []
    for tender, row in rows.items():
        older = _older_urls(row, rows)
        row["manifest"] = _manifest(row, older)
        for lot in row["register"]["lots"]:
            selected = (lot["extra"] or {}).get("current_boq")
            if selected:
                require(any(doc["role"] == "boq" and doc["id"] == selected
                            and doc["lot"] == lot["id"] and doc["url"] not in older
                            for doc in row["manifest"]), "Unbound current BOQ")
        for doc in row["manifest"]:
            if doc["url"] in older:
                report["review_required"] = True
                report["warnings"].append(dict(code="prior_file_url", document=doc["id"],
                                               tender_id=tender))
        if row["predecessor"]:
            edge = row["predecessor"]
            readings = mirrors[tender]
            report["watch_events"].append(dict(id=key("replacement", edge["predecessor"], tender),
                predecessor=edge["predecessor"], replacement=tender, lots=list(edge["lots"]),
                source=edge["source"], sightings=[readings[k] for k in sorted(readings)]))
        for code, state in sorted(row["lots"].items()):
            if state["active"]:
                report["open"].append(dict(tender_id=tender, lot=code, lot_id=state["lot_id"],
                                           round=row["round"], reference=row["reference"]["raw"]))
    return report


def history(report, tender_id, code):
    """Read one scoped lot through confirmed predecessors from oldest to newest."""
    rows = {r["tender_id"]: r for r in report["rounds"]}
    require(len(rows) == len(report["rounds"]) and tender_id in rows, "Unknown or duplicate tender")
    lineage = "watch_events" in report
    result, seen = [], set()
    while True:
        row = rows[tender_id]
        require(tender_id not in seen and code in row["lots"], "Broken lot lineage")
        seen.add(tender_id)
        tree = row["register"]
        lot_history(tree, code)
        original, = [lot for lot in tree["lots"] if lot["id"] == code]
        state = row["lots"][code]
        require(original["lot_id"] == state["lot_id"]
                and original["deadline"] == state["schedule"]["deadline"],
                "Historical lot or deadline mismatch")
        require(tender_id == _parent(row)["scope"]["tender_id"]
                and row["round"] == _parent(row)["round"], "Altered invitation identity")
        if lineage:
            require("predecessor" in row, "Missing predecessor binding")
        edge = row.get("predecessor")
        prior = _claim(row)
        require(bool(prior) == bool(edge), "Missing predecessor binding")
        if edge:
            source = rows.get(edge["predecessor"])
            require(source and code in edge["lots"] and edge == _edge(source, row)
                    and edge in source["replacements"], "Inconsistent predecessor citation")
        forward = []
        if lineage:
            edges = [child["predecessor"] for child in rows.values()
                     if child.get("predecessor") and child["predecessor"]["predecessor"] == tender_id]
            require(edges == row.get("replacements"), "Incomplete forward bindings")
        for successor in row.get("replacements", []):
            target = rows.get(successor["replacement"])
            require(target and target.get("predecessor") == successor
                    and successor == _edge(row, target), "Inconsistent successor citation")
            if code in successor["lots"]:
                forward.append(target["tender_id"])
        docs = _manifest(row, _older_urls(row, rows))
        require(not lineage or docs == row.get("manifest"), "Changed document manifest")
        result.append(dict(tender_id=tender_id, round=row["round"], lot=code,
                           deadline=row["lots"][code]["schedule"]["deadline"],
                           status=row["lots"][code]["status"], predecessor=edge,
                           replacements=forward, documents=[d for d in docs if d["lot"] in (None, code)]))
        if not edge:
            return deepcopy(result[::-1])
        tender_id = edge["predecessor"]


def search_open(report, *, buyer=None, code=None):
    """Return the open opportunity index filtered by exact authority and lot."""
    rows = {row["tender_id"]: row for row in report["rounds"]}
    if "open" in report:
        entries = report["open"]
    else:
        entries = [dict(tender_id=k, lot=local, lot_id=lot["lot_id"], round=row["round"],
                        reference=_parent(row)["scope"]["reference"])
                   for k, row in rows.items() for local, lot in sorted(row["lots"].items())
                   if lot["active"]]
    return deepcopy([item for item in entries if (code is None or item["lot"] == code)
                     and (buyer is None or _parent(rows[item["tender_id"]])["profile"]["buyer"] == buyer)])
