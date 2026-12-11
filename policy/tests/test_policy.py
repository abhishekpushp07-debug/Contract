from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from policy import evaluate
from policy.checks import corrupt, prove, verify
from policy.cli import case_numbers, main
from policy.examples import buyer, fixture, notice, reference, source, stamp


def first(request):
    return evaluate(request)["reports"]["v1"]


class Acceptance(unittest.TestCase):
    def test_every_original_case_and_its_mutation(self):
        for index in range(1, 27):
            with self.subTest(case=index):
                proof = prove(index)
                self.assertEqual(proof["result"], "pass")
                self.assertIn(index, case_numbers(proof["pocket"]))
                with self.assertRaises(AssertionError):
                    verify(index, corrupt(index, proof["decision"]))

    def test_25_pockets_in_original_receipt_order(self):
        order = [j for i in range(1, 26) for j in case_numbers(f"C001.{i:02}")]
        self.assertEqual(order, list(range(1, 27)))
        self.assertEqual(case_numbers("C001.10"), (10, 11))
        for bad in ("C001.26", "P001.00", "P002.01", "../P001.01"):
            with self.assertRaises(ValueError):
                case_numbers(bad)

    def test_replay_and_duplicate_mirror(self):
        panel = fixture(25)
        panel["sample"] = reference(panel["observations"])
        result = first(panel)
        self.assertEqual(result["sample"]["denominator"], 1)
        self.assertEqual(result["sample"]["matched"], 1)
        self.assertEqual(result["counts"]["lots"], 2)
        panel["observations"].reverse()
        panel["observations"] += deepcopy(panel["observations"])
        self.assertEqual(first(panel), result)
        result["counts"]["opportunities"] += 1
        with self.assertRaises(AssertionError):
            verify(25, {"reports": {"v1": result}})

    def test_authorities_with_and_without_results(self):
        panel = fixture(9)
        panel["authorities"].append(deepcopy(panel["authorities"][1]))
        panel["observations"].append(notice("late", published_at=stamp("08-02")))
        result = first(panel)
        self.assertEqual(result["by_buyer"], {"railways": 0, "east": 1, "west": 0})
        self.assertEqual(result["excluded"]["late"], "outside_window")

    def test_replayed_mutations_change_the_actual_projection(self):
        historical = corrupt(7, evaluate(fixture(7)))
        self.assertEqual(historical["reports"]["v1"]["counts"]["opportunities"], 1)
        duplicate = corrupt(9, evaluate(fixture(9)))
        self.assertEqual(len(duplicate["authorities"]), 4)
        unscoped = corrupt(10, evaluate(fixture(10)))
        self.assertEqual(unscoped["reports"]["v1"]["by_buyer"], {"roads": 0, "sibling": 1})

    def test_two_buyers_can_share_a_reference_and_regional_alias(self):
        panel = fixture(10)
        panel["authorities"].append(buyer("other", "state/Goa", aliases=["PWD Division 1"]))
        panel["sources"].append(source("other-route", "other"))
        panel["observations"].append(notice("copy", source="other-route", procurement="N1"))
        self.assertEqual(first(panel)["by_buyer"], {"roads": 1, "other": 1})
        verify(10, evaluate(panel))

    def test_all_public_sectors_and_unlisted_types(self):
        panel = fixture(3)
        sectors = ["mining", "rail", "defence", "infrastructure", "other"]
        panel["observations"] = [notice(s, category="special tender", sectors=[s]) for s in sectors]
        result = evaluate(panel)
        self.assertEqual(result["reports"]["v1"]["counts"]["opportunities"], len(sectors))
        self.assertEqual(result["national_coverage"], "unverified")

    def test_mirror_requires_retrieval_and_reuse_evidence(self):
        for change in (dict(grant=None), dict(receipt=None), dict(reuse="link_only"),
                       dict(accessible=False)):
            panel = fixture(16)
            panel["observations"][0]["files"][0].update(change)
            self.assertEqual(first(panel)["counts"]["mirrored"], 0)

    def test_window_uses_issuer_time_and_explicit_offsets(self):
        panel = fixture(7)
        panel["observations"] = [
            notice("first", published_at="2026-06-30T18:30:00Z"),
            notice("last", published_at="2026-07-31T18:30:00Z"),
            notice("unknown", published_at=None),
            notice("draft", visibility="draft", published_at=None),
        ]
        result = first(panel)
        self.assertEqual(result["counts"]["opportunities"], 1)
        self.assertEqual(result["excluded"], {"last": "outside_window",
                                              "unknown": "publication_unknown", "draft": "draft"})

    def test_clock_skew_and_orphan_amendment(self):
        panel = fixture(6)
        panel["observations"][0]["observed_at"] = stamp("07-06")
        opp = first(panel)["opportunities"][0]
        self.assertTrue(opp["clock_conflict"])
        self.assertIsNone(opp["delay_minutes"])
        panel["observations"].pop(0)
        self.assertEqual(first(panel)["counts"]["opportunities"], 0)
        self.assertEqual(first(panel)["excluded"]["A2"], "no_eligible_invitation")

    def test_rollback_reproduces_prior_revision(self):
        panel = fixture(22)
        original = deepcopy(panel)
        both = evaluate(panel)
        self.assertEqual(panel, original)
        panel["revisions"].pop()
        self.assertEqual(first(panel), both["reports"]["v1"])

    def test_review_authorizes_only_the_declared_sample(self):
        panel = fixture(26)
        panel["revisions"][0]["review_evidence"] = "review-7"
        self.assertTrue(first(panel)["approval"]["publishable"])
        self.assertEqual(evaluate(panel)["national_coverage"], "unverified")
        panel["sources"][0].pop("checked_at")
        self.assertFalse(first(panel)["approval"]["publishable"])
        panel.pop("sample")
        self.assertNotIn("recall", first(panel)["sample"])

    def test_owner_cannot_review_or_extend_an_approved_source_panel(self):
        panel = fixture(26)
        revision = panel["revisions"][0]
        self.assertFalse(first(panel)["approval"]["publishable"])
        revision["review_evidence"] = "review-7"
        revision["reviewer"] = "PANEL   Steward"
        self.assertIn("self_review", first(panel)["approval"]["blockers"])
        revision["reviewer"] = "Independent reviewer"
        self.assertEqual(first(panel)["approval"]["approved_source_ids"], ["portal"])
        panel["sources"].append(source("other"))
        self.assertIn("source_scope_mismatch", first(panel)["approval"]["blockers"])
        revision["reviewed_sources"].append("other")
        self.assertIn("sample_scope_mismatch", first(panel)["approval"]["blockers"])
        self.assertEqual(first(panel)["approval"]["approved_source_ids"], [])

    def quiet_panel(self):
        panel = fixture(26)
        rev = panel["revisions"][0]
        rev.update(review_evidence="review-7", reviewed_sources=["portal", "quiet"])
        panel["authorities"].append(buyer("village"))
        panel["sources"].append(source("quiet", "village"))
        audit = dict(source="quiet", start=rev["start"], end=rev["end"], evidence="audit-quiet")
        panel["sample"]["quiet"] = [audit]
        return panel

    def test_observed_invitation_blocks_quiet_audit_approval(self):
        panel = self.quiet_panel()
        panel["observations"].append(notice("Q1", source="quiet"))
        result = first(panel)
        self.assertEqual(result["by_buyer"]["village"], 1)
        self.assertFalse(result["approval"]["publishable"])
        self.assertIn("quiet_source_conflict", result["approval"]["blockers"])
        self.assertEqual(result["approval"]["approved_source_ids"], [])
        self.assertEqual(result["sample"]["quiet_conflict_sources"], ["quiet"])
        self.assertNotIn("recall", result["sample"])
        panel["observations"][-1]["visibility"] = "private"
        self.assertTrue(first(panel)["approval"]["publishable"])
        panel["observations"][-1].update(visibility="public", published_at=stamp("06-30"))
        self.assertTrue(first(panel)["approval"]["publishable"])

    def test_quiet_sources_need_a_dated_independent_check(self):
        panel = self.quiet_panel()
        audit = panel["sample"]["quiet"][0]
        self.assertTrue(first(panel)["approval"]["publishable"])
        self.assertEqual(first(panel)["by_buyer"]["village"], 0)
        self.assertEqual(first(panel)["sample"]["denominator"], 1)
        audit["start"] = stamp("07-02")
        self.assertFalse(first(panel)["approval"]["publishable"])
        panel["sample"]["members"].clear()
        self.assertNotIn("recall", first(panel)["sample"])

    def test_invalid_inputs_fail_closed(self):
        for update in ({"published_at": "2026-07-07T09:00:00"}, {"observed_at": None},
                       {"source": "unknown"}, {"unexpected": "request"},
                       {"files": [dict(id="x", official_url="javascript:void(0)", accessible=True)]}):
            panel = fixture(17)
            panel["observations"][0].update(update)
            with self.assertRaises(ValueError):
                evaluate(panel)
        panel = fixture(17)
        panel["observations"].append(notice("N1", visibility="private"))
        with self.assertRaises(ValueError):
            evaluate(panel)

    def test_cli_replay_and_failed_update_leave_evidence_intact(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            root = Path(folder)
            command = ["coverage", "evaluate", "--out", folder]
            self.assertEqual(main(command + ["--case", "C001.10"]), 0)
            paths = sorted(root.glob("P*/coverage-decision.json"))
            self.assertEqual(len(paths), 2)
            panel = root / "input.json"
            panel.write_text(json.dumps(json.loads(paths[0].read_text())["fixture"]))
            self.assertEqual(main(command + ["--input", str(panel)]), 0)
            path = root / "coverage-decision.json"
            decision = path.read_bytes()
            panel.write_text("{}")
            self.assertNotEqual(main(command + ["--input", str(panel)]), 0)
            self.assertEqual(decision, path.read_bytes())
