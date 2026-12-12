"""Reconstruct complete publications. No mutable per-document head pointers."""
from datetime import datetime, timedelta

from availability.evidence import checklist
from budget.model import digest, number
from documents import classify
from identity import resolve
from identity.model import key
from inspection import inspect_document
from lots.model import bounded, code, plain
from manifest import discover
from policy.model import fields, require
from rights import evaluate
from rights.schema import canonical_origin
from validators.metadata import utc
from versions import choose, record_id


def publication_digest(publication):
    """Commit to the complete dated extract, its predecessor and all reviews."""
    return digest({k: v for k, v in publication.items() if k != "sha256"})


def _request(panel):
    fields(panel, "started_at generated_at delivery_at request publications terms")
    req = panel["request"]
    fields(req, "source_key aliases round financial_year lots", "revision")
    aliases = set()
    for alias in bounded(req["aliases"], "aliases", 3):
        fields(alias, "kind raw bulletin" if alias.get("kind") == "publication" else "kind raw")
        require(alias["kind"] in ("buyer", "portal", "publication"), "Unknown alias type")
        aliases.add((alias["kind"], plain(alias["raw"], 256), alias.get("bulletin")))
    lots = bounded(req["lots"], "lots", 8)
    require(lots and len(set(map(code, lots))) == len(lots) and aliases
            and len(aliases) == len(req["aliases"]), "Empty or repeated selection")
    if "revision" in req:
        number(req["revision"])
    require(utc(panel["started_at"]) <= utc(panel["generated_at"]) <= utc(panel["delivery_at"]),
            "Invalid build clocks")
    terms = panel["terms"]
    fields(terms, "source_key snapshots")
    require(terms["source_key"] == req["source_key"], "Different policy source")
    for item in bounded(terms["snapshots"], "policy snapshots", 8):
        bounded(item["rules"], "rules", 64)
        bounded(item.get("robots", {}).get("disallow", []), "exclusions", 128)
        require(utc(item["observed_at"]) <= utc(panel["delivery_at"]), "Unknown terms")
        plain(item["evidence"])
    evaluate(dict(snapshots=terms["snapshots"], resources=[], requests=[]))
    return aliases


def _clock(pub, register):
    """C048 can truncate future attempts. Immutable publications must reject them."""
    cutoff = pub["published_at"]
    manifest = pub["manifest"]
    require(not any(doc["last_attempt"] and doc["last_attempt"]["at"] > cutoff
                    for doc in register["documents"]), "Future attempt")
    checklist(dict(manifest, select=register["lots"][0]["lot"]), cutoff)


def _correction(record, documents, pub):
    current = record["current"]
    order = current and current["amendment"]
    if not order:
        return None
    evidence = order["evidence"]
    row, = [d for d in documents if d["lot_id"] == record["scope"]["lot_id"]
            and d["role"] == "amendment" and d["url"] == evidence["url"]
            and not d["superseded_by"] and d["access"] == "official_link_only"
            and any(r["label"] == "Corrigendum " + order["id"] for r in d["references"])]
    day = (utc(pub["effective_at"]) + timedelta(hours=5, minutes=30)).date().isoformat()
    require(order["effective_on"] <= day and current["label"] == order["after"],
            "Ineffective correction")
    return dict(document_id=row["document_id"], revision_id=row["revision_id"],
                publication_revision=pub["revision"], id=order["id"], before=order["before"],
                after=order["after"], effective_on=order["effective_on"], sha256=evidence["sha256"],
                citation=evidence["citation"], observed_at=evidence["observed_at"])


def _timeline(pub, panel, register):
    """One C047 record per C041 document. Join on identity before comparing content."""
    fields(panel, "observations", "orders")
    sources = {}
    for observation in bounded(panel["observations"], "observations", 8):
        source = observation["source"]
        require(source["id"] not in sources, "Repeated observation")
        sources[source["id"]] = source
        require(all(s["observed_at"] <= pub["published_at"] for s in source["policy"]["snapshots"]),
                "Future observation terms")
    first = panel["observations"][0]["source"]
    rid = record_id(first)
    reads = [dict(ref=s["id"], record_id=rid, digest=s["digest"]) for s in sources.values()]
    bodies = {}
    timeline = choose(dict(panel, as_of=pub["published_at"], reads=reads),
                      deliver=lambda ref, data: bodies.update({ref: data}))
    record, = timeline["records"]
    scope = record["scope"]
    doc, = [d for d in register["documents"] if d["document_id"] == scope["document_id"]]
    require(scope["profile_id"] == key("profile", register["identity"])
            and scope["tender_id"] == register["scope"]["tender_id"]
            and scope["source_key"] == register["identity"]["source_key"]
            and all(scope[k] == doc[k] for k in ("lot", "lot_id", "role"))
            and doc["state"] == "verified_retrieved", "Detached file")
    for item in record["observations"]:
        require(item["revision_id"] == doc["revision_id"] and
                item["inspection"].get("reason") != "extraction_withheld", "Unreviewed content")
    current = record["current"]
    result = dict(record=record, sources=sources, correction=_correction(record, register["documents"], pub),
                  body=None, inspected=None, item=None, source=None)
    if current:
        ref = current["evidence"]["ref"]
        source = sources[ref]
        item, = [o for o in record["observations"] if o["ref"] == ref]
        receipt = doc["last_attempt"]
        require(receipt["sha256"] == current["digest"] and receipt["url"] == source["url"]
                and datetime.fromisoformat(item["captured_at"]) == utc(receipt["at"]),
                "Checklist and current revision disagree")
        report = inspect_document(dict(name=source["name"], transfer=source["transfer"],
                                       body_b64=source["body_b64"]))
        require(report["original_sha256"] == current["digest"]
                and report["transfer_reference"] == item["transfer_id"], "Wrong inspection")
        info = report["file"]
        safe = (info["state"] == "inspected" and info["kind"] in ("pdf", "spreadsheet")
                and not report["failures"] and not info.get("macro_parts")
                and not info.get("external_parts") and not info.get("collisions")
                and not info.get("formula_count")
                and not set(info["warnings"]) - {"text_layer_unknown"})
        result.update(item=item, source=source, body=bodies.get(ref) if safe else None,
                      inspected=dict(kind=info["kind"], state=info["state"], eligible=safe,
                                     warnings=info["warnings"], sha256=report["original_sha256"]))
    return doc["document_id"], result


def _load(pub):
    manifest = pub["manifest"]
    require("select" not in manifest, "Supply a full publication")
    register = discover(manifest)
    require(len(register["documents"]) <= 128, "Too many expectations")
    _clock(pub, register)
    files = {}
    for panel in bounded(pub["timelines"], "timelines", 24):
        did, evidence = _timeline(pub, panel, register)
        require(did not in files, "Repeated timeline")
        files[did] = evidence
    # A reviewed BOQ cannot coexist with a loose corrigendum in this
    # profile. A new order must resolve against its own lot and file.
    for lot in register["lots"]:
        scoped = [d for d in register["documents"] if d["lot_id"] == lot["lot_id"]
                  and not d["superseded_by"]]
        orders = {d["document_id"] for d in scoped if d["role"] == "amendment"}
        bills = [d["document_id"] for d in scoped if d["role"] == "boq"]
        if orders and bills:
            require(len(bills) == 1 and bills[0] in files and files[bills[0]]["correction"]
                    and {files[bills[0]]["correction"]["document_id"]} == orders,
                    "Unresolved BOQ correction")
    roles = classify(dict(manifest=manifest, processed_at=pub["published_at"]))
    return dict(pub=pub, register=register, files=files,
                roles={d["document_id"]: d for d in roles["documents"]})


def _receipts(snapshot, seen):
    """A new catalogue ID or missing timeline cannot rewrite a known capture."""
    register = snapshot["register"]
    scope = register["scope"]

    def bind(doc, url, at, checksum):
        point = (scope["source_key"], scope["selector"], scope["tender_id"],
                 doc["lot_id"], doc["role"], url, datetime.fromisoformat(at))
        require(seen.setdefault(point, checksum) == checksum, "Conflicting scoped capture")

    for doc in register["documents"]:
        for attempt in doc["attempts"]:
            if attempt["outcome"] == "retrieved":
                bind(doc, attempt["url"], attempt["at"], attempt["sha256"])
        file = snapshot["files"].get(doc["document_id"])
        if file:
            # A predecessor observation may use a different official URL
            # from the current register entry. Use the C047 transfer itself.
            for item in file["record"]["observations"]:
                source = file["sources"][item["ref"]]
                bind(doc, source["url"], item["captured_at"], item["digest"])


def _prefix(earlier, later):
    """Do not allow a successor to rewrite an existing issuer chain."""
    for did in earlier["files"].keys() & later["files"].keys():
        old, new = [s["files"][did]["record"] for s in (earlier, later)]
        require(old["record_id"] == new["record_id"]
                and new["revisions"][:len(old["revisions"])] == old["revisions"],
                "Rewritten attachment history")

    # A replacement URL changes the checklist ID. Follow the C035 edge
    # across that change and compare actual bytes, lot and issuer label.
    for info in later["files"].values():
        if not info["correction"]:
            continue
        record = info["record"]
        candidates = [f for f in earlier["files"].values()
                      if f["record"]["scope"]["role"] == "boq"
                      and f["record"]["scope"]["lot_id"] == record["scope"]["lot_id"]]
        if candidates:
            old, = candidates
            revised = record["revisions"][-1]
            previous = old["record"]["current"]
            require(previous, "Unresolved earlier bill")
            if old["correction"] and old["correction"]["id"] == info["correction"]["id"]:
                require(previous == record["current"], "Inconsistent unchanged bill")
            else:
                prior, = [r for r in record["revisions"] if r["label"] == revised["predecessor"]]
                predecessor = info["sources"][prior["evidence"]["ref"]]
                require(previous["label"] == prior["label"] and previous["digest"] == prior["digest"]
                        and old["source"]["url"] == predecessor["url"], "Unbound predecessor")


def select(panel):
    """Resolve aliases within an exact source and round, then select one immutable root."""
    aliases = _request(panel)
    req = panel["request"]
    groups, matched, receipts = {}, set(), {}
    for pub in bounded(panel["publications"], "publications", 8):
        fields(pub, "revision published_at effective_at previous citation manifest timelines sha256")
        number(pub["revision"])
        plain(pub["citation"])
        require(utc(pub["published_at"]) <= utc(pub["effective_at"])
                and publication_digest(pub) == pub["sha256"], "Invalid publication")
        snapshot = _load(pub)
        register = snapshot["register"]
        scope = register["scope"]
        record, = resolve(dict(deliveries=[pub["manifest"]["invitation"]["delivery"]]))["observations"]
        require(req["source_key"] == scope["source_key"] and scope["tender_id"] == record["tender_id"],
                "Foreign tender")
        origin = canonical_origin(record["profile"]["url"])
        require(all(s["origin"] == origin for s in panel["terms"]["snapshots"]), "Foreign terms")
        tender = scope["tender_id"]
        chain = groups.setdefault(tender, [])
        if chain:
            prior = chain[-1]["pub"]
            require(pub["previous"] == prior["sha256"] and pub["revision"] == prior["revision"] + 1
                    and pub["published_at"] > prior["published_at"]
                    and pub["effective_at"] > prior["effective_at"], "Broken publication chain")
            _prefix(chain[-1], snapshot)
        else:
            require(pub["previous"] is None, "Missing predecessor")
        _receipts(snapshot, receipts)
        chain.append(snapshot)
        snapshot["aliases"] = {(a["kind"], a["raw"], a["namespace"].get("bulletin"))
                               for a in record["aliases"]}
        if (req["round"] == record["round"] and req["financial_year"] == record["financial_year"]
                and aliases & snapshot["aliases"]):
            matched.add(tender)
    tender, = matched
    chain = groups[tender]
    require(all(aliases <= s["aliases"] for s in chain), "Ambiguous aliases")

    def head(at):
        candidates = [s for s in chain if s["pub"]["effective_at"] <= at]
        return candidates[-1]["pub"]["revision"] if candidates else None

    start = head(panel["started_at"])
    current = head(panel["generated_at"])
    delivery = head(panel["delivery_at"])
    revision = req.get("revision", current)
    selected, = [s for s in chain if s["pub"]["revision"] == revision
                 and s["pub"]["effective_at"] <= panel["generated_at"]]
    successors = [s["pub"]["effective_at"] for s in chain if s["pub"]["revision"] > revision]
    return selected, dict(superseded_at=min(successors, default=None),
                          start_revision=start, generation_revision=current, delivery_revision=delivery,
                          restarted=start != current and "revision" not in req,
                          historical=revision != delivery)
