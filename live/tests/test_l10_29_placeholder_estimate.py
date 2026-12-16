"""L10.29 A placeholder estimate: the portals print ₹1 as the estimated value of an RFP, an EOI or an empanelment that has
no value. An estimate below ESTIMATE_FLOOR (₹100) becomes no lot.estimate and a note that says what the portal showed, so
the value sort ("Lowest value") and the value range never treat it as a price. Synthetic rows only; no network."""
import unittest

import _l06_support as f  # noqa: F401  (the network tripwire)
from live import eproc2 as p
from live import eproc2_export as ee
from live import gepnic_export as ex

NOTE = "The portal shows ₹{} as the estimated value, a placeholder rather than a price, so no estimate is shown."
CHECKED = ex._instant("2026-12-20T06:00:00Z")
DEPTS = {1: ("Government of Bihar", 0), 2: ("Education Department", 1)}


def bihar(estimate):
    row = p.Row(id=900300, ref="RFP/DEMO/1", title="Request for proposal for supply of library books", dept=2,
                published=1797309000000, end=1798111800000, status=3, cancelled=False)
    return ee.to_tender(row, DEPTS, CHECKED, {"estimate": estimate, "offices": []})["lots"][0]


def gepnic(fields):
    lot = {"id": "notice", "notes": []}
    ex.values(lot, fields)
    return lot


class Placeholder(unittest.TestCase):
    def test_the_floor_and_the_wording(self):
        self.assertEqual(ex.ESTIMATE_FLOOR, 100)
        self.assertEqual(ex.PLACEHOLDER_NOTE, NOTE)

    def test_a_bihar_estimate_of_one_rupee_is_no_estimate_and_a_note(self):
        lot = bihar(1)
        self.assertNotIn("estimate", lot)
        self.assertIn(NOTE.format(1), lot["notes"])
        self.assertNotIn(ee.ESTIMATE_NOTE, lot["notes"])

    def test_a_bihar_estimate_at_the_floor_is_kept(self):
        lot = bihar(100)
        self.assertEqual(lot["estimate"], 100)
        self.assertIn(ee.ESTIMATE_NOTE, lot["notes"])
        self.assertFalse(any(n.startswith("The portal shows ₹") for n in lot["notes"]))

    def test_just_below_the_floor_is_a_placeholder(self):
        self.assertNotIn("estimate", bihar(99))
        self.assertIn(NOTE.format(99), bihar(99)["notes"])

    def test_a_real_bihar_estimate_is_unchanged(self):
        lot = bihar(14039067)
        self.assertEqual(lot["estimate"], 14039067)
        self.assertEqual(lot["notes"][-1], ee.ESTIMATE_NOTE)

    def test_a_gepnic_estimate_of_one_rupee_is_no_estimate_and_a_note(self):
        lot = gepnic({"estimate": 1})
        self.assertNotIn("estimate", lot)
        self.assertEqual(lot["notes"], [NOTE.format(1)])

    def test_a_real_gepnic_estimate_and_its_emd_are_unchanged(self):
        lot = gepnic({"estimate": 2500000, "emd": 50000})
        self.assertEqual((lot["estimate"], lot["emd"]), (2500000, 50000))
        self.assertEqual(lot["notes"], [ex.ESTIMATE_NOTE])

    def test_a_placeholder_estimate_leaves_the_emd_alone(self):
        lot = gepnic({"estimate": 1, "emd": 1})
        self.assertNotIn("estimate", lot)
        self.assertEqual(lot["emd"], 1)  # an EMD is a deposit, not a price: never judged here

    def test_no_estimate_field_adds_nothing(self):
        self.assertEqual(gepnic({}), {"id": "notice", "notes": []})

    def test_the_records_stay_valid(self):
        row = p.Row(id=900301, ref="RFP/DEMO/2", title="Empanelment of agencies", dept=2,
                    published=1797309000000, end=1798111800000, status=3, cancelled=False)
        record = ee.to_tender(row, DEPTS, CHECKED, {"estimate": 1, "offices": []})
        self.assertTrue(ee.valid(record))
        ee.render([record])


if __name__ == "__main__":
    unittest.main()
