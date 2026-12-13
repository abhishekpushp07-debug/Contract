"""Compare frozen issuer lists with observed access for exactly one reviewed tenant."""
from collections import defaultdict
import json

from attachments import locator
from budget.model import digest, encode, fields, number
from drawings.reader import _Job
from policy.model import require
from registry.model import items, key, label
from rights.schema import canonical_origin
from sampling import draw
from sampling.design import bounded, IST
from validators.metadata import utc

from .evidence import check_record, current, evaluate, fingerprint


def _selection(sample, scope):
    fields(sample, "frame seed")
    selection = draw(**sample)
    directory = selection["frame"]["directory"]
    source = next((r for r in directory["sources"] if r["id"] == scope["source_id"]), None)
    require(source and source["route"] == scope["route"] and scope["tenant"] == selection["tenant"]
            and scope["buyer"] in source["buyers"], "Sample outside scope")
    return selection


def _observations(rows, now, origin):
    observations = {}
    for row in items(rows, 512):
        check_record(row, now)
        if row["url"]:
            require(canonical_origin(row["url"]) == origin, "Out-of-scope URL")
        identity = (key(row["tender_id"]), key(row["lot"]), key(row["id"]), row["version"])
        require(identity not in observations, "Duplicate observation")
        observations[identity] = row
    return observations


def _counts(files, known):
    eligible = [f for f in files if f["access"] == "public"]
    return dict(expected=len(eligible) if known else None, listed_public=len(eligible),
                present=sum(f["present"] for f in eligible), source_links=sum(f["source"]["available"] for f in eligible),
                authorized_copies=sum(f["copy"]["available"] for f in eligible),
                gated=sum(f["access"] == "gated" for f in files), unknown_access=sum(f["access"] == "unknown" for f in files))


def _packet(packet, scope, published_ref, as_of, observations, selection, job):
    fields(packet, "tender_id lot origin manifest total files")
    tender, lot = key(packet["tender_id"]), key(packet["lot"])
    manifest = packet["manifest"]
    fields(manifest, "kind reference observed_at sha256")
    require(packet["origin"] == "manual" and manifest["kind"] in ("screenshot", "register", "notice")
            and key(manifest["reference"]) != published_ref, "Independent source evidence required")
    observed, now = utc(manifest["observed_at"]), utc(as_of)
    require(observed <= now, "Future issuer evidence")
    fingerprint(manifest["sha256"])
    unit = None
    if selection:
        unit = scope["source_id"] + "@" + observed.astimezone(IST).date().isoformat()
        require(unit in selection["selected_ids"], "Not in selected publisher-days")
    files = items(packet["files"], 128)
    if packet["total"] is not None:
        require(number(packet["total"], 128, minimum=0) == len(files), "Incomplete enumeration")
    ids, urls, results, excluded = set(), set(), [], []
    for doc in files:
        chosen, chain = current(doc, canonical_origin(scope["route"]), observed, now)
        require(doc["id"] not in ids, "Repeated file")
        ids.add(doc["id"])
        if chosen["url"]:
            require(chosen["url"] not in urls, "Repeated current locator")
            urls.add(chosen["url"])
        current_row = {}
        for tag, version in chain.items():
            row = observations.pop((tender, lot, doc["id"], tag), None)
            if row:
                require(row["url"] == version["url"], "Unbound locator")
            if tag == chosen["version"]:
                current_row = row or {}
            else:
                excluded.append(dict(id=doc["id"], version=tag, name=version["name"], observed=bool(row),
                                     reason="future" if version["effective_at"] > as_of else "replaced"))
        results.append(evaluate(job, doc, chosen, current_row, as_of))
    known = packet["total"] is not None and all(f["access"] != "unknown" for f in results)
    counts = _counts(results, known)
    public_complete = bool(counts["expected"] and counts["present"] == counts["expected"]) if known else None
    complete = (public_complete and not counts["gated"]) if known else None
    return dict(tender_id=tender, lot=lot, origin=packet["origin"], manifest=manifest, sample_unit=unit,
                total=packet["total"], files=results, excluded=excluded, counts=counts,
                public_complete=public_complete, complete=complete)


def _summary(packets):
    files = [f for p in packets for f in p["files"]]
    known = all(p["counts"]["expected"] is not None for p in packets)
    gaps, roles, members = [], defaultdict(list), []
    for index, packet in enumerate(packets):
        for file in packet["files"]:
            members.extend(file["members"])
            for doc in [file, *file["members"]]:
                if doc["critical"] and not doc["present"]:
                    gaps.append(dict(tender_id=packet["tender_id"], lot=packet["lot"], id=doc["id"],
                                     parent=doc.get("parent"), role=doc["role"], version=doc["version"],
                                     reasons=doc["reasons"]))
            if file["access"] == "public":
                for doc in file["members"] or [file]:
                    roles[doc["role"]].append((index, doc))
    table = {}
    roles_known = known and "UNKNOWN" not in roles and not any(
        f["name"].lower().endswith(".zip") and not f["members"] and f["access"] == "public" for f in files)
    for role in sorted(roles):
        entries = roles[role]
        eligible = {i for i, _ in entries}
        missing = {i for i, doc in entries if not doc["present"]}
        table[role] = dict(numerator=sum(d["present"] for _, d in entries),
                           denominator=len(entries) if roles_known else None,
                           packets_with_all=len(eligible - missing), eligible_packets=len(eligible) if roles_known else None,
                           access_basis="current public files or indexed members via checked issuer link or reviewed copy",
                           source=sum(d["basis"] == "source" for _, d in entries),
                           copy=sum(d["basis"] == "copy" for _, d in entries))
    packs = dict(complete=sum(p["complete"] is True for p in packets),
                 expected=len(packets) if known else None, audited=len(packets),
                 unknown=sum(p["complete"] is None for p in packets))
    warnings = ["Private sample only. Verify the publisher, scope, reviews and original evidence independently."]
    if not known:
        warnings.append("Unknown public denominator. Counts of observed files cannot establish a rate.")
    if any(f["access"] == "gated" for f in files):
        warnings.append("Gated entries are listed separately and prevent full packet credit.")
    if any(f["role"] == "UNKNOWN" for f in files + members):
        warnings.append("Unclassified headings require review.")
    return dict(files=_counts(files, known), packs=packs, roles=table, critical_gaps=gaps,
                members=dict(listed=len(members), present=sum(m["present"] for m in members),
                             gaps=sum(not m["present"] for m in members)), warnings=warnings)


def _compare(truth, published):
    fields(truth, "scope as_of inspection_review packets", "sample")
    fields(published, "scope as_of reference rows")
    scope = truth["scope"]
    fields(scope, "tenant source_id buyer route")
    key(scope["tenant"])
    key(scope["source_id"])
    label(scope["buyer"])
    origin = canonical_origin(scope["route"])
    review = truth["inspection_review"]
    fields(review, "reference effect since until")
    key(review["reference"])
    require(review["effect"] == "allow" and utc(review["since"]) <= utc(truth["as_of"]) < utc(review["until"]),
            "Missing current inspection review")
    require(scope == published["scope"] and truth["as_of"] == published["as_of"], "Scope or clock mismatch")
    now = utc(truth["as_of"])
    selection = _selection(truth["sample"], scope) if "sample" in truth else None
    observations = _observations(published["rows"], now, origin)
    ref = key(published["reference"])
    require(items(truth["packets"], 32), "Missing packets")
    job = _Job(dict(expanded_bytes=4 * 1024 * 1024), None)
    packets, seen = [], set()
    for packet in truth["packets"]:
        result = _packet(packet, scope, ref, truth["as_of"], observations, selection, job)
        identity = (result["tender_id"], result["lot"])
        require(identity not in seen, "Duplicate packet")
        seen.add(identity)
        packets.append(result)
    require(not observations, "Unmatched observation outside checklist")
    return dict(scope=dict(tenant=scope["tenant"], source_id=scope["source_id"], buyer=scope["buyer"],
                           route_sha256=locator(scope["route"])), as_of=truth["as_of"],
                inspection_review=truth["inspection_review"], product_reference=ref,
                truth_sha256=digest(truth), published_sha256=digest(published),
                frame_sha256=selection and selection["frame_sha256"], packets=packets,
                inspection_used=job.used, live=False, publication_allowed=False, download_allowed=False,
                national_rate=None, **_summary(packets))


def compare_manifest(truth, published):
    """Audit one bounded manual list against scoped offline observations."""
    request = dict(truth=truth, published=published)
    try:
        bounded(request)
        return _compare(**json.loads(encode(request)))
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError, OverflowError):
        raise ValueError("Invalid packet evidence, scope or limits") from None


def replay(request):
    fields(request, "truth published")
    return compare_manifest(**request)


def validate(request, decision):
    """Recompute every field and reject the first changed report coordinate."""
    def check(expected, actual, path):
        require(type(expected) is type(actual), "Changed " + path)
        if type(expected) is dict:
            require(expected.keys() == actual.keys(), "Changed " + path)
            for name, value in expected.items():
                check(value, actual[name], path + "." + name)
        elif type(expected) is list:
            require(len(expected) == len(actual), "Changed " + path)
            for i, (a, b) in enumerate(zip(expected, actual)):
                check(a, b, f"{path}.{i}")
        else:
            require(expected == actual, "Changed " + path)
    check(replay(request), decision, "report")
    return True
