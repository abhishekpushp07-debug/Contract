"""Adversarial edits to the independent, public sample walkthrough."""

from copy import deepcopy
import json
from pathlib import Path
import unittest

from sources.samples import evaluate, sanitize


def example():
    guide = (Path(__file__).resolve().parents[1] / "samples.md").read_text(encoding="utf-8")
    panel = json.loads(guide.split("```json")[1].split("```")[0])
    return panel, panel["samples"][0]


def review(panel):
    return evaluate(panel)["profiles"][0]["sample_review"]


class SampleTests(unittest.TestCase):
    def test_walkthrough_is_replayable_in_shadow(self):
        panel, sample = example()
        saved = deepcopy(panel)
        result = evaluate(panel)
        self.assertEqual(evaluate(json.loads(json.dumps(panel))), result)
        profile, = result["profiles"]
        checked = profile["sample_review"]
        self.assertTrue(checked["ready"])
        self.assertEqual(checked["languages"], ["English", "Hindi"])
        self.assertEqual(checked["status_partitions"], ["open", "canceled"])
        self.assertEqual(checked["boundaries"][0]["public_flow"], "stop")
        self.assertEqual(checked["cadence"], sample["cadence"])
        self.assertEqual(checked["contact"], dict(sample["contact"], verified=True))
        self.assertFalse(profile["active"] or result["fetch_allowed"] or result["onboarded"])
        self.assertEqual(profile["mode"], "shadow")
        checked["notices"].clear()
        checked["contact"]["evidence"].clear()
        self.assertEqual(panel, saved)
        sample["approved"] = False
        self.assertFalse(review(panel)["ready"])

    def test_shared_listing_never_supplies_another_tenants_samples(self):
        panel, east = example()
        west = dict(tenant="west", selector="tab-west")
        for group in [*panel["identity"].values(), panel["navigation"]]:
            group.append(dict(group[0], **west))
        first, second = evaluate(panel)["profiles"]
        self.assertEqual(first["sample_review"]["source_key"], east["source_key"])
        self.assertIsNone(second["sample_review"])
        other = dict(east, source_key=second["source_key"], selector="tab-west", sample_set="west")
        for borrowed in ([dict(east, source_key=other["source_key"])],
                         [east, dict(other, sample_set=east["sample_set"])],
                         [east, dict(east, sample_set="more")]):
            with self.assertRaises(ValueError):
                evaluate(dict(panel, samples=borrowed))
        panel["samples"].insert(0, other)
        self.assertEqual([p["sample_review"]["sample_set"] for p in evaluate(panel)["profiles"]],
                         ["east-march", "west"])

    def test_only_explicit_cited_observations_resolve_missing_facts(self):
        panel, sample = example()
        checked = review(panel)
        self.assertIsNone(checked["timezone"])
        self.assertEqual(checked["closing"], dict(value=sample["closing"], precision="day"))
        self.assertEqual(checked["emd"], dict(value=None, reason="unavailable"))
        self.assertEqual(checked["total"], dict(value=100, precision="approximate", exact_coverage=False))
        zone = dict(name="Asia/Kolkata", evidence=dict(sample["evidence"], source="District clock guide"))
        sample.update(closing="2028-02-29T09:30", timezone=zone, emd=0, display_total="47",
                      separate_statuses=[], login_required=[],
                      notices=[dict(reference="EP-8", language="Marathi")])
        checked = review(panel)
        self.assertEqual(checked["closing"]["precision"], "minute")
        self.assertEqual(checked["timezone"], zone)
        self.assertEqual(checked["emd"], dict(value=0, reason=None))
        self.assertEqual(checked["total"], dict(value=47, precision="exact", exact_coverage=False))
        self.assertEqual(checked["languages"], ["Marathi"])
        self.assertEqual(checked["status_partitions"], ["open"])
        self.assertEqual(checked["boundaries"], [])

    def test_reject_unsupported_or_unscoped_claims(self):
        for change in (
            dict(source_key="unknown"), dict(listing_url="https://parks.example/archive"),
            dict(selector="tab-west"), dict(approved=1), dict(ready=True), dict(reviewer="FIELD-team"),
            dict(adapter_version=""), dict(sample_set=None), dict(notices=[]), dict(display_total="~"),
            dict(emd=False), dict(emd=-1), dict(closing="2026-02-29"), dict(closing="20260301"),
            dict(timezone={"name": "UTC"}), dict(timezone="IST"), dict(separate_statuses=["open"]),
            dict(login_required=["a", "a"]), dict(capture={"session_token_removed": 1}),
        ):
            panel, sample = example()
            sample.update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                evaluate(panel)
        panel, sample = example()
        listing, = panel["navigation"]
        panel["navigation"].append(dict(listing, role="filter", parameter="status", default="closed",
                                        from_url=listing["url"]))
        del panel["navigation"][-1]["public"]
        with self.assertRaisesRegex(ValueError, "Conflicting default"):
            evaluate(panel)

    def test_citations_required_individually(self):
        for key in ("cadence", "contact", "budget", "timezone", None):
            for change in (dict(kind="third_party"), dict(source=""), dict(observed_at="today")):
                panel, sample = example()
                sample["timezone"] = dict(name="UTC", evidence=sample["evidence"].copy())
                field = sample[key] if key else sample
                field["evidence"].update(change)
                with self.subTest(key=key, change=change), self.assertRaises(ValueError):
                    evaluate(panel)
        panel, sample = example()
        sample["contact"]["url"] += "?private=value"
        with self.assertRaises(ValueError):
            evaluate(panel)

    def test_rolling_limit_counts_simultaneous_requests_across_clock_boundaries(self):
        panel, sample = example()
        plan = sample["budget"]
        plan["per_minute"] = 2
        plan["requests"] = [
            dict(publisher_at="2026-03-01T10:01:59Z", processed_at="2026-03-01T10:02:00Z"),
            dict(publisher_at="2026-03-01T15:30:59+05:30", processed_at="2026-03-01T10:03:00Z"),
            dict(publisher_at="2026-03-01T10:00:59Z", processed_at="2026-03-01T10:04:00Z")]
        self.assertEqual(review(panel)["budget"]["peak_per_minute"], 2)
        self.assertTrue(review(panel)["ready"])
        plan["requests"][0]["publisher_at"] = "2026-03-01T10:01:58.999Z"
        self.assertEqual(review(panel)["budget"]["peak_per_minute"], 3)
        self.assertFalse(review(panel)["ready"])
        for change in (dict(per_minute=True), dict(requests=[]),
                       dict(requests=[dict(plan["requests"][0], publisher_at="2026-03-01T10:01:59+01:61")]),
                       dict(requests=[dict(plan["requests"][0], publisher_at="2026-03-01T10:01:59")])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                review(dict(panel, samples=[dict(sample, budget=dict(plan, **change))]))

    def test_page_identity_and_outcome_are_independent(self):
        panel, sample = example()
        pages = sample["pages"]
        pages.append(dict(id="listing", success=True, count=10))
        self.assertEqual([p["outcome"] for p in review(panel)["pages"]], ["zero", "failure", "results"])
        for change in (dict(success=1), dict(count=False), dict(count=-1), dict(count=None),
                       dict(success=False), dict(id="timeout")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                review(dict(panel, samples=[dict(sample, pages=[dict(pages[0], **change), pages[1]])]))

    def test_structured_redaction_precedes_replay_and_checks_all_scopes(self):
        panel, sample = example()
        marker = "discard-" + sample["sample_set"]
        sample["capture"] = dict(session_token=marker)
        safe = sanitize(panel)
        self.assertEqual(safe, sanitize(safe))
        self.assertNotIn(marker, json.dumps([safe, evaluate(panel)]))
        self.assertEqual(review(safe)["capture"], {"session_token_removed": True})
        self.assertEqual(evaluate(safe), evaluate(panel))
        self.assertEqual(sample["capture"], {"session_token": marker})
        with self.assertRaises(ValueError):
            evaluate(panel, extra=[{"job": {"notices": [marker]}}])
        sample["contact"]["evidence"]["source"] += " " + marker
        with self.assertRaises(ValueError) as caught:
            evaluate(panel)
        self.assertNotIn(marker, str(caught.exception))
