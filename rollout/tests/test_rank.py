from copy import deepcopy
import unittest

from rollout import rank
from rollout.engine import UnlinkedRevision


def source(name, *ids, **extra):
    return dict(id=name, region="north", cost=2, cadence_days=1, citation="index " + name,
                rights=dict(citation="decision 8", collect=True, mirror=True),
                notices=[dict(id=item) for item in ids], **extra)


def snapshot(*candidates):
    baseline = dict(id="national", buyers=[], notices=[dict(id="old")], citation="reference")
    return dict(id="a", predecessor=None, as_of="2026-01-15", baseline=[baseline],
                candidates=list(candidates))


def priorities(*candidates):
    return rank(dict(revisions=[snapshot(*candidates)]))["history"][0]["priorities"]


class Rank(unittest.TestCase):
    def test_district_beats_duplicates_and_rights_loss_changes_the_order(self):
        district = source("district", "H1", "H2", "H3")
        municipal = source("city", *(["old"] * 200))
        original = snapshot(municipal, district)
        next_version = dict(deepcopy(original), id="b", predecessor="a")
        next_version["candidates"][1]["rights"]["mirror"] = False
        result = rank(dict(revisions=[original, next_version], read="a"))
        self.assertEqual((result["current"], result["read"]), ("b", "a"))
        self.assertEqual((result["coverage"], result["activation_allowed"]), ("unknown", False))
        earlier, later = result["history"]
        self.assertEqual(earlier["sha256"], later["predecessor_sha256"])
        first, second = earlier["priorities"]
        self.assertEqual((first["source"], first["new_count"], first["score"]), ("district", 3, 1.5))
        self.assertEqual((second["overlap_ids"], second["score"]), (["old"], 0))
        held = later["priorities"][1]
        self.assertEqual((held["source"], held["previous_rank"], held["score"]), ("district", 1, 0))
        self.assertEqual(held["holds"], ["access_review"])
        self.assertEqual(held["credited_ids"], [])

    def test_update_interval_affects_rank(self):
        east, west = source("east", "1", "2"), source("west", "3")
        self.assertEqual(priorities(east, west)[0]["source"], "east")
        east["cadence_days"] = 3
        self.assertEqual(priorities(east, west)[0]["source"], "west")

    def test_no_duplicate_credit_or_candidate_as_baseline(self):
        a = source("a", "1", "2", "3", "4")
        b = source("b", "1", "2", "3")
        c = source("c", "5")
        for item in (a, b):
            item["notices"][0]["amendments"] = [dict(id="1", kind="extension")]
        result = priorities(b, c, a)
        self.assertEqual(result, priorities(a, b, c))
        self.assertEqual([r["source"] for r in result], ["a", "c", "b"])
        self.assertEqual(result[2]["new_ids"], ["1", "2", "3"])
        self.assertEqual(result[2]["credited_amendments"], [])
        self.assertEqual(result[2]["score"], 0)
        self.assertEqual(result[0]["score"], 2.25)
        for bad in (dict(a, id="national"), dict(a, citation="reference"), a):
            with self.assertRaises(ValueError):
                priorities(a, bad)

    def test_blocked_source_cannot_hide_eligible_yield(self):
        pending = source("a", "1", "2", "3")
        del pending["rights"]
        ready = source("b", "1")
        rows = priorities(pending, ready)
        self.assertEqual(rows[0]["credited_ids"], ["1"])
        self.assertEqual(rows[1]["holds"], ["access_review"])

    def test_gate_threshold_is_inclusive_and_empty_pilot_fails(self):
        item = source("works", "1", "2", pilot=dict(validated=True, target_percent=50))
        item["notices"][0]["boq"] = True
        self.assertEqual(priorities(item)[0]["holds"], [])
        item["notices"].clear()
        self.assertEqual(priorities(item)[0]["holds"], ["boq_target"])

    def test_due_on_and_after_date_does_not_remove_hold(self):
        for n, due in ((14, True), (15, True), (16, False)):
            item = source("x", "1", defer=dict(reason="Check the archive", review_on=f"2026-01-{n}"))
            row = priorities(item)[0]
            self.assertEqual((row["review_due"], row["holds"]), (due, ["deferred"]))

    def test_detached_or_invalid_history_and_bad_inputs(self):
        item = source("a", "1")
        one = snapshot(item)
        for parent in (None, "", "other"):
            with self.assertRaises(UnlinkedRevision):
                rank(dict(revisions=[one, dict(one, id="b", predecessor=parent)], read="a"))
        for panel in (dict(revisions=[]), dict(revisions=[one], read="other"),
                      dict(revisions=[one, dict(one, id="b", predecessor="a", as_of="2025-01-01")]),
                      dict(revisions=[one, dict(one, predecessor="a")])):
            with self.assertRaises(ValueError):
                rank(panel)
        for attrs in (dict(cost=0), dict(cost=True), dict(cadence_days=0), dict(activate=True),
                      dict(national="yes"), dict(pilot=dict(validated=True, target_percent=101))):
            with self.assertRaises(ValueError):
                priorities(dict(item, **attrs))


class MarginalOrder(unittest.TestCase):
    def test_priority_queue_matches_full_rescan(self):
        from fractions import Fraction
        from random import Random

        rng = Random(107)
        for trial in range(50):
            panel, choices = [], {}
            for i in range(9):
                ids = set(rng.sample(list("abcdefgh"), rng.randrange(9)))
                changes = set(rng.sample(sorted(ids), rng.randrange(len(ids) + 1)))
                cost, interval = rng.randint(1, 4), rng.randint(1, 3)
                permitted = rng.random() > 0.2
                name = str(i)
                item = source(name, *sorted(ids))
                item.update(cost=cost, cadence_days=interval)
                item["rights"]["collect"] = permitted
                for notice in item["notices"]:
                    if notice["id"] in changes:
                        notice["amendments"] = [dict(id="R1", kind="extension")]
                panel.append(item)
                choices[name] = ids, changes, cost * interval, permitted

            used, revised, expected = set(), set(), []
            while choices:
                def order(name):
                    ids, changes, weight, permitted = choices[name]
                    if permitted:
                        ids = ids - used
                        changes = changes - revised
                    return not permitted, -Fraction(2 * len(ids) + len(changes), 2 * weight), name

                name = min(choices, key=order)
                held, negative_score, _ = order(name)
                ids, changes, _, _ = choices.pop(name)
                expected.append((name, 0 if held else round(-float(negative_score), 6)))
                if not held:
                    used.update(ids)
                    revised.update(changes)
            actual = [(row["source"], row["score"]) for row in priorities(*panel)]
            self.assertEqual(actual, expected, trial)
