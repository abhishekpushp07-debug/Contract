"""L10.34 The national PMGSY portal (source gepnic-pmg) and the state PMGSY portals (gepnic-pmg<state>) share one back
end, so the merge keeps one copy of a tender found in both: the state portal's. Synthetic editions only; no network."""
from datetime import datetime, timezone

import _l06_support as f
import test_l06_04_merge as mg
from live import editions as ed

NOW = datetime(2026, 12, 20, 7, 0, tzinfo=timezone.utc)
X, Y, Z = "2026_RRD_100001_1", "2026_RRD_100002_1", "2026_RRD_100003_1"


class Shadow(f.Offline):
    def put(self, name, *tender_ids):
        mg.put(self.editions, name, [mg.record(f"{name}-{t}") for t in tender_ids])

    def merge(self, *names):
        code, summary = ed.run(self.editions, list(names), NOW)
        self.assertEqual(code, 0, summary)
        manifest, records = mg.Merge.served(self)
        return summary, sorted(r["id"] for r in records)

    def test_the_state_copy_wins_and_the_national_copy_goes(self):
        self.put("gepnic-pmg", X, Y)
        self.put("gepnic-pmgbr", X, Z)
        summary, ids = self.merge("gepnic-pmg", "gepnic-pmgbr")
        self.assertEqual(ids, ["gepnic-pmg-" + Y, "gepnic-pmgbr-" + X, "gepnic-pmgbr-" + Z])
        self.assertEqual((summary["sources"], summary["dropped"], summary["exported"]),
                         ({"gepnic-pmg": 1, "gepnic-pmgbr": 2}, {"shadowed": 1}, 3))

    def test_the_order_of_the_sources_does_not_matter(self):
        self.put("gepnic-pmg", X, Y)
        self.put("gepnic-pmgbr", X)
        self.assertEqual(self.merge("gepnic-pmgbr", "gepnic-pmg")[1], ["gepnic-pmg-" + Y, "gepnic-pmgbr-" + X])

    def test_every_state_source_counts(self):
        self.put("gepnic-pmg", X, Y, Z)
        self.put("gepnic-pmgbr", X)
        self.put("gepnic-pmgrj", Y)
        summary, ids = self.merge("gepnic-pmg", "gepnic-pmgbr", "gepnic-pmgrj")
        self.assertEqual(ids, ["gepnic-pmg-" + Z, "gepnic-pmgbr-" + X, "gepnic-pmgrj-" + Y])
        self.assertEqual(summary["dropped"], {"shadowed": 2})

    def test_a_state_source_that_is_not_merged_shadows_nothing(self):
        self.put("gepnic-pmg", X)
        summary, ids = self.merge("gepnic-pmg", "gepnic-pmgbr")  # gepnic-pmgbr has no folder: missing
        self.assertEqual((ids, summary["dropped"]), (["gepnic-pmg-" + X], {"missing": 1}))
        mg.put(self.editions, "gepnic-pmgbr", [mg.record("gepnic-pmgbr-" + X)], stale="2026-12-20T07:30:00Z")  # 30 min left
        summary, ids = self.merge("gepnic-pmg", "gepnic-pmgbr")
        self.assertEqual((ids, summary["dropped"]), (["gepnic-pmg-" + X], {"stale": 1}))

    def test_only_state_pmgsy_sources_shadow_and_only_the_national_one_is_shadowed(self):
        self.put("gepnic-pmg", X)
        self.put("gepnic-mah", X)  # another portal with the same text after its prefix: not the PMGSY back end
        self.put("gepnic-pmgbr", Y)
        self.put("gepnic-pmgrj", Y)  # two state portals with one tender id: neither is shadowed
        summary, ids = self.merge("gepnic-pmg", "gepnic-mah", "gepnic-pmgbr", "gepnic-pmgrj")
        self.assertEqual(ids, ["gepnic-mah-" + X, "gepnic-pmg-" + X, "gepnic-pmgbr-" + Y, "gepnic-pmgrj-" + Y])
        self.assertEqual(summary["dropped"], {})
        self.assertEqual(set(ed.SHADOWS), {"gepnic-pmg"})
        self.assertIsNone(ed.SHADOWS["gepnic-pmg"].fullmatch("gepnic-pmg"))
        self.assertIsNone(ed.SHADOWS["gepnic-pmg"].fullmatch("gepnic-pmgbr-x"))

    def test_a_record_outside_its_source_prefix_is_never_matched(self):
        # ids the exporter never writes, cut so that the text after the prefix's length is a shared tender id
        mg.put(self.editions, "gepnic-pmgbr", [mg.record("gepnic-pmgbr-" + X), mg.record("gepnic-pmgbrq" + Y)])
        mg.put(self.editions, "gepnic-pmg", [mg.record("gepnic-pmgq" + X), mg.record("gepnic-pmg-" + Y)])
        summary, ids = self.merge("gepnic-pmg", "gepnic-pmgbr")
        self.assertEqual(ids, sorted(["gepnic-pmg-" + Y, "gepnic-pmgq" + X, "gepnic-pmgbr-" + X, "gepnic-pmgbrq" + Y]))
        self.assertEqual(summary["dropped"], {})

    def test_the_same_record_id_in_two_sources_still_refuses_the_merge(self):
        self.put("gepnic-pmg", X)
        mg.put(self.editions, "gepnic-pmgbr", [mg.record("gepnic-pmg-" + X)])
        code, summary = ed.run(self.editions, ["gepnic-pmg", "gepnic-pmgbr"], NOW)
        self.assertEqual((code, summary["reasons"]), (2, ["duplicate-id"]))

    def test_the_same_merge_again_writes_nothing(self):
        self.put("gepnic-pmg", X, Y)
        self.put("gepnic-pmgbr", X)
        first = ed.run(self.editions, ["gepnic-pmg", "gepnic-pmgbr"], NOW)[1]
        again = ed.run(self.editions, ["gepnic-pmg", "gepnic-pmgbr"], NOW)[1]
        self.assertEqual((first["status"], again["status"], again["edition"]), ("written", "unchanged", first["edition"]))
        self.assertEqual(again["dropped"], {"shadowed": 1})
