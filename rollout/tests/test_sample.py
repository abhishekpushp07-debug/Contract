import unittest

from rollout.sample import gain, measure


class Scope(unittest.TestCase):
    def test_new_and_overlapping_notices(self):
        notices = [{"id": str(i)} for i in range(14)]
        ids, events, metrics = measure(notices * 2)
        known = {str(i) for i in range(6)}
        result = gain(ids, events, known, {})
        self.assertEqual(metrics["sample_size"], 14)
        self.assertEqual(result["new_count"], 8)
        self.assertEqual(result["overlap_ids"], sorted(known))

    def test_amendments_do_not_create_invitations(self):
        items = [dict(id=i, amendments=[dict(id="E1", kind="extension")]) for i in ("N1", "N2")]
        ids, events, _ = measure(items + [items[0]])
        result = gain(ids, events, ids, {("N1", "E1"): "extension"})
        self.assertEqual(result["new_count"], 0)
        self.assertEqual(result["new_amendments"], [dict(invitation="N2", id="E1", kind="extension")])
        with self.assertRaises(ValueError):
            gain(ids, events, ids, {("N1", "E1"): "correction"})

    def test_lot_file_and_district_scopes(self):
        rows = [dict(id=i, lots=["01", "02"], documents=[
            dict(id="plans", lot="01", accessible=True),
            dict(id="plans", lot="02", accessible=False)]) for i in ("A", "B")]
        _, _, result = measure(rows + [dict(id="A", district="east", lots=["02", "03"])])
        self.assertEqual(result["lots_per_invitation"], 2.5)
        self.assertEqual(result["document_access"], "2/4")
        self.assertEqual(result["district_yield"], "1/2")

    def test_no_sample_is_not_zero_or_perfect_quality(self):
        _, _, result = measure([])
        for name in ("document_access", "lots_per_invitation", "district_yield", "boq_complete"):
            self.assertIsNone(result[name])
        self.assertEqual(result["uncertainty"], "empty")

    def test_invalid_observations(self):
        for group in (
            [dict(id="A", district="D"), dict(id="A", district="F")],
            [dict(id="A", documents=[dict(id="F", lot="1", accessible=True)])],
            [dict(id="A", documents=[dict(id="F", accessible=1)])],
            [dict(id="A", lots="12")], [dict(id="")], [dict(id="a ", buyer="B")],
        ):
            with self.subTest(group=group), self.assertRaises(ValueError):
                measure(group)
