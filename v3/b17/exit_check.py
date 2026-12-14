"""B17 exit (offline): direct tender and change, state and municipal tenant checks, distinct digital and paper deadlines."""
from v3.b17 import accounts as A
from v3.b17 import fixtures as F
from v3.b17 import offportal as O
from v3.b17 import omissions as M
from v3.b17 import tenants as T
from v3.b17 import terms as TM
from v3.b17.common import digest


def run(store, technical_online=False, down=None):
    """B17-exit Assemble the chain on synthetic inputs and account for every department, delegated unit and gap."""
    seed = A.seed_register(F.grant_rows())
    rec = A.reconcile(F.baseline_headings(), F.allocation_orders(), F.gad_directory())
    deps = {h["id"]: h["name"] for h in F.baseline_headings()}
    subs = A.map_subsidiaries(deps, F.subsidiaries(), F.CHARTS, F.GROUP_SIZES)
    offices = A.register_offices(F.office_rows(), F.OFFICE_BASELINE)
    local = A.district_register(F.district_rows(), F.local_bodies(), F.local_notices(), offices)
    inventory = T.inventory_hosts(F.BIDS, F.probes(down))
    traces = T.trace_all(F.TRACE_CASES, F.search_pages(down=down), F.DETAILS)
    tenant_checks = {"state": T.qualify(F.STATE_HOST, inventory, traces),
                     "municipal": T.qualify(F.SMC_HOST, inventory, traces),
                     "gmdc": T.qualify(F.GMDC_HOST, inventory, traces)}
    manifest = O.company_manifest(F.gmdc_listing(), F.gmdc_files())
    schedule = TM.Schedule(F.GMDC_RFP, store / "alerts.jsonl")
    for amendment in F.GMDC_AMENDMENTS:
        schedule.deliver(amendment)
    sched = schedule.view()
    wind = TM.wind_milestones(F.wind_amendment(True), F.WIND_META, F.WIND_PRIOR)
    envelopes = T.envelope_rows(F.gmdc_fms3(technical_online))
    cov = M.coverage(F.COVERAGE_REGISTERS, F.coverage_checks(), F.COVERAGE_EXCEPTIONS)
    cross = T.crosswalk(F.CROSS_DEPARTMENTS, F.CROSS_BUYERS, F.channel_routes())
    departments = {}
    for did in rec["current"]:
        row = cov["department"]["rows"].get(did)
        departments[did] = row["state"] if row else "pending-verification (not in coverage register)"
    pending = sorted(d for d, state in departments.items() if state.startswith("pending"))
    directory = dict(F.DIRECTORY_STATE, unresolved_rows=pending)
    approval = M.approve(F.REQUIRED_ROUTES, F.signed_exceptions(), directory, "2026-12-14")
    delegated = {"guvnl_group": subs["groups"]["GUVNL"]["children"],
                 "institutions": {k: v for k, v in local["chains"].items()},
                 "forest_circles": sorted(k for k in offices["offices"] if k.startswith("FOREST:CIR-")),
                 "offices": offices["counts"]}
    unresolved = {}

    def add(item, why):
        unresolved.setdefault(item, set()).add(why)
    for did, state in departments.items():
        if state != "evidence":
            add(did, "department:" + state.split(" ")[0])
    for dim in ("buyer", "local_body", "channel"):
        for eid, row in cov[dim]["rows"].items():
            if row["state"] != "evidence":
                add(eid, "%s:%s" % (dim, row["state"]))
    for q in cross["queue"]:
        add(q["item"], "crosswalk:" + q["reason"])
    for p in rec["pending"]:
        add(p["item"], "register:" + p["why"])
    for h in inventory["gaps"]:
        add(h, "host:" + inventory["hosts"][h]["state"])
    for g in approval["open_gaps"]:
        add(g["route"], "signed-exception:next-check " + g["next_check"])
    proofs = {
        "direct_tender_and_change": traces[F.GMDC_HOST]["state"] == "bound" and manifest["state"] == "resolved"
        and traces[F.GMDC_HOST]["amendments"] == ["I", "II", "III"]
        and sched["fields"]["bid_due"] == "2027-01-12T18:00:00+05:30"
        and sched["fields"]["opening"] == "2027-01-13T15:00:00+05:30",
        "state_tenant": tenant_checks["state"]["qualified"],
        "municipal_tenant": tenant_checks["municipal"]["qualified"],
        "distinct_wind_deadlines": wind["milestones"] == {"online_submission": "2026-12-17",
                                                          "paper_submission": "2026-12-19", "opening": "2026-12-21"}
        and all("2028-03-31" not in d for d in wind["milestones"].values()),
        "distinct_gmdc_channels": envelopes["channels"] == {"online": ["price"], "physical": ["technical"]},
        "every_heading": seed["accounted"],
        "every_department_has_a_row": len(departments) == len(rec["current"]),
        "delegated_units_distinct": subs["groups"]["GUVNL"]["distinct"] and "ISS-SMIMER" in local["chains"],
    }
    failed = sorted(k for k, ok in proofs.items() if not ok)
    out = {"verdict": "offline-complete" if not failed else "limited", "failed": failed, "proofs": proofs,
           "tenant_checks": tenant_checks, "schedule": sched["fields"], "wind": wind["milestones"],
           "wind_excluded": wind["excluded"], "envelopes": [r["row"] for r in envelopes["rows"]],
           "departments": departments, "delegated": delegated, "claim": approval["claim"],
           "claim_withheld": approval["withheld"],
           "unresolved": {k: sorted(v) for k, v in sorted(unresolved.items())}}
    out["digest"] = digest({k: v for k, v in out.items() if k != "digest"})
    return out
