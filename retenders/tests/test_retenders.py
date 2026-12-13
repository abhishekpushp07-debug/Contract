"""Exercise the caller contract independently of the ordered replay examples."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest

from identity.model import encode
from rounds.fixtures import resolution
from retenders import link_successor, verify_lineage
from retenders.cli import CASES, REPORT, main
from retenders.fixtures import fixture, invitation
from retenders.proofs import prove


CLAUSE = "Replaces J07 | RP-07 | 2026-27 | 2nd call | Package 02 -> Package 2"


def road(*, clause=CLAUSE, closing="2026-06-22T12:00", wording="Fourth round",
         new_terms=None, old_terms=None, **scope):
    terms = dict(deadline=closing, emd=6500, **(old_terms or {}))
    prior = invitation("J07", "RP-07", "2nd call", {"02": terms},
                       issued="2026-06-01", fee=120)
    fresh = invitation("J15", "RP-15", wording,
                       {"2": dict(deadline="2026-08-12T15:00", **(new_terms or {}))},
                       issued="2026-07-01", lineage=clause, **scope)
    return dict(current="J15", invitations=[fresh, prior], orders=[],
                as_of="2026-07-06T09:00", known_at="2026-07-07T09:00:00Z")


class Lineage(unittest.TestCase):
    def test_renamed_call_preserves_both_lookups_and_unknowns(self):
        panel = road()
        frozen = deepcopy(panel)
        report = link_successor(panel)
        self.assertEqual(panel, frozen)
        verify_lineage(panel, report)
        old, new = [report["records"][k] for k in ("J07", "J15")]
        self.assertEqual(new["call_index"], 4)
        self.assertNotEqual(old["tender_id"], new["tender_id"])
        self.assertEqual(old["successors"][0]["edge"], new["predecessors"][0]["edge"])
        self.assertEqual([old["successors"][0]["lot"], new["predecessors"][0]["lot"]], ["2", "02"])
        self.assertEqual([old["fee_inr"], new["fee_inr"]], [120, None])
        self.assertIsNone(new["lots"]["2"]["emd_inr"])
        self.assertIsNone(report["audit"]["precision_percent"])
        self.assertFalse(any(report[k] for k in ("download_allowed", "publication_allowed",
                                                 "notification_allowed", "fetch_allowed")))
        new["fee_inr"] = 120
        with self.assertRaisesRegex(ValueError, "differs"):
            verify_lineage(panel, report)
        self.assertEqual(panel, frozen)

    def test_scope_and_inexact_identity_never_authorize(self):
        for kwargs, reason in [
            (dict(tenant="foreign"), "different_authority"),
            (dict(source="foreign"), "different_authority"),
            (dict(buyer="foreign"), "different_authority"),
            (dict(division="West"), "different_division"),
            (dict(district=None), "missing_district"),
            (dict(division=None), "missing_division"),
            (dict(division="north"), "different_division"),
            (dict(old_terms=dict(worksites=["A"]), new_terms=dict(worksites=["B"])),
             "different_worksites"),
            (dict(clause=CLAUSE.replace("RP-07", "RP-7")), "different_prior_identity"),
            (dict(clause=CLAUSE.replace("2026-27", "2025-26")), "different_prior_identity"),
            (dict(clause=CLAUSE.replace("Package 02", "Package 2")), "different_prior_lot"),
            (dict(clause=CLAUSE.replace("Package 02", "Lot 02")), "different_prior_lot"),
            (dict(wording="1st call"), "unproven_call_sequence"),
            (dict(wording="Date extension"), "unproven_call_sequence"),
            (dict(wording="11st call"), "unproven_call_sequence"),
            (dict(closing="2026-07-01T01:00"), "prior_closure_unproven"),
        ]:
            with self.subTest(kwargs=kwargs):
                result = link_successor(road(**kwargs))
                self.assertEqual(result["review_queue"][0]["reason"], reason)
                self.assertEqual(result["edges"] + result["alerts"], [])

    def test_reversed_or_late_closure_cannot_support_a_rebid(self):
        panel = road(closing="2026-07-18T11:00")
        prior = panel["invitations"][1]
        stop = resolution(prior, issued="2026-06-25", effective="2026-06-26", seen="2026-06-27")
        panel["orders"] = [stop]
        self.assertEqual(len(link_successor(panel)["edges"]), 1)
        panel["orders"].append(resolution(prior, number="undo", action="Revoke cancellation STOP",
                                          issued="2026-06-27", effective="2026-06-28", seen="2026-06-29"))
        self.assertFalse(link_successor(panel)["edges"])
        panel["orders"] = [resolution(prior, issued="2026-07-02", effective="2026-07-02",
                                      seen="2026-07-03")]
        self.assertFalse(link_successor(panel)["edges"])
        panel["orders"][0]["text"] += "\nReason: Missing from source"
        with self.assertRaisesRegex(ValueError, "receipt"):
            link_successor(panel)

    def test_explicit_multiple_registers_merge(self):
        other = invitation("J08", "RP-08", "First call", {"1": dict(deadline="2026-06-24T11:00")},
                           issued="2026-06-02")
        panel = road(clause=CLAUSE + " || Replaces J08 | RP-08 | 2026-27 | First call | Package 1 -> Package 2")
        panel["invitations"].append(other)
        report = link_successor(panel)
        links = report["records"]["J15"]["predecessors"]
        self.assertEqual([(v["portal_id"], v["lot"]) for v in links], [("J07", "02"), ("J08", "1")])
        self.assertEqual(len(report["alerts"]), 1)

    def test_no_conversion_or_silent_rounding(self):
        first = dict(extra=dict(item="clay", unit="kg", quantity="120"))
        for unit, delta in (("kg", -10), ("tonne", None)):
            second = dict(extra=dict(item="clay", unit=unit, quantity="110"))
            result = link_successor(road(old_terms=first, new_terms=second, fee=0))
            measured = result["edges"][0]["quantity_delta"]
            self.assertEqual(measured["change"] if measured else None, delta)
            self.assertEqual(result["records"]["J15"]["fee_inr"], 0)

    def test_unqualified_or_unbound_registers(self):
        for panel in [road(clause=CLAUSE + "; Package 02 -> Package 2"),
                      road(clause=CLAUSE.replace("J07", "J15")),
                      road(clause=CLAUSE.replace(" -> Package 2", " -> Package 02")),
                      road(clause=CLAUSE + " || " + CLAUSE), road(division="unknown"),
                      road(closing="2026-05-01T12:00"), dict(road(), lookup="missing"),
                      dict(road(), known_at="2026-06-23T08:00:00Z"), dict(road(), live=True),
                      dict(road(), invitations=[{}] * 17), dict(road(), ignored="x" * 4194304)]:
            with self.assertRaises(ValueError):
                link_successor(panel)

    def test_detached_source_evidence_and_document(self):
        panel = road()
        panel["invitations"][0]["events"][0]["add"][0]["emd"] = 300
        with self.assertRaisesRegex(ValueError, "Schedule digest"):
            link_successor(panel)
        panel = road()
        panel["invitations"][0]["delivery"]["observation"]["fields"][-1]["raw"] = "unbound text"
        with self.assertRaisesRegex(ValueError, "capture"):
            link_successor(panel)
        panel = fixture(12)
        panel["files"]["T9"] = panel["files"]["T8"]
        with self.assertRaisesRegex(ValueError, "digest"):
            link_successor(panel)

    def test_mirrors_cannot_override_register(self):
        panel = fixture(25)
        panel["syndication"].append(deepcopy(panel["syndication"][0]))
        report = link_successor(panel)
        self.assertEqual(len(report["alerts"][0]["observations"]), 3)
        panel["syndication"][0]["profile"]["buyer"] = "another"
        with self.assertRaises(ValueError):
            link_successor(panel)

    def test_audit_and_reversal_evidence(self):
        panel = road()
        edge = link_successor(panel)["edges"][0]
        review = dict(edge=edge["id"], action="audit", operator="review7", correct=False,
                      citation="Schedule row 4", at="2026-07-04T09:00:00Z")
        panel["reviews"] = [review]
        result = link_successor(panel)
        self.assertEqual(result["audit"]["precision_percent"], 0)
        self.assertFalse(result["alerts"])
        for bad in [dict(review, at="2026-07-01T08:00:00Z"), dict(review, at="2026-07-11T09:00:00Z"),
                    dict(review, correct=1), dict(review, edge="unbound"), dict(review, citation="")]:
            with self.assertRaises(ValueError):
                link_successor(dict(panel, reviews=[bad]))
        with self.assertRaises(ValueError):
            link_successor(dict(panel, reviews=[review, review]))
        revoke = dict(review, action="revoke", citation="Clerk confirmed a different section")
        del revoke["correct"]
        panel["reviews"].append(revoke)
        report = link_successor(panel)
        self.assertEqual([v["action"] for v in report["history"]], ["verify", "audit", "revoke"])
        self.assertFalse(report["records"]["J07"]["successors"] + report["records"]["J15"]["predecessors"])
        with self.assertRaisesRegex(ValueError, "stale"):
            link_successor(dict(road(fee=150), reviews=[revoke]))

    def test_closed_successor_has_no_alert(self):
        result = link_successor(dict(road(), as_of="2026-08-12T15:00"))
        self.assertFalse(result["alerts"])
        self.assertEqual(result["classification"], "rebid")

    def test_original_order_controls_and_replay(self):
        self.assertEqual(CASES["C066.21"], (21, 22))
        self.assertEqual(CASES["C066.25"], (26,))
        for n in range(1, 27):
            with self.subTest(n=n):
                proof = prove(n)
                self.assertEqual(proof["pocket"], f"C066.{n - (n > 21):02}")
                self.assertIn("Incorrect ", proof["mutation_detected"])
                self.assertEqual(sha256(encode(proof["fixture"]).encode()).hexdigest(), proof["input_sha256"])

    def test_bounded_cli_and_exclusive_output(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            path = Path(tmp)
            source = path / "panel.json"
            output = path / "results"
            args = ["retenders", "link-successor", "--input", str(source), "--out", str(output)]
            source.write_text(encode(road()))
            self.assertEqual(main(args), 0)
            before = (output / REPORT).read_bytes()
            self.assertEqual(json.loads(before), link_successor(road()))
            self.assertEqual(main(args), 1)
            self.assertEqual((output / REPORT).read_bytes(), before)
            args[-1] = str(path / "another")
            source.write_text('{"current":"J15",' + encode(road())[1:])
            self.assertEqual(main(args), 1)
            source.unlink()
            source.symlink_to(output / REPORT)
            self.assertEqual(main(args), 1)
            source.unlink()
            source.write_text(encode(road()))
            Path(args[-1]).symlink_to(output, target_is_directory=True)
            self.assertEqual(main(args), 1)
