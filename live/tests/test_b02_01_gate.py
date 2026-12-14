"""B02.01: publisher policy gate for access, fields, retention, attachments, processing,
redistribution and cadence."""
from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from live.gate import DIMENSIONS, USES, decide, hold, process
from live.tests.support import AT, BODY, LATER, panel, rule, rules, tripwire, without


ALLOW = dict(status="allow", reason="granted")


class PublisherPolicyGate(unittest.TestCase):
    def setUp(self):
        tripwire(self)

    def test_fixed_listing_input_allows_each_dimension_separately(self):
        gate = decide(panel(), "latest", "listing", AT, 60)
        self.assertEqual(gate["retrieval"], True)
        self.assertIsNone(gate["refusal"])
        self.assertEqual(list(gate["decisions"]), list(DIMENSIONS))
        for name, decision in gate["decisions"].items():
            self.assertEqual({k: decision[k] for k in ALLOW}, ALLOW, name)
            self.assertEqual(decision["snapshot"], "terms-bids")
            self.assertEqual(decision["rules"], [DIMENSIONS[name]])
        self.assertEqual(gate["retain_until"], "2026-12-31T09:00:00Z")
        document = decide(panel(), "boq", "document", AT, 60)
        self.assertEqual(document["decisions"]["cadence"]["status"], "not_applicable")
        self.assertTrue(document["retrieval"])

    def test_retrieval_permitted_but_processing_unknown_stays_unprocessed(self):
        # Pass condition: if retrieval is permitted but processing rights remain
        # unknown, the affected material stays unprocessed.
        missing = without(panel(), "extract")
        future = panel()
        rule(future, "extract")["start"] = "2026-12-01T10:00:00Z"
        conflict = panel()
        rules(conflict).append(dict(rule(conflict, "extract"), id="veto", effect="deny"))
        for label, spec, reason in (("missing", missing, "no_grant"),
                                    ("not yet effective", future, "not_started"),
                                    ("conflicting", conflict, "conflict")):
            with self.subTest(label):
                gate = decide(spec, "boq", "document", AT, 60)
                self.assertTrue(gate["retrieval"])
                self.assertEqual(gate["decisions"]["access"]["status"], "allow")
                self.assertEqual(gate["decisions"]["processing"]["status"], "unknown")
                self.assertEqual(gate["decisions"]["processing"]["reason"], reason)
                material = hold(gate, BODY)
                self.assertEqual((material["state"], material["held"]),
                                 ("unprocessed", "processing_unknown"))
                processor = Mock(return_value="rows")
                after, result = process(spec, material, BODY, AT, processor)
                processor.assert_not_called()
                self.assertIsNone(result)
                self.assertEqual(after["state"], "unprocessed")
        # A grant that later comes into force is honoured, exactly once.
        material = hold(decide(future, "boq", "document", AT, 60), BODY)
        processor = Mock(return_value="rows")
        after, result = process(future, material, BODY, LATER, processor)
        self.assertEqual((after["state"], after["held"], result), ("processed", None, "rows"))
        processor.assert_called_once_with(BODY)

    def test_each_dimension_is_decided_without_implying_another(self):
        for name, action in DIMENSIONS.items():
            with self.subTest(name):
                gate = decide(without(panel(), action), "latest", "listing", AT, 60)
                changed = {k for k, v in gate["decisions"].items() if v["status"] != "allow"}
                self.assertEqual(changed, {name})
                self.assertEqual(gate["decisions"][name]["status"], "unknown")
                blocks = name in ("access", "cadence")
                self.assertEqual(gate["retrieval"], not blocks)
                self.assertEqual(gate["refusal"], f"{name}_unknown" if blocks else None)
                if name == "retention":
                    self.assertIsNone(gate["retain_until"])
                if name in USES:
                    self.assertEqual(hold(gate, BODY)["uses"][name], "unknown")
        detail = decide(without(panel(), "detail"), "notice", "detail", AT, 60)
        self.assertEqual((detail["retrieval"], detail["refusal"]), (False, "access_unknown"))

    def test_bidder_only_file_or_fast_interval_is_refused_without_side_effects(self):
        restricted = panel()
        rule(restricted, "retrieve")["effect"] = "bidder_only"
        cases = ((restricted, "boq", "document", 60, "access_deny", "bidder_only"),
                 (panel(), "latest", "listing", 30, "cadence_deny", "rate_limit"))
        for spec, resource, kind, minutes, refusal, reason in cases:
            with self.subTest(refusal):
                frozen = deepcopy(spec)
                fetch = Mock()
                gate = decide(spec, resource, kind, AT, minutes)
                if gate["retrieval"]:
                    fetch()
                fetch.assert_not_called()
                self.assertEqual((gate["retrieval"], gate["refusal"]), (False, refusal))
                name = refusal.split("_")[0]
                self.assertEqual(gate["decisions"][name]["reason"], reason)
                with self.assertRaises(ValueError):
                    hold(gate, BODY)
                self.assertEqual(spec, frozen)
        for bad in (dict(kind="mirror"), dict(minutes=0), dict(resource="missing")):
            args = dict(dict(resource="latest", kind="listing", minutes=60), **bad)
            with self.assertRaises(ValueError):
                decide(panel(), args["resource"], args["kind"], AT, args["minutes"])

    def test_replay_is_identical_and_processing_never_repeats(self):
        spec = panel()
        frozen = deepcopy(spec)
        first = decide(spec, "boq", "document", AT, 60)
        second = decide(spec, "boq", "document", AT, 60)
        self.assertEqual(json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True))
        self.assertEqual(hold(first, BODY), hold(second, BODY))
        processor = Mock(return_value="rows")
        material, _ = process(spec, hold(first, BODY), BODY, AT, processor)
        again, result = process(spec, material, BODY, AT, processor)
        self.assertEqual((again, result), (material, None))
        processor.assert_called_once_with(BODY)
        self.assertEqual(spec, frozen)
        with self.assertRaises(ValueError):
            process(spec, material, BODY + b"x", AT, processor)


if __name__ == "__main__":
    unittest.main()
