"""B15 group 3 controls: board and archive inventory, low-value service, branch RFQs, council quotations, issuers."""
import re

from nic.reader import _prompt  # reuse the repository's session-expiry and access-prompt wording rules
from values import normalize as read_value  # reuse the repository's amount reader (lakh and crore included)
from v3.b15.common import Rejected, at, day, fold, host, ref, sha


def _index(rows, where):
    return [{"published": r["published"], "issuer": r["issuer"], "ref": r["ref"], "title": r["title"], "list": where}
            for r in rows]


def board_inventory(current, archive, tracked, prior=None):
    """B15.11 Index current and archive links by date and issuer; trace tracked items and record migration to archive."""
    index = sorted(_index(current, "current") + _index(archive, "archive"),
                   key=lambda r: (r["published"], fold(r["issuer"]), ref(r["ref"])), reverse=True)
    before = {ref(r["ref"]): r["list"] for r in (prior or {}).get("index", [])}
    trace = {}
    for item in tracked:
        hits = [r for r in index if ref(r["ref"]) == ref(item["ref"]) and r["published"] == item["published"]]
        if len(hits) > 1:
            raise Rejected("tracked-item-in-both-lists", key=item["key"])
        if not hits:
            trace[item["key"]] = {"state": "missing", "list": None, "was": before.get(ref(item["ref"]))}
            continue
        now, was = hits[0]["list"], before.get(ref(item["ref"]))
        state = "migrated-to-archive" if (now, was) == ("archive", "current") else now
        trace[item["key"]] = {"state": state, "list": now, "was": was, "issuer": hits[0]["issuer"],
                              "published": hits[0]["published"]}
    return {"index": index, "counts": {"current": len(current), "archive": len(archive)}, "tracked": trace,
            "gaps": sorted(k for k, v in trace.items() if v["state"] == "missing")}


def _amount(text):
    found = re.search(r"₹\s*[\d.,]+\s*(?:lakh|crore)?", text or "")
    parsed = read_value(found.group(0), "estimate", "en-IN") if found else None
    return parsed["amount"] if parsed and parsed["state"] == "number" else None


def low_value_service(link, hops, notices, orders, as_of, stale_days=365):
    """B15.12 Log destination, access and last dated notice; apply the label's cutoff only under a current order."""
    if not hops or hops[0]["url"] != link["url"]:
        raise Rejected("hop-chain-does-not-start-at-link", url=link["url"])
    final = hops[-1]
    prompt = _prompt([final.get("text", "")])
    access = prompt or ("accessible" if final["status"] == 200 else "http-%d" % final["status"])
    dated = sorted((n for n in notices if n.get("date")), key=lambda n: (n["date"], n["ref"]))
    last = dated[-1] if dated else None
    age = (day(as_of) - day(last["date"])).days if last else None
    label_value = _amount(link["label"])
    in_force = [o for o in orders if day(o["effective"]) <= day(as_of) and (not o["until"] or day(as_of) <= day(o["until"]))]
    support = [o["id"] for o in in_force if _amount(o["threshold"]) == label_value]
    cutoff = ({"applied": True, "amount": label_value, "order": support[0]} if label_value and support else
              {"applied": False, "amount": None, "order": None,
               "reason": "no-value-in-label" if not label_value else "no-current-order"})
    return {"link": link["url"], "destination": final["url"], "destination_host": host(final["url"]),
            "hops": len(hops), "access": access, "last_notice": last, "undated_notices": sum(1 for n in notices
                                                                                          if not n.get("date")),
            "maintenance": "unknown" if last is None else "maintained" if age <= stale_days else "dormant",
            "days_since_last": age, "label_value": label_value, "cutoff": cutoff}


def rfq_keys(items):
    """B15.13 Key an RFQ by portal ID, else by branch, issue date and PDF digest; incomplete evidence is held, not dropped."""
    keys, held, seen = {}, [], {}
    for item in items:
        if item.get("portal_id"):
            key, basis = "portal:" + item["portal_id"], "portal-id"
        elif item.get("branch") and item.get("issued") and item.get("pdf"):
            key, basis = "prov:%s|%s|%s" % (fold(item["branch"]), item["issued"], sha(item["pdf"])[:16]), "provisional"
        else:
            held.append({"id": item["id"], "reason": "incomplete-provisional-key",
                         "missing": [f for f in ("branch", "issued", "pdf") if not item.get(f)]})
            continue
        if key in seen:
            raise Rejected("key-collision", key=key, items=[seen[key], item["id"]])
        seen[key] = item["id"]
        keys[item["id"]] = {"key": key, "basis": basis, "branch": item["branch"], "issued": item["issued"],
                            "title": item["title"]}
    return {"keys": keys, "held": held}


_PHYSICAL = re.compile(r"\b(?:sealed|tender box|by hand|in person|physical)\b", re.I)
_ONLINE = re.compile(r"\b(?:online|e-?procurement portal|e-?tender)\b", re.I)


def _clause(text):
    physical, online = bool(_PHYSICAL.search(text)), bool(_ONLINE.search(text))
    if physical == online:
        raise Rejected("ambiguous-submission-mode", clause=text)
    return "physical" if physical else "online", at(text).isoformat()


def index_council(quotations, etenders):
    """B15.14 Key quotations by council reference and e-tenders by portal ID; each reads its own submission clause."""
    opps, review = {}, []
    for q in quotations:
        mode, deadline = _clause(q["clause"])
        opps["council:" + ref(q["ref"])] = {"route": "council-quotation", "buyer": q["buyer"], "published": q["published"],
                                            "mode": mode, "deadline": deadline, "subject": q["subject"]}
    for e in etenders:
        mode, deadline = _clause(e["clause"])
        key = "portal:" + e["portal_id"]
        if key in opps:
            raise Rejected("duplicate-portal-id", key=key)
        opps[key] = {"route": "e-tender", "buyer": e["buyer"], "published": e["published"], "mode": mode,
                     "deadline": deadline, "subject": e["subject"]}
    keys = sorted(opps)
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            if (fold(opps[a]["buyer"]), opps[a]["published"]) == (fold(opps[b]["buyer"]), opps[b]["published"]):
                review.append({"keys": [a, b], "reason": "same-buyer-and-date-not-merged"})
    return {"opportunities": opps, "review": review}


def attribute_postings(postings, documents, signatories, host_owners):
    """B15.15 The issuer comes from the attached document's reference and signature; the posting host is never the buyer."""
    notices = {}
    for post in postings:
        doc = documents.get(sha(post["attachment"]))
        owner = host_owners.get(host(post["url"]))
        key = ref(doc["ref"]) if doc else "unread:" + post["id"]
        issuer = signatories.get(fold(doc.get("signature"))) if doc else None
        entry = notices.setdefault(key, {"issuer": issuer, "basis": "document-signature" if issuer else None,
                                         "title": doc["title"] if doc else None, "postings": [], "review": []})
        entry["postings"].append({"id": post["id"], "host": host(post["url"]), "heading": post["heading"],
                                  "host_owner": owner})
        if "it procurement" in fold(post["heading"]) and issuer != "ITDEPT":
            entry["review"].append({"posting": post["id"], "reason": "heading-issuer-mismatch"})
    for entry in notices.values():
        entry["it_procurement"] = entry["issuer"] == "ITDEPT"
        entry["cross_posted"] = len({p["host"] for p in entry["postings"]}) > 1 or any(
            p["host_owner"] != entry["issuer"] for p in entry["postings"])
        if entry["issuer"] is None:
            entry["review"].append({"posting": entry["postings"][0]["id"], "reason": "issuer-not-in-document"})
    return notices


def compare_routes(council):
    """B15-3 A physical council quotation and a digital bid stay two opportunities with their own mode and deadline."""
    rows = council["opportunities"]
    physical = sorted(k for k, v in rows.items() if v["mode"] == "physical")
    digital = sorted(k for k, v in rows.items() if v["mode"] == "online")
    return {"physical": {k: rows[k]["deadline"] for k in physical}, "digital": {k: rows[k]["deadline"] for k in digital},
            "opportunities": len(rows), "same_deadline": len({v["deadline"] for v in rows.values()}) < len(rows),
            "review": council["review"]}
