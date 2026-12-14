"""R36 group 5 (change evidence): A, B and A-prime runs on synthetic diffs, orders and a replica order."""
import tempfile
import unittest

from v3.r36 import evidence as E
from v3.r36 import fixtures as F
from v3.r36.core import PrivateRecord, Queue, Rejected, digest

PRIOR = {"value": 250000, "locator": F.BASE + "nit/rd-46.pdf#page=4&clause=12"}
PROPOSED = {"value": 300000, "locator": F.BASE + "corrigenda/rd-46-c2.pdf#page=1&item=3"}
SIBLING = ("TND-1", "P1", "closing", {"value": "2026-12-15", "locator": F.BASE + "nit/rd-46.pdf#page=2"},
           {"value": "2026-12-21", "locator": F.BASE + "corrigenda/rd-46-c2.pdf#page=1&item=1"})


class TestR36_21(unittest.TestCase):
    """R36.21 A revised security amount shows both values with their respective document references."""

    def run_log(self, prior):
        log = E.DiffLog()
        log.record(*SIBLING)
        return log.record("TND-1", "P2", "security", prior, PROPOSED), log

    def test_a_original(self):
        row, log = self.run_log(PRIOR)
        self.assertEqual(row, {"tender": "TND-1", "lot": "P2", "field": "security", "prior": PRIOR,
                               "proposed": PROPOSED})
        self.assertEqual(sorted(log.rows), [("TND-1", "P1", "closing"), ("TND-1", "P2", "security")])

    def test_b_changed(self):
        log = E.DiffLog()
        sibling = log.record(*SIBLING)
        with self.assertRaises(Rejected) as refused:
            log.record("TND-1", "P2", "security", dict(PRIOR, locator=None), PROPOSED)
        self.assertEqual(refused.exception.reason, "missing_prior_locator")
        self.assertEqual(list(log.rows), [("TND-1", "P1", "closing")])
        self.assertEqual(log.rows[("TND-1", "P1", "closing")], sibling)
        with self.assertRaises(Rejected) as same:
            log.record("TND-1", "P2", "security", dict(PRIOR, locator=PROPOSED["locator"]), PROPOSED)
        self.assertEqual(same.exception.reason, "locators_not_independent")

    def test_a_replay(self):
        first, first_log = self.run_log(PRIOR)
        with self.assertRaises(Rejected):
            self.run_log(dict(PRIOR, locator=None))
        again, log = self.run_log(PRIOR)
        log.record("TND-1", "P2", "security", PRIOR, PROPOSED)
        self.assertEqual(digest([again, sorted(map(list, log.rows.items()))]),
                         digest([first, sorted(map(list, first_log.rows.items()))]))
        self.assertEqual(len(log.rows), 2)


def extension(**over):
    return dict({"id": "EXT-1", "authority": "AUTH-RD", "tender": "TND-1", "order_ref": "ORD/2026/118"}, **over)


class TestR36_22(unittest.TestCase):
    """R36.22 Each extension points to the issuing authority's order for the exact tender."""

    def test_a_original(self):
        self.assertEqual(E.link_order(extension(), F.orders()),
                         {"extension": "EXT-1", "order": "ORD-RD-118", "locator": F.BASE + "orders/rd-118.pdf#page=1"})

    def test_b_changed(self):
        with self.assertRaises(Rejected) as refused:
            E.link_order(extension(order_ref="ORD/2026/131"), F.orders())
        self.assertEqual(refused.exception.reason, "order_tender_mismatch")
        sibling = E.link_order(extension(id="EXT-4", tender="TND-4", order_ref="ORD/2026/131"), F.orders())
        self.assertEqual(sibling["order"], "ORD-RD-131")
        with self.assertRaises(Rejected) as absent:
            E.link_order(extension(authority="AUTH-WR"), F.orders())
        self.assertEqual(absent.exception.reason, "order_not_found")

    def test_a_replay(self):
        first = E.link_order(extension(), F.orders())
        with self.assertRaises(Rejected):
            E.link_order(extension(order_ref="ORD/2026/131"), F.orders())
        self.assertEqual(digest(E.link_order(extension(), F.orders())), digest(first))


LAYOUT = {"id": "REV-L1", "tender": "TND-1", "changes": {"font": ["Arial", "Noto Sans"], "page_order": ["1-2-3", "1-3-2"]}}
OTHER = {"id": "REV-W1", "tender": "TND-2", "changes": {"header": ["v1", "v2"]}}


class TestR36_23(unittest.TestCase):
    """R36.23 A layout correction produces no deadline alert, while a shortened cutoff does."""

    def run_rev(self, revision):
        alerts = Queue()
        return E.classify(revision, F.RULES, alerts), E.classify(OTHER, F.RULES, alerts), alerts

    def test_a_original(self):
        mine, other, alerts = self.run_rev(LAYOUT)
        self.assertEqual(mine, {"revision": "REV-L1", "class": "administrative", "material_fields": [],
                                "deadline": None, "alert": None})
        self.assertEqual(alerts.items, [])

    def test_b_changed(self):
        changes = dict(LAYOUT["changes"], closing=["21 December 2026 17:00", "21 December 2026 15:00"])
        mine, other, alerts = self.run_rev(dict(LAYOUT, changes=changes))
        self.assertEqual((mine["class"], mine["material_fields"], mine["deadline"]),
                         ("material", ["closing"], "shortened"))
        alert, = alerts.items
        self.assertEqual((alert["kind"], alert["before"], alert["after"], alert["id"]),
                         ("deadline_shortened", "2026-12-21T11:30:00Z", "2026-12-21T09:30:00Z", mine["alert"]))
        self.assertEqual(other, {"revision": "REV-W1", "class": "administrative", "material_fields": [],
                                 "deadline": None, "alert": None})
        E.classify(dict(LAYOUT, changes=changes), F.RULES, alerts)
        self.assertEqual(len(alerts.items), 1)

    def test_a_replay(self):
        first = self.run_rev(LAYOUT)
        self.run_rev(dict(LAYOUT, changes=dict(LAYOUT["changes"], closing=["21 Dec 2026 17:00", "21 Dec 2026 15:00"])))
        again = self.run_rev(LAYOUT)
        self.assertEqual(digest([again[0], again[1], again[2].items]), digest([first[0], first[1], first[2].items]))


class TestR36_24(unittest.TestCase):
    """R36.24 The pinned notice 46 comparison reproduces the signed extension to 21 December (replica only)."""

    def test_a_original(self):
        got = E.check_signed_extension(F.BSPTCL_46_REPLICA, F.BSPTCL_46_PIN, "21 December 2026", F.RULES)
        self.assertEqual((got["signed"], got["reconstructed"], got["passage"]),
                         ("2026-12-21", "2026-12-21", "extended up to 21.12.2026."))
        self.assertTrue(F.BSPTCL_46_REPLICA.startswith(b"SYNTHETIC REPLICA"))
        with self.assertRaises(Rejected) as refused:
            E.check_signed_extension(F.BSPTCL_46_REPLICA + b" ", F.BSPTCL_46_PIN, "21 December 2026", F.RULES)
        self.assertEqual(refused.exception.reason, "order_not_pinned")

    def test_b_changed(self):
        with self.assertRaises(Rejected) as refused:
            E.check_signed_extension(F.BSPTCL_46_REPLICA, F.BSPTCL_46_PIN, "20 December 2026", F.RULES)
        self.assertEqual((refused.exception.reason, refused.exception.detail),
                         ("extension_mismatch", {"signed": "2026-12-21", "reconstructed": "2026-12-20"}))
        self.assertEqual(E.sha(F.BSPTCL_46_REPLICA), F.BSPTCL_46_PIN)

    def test_a_replay(self):
        first = E.check_signed_extension(F.BSPTCL_46_REPLICA, F.BSPTCL_46_PIN, "21 December 2026", F.RULES)
        with self.assertRaises(Rejected):
            E.check_signed_extension(F.BSPTCL_46_REPLICA, F.BSPTCL_46_PIN, "20 December 2026", F.RULES)
        again = E.check_signed_extension(F.BSPTCL_46_REPLICA, F.BSPTCL_46_PIN, "21 December 2026", F.RULES)
        self.assertEqual(digest(again), digest(first))


CORR = {"issuer": "AUTH-RD", "tender": "TND-1", "official_id": "Corrigendum-2", "body": b"closing 21 December 2026"}
OTHER_CORR = {"issuer": "AUTH-WR", "tender": "TND-2", "official_id": "Corrigendum-1", "body": b"site visit revised"}


class TestR36_25(unittest.TestCase):
    """R36.25 Repeated observations of one official corrigendum generate a single recorded change."""

    def run_log(self, extra_url=None):
        log = E.CorrectionLog()
        log.upsert(OTHER_CORR, F.BASE + "wr/list", "2026-12-13T09:00:00Z")
        out = [log.upsert(CORR, F.BASE + "rd/list", "2026-12-14T09:00:00Z")]
        if extra_url:
            out.append(log.upsert(CORR, extra_url, "2026-12-14T09:30:00Z"))
        return out, log

    def test_a_original(self):
        (got,), log = self.run_log()
        self.assertEqual((got["new_change"], got["new_observation"]), (True, True))
        self.assertEqual(log.counts(), {"changes": 2, "observations": 2})

    def test_b_changed(self):
        (first, second), log = self.run_log(F.BUYER + "rd/notices")
        self.assertEqual(second["change"], first["change"])
        self.assertEqual((second["new_change"], second["new_observation"]), (False, True))
        self.assertEqual(log.counts(), {"changes": 2, "observations": 3})
        self.assertEqual(log.observations(first["change"]),
                         [[F.BASE + "rd/list", "2026-12-14T09:00:00Z"], [F.BUYER + "rd/notices", "2026-12-14T09:30:00Z"]])
        other = log.upsert(OTHER_CORR, F.BASE + "wr/list", "2026-12-13T09:00:00Z")
        self.assertEqual(len(log.observations(other["change"])), 1)
        with self.assertRaises(Rejected) as refused:
            log.upsert(dict(CORR, body=b"closing 22 December 2026"), F.BASE + "rd/list", "2026-12-15T09:00:00Z")
        self.assertEqual(refused.exception.reason, "same_identity_different_content")

    def test_a_replay(self):
        first, first_log = self.run_log()
        self.run_log(F.BUYER + "rd/notices")
        again, log = self.run_log()
        repeat = log.upsert(CORR, F.BASE + "rd/list", "2026-12-14T09:00:00Z")
        self.assertEqual(digest(again), digest(first))
        self.assertEqual((repeat["new_change"], repeat["new_observation"]), (False, False))
        self.assertEqual(log.counts(), first_log.counts())


def proposals():
    return [
        {"id": "PR-1", "tender": "TND-1", "lot": "P2", "field": "security", "prior": PRIOR, "proposed": PROPOSED,
         "extension": extension()},
        {"id": "PR-2", "tender": "TND-1", "lot": "P3", "field": "closing",
         "prior": {"value": "2026-12-15", "locator": None},
         "proposed": {"value": "2026-12-28", "locator": F.BUYER + "rd/listing#row=4"}, "extension": extension(id="EXT-2")},
        {"id": "PR-3", "tender": "TND-1", "lot": "P4", "field": "security", "prior": PRIOR, "proposed": PROPOSED,
         "extension": extension(id="EXT-3", order_ref="ORD/2026/131")},
    ]


class TestGroupR36_5(unittest.TestCase):
    """R36-5 An unsupported field difference cannot trigger a public claim."""

    def scenario(self, root, log, claims, held):
        E.public_claims(proposals(), F.orders(), log, claims, held)
        record = PrivateRecord(root)
        wrote = [record.write("diff-r36-5", {"rows": sorted(map(list, log.rows.items()))}),
                 record.write("review-r36-5", {"held": held.items, "claims": [c["id"] for c in claims.items],
                                               "synthetic": True})]
        return wrote

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            log, claims, held = E.DiffLog(), Queue(), Queue()
            wrote = self.scenario(root, log, claims, held)
            self.assertEqual([(c["proposal"], c["lot"], c["order"]["order"]) for c in claims.items],
                             [("PR-1", "P2", "ORD-RD-118")])
            self.assertEqual([(h["proposal"], h["reason"]) for h in held.items],
                             [("PR-2", "missing_prior_locator"), ("PR-3", "order_tender_mismatch")])
            self.assertEqual(list(log.rows), [("TND-1", "P2", "security")])
            self.assertEqual(wrote, [True, True])
            snapshot = digest([claims.items, held.items, sorted(map(list, log.rows.items()))])
            # Replay the original unchanged: no duplicate claim, held item or private record.
            again = self.scenario(root, log, claims, held)
            self.assertEqual(again, [False, False])
            self.assertEqual(digest([claims.items, held.items, sorted(map(list, log.rows.items()))]), snapshot)


if __name__ == "__main__":
    unittest.main()
