"""Adversarial changes to supplied, offline source import observations."""

from copy import deepcopy
import json
import unittest

from sources.rehearsal import evaluate
from sources.rehearsal_proofs import _clean


class RehearsalTests(unittest.TestCase):
    def setUp(self):
        self.panel = _clean()
        self.sample, = self.panel["samples"]
        self.run, = self.panel["rehearsals"]
        self.job = self.run["job"]
        self.routes = {r["role"]: r for r in self.panel["navigation"]}

    def decision(self):
        result = evaluate(self.panel)
        profile, = result["profiles"]
        review = profile["rehearsal"]
        self.assertEqual(profile["mode"], "shadow")
        self.assertFalse(profile["active"] or profile["navigation"]["downloader_active"]
                         or result["fetch_allowed"] or result["onboarded"] or review["activation_allowed"])
        return review

    def blocked(self, *reasons):
        review = self.decision()
        self.assertEqual(review["disposition"], "shadow")
        self.assertEqual([row["reason"] for row in review["discrepancies"]], list(reasons))
        return review["discrepancies"]

    def test_replay_is_deterministic_detached_and_inactive(self):
        saved = deepcopy(self.panel)
        review = self.decision()
        self.assertEqual(review["disposition"], "ready_for_review")
        self.assertEqual(review["discrepancies"], [])
        self.assertEqual(evaluate(self.panel), evaluate(json.loads(json.dumps(saved))))
        review["job"]["evidence"].clear()
        review["required_files"].clear()
        self.assertEqual(self.panel, saved)

    def test_job_identity_must_match_the_exact_review(self):
        for key in ("source_key", "adapter_version", "reviewer", "sample_set"):
            with self.subTest(field=key):
                self.job[key] += "-other"
                issue, = self.blocked("identity_mismatch")
                self.assertEqual((issue["field"], issue["expected"], issue["observed"]),
                                 (key, self.sample[key], self.job[key]))
                self.job[key] = self.sample[key]
        self.sample["approved"] = False
        self.blocked("sample_not_ready")
        self.sample["approved"] = True
        self.sample["budget"]["per_minute"] = 1
        self.blocked("sample_not_ready")

    def test_verified_empty_must_precede_the_cited_detail_then_amendment(self):
        self.job["empty_page"] = "failure"
        self.blocked("unverified_empty_page")
        self.job["empty_page"] = "empty"
        for obj, field, value in (
            (self.sample["evidence"], "observed_at", self.job["listed_at"]),
            (self.job, "listed_at", "2026-08-05T07:00:01Z"),
            (self.job, "new_reference", "NIT-2"),
            (self.routes["amendment"]["evidence"], "observed_at", self.job["listed_at"]),
            (self.job["evidence"], "observed_at", self.job["listed_at"]),
        ):
            with self.subTest(field=field, value=value):
                before, obj[field] = obj[field], value
                self.blocked("unverified_sequence")
                obj[field] = before

    def test_a_later_change_to_a_sibling_notice_cannot_verify_the_sequence(self):
        first, change = self.routes["detail"], self.routes["amendment"]
        other = dict(first, row_reference="NIT-2", reference="NIT-2", url=first["url"] + "2")
        self.panel["navigation"].append(other)
        change.update(reference="NIT-2", from_url=other["url"])
        self.job["amendments"][0]["reference"] = "NIT-2"
        self.blocked("unverified_sequence")

    def test_preserve_all_missing_and_unexpected_entities_even_at_equal_counts(self):
        self.job["notices"][1] = "NIT-3"
        self.job["attachments"][0]["lot"] = "L3"
        self.job["amendments"][0]["amendment_reference"] = "A-2"
        issues = self.blocked("missing_notice", "unexpected_notice", "missing_attachment",
                              "unexpected_attachment", "missing_amendment", "unexpected_amendment")
        self.assertEqual(issues[0]["reference"], "NIT-2")
        self.assertEqual(issues[2], dict(self.run["required_files"][0], reason="missing_attachment"))
        self.assertEqual(issues[4]["amendment_reference"], "A-1")

    def test_a_shared_path_still_requires_each_lot_and_respects_login(self):
        self.run["required_files"].append(dict(self.run["required_files"][0], lot="L2"))
        issue, = self.blocked("missing_attachment")
        self.assertEqual(issue["lot"], "L2")
        self.run["required_files"].pop()
        self.sample["login_required"].append("BoQ")
        self.blocked("login_required")

    def test_incomplete_evidence_and_injected_decisions_fail_closed(self):
        for obj, key, value in (
            (self.job, "activation_allowed", True), (self.job, "evidence", {}),
            (self.job, "listed_at", "2026-08-05T08:00:00+00:60"),
            (self.job["evidence"], "kind", "third_party"),
            (self.run, "source_key", "unknown"), (self.run, "required_files", []),
            (self.job["attachments"][0], "source_path", "https://files.example/a?token=1"),
            (self.panel, "samples", []), (self.panel, "rehearsals", [self.run, self.run]),
            (self.job, "notices", ["NIT-1", "NIT-1"]),
            (self.job, "amendments", self.job["amendments"] * 2),
        ):
            with self.subTest(key=key):
                original = obj.get(key)
                obj[key] = value
                with self.assertRaises(ValueError):
                    evaluate(self.panel)
                if original is None:
                    del obj[key]
                else:
                    obj[key] = original
        self.panel["navigation"].remove(self.routes["amendment"])
        self.job["amendments"].clear()
        with self.assertRaises(ValueError):
            evaluate(self.panel)

    def test_capture_token_cannot_be_echoed_by_a_rehearsal(self):
        marker = "private-capture-marker"
        self.sample["capture"] = dict(session_token=marker)
        self.assertNotIn(marker, json.dumps(evaluate(self.panel)))
        self.job["evidence"]["source"] += " " + marker
        with self.assertRaises(ValueError) as error:
            evaluate(self.panel)
        self.assertNotIn(marker, str(error.exception))
