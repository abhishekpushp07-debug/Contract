"""B23 group 4 (Dadra and Nagar Haveli and Daman and Diu): hosts, historic names, civic copies, districts, aliases."""
from copy import deepcopy
from urllib.parse import urlsplit

from v3.b23 import parties
from v3.b23.common import Rejected, ref_key

MERGED_UT = "DNHDD"


def place(text):
    """B23 Comparable place text: casefold, '&' read as 'and', dots dropped, spaces collapsed."""
    return " ".join(text.casefold().replace("&", " and ").replace(".", " ").split())


def _host(url):
    return (urlsplit(url).hostname or "").lower()


def access_outcomes(targets, checks):
    """B23.16 One dated check per board, archive and legacy host; redirects kept, no shared verdict."""
    by_target = {}
    for check in checks:
        if check["target"] not in targets:
            raise Rejected("unknown-target", target=check["target"])
        if check["target"] in by_target:
            raise Rejected("duplicate-target-check", target=check["target"])
        by_target[check["target"]] = check
    missing = sorted(set(targets) - set(by_target))
    if missing:
        raise Rejected("missing-target-check", targets=missing)
    out = {}
    for name in sorted(targets):
        check, final = by_target[name], by_target[name]["final"]
        if final["status"] >= 400:
            outcome = "error-%d" % final["status"]
        elif final["page"] == "sign-in":
            outcome = "sign-in-required"
        elif _host(final["url"]) != targets[name]["host"]:
            outcome = "redirected-to-%s" % _host(final["url"])
        else:
            outcome = "listing"
        out[name] = {"outcome": outcome, "at": check["at"], "start": check["url"],
                     "redirects": [h["url"] for h in check.get("hops", ())], "final_url": final["url"]}
    return out



def resolve_alias(text, on, aliases):
    """B23 Map district text through the alias table valid on that date; unknown text holds instead of minting."""
    hits = [a for a in aliases if place(a["alias"]) == place(text) and a["from"] <= on
            and (a["to"] is None or on <= a["to"])]
    if len(hits) != 1:
        raise Rejected("unknown-district-alias" if not hits else "ambiguous-district-alias", text=text, on=on)
    return hits[0]


def works_tenders(notices, aliases):
    """B23.17 Keep issuing division and original spelling; historic names map to a district of the one UT."""
    out = []
    for notice in notices:
        alias = resolve_alias(notice["district_text"], notice["date"], aliases)
        out.append({"notice": notice["id"], "division": notice["division"], "district": alias["district"],
                    "territory": alias["territory"], "original_spelling": notice["district_text"]})
    return {"tenders": out, "territories": sorted({t["territory"] for t in out}),
            "districts": sorted({t["district"] for t in out})}


def civic_trace(sources, copies, registry):
    """B23.18 Trace each UT copy to its signed municipal source; the copy is a second publication event."""
    signed = {ref_key(s["ref"]): s for s in sources}
    out = []
    for copy in copies:
        source = signed.get(ref_key(copy["ref"]))
        row = {"ref": copy["ref"], "heading_mentions": parties.find(copy["heading"], registry)}
        if source is None:
            row.update(status="untraced", buyer=None, events=[{"kind": "ut-copy", "on": copy["published"],
                                                               "register": copy["register"]}])
        else:
            buyer = parties.find(source["signature"], registry)
            if len(buyer) != 1:
                raise Rejected("signature-not-unique", ref=copy["ref"], found=buyer)
            row.update(status="traced", buyer=buyer[0], events=[
                {"kind": "municipal-source", "on": source["published"], "register": source["register"]},
                {"kind": "ut-copy", "on": copy["published"], "register": copy["register"]}])
            row["heading_mentions"] = [m for m in row["heading_mentions"] if m != buyer[0]]
        out.append(row)
    return out


def district_split(host, requests, responses):
    """B23.19 One outcome per requested district on a shared host, from the district named in each notice."""
    out = {}
    for district in requests:
        notices = responses.get(district, [])
        own = [n["notice"] for n in notices if place(n["district_text"]) == place(district)]
        foreign = [n["notice"] for n in notices if place(n["district_text"]) != place(district)]
        outcome = ("empty" if not notices else "verified" if not foreign else
                   "wrong-district" if not own else "mixed")
        out[district] = {"host": host, "outcome": outcome, "verified": own, "foreign": foreign}
    return out


def legacy_correction(correction, alias_sets, procurements):
    """B23.20 Look up an old reference only among that office's recorded aliases; apply it to one target or refuse."""
    entries = [a for a in alias_sets.get(correction["office"], ())
               if ref_key(a["legacy"]) == ref_key(correction["legacy_ref"]) and a["recorded"] <= correction["dated"]]
    if not entries:
        raise Rejected("legacy-reference-not-found", office=correction["office"], ref=correction["legacy_ref"])
    if len(entries) > 1:
        raise Rejected("ambiguous-legacy-reference", office=correction["office"], ref=correction["legacy_ref"])
    target = entries[0]["target"]
    if procurements[target]["office"] != correction["office"]:
        raise Rejected("target-outside-office", target=target)
    updated = deepcopy(procurements)
    updated[target]["fields"][correction["field"]] = correction["value"]
    updated[target]["applied"] = sorted(updated[target].get("applied", []) + [correction["id"]])
    return {"procurements": updated, "changed": [target]}
