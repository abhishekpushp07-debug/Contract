"""Exercise caller-controlled evidence, authority boundaries and traffic decisions."""
from copy import deepcopy
from unittest import TestCase

from migration import predecessor, reconcile, resolve
from migration.fixtures import fixture


class ReconcileTests(TestCase):
    def test_union_and_historical_lookup(self):
        panel = fixture(15)
        panel["new"]["notices"][1]["reference"] = "Road 01 – 第2期"
        pristine = deepcopy(panel)
        result = reconcile(panel)
        self.assertEqual(panel, pristine)
        self.assertEqual([r["reference"] for r in result["public"]], ["NIT-01/26", "Road 01 – 第2期"])
        self.assertEqual(result["public"][0]["archive_files"], [panel["archives"][0]["url"]])
        self.assertEqual(result["public"][0]["official_url"], panel["new"]["notices"][0]["url"])
        self.assertEqual(result["public"][1]["archive_files"], [])
        old = panel["old"]["source"]
        self.assertEqual(predecessor(result)["source"], old)
        self.assertEqual(resolve(result, old, "NIT-01/26")["evidence"], "quay-page-1")
        self.assertIsNone(resolve(result, dict(old, tenant="3"), "NIT-01/26"))
        self.assertIsNone(resolve(result, old, "Road 01 – 第2期"))
        del result["routes"]["new"]["predecessor"]
        self.assertIsNone(predecessor(result))

    def test_tenant_and_review_mixups(self):
        for field in ("tenant", "source_id", "buyer"):
            panel = fixture(15)
            panel["new"]["source"][field] = "other"
            with self.subTest(field=field), self.assertRaises(ValueError):
                reconcile(panel)
        panel = fixture(15)
        panel["new"]["review"] = panel["old"]["review"]
        with self.assertRaises(ValueError):
            reconcile(panel)
        panel = fixture(15)
        panel["new"]["source"]["buyer"] = panel["new"]["review"]["source"]["buyer"] = "different"
        with self.assertRaises(ValueError):
            reconcile(panel)

    def test_different_tenants_can_share_a_host(self):
        panel = fixture(15)
        new = panel["new"]
        new["base"] = new["review"]["base"] = "https://quay.example/current/"
        for i, item in enumerate(new["notices"]):
            item["url"] = new["base"] + str(i)
        self.assertEqual(reconcile(panel)["traffic"]["new_percent"], 100)
        new["notices"][0]["url"] = "https://quay.example/current-other/1"
        with self.assertRaises(ValueError):
            reconcile(panel)

    def test_no_implicit_grants(self):
        for key in ("link", "metadata", "collect", "expiry", "missing", "claim"):
            panel = fixture(15)
            new = panel["new"]
            if key == "missing":
                del new["review"]
            elif key == "expiry":
                new["review"]["end"] = panel["as_of"]
            elif key == "claim":
                new["review"]["ownership"] = "claim"
            else:
                new["review"][key] = False
            result = reconcile(panel)
            with self.subTest(key=key):
                self.assertFalse(result["routes"]["new"]["approved"])
                self.assertEqual(result["traffic"]["old_percent"], 100)
                self.assertEqual(len(result["public"]), 1)
                self.assertFalse(result["continuity"]["legacy_covered"])
        panel = fixture(15)
        del panel["old"]["review"]
        result = reconcile(panel)
        self.assertEqual(result["traffic"]["held_percent"], 100)
        self.assertEqual(result["public"], [])

    def test_archive_evidence_and_scope(self):
        for key in ("missing", "expired", "denied", "broken", "retired"):
            panel = fixture(15)
            item = panel["archives"][0]
            if key == "missing":
                del item["review"]
            elif key == "expired":
                item["review"]["end"] = panel["as_of"]
            elif key == "denied":
                item["review"]["link"] = False
            elif key == "broken":
                item["reachable"] = False
            else:
                panel["old"]["retired_on"] = "2026-09-30"
                panel["as_of"] = "2026-10-01T00:00:00Z"
            result = reconcile(panel)
            with self.subTest(key=key):
                self.assertEqual(result["inventory"][0]["url"], item["url"])
                self.assertEqual(result["public"][0]["archive_files"], [])
        for key in ("url", "source"):
            panel = fixture(15)
            item = panel["archives"][0]
            item["review"][key] = panel["new"]["source"] if key == "source" else item["url"]+"x"
            with self.assertRaises(ValueError):
                reconcile(panel)

    def test_equal_counts_do_not_erase_a_gap(self):
        panel = fixture(14)
        for old in panel["old"]["notices"][-2:]:
            panel["new"]["notices"].append(dict(old, reference=old["reference"] + "-II",
                                               url=old["url"].replace("quay", "dock")))
        decision = reconcile(panel)
        self.assertEqual(decision["continuity"]["unresolved"], 2)
        self.assertEqual(len(decision["continuity"]["added"]), 2)
        self.assertFalse(decision["continuity"]["parity"])
        self.assertEqual(decision["traffic"]["new_percent"], 0)

    def test_no_empty_or_unsafe_switch(self):
        for case in (13, 17, 18, 26):
            panel = fixture(case)
            panel["mode"] = "switch"
            self.assertEqual(reconcile(panel)["traffic"]["old_percent"], 100)
        panel = fixture(15)
        panel["old"]["notices"].clear()
        panel["archives"].clear()
        result = reconcile(panel)
        self.assertIsNone(result["latency"]["regression"])
        self.assertFalse(result["continuity"]["parity"])
        self.assertEqual(result["traffic"]["new_percent"], 0)

    def test_maintenance_half_open(self):
        panel = fixture(2)
        for time, alert in (("09:59:59", True), ("10:00:00", False), ("11:00:00", True)):
            panel["as_of"] = "2026-09-29T" + time + "Z"
            self.assertIs(reconcile(panel)["maintenance"]["alert"], alert)
        panel["old"]["status"] = "up"
        self.assertFalse(reconcile(panel)["maintenance"]["alert"])

    def test_rollback_and_partial_allocation(self):
        panel = fixture(19)
        for target in (0, 1, 42, 99, 100):
            panel["new_percent"] = target
            result = reconcile(panel)
            self.assertEqual(result["traffic"]["old_percent"], 100 - target)
        panel["old"]["status"] = "unknown"
        panel["new_percent"] = 37
        self.assertEqual(reconcile(panel)["traffic"]["held_percent"], 100)
        panel["mode"] = "rollback"
        self.assertEqual(reconcile(panel)["traffic"]["held_percent"], 100)
        panel["old"]["status"] = "up"
        rolled_back = reconcile(panel)
        self.assertEqual(rolled_back["traffic"]["old_percent"], 100)
        self.assertEqual(rolled_back["opportunities"], result["opportunities"])

    def test_shadow_rehearsal_and_recovery_budget(self):
        panel = fixture(15)
        panel["mode"] = "shadow"
        result = reconcile(panel)
        panel["new"]["notices"][0]["title"] = "Candidate only"
        shadow = reconcile(panel)
        self.assertEqual(shadow["public"], result["public"])
        self.assertNotEqual(shadow["queue"], result["queue"])
        panel = fixture(26)
        panel["legacy_slots"] = 0
        self.assertFalse(reconcile(panel)["backfill"]["scheduled"])
        panel["gap"]["start"] = "2026-09-28T09:06:00Z"
        with self.assertRaises(ValueError):
            reconcile(panel)

    def test_legacy_reservation_survives_outage_and_expires_on_retirement(self):
        panel = fixture(15)
        panel.update(legacy_slots=3, as_of="2026-09-29T10:45:00Z")
        panel["old"].update(status="down", retired_on="2026-09-30")
        outage = reconcile(panel)
        self.assertEqual(outage["traffic"]["new_percent"], 100)
        self.assertEqual(outage["traffic"]["legacy_slots"], 3)
        self.assertEqual(outage["traffic"]["usable_legacy_slots"], 0)
        self.assertFalse(outage["traffic"]["rollback_available"])

        panel["gap"] = fixture(26)["gap"]
        for status in ("down", "unknown"):
            panel["old"]["status"] = status
            pending = reconcile(panel)
            self.assertEqual(pending["traffic"]["legacy_slots"], 3)
            self.assertEqual(pending["traffic"]["usable_legacy_slots"], 0)
            self.assertFalse(pending["backfill"]["scheduled"])
            self.assertEqual(pending["traffic"]["held_percent"], 100)

        panel["old"]["status"] = "up"
        panel["as_of"] = "2026-09-29T11:10:00Z"
        recovered = reconcile(panel)
        self.assertEqual(recovered["traffic"]["legacy_slots"], 3)
        self.assertEqual(recovered["traffic"]["usable_legacy_slots"], 3)
        self.assertTrue(recovered["backfill"]["scheduled"])
        self.assertEqual(recovered["traffic"]["old_percent"], 100)

        panel["as_of"] = "2026-09-30T00:00:00Z"
        self.assertFalse(reconcile(panel)["backfill"]["scheduled"])
        del panel["gap"]
        retired = reconcile(panel)
        self.assertEqual(retired["opportunities"], outage["opportunities"])
        self.assertEqual(retired["inventory"][0]["evidence"], outage["inventory"][0]["evidence"])
        self.assertEqual(retired["traffic"]["legacy_slots"], 0)
        self.assertEqual(retired["traffic"]["usable_legacy_slots"], 0)
        self.assertEqual(retired["traffic"]["held_percent"], 100)
        self.assertIn("prior_retired", retired["traffic"]["holds"])
        self.assertIn("no_recovery_budget", retired["traffic"]["holds"])

    def test_absent_or_unauthorized_recovery_reserve_blocks_switch(self):
        for missing in ("review", "slots"):
            panel = fixture(15)
            if missing == "review":
                del panel["old"]["review"]
            else:
                panel["legacy_slots"] = 0
            plan = reconcile(panel)["traffic"]
            self.assertEqual(plan["new_percent"], 0)
            self.assertEqual(plan["legacy_slots"], 0)
            self.assertEqual(plan["usable_legacy_slots"], 0)
            self.assertIn("no_recovery_budget", plan["holds"])

    def test_invalid_input(self):
        for key, value in (("mode", "approve"), ("new_percent", 101), ("legacy_slots", True),
                           ("cutover_at", "2026-09-28T09:00:00Z"), ("as_of", "today"), ("extra", 1)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                reconcile(dict(fixture(15), **{key: value}))
        for field, value in (("reference", "NIT-01/26"), ("url", "https://dock.example/board/1"),
                             ("url", "https://dock.example/board/../private"),
                             ("url", "https://dock.example/board/2?secret"),
                             ("amendments", ["A", "A"]), ("evidence", "dock-page-1"),
                             ("seen_at", "2026-09-28T17:04:01Z")):
            panel = fixture(15)
            panel["new"]["notices"][1][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                reconcile(panel)
