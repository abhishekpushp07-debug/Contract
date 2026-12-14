"""B24 group 4 (Andaman and Nicobar): route qualification, delivery tables, port bids, civic copies and windows."""
from copy import deepcopy

from nic.reader import _prompt  # reuse the repository's login/captcha/access-prompt wording rules

from v3.b24.common import Rejected, digest, host, ref_key


# ---------------------------------------------------------------- B24.16
def qualify_route(trace, area="AN"):
    """B24.16 Log every hop; only a dated result for this UT/state on a public listing page qualifies the route."""
    hops = trace["hops"]
    final = hops[-1]
    record = {"route": trace["route"], "path": [{"url": h["url"], "status": h["status"]} for h in hops],
              "final_host": host(final["url"]), "final_type": final.get("content_type", ""),
              "legacy_redirect": host(hops[0]["url"]) != host(final["url"])}
    rows = [r for r in final.get("rows", []) if r.get("area") == area and r.get("ref") and r.get("published_on")]
    if final["status"] != 200:
        record.update(access="unverified", reason="final-status-%d" % final["status"])
    elif _prompt([final.get("body", "")]):
        record.update(access="unverified", reason="login-screen")
    elif not record["final_type"].startswith("text/html"):
        record.update(access="unverified", reason="not-a-listing-page")
    elif not rows:
        record.update(access="unverified", reason="no-dated-area-result")
    else:
        first = sorted(rows, key=lambda r: (r["published_on"], r["ref"]))[0]
        record.update(access="verified", reason="dated-area-result",
                      evidence={"ref": ref_key(first["ref"]), "published_on": first["published_on"]})
    return record


# ---------------------------------------------------------------- B24.17
LABELS = {"consignment": {"consignment", "consignment no", "consignment id"},
          "ship_from": {"ship from", "dispatch from", "despatch depot", "dispatch depot"},
          "deliver_to": {"deliver to", "delivery point", "destination", "consignee"},
          "island": {"island"}}


def read_supply_schedule(table):
    """B24.17 Read ship-from and deliver-to by column label into separate fields and cite the island schedule row."""
    header = [" ".join(h.casefold().split()) for h in table["header"]]
    columns = {}
    for field, names in LABELS.items():
        hits = [i for i, h in enumerate(header) if h in names]
        if len(hits) != 1:
            raise Rejected("schedule-column-unresolved", table=table["id"], field=field, hits=len(hits))
        columns[field] = hits[0]
    rows = []
    for number, cells in enumerate(table["rows"], 1):
        row = {field: cells[i].strip() for field, i in columns.items()}
        if not row["deliver_to"] or not row["island"]:
            raise Rejected("deliver-to-missing", table=table["id"], consignment=row["consignment"])
        row["cite"] = "%s#row-%d" % (table["id"], number)
        rows.append(row)
    return {"ref": ref_key(table["ref"]), "consignments": sorted(rows, key=lambda r: r["consignment"])}


# ---------------------------------------------------------------- B24.18
def link_port_bid(captures, divisions):
    """B24.18 The signing works division is the buyer; each republication is a separate route, mastheads ignored."""
    signed = sorted({c["signature"]["division_id"] for c in captures if c.get("signature")})
    if len(signed) != 1:
        raise Rejected("signing-division-unresolved", seen=signed)
    division = signed[0]
    if division not in divisions:
        raise Rejected("division-unknown", division=division)
    refs = sorted({ref_key(c["ref"]) for c in captures})
    if len(refs) != 1:
        raise Rejected("reference-conflict", refs=refs)
    routes = sorted(({"route": c["route"], "url": c["url"], "masthead": c["masthead"]} for c in captures),
                    key=lambda r: r["route"])
    return {"ref": refs[0], "buyer": division, "buyer_kind": divisions[division], "routes": routes}


# ---------------------------------------------------------------- B24.19
def civic_records(originals, board_posts):
    """B24.19 Keep the civic issuer from the municipal original; district repeats attach as sources by reference."""
    by_ref = {}
    for item in originals:
        by_ref[ref_key(item["ref"])] = {"ref": ref_key(item["ref"]), "issuer": item["issuer"], "issuer_kind": "municipal",
                                        "sources": [item["url"]], "headings": []}
    district = []
    for post in sorted(board_posts, key=lambda p: p["url"]):
        rec = by_ref.get(ref_key(post["ref"]))
        if rec is not None:
            rec["sources"].append(post["url"])
            rec["headings"].append(post["heading"])
        else:
            district.append({"ref": ref_key(post["ref"]), "issuer": post["issuer"], "issuer_kind": "district",
                             "sources": [post["url"]]})
    return {"civic": sorted(by_ref.values(), key=lambda r: r["ref"]), "district": district}


# ---------------------------------------------------------------- B24.20
def open_schedule(schedule):
    """B24.20 Version 1 of every (consignment, island) delivery window and the bid's submission events."""
    consignments = {}
    for row in schedule["rows"]:
        key = "%s|%s" % (row["consignment"], row["island"])
        consignments[key] = {"versions": [{"v": 1, "from": row["from"], "to": row["to"], "source": schedule["id"]}]}
    return {"ref": ref_key(schedule["ref"]), "consignments": consignments,
            "submission": {"deadline": schedule["deadline"], "events": [{"kind": "published", "source": schedule["id"]}]},
            "applied": [schedule["id"]], "ignored": []}


def apply_schedule_revision(state, revision):
    """B24.20 Join revised rows by consignment and island; delivery versions never touch the submission deadline."""
    state = deepcopy(state)
    if revision["id"] in state["applied"]:
        return state
    for row in revision["rows"]:
        key = "%s|%s" % (row["consignment"], row["island"])
        if key not in state["consignments"]:
            raise Rejected("consignment-not-found", revision=revision["id"], consignment=row["consignment"],
                           island=row["island"])
        versions = state["consignments"][key]["versions"]
        if (row["from"], row["to"]) != (versions[-1]["from"], versions[-1]["to"]):
            versions.append({"v": len(versions) + 1, "from": row["from"], "to": row["to"], "source": revision["id"]})
    if revision.get("deadline") and revision["deadline"] != state["submission"]["deadline"]:
        state["ignored"].append({"revision": revision["id"], "field": "deadline", "reason": "not-a-submission-event"})
    state["applied"].append(revision["id"])
    return state


# ---------------------------------------------------------------- B24-4
def group_check(route_traces, office, table, captures, divisions, schedule, revisions):
    """B24-4 A notice from a mainland office keeps each island delivery point through copies and revisions."""
    routes = {t["route"]: qualify_route(t)["access"] for t in route_traces}
    supply = read_supply_schedule(table)
    port = link_port_bid(captures, divisions)
    state = open_schedule(schedule)
    for revision in revisions:
        state = apply_schedule_revision(state, revision)
    return {"routes": routes, "issuing_office": [office["name"], office["city"]],
            "delivery": {r["consignment"]: [r["deliver_to"], r["island"]] for r in supply["consignments"]},
            "dispatch": {r["consignment"]: r["ship_from"] for r in supply["consignments"]},
            "buyer": port["buyer"], "route_count": len(port["routes"]),
            "windows": {k: [v["versions"][-1]["from"], v["versions"][-1]["to"]]
                        for k, v in sorted(state["consignments"].items())},
            "deadline": state["submission"]["deadline"], "state_digest": digest(state)}
