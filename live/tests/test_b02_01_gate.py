"""B02.01: publisher policy gate for access, fields, retention, attachments, processing,
redistribution and cadence."""
from copy import deepcopy
from hashlib import sha256
import json
import unittest
from unittest.mock import Mock

from live.gate import DIMENSIONS, USES, combine, decide, hold, process
from live.worker import Worker
from live.tests.support import (AT, BODY, CDN, LATER, RESOURCES, Clock, FakeNet, moved, ok, panel,
                                profile, rule, rules, tripwire, without)


PDF = b"%PDF-1.7 synthetic bill of quantities"
CHAIN = {RESOURCES["boq"]: moved(RESOURCES["cdn-boq"]),
         RESOURCES["cdn-boq"]: moved(RESOURCES["cdn-final"]),
         RESOURCES["cdn-final"]: ok(PDF)}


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
                                 ("unprocessed", ["processing"]))
                processor = Mock(return_value="rows")
                after, result = process(spec, material, BODY, AT, processor)
                processor.assert_not_called()
                self.assertIsNone(result)
                self.assertEqual((after["state"], after["held"]), ("unprocessed", ["processing"]))
        # A grant that later comes into force is honoured, exactly once.
        material = hold(decide(future, "boq", "document", AT, 60), BODY)
        processor = Mock(return_value="rows")
        after, result = process(future, material, BODY, LATER, processor)
        self.assertEqual((after["state"], after["held"], result), ("processed", [], "rows"))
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

    def test_processed_material_replays_without_calling_the_processor(self):
        material, _ = process(panel(), hold(decide(panel(), "boq", "document", AT, 60), BODY),
                              BODY, AT, Mock(return_value="rows"))
        replay = Mock(return_value="rows")
        for spec in (panel(), without(panel(), "extract")):
            again, result = process(spec, material, BODY, LATER, replay)
            self.assertEqual((again, result), (material, None))
        replay.assert_not_called()

    def test_retention_or_fields_not_allowed_means_bytes_are_not_kept(self):
        kept = hold(decide(panel(), "boq", "document", AT, 60), BODY)
        self.assertEqual((kept["retain"], kept["held"], kept["retain_until"]),
                         (True, [], "2026-12-31T09:00:00Z"))
        for action, name in (("retain", "retention"), ("metadata", "fields")):
            with self.subTest(name):
                gate = decide(without(panel(), action), "boq", "document", AT, 60)
                self.assertTrue(gate["retrieval"])
                material = hold(gate, BODY)
                self.assertEqual((material["retain"], material["held"], material["retain_until"]),
                                 (False, [name], None))

    def test_combined_rights_take_the_strictest_decision_of_every_resource(self):
        spec = panel()
        rule(spec, "retain", CDN)["days"] = 7
        rule(spec, "derivative", CDN)["effect"] = "deny"
        spec = without(spec, "derivative")
        gates = [decide(spec, key, "document", AT, 60) for key in ("boq", "cdn-boq", "cdn-final")]
        merged = combine(gates)
        self.assertEqual(merged["resources"], ["boq", "cdn-boq", "cdn-final"])
        self.assertEqual(merged["decisions"]["redistribution"]["status"], "deny")
        self.assertEqual(merged["retain_until"], "2026-12-08T09:00:00Z")
        uncatalogued = combine([gates[0], None])
        statuses = {k: v["status"] for k, v in uncatalogued["decisions"].items()}
        self.assertEqual(statuses, dict(access="allow", fields="unknown", retention="unknown",
                                        attachments="unknown", processing="unknown",
                                        redistribution="unknown", cadence="not_applicable"))
        material = hold(uncatalogued, PDF)
        self.assertEqual((material["resources"], material["retain"], material["held"]),
                         (["boq", None], False, sorted(USES)))
        processor = Mock()
        self.assertEqual(process(panel(), material, PDF, LATER, processor)[0]["state"], "unprocessed")
        processor.assert_not_called()


class RedirectedRights(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tripwire(self)

    async def fetch(self, spec):
        net = FakeNet(CHAIN)
        clock = Clock()
        worker = Worker(spec, resolver=net.resolve, connect=net.connect, clock=clock,
                        system_clock=clock)
        return await worker.run(dict(key="doc-1", route="boq"))

    async def test_redirected_bytes_inherit_missing_rights_of_the_serving_host(self):
        # Reviewer probe: the cdn.example terms lack extract and retain rules.
        spec = profile()
        spec["panel"] = without(without(spec["panel"], "extract", CDN), "retain", CDN)
        outcome, body = await self.fetch(spec)
        self.assertEqual((outcome["status"], body), ("received", PDF))
        self.assertEqual(outcome["material"], dict(
            resources=["boq", "cdn-boq", "cdn-final"], kind="document", received_at=AT,
            sha256=sha256(PDF).hexdigest(), size=len(PDF),
            uses=dict(fields="allow", retention="unknown", attachments="allow",
                      processing="unknown", redistribution="allow"),
            retain=False, retain_until=None, state="unprocessed",
            held=["processing", "retention"]))
        processor = Mock()
        after, _ = process(spec["panel"], outcome["material"], body, LATER, processor)
        self.assertEqual((after["state"], after["held"]), ("unprocessed", ["processing", "retention"]))
        processor.assert_not_called()
        replay, _ = await self.fetch(spec)
        self.assertEqual(json.dumps(replay, sort_keys=True), json.dumps(outcome, sort_keys=True))


if __name__ == "__main__":
    unittest.main()
