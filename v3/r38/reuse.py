"""R38 cross-checks through existing offline modules (cancellations, awards, retenders) and the site search library."""
from base64 import b64encode
import json
import subprocess
from pathlib import Path

from awards import classify_outcome
from awards.fixtures import fixture as award_fixture
from cancellations import apply_cancellation
from cancellations.fixtures import fixture as cancel_fixture
from retenders import link_successor
from retenders.fixtures import invitation as retender_invitation

ROOT = Path(__file__).resolve().parents[2]


def cancellation_case(n):
    """R38 Existing reducer on its own synthetic case n: status, per-lot status, audit kinds and warning codes."""
    r = apply_cancellation(cancel_fixture(n))
    return {"status": r["status"], "lots": {k: v["status"] for k, v in r["lots"].items()},
            "active": r["active_lots"], "audit": [[e["order"], e["kind"]] for e in r["audit"]],
            "warnings": sorted({w["code"] for w in r["warnings"]}), "conflicts": [x["conflict"] for x in r["listings"]]}


def award_case(n):
    """R38 Existing awards reader: a formal award carries its reference; a ranking names no winner."""
    lot = classify_outcome(award_fixture(n))["lots"]["2"]
    award = lot["current_award"]
    return {"outcome": lot["outcome"], "lifecycle": lot["lifecycle"],
            "reference": award["award_reference"] if award else None}


def retender_case(lineage):
    """R38 Existing retenders resolver on a same-titled second call, with or without the issuer's lineage clause."""
    file = b"work,km\ncanal road,12\n"
    first = retender_invitation("BR71", "Works-07", "First call", {"02": dict(deadline="2026-06-10T09:00", emd=4200)},
                                issued="2026-05-12", title="Canal road repairs", fee=240, boq=file)
    second = retender_invitation("BR95", "Works-09", "Second invitation", {"E": dict(deadline="2026-07-12T10:00")},
                                 issued="2026-06-15", title="Canal road repairs", lineage=lineage)
    r = link_successor(dict(current="BR95", invitations=[first, second], orders=[],
                            files={"BR71": b64encode(file).decode()}, lookup="BR71",
                            as_of="2026-06-18T11:00", known_at="2026-06-19T09:00:00Z"))
    return {"successors": [s["portal_id"] for s in r["detail"]["successors"]],
            "predecessors": [[p["portal_id"], p["lot"], p["new_lot"], p["status"]] for p in r["records"]["BR95"]["predecessors"]],
            "warnings": sorted({w["code"] for w in r.get("warnings", []) if "lot" not in w})}


def site_rows(ledger, keys, deadline="2026-12-30T15:00"):
    """R38 Express ledger state in the website's Tender shape (only withdrawn/cancelled exist there)."""
    rows = []
    for k in sorted(keys):
        t, lots = ledger.tenders[k], ledger.state(k)["lots"]
        out = []
        for code in sorted(t["lots"]):
            status = lots[code]["status"]
            lot = {"id": code, "title": t["lots"][code]["title"], "state": "Bihar", "district": t["lots"][code]["district"],
                   "changes": [], "notes": [], "evidence": [{"label": "Synthetic order", "url": "https://bsptcl.invalid/o.pdf"}]}
            if status in ("cancelled", "withdrawn"):
                lot["status"] = status
            else:
                lot["deadline"] = deadline
            out.append(lot)
        rows.append({"id": k, "reference": "NIT-" + t["notice"], "title": t["title"], "buyer": "Synthetic utility",
                     "category": "Electrical works", "source": "https://bsptcl.invalid/tenders",
                     "checked": "2026-12-10T10:00:00Z", "lots": out})
    return rows


def site_search(rows, queries, as_of="2026-12-10"):
    """R38 Run queries through lib/search.ts with Node (strip-types); returns {query: [[tender, matched lot]]}."""
    args = json.dumps({"rows": rows, "asOf": as_of, "queries": list(queries)})
    done = subprocess.run(["node", "--experimental-strip-types", "--no-warnings", str(Path(__file__).with_name("search_probe.mjs")), args],
                          cwd=ROOT, capture_output=True, text=True, timeout=60, check=True)
    return json.loads(done.stdout)
