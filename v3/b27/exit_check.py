"""B27 exit (offline): a departmental and a district route per jurisdiction, councils and new districts kept apart."""
from v3.b27 import arunachal as R
from v3.b27 import meghalaya as M
from v3.b27.common import digest

JURISDICTIONS = ("AS", "AR", "ML", "SK")


def exit_check(routes, observations, window, labels, links, councils, council_checks, new_boards, months):
    """B27-exit Verify routes per state; councils and new districts are recorded beside, never inside, coverage."""
    states, verified_codes, held = {}, set(), []
    certain = {l["route"]: l for l in links if l["certain"]}
    uncertain = sorted((l for l in links if not l["certain"]), key=lambda l: l["route"])
    for state in JURISDICTIONS:
        mine = [r for r in routes if r["state"] == state]
        checked = R.channel_checks(mine, [r["route"] for r in mine],
                                   [o for o in observations if o["route"] in {r["route"] for r in mine}], window)
        ok = {rid for rid, row in checked["routes"].items() if row["status"] == "verified"}
        kinds = {r["route"]: r["kind"] for r in mine}
        districts = []
        for rid in sorted(ok):
            if kinds[rid] != "district":
                continue
            link = certain.get(rid)
            if link is None:
                continue
            code = labels.get(link["label"])
            if code is None:
                held.append({"route": rid, "label": link["label"], "reason": "undocumented-district-label",
                             "row_digest": digest(link)})
                continue
            districts.append(code)
        verified_codes.update(districts)
        states[state] = {"department": any(kinds[r] == "department" for r in ok),
                         "district": bool(districts), "districts": sorted(set(districts))}
    autonomous = M.council_evidence(councils, council_checks)["councils"]
    boards = {code: R.board_timeline(code, entries, months) for code, entries in sorted(new_boards.items())}
    checks = {"department_and_district_each_state": all(s["department"] and s["district"] for s in states.values()),
              "autonomous_bodies_recorded": sorted(autonomous) == sorted(c["council"] for c in councils)
              and not set(autonomous) & verified_codes,
              "district_labels_reconciled": not held,
              "new_districts_anchored": all(b["anchor"] for b in boards.values()),
              "uncertain_links_separate": not {l["route"] for l in uncertain} & set(certain)}
    return {"checks": checks, "offline_pass": all(checks.values()), "states": states,
            "district_total": len(verified_codes), "districts": sorted(verified_codes),
            "autonomous": {c: r["status"] for c, r in autonomous.items()},
            "new_districts": {c: {"covered_from": b["covered_from"], "unknown": b["unknown"]}
                              for c, b in boards.items()},
            "held": held, "uncertain_district_links": [{"route": l["route"], "label": l["label"]} for l in uncertain]}
