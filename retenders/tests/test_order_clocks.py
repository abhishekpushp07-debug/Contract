"""Regression tests for the shared rounds chronology used by procurement lineage."""
from copy import deepcopy
import unittest

from rounds import trace
from rounds.fixtures import resolution
from retenders import link_successor
from retenders.fixtures import invitation


def earlier(tenant="harbor"):
    return invitation("A044", "NIT-44", "First call",
                      {"F": dict(deadline="2026-10-25T09:00")},
                      tenant=tenant, issued="2026-08-05")


def panel():
    original = earlier()
    fresh = invitation("A052", "NIT-52", "Second call",
                       {"F": dict(deadline="2026-10-31T14:00")}, tenant="harbor",
                       issued="2026-09-01",
                       lineage="Replaces A044 | NIT-44 | 2026-27 | First call | Package F -> Package F")
    return dict(current="A052", invitations=[original, fresh], orders=[],
                as_of="2026-09-06T10:00", known_at="2026-09-06T12:00:00Z")


def stop(original, *, seen="2026-08-25", **extra):
    return resolution(original, issued="2026-08-25", effective="2026-08-26T11:00",
                      seen=seen, **extra)


def original_lot(request):
    report = trace({k: request[k] for k in ("orders", "invitations", "as_of", "known_at")})
    return next(r["lots"]["F"] for r in report["rounds"] if r["round"] == "First call")


class OrderClocks(unittest.TestCase):
    def test_open_until_valid_termination(self):
        data = panel()
        prior = data["invitations"][0]
        self.assertFalse(link_successor(data)["edges"])
        for action in ("Cancel entire NIT", "Cancel only Package F",
                       "Administrative withdrawal of entire NIT"):
            with self.subTest(action=action):
                data["orders"] = [stop(prior, action=action, seen="2026-07-10")]
                with self.assertRaisesRegex(ValueError, "receipt predates issuance"):
                    link_successor(data)
                data["orders"] = [stop(prior, action=action)]
                result = link_successor(data)
                self.assertEqual(len(result["edges"]), 1)
                self.assertEqual(len(result["alerts"]), 1)

    def test_prior_utc_day_at_indian_midnight(self):
        data = panel()
        prior = data["invitations"][0]
        item = stop(prior, published="2026-08-24T18:30:00Z")
        item["receipt"]["observed_at"] = "2026-08-24T18:30:00Z"
        data["orders"] = [item]
        self.assertEqual(link_successor(data)["records"]["A044"]["lots"]["F"]["status"], "cancelled")
        item["receipt"]["observed_at"] = "2026-08-24T18:29:59Z"
        with self.assertRaisesRegex(ValueError, "receipt predates issuance"):
            link_successor(data)
        data["orders"] = [stop(prior, published="2026-08-24T18:29:59Z")]
        with self.assertRaisesRegex(ValueError, "publication predates issuance"):
            link_successor(data)
        data["orders"] = [stop(prior, published="2026-08-25T09:00:01Z")]
        with self.assertRaisesRegex(ValueError, "Premature receipt"):
            link_successor(data)

    def test_each_observation_checked_regardless_of_order(self):
        data = panel()
        valid = stop(data["invitations"][0])
        bad = deepcopy(valid)
        bad["receipt"]["observed_at"] = "2026-08-24T18:29:59Z"
        for captures in ([bad, valid], [valid, bad]):
            with self.assertRaisesRegex(ValueError, "receipt predates issuance"):
                link_successor(dict(data, orders=captures))
        bad["processed_at"] = "2026-09-06T12:00:01Z"
        data["orders"] = [valid, bad]
        self.assertEqual(len(link_successor(data)["edges"]), 1)
        data["known_at"] = bad["processed_at"]
        with self.assertRaisesRegex(ValueError, "receipt predates issuance"):
            link_successor(data)

    def test_reversal_obeys_own_issue_clock(self):
        data = panel()
        prior = data["invitations"][0]
        reverse = resolution(prior, number="UNDO", action="Revoke cancellation STOP",
                             issued="2026-08-27", effective="2026-08-28", seen="2026-08-26")
        data["orders"] = [stop(prior), reverse]
        with self.assertRaisesRegex(ValueError, "receipt predates issuance"):
            link_successor(data)
        reverse["receipt"]["observed_at"] = "2026-08-26T18:30:00Z"
        reverse["processed_at"] = "2026-08-26T18:31:00Z"
        report = link_successor(data)
        self.assertEqual(report["edges"] + report["alerts"], [])
        self.assertEqual(report["records"]["A044"]["lots"]["F"]["status"], "open")

    def test_effective_time_and_evidence_time_are_independent(self):
        data = panel()
        data["orders"] = [stop(data["invitations"][0])]
        data.update(as_of="2026-08-26T10:59:59", known_at="2026-08-25T11:00:00Z")
        self.assertTrue(original_lot(data)["active"])
        data["as_of"] = "2026-08-26T11:00"
        self.assertEqual(original_lot(data)["status"], "cancelled")
        data["known_at"] = "2026-08-25T10:59:59Z"
        self.assertTrue(original_lot(data)["active"])

    def test_same_tender_id_in_different_tenant_does_not_authorize_order(self):
        data = panel()
        alien = stop(earlier("inland"))
        source = data["invitations"][0]["events"][0]["scope"]
        self.assertEqual(source["tender_id"], alien["scope"]["tender_id"])
        self.assertNotEqual(source["source_key"], alien["scope"]["source_key"])
        with self.assertRaisesRegex(ValueError, "Unrelated order"):
            link_successor(dict(data, orders=[alien]))
