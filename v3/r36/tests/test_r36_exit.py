"""R36 exit (offline stand-in): trace a synthetic replica corrigendum from its designated channel to one lot."""
import tempfile
import unittest

from v3.r36 import association as S
from v3.r36 import channels as C
from v3.r36 import detection as D
from v3.r36 import evidence as E
from v3.r36 import fixtures as F
from v3.r36 import order as O
from v3.r36.core import PrivateRecord, Queue, digest

CORRIGENDUM = {"id": "COR-RD-46-2", "official_id": "Corrigendum-2", "authority": "AUTH-RD", "authority_verified": True,
               "tender_no": "RD/NIT-46/2026-27", "short": "NIT-46", "year": "2026-27", "seq": 1, "tender": "TND-1",
               "issued": "12 December 2026", "scope": "Package 3", "field": "closing", "value": "2026-12-21T09:30:00Z",
               "body": b"Corrigendum-2: Package 3 closing extended to 21 December 2026 15:00 (synthetic)"}
EVENT = {"id": "EV-COR-2", "channel": "portal_alert", "tender": "TND-1", "clause": "4.1",
         "text": "Corrigendum-2 posted on the corrigendum list"}


class State:
    """R36-exit Fresh local state for one offline run (no delivery, no network)."""

    def __init__(self, root):
        self.registry = S.Registry(F.tenders())
        self.queue, self.alerts, self.review = Queue(), Queue(), Queue()
        self.links, self.log, self.diffs = S.CorrectionLinks(), E.CorrectionLog(), E.DiffLog()
        self.seq, self.pages = O.Sequencer(), D.TenderRecords(F.RULES)
        self.record = PrivateRecord(root)


def run(state, history=True):
    index = C.index_routes(F.rfp(), F.routes())
    checks = C.required_checks(index, {"R-LIST", "R-EPROC", "R-BOARD", "R-BUYER"})
    gaps = C.route_gaps(F.expected_routes(), F.access(), F.observations())
    C.channel_queue([EVENT], state.queue)
    target = S.ScopedIndex(state.registry.tenders.values()).resolve(CORRIGENDUM)
    linked = S.link_by_key(CORRIGENDUM, state.registry)
    observed = [state.log.upsert({"issuer": "AUTH-RD", "tender": target, "official_id": "Corrigendum-2",
                                  "body": CORRIGENDUM["body"]}, url, at)
                for url, at in ((F.BASE + "corrigenda", "2026-12-14T09:00:00Z"),
                                (F.BUYER + "tenders", "2026-12-14T09:20:00Z"))]
    order = E.link_order({"id": "EXT-46-2", "authority": "AUTH-RD", "tender": target, "order_ref": "ORD/2026/118"},
                         F.orders())
    released = state.seq.receive(CORRIGENDUM)
    if observed[0]["new_change"]:  # apply once per official correction identity
        before = state.registry.tenders[target]["lots"]["P3"]["closing"]
        S.apply_lot_change(state.registry.tenders[target], CORRIGENDUM)
        state.diffs.record(target, "P3", "closing",
                           {"value": before, "locator": F.BASE + "nit/rd-46.pdf#page=2&lot=P3"},
                           {"value": CORRIGENDUM["value"], "locator": order["locator"]})
    lots = S.lot_targets(CORRIGENDUM["scope"], state.registry.tenders[target])
    links = state.links.record(CORRIGENDUM["id"], target, lots)
    diff = state.diffs.rows[(target, "P3", "closing")]
    ingested = O.ingest(CORRIGENDUM, "2026-12-14T09:00:00Z", F.RULES)
    kind = E.classify({"id": "REV-46-2", "tender": target, "changes": {"closing": [
        "15 December 2026 17:00", "21 December 2026 15:00"]}}, F.RULES, state.alerts)
    revised = None
    if history:
        state.pages.observe(F.capture(closing="15 December 2026"))
        revised = state.pages.observe(F.capture(closing="21 December 2026"))
    # Cosmetic page change: banner rotation and a reformatted (equal) date on the next capture.
    cosmetic = state.pages.observe(F.capture(banner="banner-winter.jpg", closing="21 Dec 2026",
                                             rendered_at="2026-12-15T10:00:00Z"))
    # Rollback rule: an unverified association pauses; earlier public revisions stay.
    paused = S.associate({"id": "COR-UNK-46", "short": "NIT-46", "year": "2026-27"}, state.registry, state.review)
    report = {"checks": checks["corrigendum"], "gaps": gaps["TND-1"], "target": target, "linked": linked,
              "lots": lots, "links": links, "released": released, "ingested": ingested, "order": order,
              "diff": diff, "class": kind, "observed": observed, "revised": revised, "cosmetic": cosmetic,
              "paused": paused}
    wrote = [state.record.write("diff-r36-exit", {"diff": diff, "class": kind, "lots": lots}),
             state.record.write("review-r36-exit", {"review": state.review.items, "queue": state.queue.items,
                                                    "synthetic": True})]
    return report, wrote


class TestExitR36(unittest.TestCase):
    """R36-exit A replica corrigendum reaches TND-1 package 3 only; a cosmetic page change raises no alert."""

    def test_exit(self):
        with tempfile.TemporaryDirectory() as root:
            state = State(root)
            report, wrote = run(state)
            self.assertEqual((report["checks"]["required"], report["checks"]["checked"]), ("R-EPROC", True))
            self.assertTrue(report["gaps"]["complete"])
            self.assertEqual([(i["tender"], i["source"]) for i in state.queue.items], [("TND-1", "EV-COR-2")])
            self.assertEqual((report["target"], report["linked"], report["lots"]), ("TND-1", "TND-1", ["P3"]))
            lots = state.registry.tenders["TND-1"]["lots"]
            self.assertEqual({k: v["closing"] for k, v in lots.items()},
                             {"P1": "2026-12-15T11:30:00Z", "P2": "2026-12-15T11:30:00Z",
                              "P3": "2026-12-21T09:30:00Z", "P4": "2026-12-15T11:30:00Z"})
            self.assertEqual(state.registry.tenders["TND-3"]["lots"]["P3"]["closing"], "2026-12-15T11:30:00Z")
            self.assertEqual(state.registry.tenders["TND-3"]["corrections"], [])
            self.assertEqual(report["links"], {"correction": "COR-RD-46-2", "rows": 1, "packages": ["P3"]})
            self.assertEqual((report["released"], report["ingested"]["lag_days"]), (["COR-RD-46-2"], 2))
            self.assertEqual(report["order"]["order"], "ORD-RD-118")
            self.assertEqual((report["class"]["class"], report["class"]["deadline"]), ("material", "extended"))
            self.assertEqual([a["kind"] for a in state.alerts.items], ["deadline_extended"])
            self.assertEqual(state.log.counts(), {"changes": 1, "observations": 2})
            self.assertEqual(report["revised"]["version"], 2)
            self.assertIsNone(report["cosmetic"])
            self.assertEqual([a["version"] for a in state.pages.alerts], [2])
            self.assertEqual([v["version"] for v in state.pages.versions["TND-1"]], [1, 2])
            self.assertIsNone(report["paused"]["linked"])
            self.assertEqual([c["tender"] for c in state.review.items[0]["candidates"]], ["TND-1", "TND-3"])
            self.assertEqual(wrote, [True, True])

            # A-prime: untouched replay on the same state adds nothing; on fresh state the digest is equal.
            again, wrote_again = run(state, history=False)
            self.assertEqual((again["released"], again["observed"][0]["new_change"], again["cosmetic"]), ([], False, None))
            self.assertEqual(again["diff"], report["diff"])
            self.assertEqual(wrote_again, [False, False])
            self.assertEqual((len(state.alerts.items), len(state.pages.alerts), len(state.queue.items),
                              len(state.review.items)), (1, 1, 1, 1))
            self.assertEqual(state.log.counts(), {"changes": 1, "observations": 2})
            self.assertEqual(state.registry.tenders["TND-1"]["corrections"], ["COR-RD-46-2"])
            with tempfile.TemporaryDirectory() as other:
                fresh, _ = run(State(other))
            self.assertEqual(digest(fresh), digest(report))


if __name__ == "__main__":
    unittest.main()
