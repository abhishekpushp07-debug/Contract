"""Group exact GeM numbers in one tenant. Compare like-for-like observations only."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from urllib.parse import urlsplit

from adapter import replay
from policy.model import fields, require, rows, text
from rights.schema import canonical_origin
from validators.metadata import utc
from .facts import appearance, clock, page
from .reader import BUYER, GemReader, PANEL_LIMIT, encode, kind, label


_HOSTS = {"gem": ("gem.gov.in", "gem.example"), "cppp": ("eprocure.gov.in", "cppp.example")}
_GAPS = ("attachments", "amendments")
_UNVERIFIED = ("bid_pdf", "annexure", "specification", "amendment", "attachment", "bidder_only")


def _register(entry, warnings):
    fields(entry, "channel permission_ref identity request capture", "budget_ms max_bytes")
    channel = label(entry["channel"])
    require(channel in ("gem", "cppp", "licensed"), "Unrecognized channel")
    permission = label(entry["permission_ref"])
    panel = {k: v for k, v in entry.items() if k not in ("channel", "permission_ref")}
    report = replay(panel, reader=GemReader())
    require(report["status"] == "parsed", "Adapter rejected a register")
    source = dict(report["source"], channel=channel, permission_ref=permission,
                  operation=report["operation"])
    host = urlsplit(source["url"]).hostname
    if channel in _HOSTS:
        require(any(host == h or host.endswith("." + h) for h in _HOSTS[channel]),
                "Wrong register origin")
    for key in ("buyer", "source_id", "selector", "tenant"):
        label(source[key])
    label(source["evidence"]["source"])
    # The common reader calls extension cells unknown columns. The GeM
    # reader has a closed schema and these are consumed below.
    require(all(w["code"] == "unknown_column" for w in report["warnings"]),
            "Unexpected adapter warning")
    data = [appearance(row, source, warnings) for row in report["observations"]]
    return source, data


def _issuer(entry):
    """A page review cites a PDF digest. It is never a register capture."""
    fields(entry, "tenant source_id reference number url observed_at sha256 page pages",
           "permission_ref notice_id gap")
    kind(entry["number"])
    page(entry)
    utc(entry["observed_at"])
    url = text(entry["url"], "issuer PDF")
    require(len(url) <= 2048 and urlsplit(url).path.lower().endswith(".pdf"), "Expected a PDF path")
    # Permit encoded spaces in reviewed PDF filenames, never escaped separators.
    canonical_origin(url.replace("%20", "_"))
    require("%" not in urlsplit(url).netloc, "Invalid issuer host")
    for key in ("tenant", "source_id", "reference", "permission_ref", "notice_id", "gap"):
        if key in entry:
            label(entry[key])
    source = {key: entry[key] for key in ("tenant", "source_id", "url", "observed_at", "sha256")}
    source.update(channel="issuer", permission_ref=entry.get("permission_ref"),
                  notice_id=entry.get("notice_id"), operation="page_review")
    citation = {key: entry[key] for key in ("page", "pages", "url", "sha256")}
    ref = sha256(encode(entry).encode()).hexdigest()
    item = dict(number=entry["number"], reference=ref, issuer_reference=entry["reference"],
                details_verified=False, gap=entry.get("gap"), evidence=citation)
    return source, [item]


def _content(row):
    """Only compare supported, present business facts. Exclude evidence and list dates."""
    values = {k: row[k] for k in ("title", *BUYER, "status") if row[k] is not None}
    # Count equal rows, keeping repeated deliveries while ignoring display order.
    if row["consignees"] is not None:
        values["consignees"] = Counter(tuple(sorted(site.items())) for site in row["consignees"])
    for k in ("closes_at", "opens_at"):
        if row[k]:
            values[k] = clock(row[k])
    if row["pdf_closing"]:
        values["pdf_closing"] = clock(row["pdf_closing"]["closes_at"])
    if row["specification"]:
        values["specification"] = (row["specification"]["version"], row["specification"]["minimum"])
    if row["documents"]:
        # Compare aware datetimes by instant and keep printed offsets in history.
        values["documents"] = Counter(
            (d["kind"], d["label"], d["url"], clock(d["effective_at"]) if d.get("effective_at") else None)
            for d in row["documents"]
        )
    return values


def _snapshots(history, sources, warnings):
    previous, revisions, comparisons = {}, [], []
    for row in history:
        source = sources[row["source"]]
        if source["channel"] != "gem":
            continue
        key = (source["source_key"], source["selector"], source["url"], source["operation"],
               row["listing_class"])
        current = _content(row)
        if key in previous:
            prior, at, old = previous[key]
            require(at < source["observed_at"], "Ambiguous snapshot order")
            changed = sorted(k for k in old.keys() & current.keys() if old[k] != current[k])
            gaps = sorted(old.keys() ^ current.keys())
            item = dict(before=prior, after=row["reference"], changed=changed, gaps=gaps,
                        outcome="changed" if changed else "incomplete" if gaps else "unchanged")
            comparisons.append(item)
            if gaps:
                warnings.append(dict(code="comparison_gap", observation=row["reference"], fields=gaps))
            if changed:
                revisions.append(dict(before=prior, after=row["reference"], fields=changed,
                                      observed_at=source["observed_at"]))
        previous[key] = row["reference"], source["observed_at"], current
    return comparisons, revisions


def _opportunity(number, history, sources, warnings):
    history.sort(key=lambda item: sources[item["source"]]["observed_at"])
    official = [item for item in history if sources[item["source"]]["channel"] == "gem"]
    comparisons, revisions = _snapshots(history, sources, warnings)
    outstanding = list(_GAPS)
    if not official:
        outstanding.insert(0, "gem_listing")
        warnings.append(dict(code="no_direct_gem_observation", number=number))
    return dict(number=number, lookup=number, kind=kind(number),
                tenant=sources[history[0]["source"]]["tenant"], history=history,
                gem_observed=bool(official), views=sorted({r["listing_class"] for r in official}),
                comparisons=comparisons, material_revisions=revisions, outstanding=outstanding,
                documents_verified=False)


def _sample(sample, opportunities):
    fields(sample, "evidence numbers")
    evidence = label(sample["evidence"])
    numbers = rows(sample["numbers"], "numbers")
    require(1 <= len(numbers) <= 4096, "Expected a nonempty sample")
    for number in numbers:
        kind(number)
    population = set(numbers)
    require(len(population) == len(numbers), "Repeated sample number")
    captured = {item["number"] for item in opportunities if item["gem_observed"]}
    matches = population & captured
    return dict(evidence=evidence, population=sorted(population), matched=sorted(matches),
                missing=sorted(population - matches), extra=sorted(captured - population),
                numerator=len(matches), denominator=len(population),
                fraction=f"{len(matches)}/{len(population)}")


def _coverage(classes, opportunities, sources):
    require(len(rows(classes, "untested_classes")) <= 64, "Too many review classes")
    unverified = list(_UNVERIFIED)
    for name in classes:
        if label(name) not in unverified:
            unverified.append(name)
    counts = {}
    for item in opportunities:
        for row in item["history"]:
            if sources[row["source"]]["channel"] == "gem":
                for doc in row["documents"]:
                    role = doc["kind"]
                    counts[role] = counts.get(role, 0) + 1
    return dict(scope="supplied_observations_only", live=None, references=counts, unverified=unverified)


def inspect(panel):
    """Validate one private, bounded panel. Fail atomically on ambiguous input."""
    fields(panel, "", "sources issuer_reviews sample untested_classes")
    require(len(encode(panel).encode()) <= PANEL_LIMIT, "Panel too large")
    captures = rows(panel.get("sources", []), "sources")
    reviews = rows(panel.get("issuer_reviews", []), "issuer_reviews")
    require(len(captures) <= 32 and len(reviews) <= 256 and (captures or reviews),
            "Expected reviewed sources")
    sources, grouped, warnings = [], {}, []
    tenants, buyers, seen, origins = set(), set(), set(), {}
    issuer_files = {}
    for i, entry in enumerate([*captures, *reviews]):
        source, records = _register(entry, warnings) if i < len(captures) else _issuer(entry)
        tenants.add(source["tenant"])
        if "buyer" in source:
            buyers.add(source["buyer"])
        require(len(tenants) == 1 and len(buyers) <= 1, "Use a single tenant and buyer per panel")
        origin = (source["channel"], urlsplit(source["url"]).hostname)
        require(origins.setdefault(source["source_id"], origin) == origin,
                "A source changed channel or origin")
        if source["channel"] == "issuer":
            key = source["source_id"], source["url"], source["observed_at"]
            pin = source["sha256"], entry["pages"]
            require(issuer_files.setdefault(key, pin) == pin, "Conflicting page evidence")
        sources.append(source)
        for item in records:
            ref = item["reference"]
            require(ref not in seen and len(seen) < 1024, "Duplicate or excess observations")
            seen.add(ref)
            item["source"] = i
            grouped.setdefault(item["number"], []).append(item)
    opportunities = [_opportunity(n, h, sources, warnings) for n, h in grouped.items()]
    sample = _sample(panel["sample"], opportunities) if "sample" in panel else None
    return dict(schema=1, sources=deepcopy(sources), opportunities=opportunities,
                opportunity_count=len(opportunities), sample=sample, warnings=warnings,
                coverage=_coverage(panel.get("untested_classes", []), opportunities, sources),
                fetch_allowed=False, withdrawals=[])
