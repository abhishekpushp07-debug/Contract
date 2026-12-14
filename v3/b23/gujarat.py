"""B23 group 2 (Gujarat): nProcure tenants, platform versus buyer, estate contracts, Surat register, corrections."""
from urllib.parse import urlsplit

from v3.b23 import parties
from v3.b23.common import Rejected, digest, ref_key, scoped_key


def tenant_access(tenants, probes):
    """B23.06 Judge each exact nProcure hostname on its own dated searches and its own known notice."""
    seen = {h: {"successes": [], "errors": []} for h in tenants}
    for probe in probes:
        host = (urlsplit(probe["url"]).hostname or "").lower()
        if host not in tenants:
            raise Rejected("unknown-host", host=host)
        if probe["status"] == 200:
            own = tenants[host]["known_notice"] in probe["found"]
            seen[host]["successes"].append({"at": probe["at"], "own_notice": own})
        else:
            seen[host]["errors"].append({"at": probe["at"], "status": probe["status"]})
    out = {}
    for host, log in sorted(seen.items()):
        if any(s["own_notice"] for s in log["successes"]):
            outcome = "qualified"
        elif log["successes"]:
            outcome = "not-qualified"
        else:
            outcome = "unresolved"
        out[host] = dict(log, tenant=tenants[host]["tenant"], outcome=outcome)
    return out


def bid_buyer(bid, registry, officers, platforms):
    """B23.07 Buyer and office from the attached bid's department and officer; nProcure stays the platform."""
    attached = bid["attached_bid"]
    found = parties.find(attached["department"], registry)
    if len(found) != 1:
        raise Rejected("department-not-unique", bid=bid["id"], found=found)
    dept = found[0]
    if registry[dept]["kind"] == "platform":
        raise Rejected("platform-as-buyer", bid=bid["id"], entity=dept)
    office = officers.get((dept, " ".join(attached["officer"].casefold().split())))
    if office is None:
        raise Rejected("unknown-officer", bid=bid["id"], department=dept)
    host = (urlsplit(bid["url"]).hostname or "").lower()
    return {"bid": bid["id"], "buyer": dept, "office": office, "platform": platforms.get(host),
            "heading_mentions": sorted(set(parties.find(bid["heading"], registry)) - {dept})}


def estate_contract(contract, registry):
    """B23.08 The signing corporation buys; a water board is a supplier role or a mention, never the buyer."""
    found = parties.resolve(contract, registry, "signatory")
    return {"contract": contract["id"], "buyer": found["buyer"], "roles": found["roles"],
            "mentions": found["mentions"]}


def municipal_reconcile(register, division_rows, history):
    """B23.09 Match work and division first; a cutoff mismatch searches amendments before any missing verdict."""
    divisions = {(ref_key(r["work"]), r["division"]): r for r in division_rows}
    rows, searches = [], []
    for row in register:
        entry = divisions.get((ref_key(row["work"]), row["division"]))
        out = {"work": row["work"], "division": row["division"], "register_cutoff": row["cutoff"]}
        if entry is None:
            out.update(status="missing-division-record", amendment=None)
        elif entry["cutoff"] == row["cutoff"]:
            out.update(status="matched", amendment=None)
        else:
            searches.append(row["work"])
            hit = [h for h in history if ref_key(h["work"]) == ref_key(row["work"])
                   and h["prior"] == entry["cutoff"] and h["new"] == row["cutoff"]]
            out.update(status="division-stale-amended" if hit else "cutoff-mismatch-unexplained",
                       amendment=hit[0]["amendment"] if hit else None, division_cutoff=entry["cutoff"])
        rows.append(out)
    return {"rows": rows, "amendment_searches": searches}


def correction_events(posts):
    """B23.10 Issuer, number, field and value match across languages; both texts attach to one change event."""
    events = {}
    for post in posts:
        number, value = ref_key(post["number"]), ref_key(post["value"])
        head = (post["issuer"], number, post["field"])
        event = events.setdefault(head, {"event": scoped_key("b23-corr", *head), "issuer": post["issuer"],
                                         "number": number, "field": post["field"], "value": value, "sources": {}})
        if event["value"] != value:
            raise Rejected("correction-conflict", event=event["event"], values=[event["value"], value])
        source = event["sources"].setdefault((post["lang"], digest(post["text"])),
                                             {"lang": post["lang"], "raw_value": post["value"], "text": post["text"],
                                              "files": []})
        if post["file"] not in source["files"]:
            source["files"] = sorted(source["files"] + [post["file"]])
    out = []
    for head in sorted(events):
        event = dict(events[head])
        event["sources"] = [event["sources"][k] for k in sorted(event["sources"])]
        out.append(event)
    return {"events": out, "count": len(out)}
