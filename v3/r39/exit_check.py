"""R39 exit (offline stand-in): reports from the search shell end as correction, bounded backfill or exclusion."""
import json
import os

from indexing import archive_revision, index_projection
from indexing.model import query

from v3.r39 import closure as C
from v3.r39 import fixtures as F
from v3.r39 import intake as I
from v3.r39 import investigate as V
from v3.r39 import repair as R
from v3.r39.core import Clock, Rejected, digest

T = F.TENDER
BSB = "https://bsbccl.bihar-example.invalid"  # synthetic replica route for the archive buyer
BUYER = "host-bsbccl-bihar-gov-in"
INVENTORY = F.authorities() + [{"id": BUYER, "state": "Bihar", "districts": ["Saharsa", "Darbhanga"],
                                "offices": ["Head Office, Patna"], "sources": ["src-bsbccl"],
                                "names": [{"name": "Bihar State Building Construction Corporation Limited",
                                           "valid_from": "2008-01-01", "valid_to": None}]}]
DIRECTORY = dict(F.directory(), **{BUYER: {
    "name": "Bihar State Building Construction Corporation Limited", "official_url": BSB + "/tenders/",
    "citation": {"kind": "official_directory", "observed_at": "2026-11-20T00:00:00Z",
                 "source": "synthetic replica directory entry for the archive buyer"}}})
TERMS = F.terms() + [F.snapshot(BSB, "bsb-terms-1", "2026-11-01T00:00:00Z", owner=BUYER)]
RESOURCES = F.resources() + [F.resource("src-bsbccl", BSB, BUYER)]
OFFICIAL = {"buyer": BUYER, "lots": {"01": {"status": "open", "cutoff": "2026-06-10T09:30:00Z"},  # synthetic replica
                                     "02": {"status": "open", "cutoff": "2026-06-22T09:30:00Z"}}}
APPROVAL = {"source": "src-bsbccl", "start": "2026-12-01", "end": "2026-12-05", "max_requests": 4}
LEDGER = [{"source": "src-bsbccl", "stage": "capture", "at": f"2026-12-0{d}T04:00:00Z", "ok": d < 2}
          for d in range(1, 5)]  # synthetic run ledger: captures fail from 2 December
REPORTS = [  # (session, form, stage key)
    ("contractor-a", {"department": "Bihar State Building Construction Corporation Limited",
                      "reference": "NIT-04/2026-27", "state": "Bihar", "district": "Darbhanga",
                      "description": "Darbhanga madrasa work is missing from search."}, "NIT-04/2026-27/01"),
    ("contractor-b", {"department": "Bihar State Building Construction Corporation Limited",
                      "reference": "NIT-04/2026-27", "state": "Bihar", "district": "Saharsa",
                      "url": BSB + "/tenders/nit-04", "description": "Saharsa museum work never appeared."},
     "NIT-04/2026-27/02"),
    ("contractor-c", {"department": "Example Irrigation Department", "reference": "UPI/LKO/03/2026-27",
                      "state": "Uttar Pradesh"}, "UPI/LKO/03/2026-27"),
]


def _stages(db):
    have = R.known(db)
    st = F.stages()
    st["expected"].update({"NIT-04/2026-27/01": "src-bsbccl", "NIT-04/2026-27/02": "src-bsbccl"})
    st["captures"]["NIT-04/2026-27/01"] = "cap-archive-01"
    st["parsed"]["NIT-04/2026-27/01"] = "archive 01 r1"
    if (T, "01") in have:
        st["indexed"]["NIT-04/2026-27/01"] = have[(T, "01")]
    return st


def _chain(db, lot, revision, q):
    report = index_projection({"revisions": [archive_revision(T, lot, revision)]}, database=db)
    docs = report["documents"]
    write = dict(report["writes"][0])
    row = archive_revision(T, lot, revision)
    scope = {k: row[k] for k in ("source_key", "tenant", "selector")}
    result = next((r for r in query(docs, dict(scope, q=q)) if r["lot"] == lot), None)
    notice = {"citation": row["evidence"]["citation"], "tender_id": T, "lot": lot, "revision": revision}
    return C.recovery_chain(notice, write, result, docs), docs


def run(root):
    """R39-exit Three authorised reports: correction (lot 01), bounded backfill (lot 02), exclusion (UP)."""
    db = os.path.join(root, "search.sqlite")
    index_projection({"revisions": []}, database=db)  # empty search store: neither lot is searchable yet
    view = I.shell({"total": 0, "query": "NIT-04/2026-27"})
    if "report_missing" not in I.visible_actions(view):
        raise Rejected("no_report_action")
    store = I.CaseStore(Clock(*[f"2026-12-14T09:{m:02d}:00Z" for m in range(30)]), I.seeded_tokens(39),
                        acquisition=[])
    inv = V.Investigation()
    flows = {}
    for session, form, key in REPORTS:
        ref = store.submit(session, form)["reference"]
        case = inv.open(ref, store.cases[ref]["received_at"])
        who = V.resolve_authority(form["department"], INVENTORY, state=form.get("state"), on="2026-12-14")
        identity = V.verify_identity(who["authority"], INVENTORY, DIRECTORY, form.get("url"))
        diag = V.classify(key, _stages(db))
        inv.assign(ref, diag["reason"], V.QUEUES[diag["reason"]], "2026-12-14T11:00:00Z")
        flow = {"authority": who["authority"], "matched": who["matched"], "identity": identity["status"],
                "submitted_url_used": bool(form.get("url")) and identity["official_url"] == form["url"], "diagnosis": diag["reason"],
                "queue": case["queue"]}
        if diag["reason"] == "indexing_lag" or diag["reason"] == "collection_failure":
            if diag["reason"] == "collection_failure":
                gap = R.bound_gap(LEDGER, "src-bsbccl")
                plan = R.plan_rescan({"source": "src-bsbccl", "start": gap["last_success"][:10], "end": "2026-12-08"},
                                     APPROVAL, TERMS, RESOURCES, "2026-12-14T12:00:00Z")
                pages = {"2026-12-02": [archive_revision(T, "02", 1)], "2026-12-03": [archive_revision(T, "02", 2)],
                         "2026-12-04": [archive_revision(T, "02", 3)]}
                scan = R.run_rescan(plan, lambda s, day: pages.get(day, []), R.Budget(plan["max_requests"]))
                rows = scan["rows"]
                got = R.recover(db, {"buyer": BUYER, "reference": "NIT-04/2026-27"}, rows[0], rows[1:])
                flow["backfill"] = {"gap": [gap["stage"], gap["last_success"], gap["first_failure"]],
                                    "pages": plan["pages"], "clipped": plan["clipped"], "requests": scan["requests"],
                                    "writes": got["writes"]}
                lot, revision, q, scope = "02", 3, "museum", ("01", "02")
            else:
                flow["correction"] = R.ingest(db, [archive_revision(T, "01", 1)])
                lot, revision, q, scope = "01", 1, "madrasa", ("01",)  # lot 02 is still the open backfill case
            chain, docs = _chain(db, lot, revision, q)
            official = {"buyer": OFFICIAL["buyer"], "lots": {k: OFFICIAL["lots"][k] for k in scope}}
            flow["projection"] = R.compare_projection(R.search_row(docs, T), official)
            inv.close(ref, "recovered", "2026-12-14T15:00:00Z", chain)
            flow["chain"] = chain["digest"]
            times = {"intake_at": case["opened_at"], "diagnosed_at": "2026-12-14T11:00:00Z",
                     "recovered_at": "2026-12-14T15:00:00Z", "recovery_verified": True}
        else:
            inv.close(ref, "documented_exclusion", "2026-12-14T13:00:00Z", diag["exclusion"])
            times = {"intake_at": case["opened_at"], "diagnosed_at": "2026-12-14T11:00:00Z"}
        flow["outcome"] = case["outcome"]
        flow["status"] = C.check_status(C.status_view(ref, case))["progress"]
        flow["intervals"] = C.intervals(times)
        flows[key] = flow
    return {"flows": flows, "coverage": inv.coverage(), "known": sorted(R.known(db).items()),
            "acquisition": store.acquisition, "queue": len(store.queue),
            "log_events": [json.loads(line)["event"] for line in store.log.lines],
            "digest": digest(flows)}
