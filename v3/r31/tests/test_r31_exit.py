"""R31 exit (offline stand-in): reconcile a synthetic notice's files, versions and permitted retrieval outcomes."""
import os
import tempfile
import unittest
from pathlib import Path

from v3.r31 import discovery as D
from v3.r31 import fixtures as F
from v3.r31 import grants as G
from v3.r31 import reconcile as P
from v3.r31 import retrieval as R
from v3.r31.core import digest, sha

PATHS = {"NIT-1": "/docs/n1/l1/nit.pdf", "BOQ-1": "/docs/n1/l1/boq.xlsx", "DRG-01": "/docs/n1/l1/drg-01.pdf",
         "DRG-21": "/docs/n1/l2/drg-21.pdf", "DRG-22": "/docs/n1/l2/drg-22.pdf"}
BODIES = {"NIT-1": F.nit_combined(), "BOQ-1": F.rate_schedule(), "DRG-01": F.drawing("Site plan")}
CLAUSES = [{"lot": "L1", "clause": "6.1", "ref": "DRG-01"}, {"lot": "L1", "clause": "9", "ref": "ANX-4"},
           {"lot": "L2", "clause": "3", "ref": "DRG-21"}]


def decisions(revoked=()):
    rules = [G.rule(f"{ref}-retrieve", "retrieve", path) for ref, path in PATHS.items()
             if ref != "DRG-21" and ref not in revoked]
    rules += [G.rule("DRG-21-meta", "metadata", PATHS["DRG-21"])]
    return G.decide(rules, [G.resource(ref, path) for ref, path in PATHS.items()],
                    [(ref, "retrieve") for ref in PATHS])


def run_notice(root, revoked=()):
    listing = D.read_attachments(F.detail_page(F.edit(F.base_lots(), "DRG-22", href=None)), F.page_decision())
    records = D.version_pairs(listing, F.RETRIEVED_AT)
    D.verify_pairs(records, listing)
    ledger = D.ListingLedger(Path(root, "ledger.jsonl"))
    ledger.append("2026-12-14T10:00:00Z", listing)
    grant = decisions(revoked)
    transport = R.Transport({i["url"]: {"status": 200, "headers": {}} for i in listing["items"] if i["url"]})
    staging, store = Path(root, "staging"), Path(root, "store")
    staging.mkdir(exist_ok=True)
    store.mkdir(exist_ok=True)
    transfers, linked = {}, []
    for item in listing["items"]:
        ref = item["ref"]
        if not item["url"]:
            continue
        linked.append(ref)
        if grant[(ref, "retrieve")]["status"] != "allow":
            continue
        hop = R.follow(item["url"], transport, [(G.ORIGIN, "/docs/n1/")])
        body = BODIES[ref]
        transfers[ref] = R.stage_and_store(ref, {"status": hop["status"], "closed": "clean",
                                                 "headers": {"content-length": str(len(body))},
                                                 "chunks": [body]}, staging, store)
    outcomes = P.packet_outcomes(linked, grant, transfers)
    outcomes += [{"file": i["ref"], "stage": "listing", "reason": "listed_without_link"}
                 for i in listing["items"] if not i["url"]]
    listed = [{"lot": i["lot"], "ref": i["ref"]} for i in listing["items"]]
    verified = [{"id": ref, "verified": t["state"] == "stored"} for ref, t in transfers.items()]
    avail = P.availability([i["ref"] for i in listing["items"]], verified)
    access = {ref: grant[(ref, "retrieve")]["status"] for ref in PATHS}
    report = P.notice_report(listing, records, access, outcomes, P.reconcile(CLAUSES, listed), avail)
    return report, transfers, transport, ledger


class TestExitR31(unittest.TestCase):
    """R31-exit A synthetic replica notice reconciles listing, versions and outcomes, naming gaps explicitly."""

    def test_exit(self):
        with tempfile.TemporaryDirectory() as root:
            report, transfers, transport, ledger = run_notice(root)
            self.assertEqual(report["notice"], F.NOTICE)
            self.assertEqual([(f["ref"], f["revision"], f["published"], f["stage"]) for f in report["files"]],
                             [("NIT-1", "Rev 0", "2026-12-02", "stored"), ("BOQ-1", "Rev 1", "2026-12-05", "stored"),
                              ("DRG-01", "Rev A", "2026-12-02", "stored"), ("DRG-21", "Rev B", "2026-12-03", "policy"),
                              ("DRG-22", "Rev A", "2026-12-03", "listing")])
            self.assertEqual(report["restricted"], ["DRG-21"])
            self.assertEqual(report["unlinked"], ["DRG-22"])
            self.assertEqual(report["missing"], [["L1", "ANX-4"]])
            self.assertEqual(report["outstanding"], ["DRG-21", "DRG-22"])
            self.assertEqual(report["label"], "incomplete")
            self.assertNotIn(F.DOCS + "l2/drg-21.pdf", transport.contacts)
            self.assertEqual(sorted(os.listdir(Path(root, "store"))), sorted(sha(b) for b in BODIES.values()))
            # Replay the untouched original: equal report digest, no new stored file or ledger record.
            again, transfers2, _, ledger2 = run_notice(root)
            self.assertEqual(digest(again), digest(report))
            self.assertEqual({t["written"] for t in transfers2.values()}, {False})
            self.assertEqual(len(ledger2.entries()), 1)
            # Rollback: disable download for DRG-01, drop its bytes, keep its approved listing reference.
            stored = {ref: t["sha256"] for ref, t in transfers.items()}
            self.assertEqual(P.disable_download(Path(root, "store"), stored, ["DRG-01"]), ["DRG-01"])
            rolled, _, _, _ = run_notice(root, revoked=("DRG-01",))
            self.assertEqual(rolled["restricted"], ["DRG-01", "DRG-21"])
            self.assertIn("DRG-01", [f["ref"] for f in rolled["files"]])
            self.assertNotIn(sha(BODIES["DRG-01"]), os.listdir(Path(root, "store")))


if __name__ == "__main__":
    unittest.main()
