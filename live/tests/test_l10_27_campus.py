"""L10.27 Bihar: a buyer that is an institution with a single campus (IGIMS and CNLU, both in Patna) gives that campus's
district when neither the title nor the issuing office names one. Synthetic rows only; no test touches a network."""
from pathlib import Path
import unittest

import _l06_support as f  # noqa: F401  (the network tripwire)
from live import eproc2 as p
from live import eproc2_export as ee

ROOT = Path(__file__).resolve().parents[2]
CHECKED = ee.ex._instant("2026-12-20T06:00:00Z")
CAMPUS_NOTE = "District {0}: the issuing body {1} has one campus, in {0} district."
TITLE_NOTE = "District {}: named in the tender title."
BODY_NOTE = "District {0}: the issuing office {1} is an urban local body in {0} district."
IGIMS = "Indira Gandhi Institute Of Medical Sciences"  # as the live site shows the buyer
CNLU = "Chanakya National Law University"
DEPTS = {1: ("Government of Bihar", 0), 2: (IGIMS, 1), 3: ("Engineering Cell, IGIMS", 2), 4: (CNLU, 1),
         5: ("Chanakya National Law University(HQ)", 4), 6: ("Vaishal Patliputra Dugdh Utpadak Sahkari Sangh Ltd", 1),
         7: ("VPDUSSL (HQ)", 6), 8: ("Bihar State Milk Cooperative Federation Limited", 1), 9: ("PIPRA NAGAR PANCHAYAT", 2),
         10: ("Works Division Gaya", 2)}


def tender(title, dept, detail=None):
    row = p.Row(id=900200, ref="DEMO/REF/27", title=title, dept=dept, published=1797309000000, end=1798111800000,
                status=3, cancelled=False)
    return ee.to_tender(row, DEPTS, CHECKED, detail)


def district(title, dept):
    lot = tender(title, dept)["lots"][0]
    return lot.get("district"), lot["notes"][2:]


class Campus(unittest.TestCase):
    def test_the_table_names_districts_of_bihar_and_each_entry_cites_a_source(self):
        self.assertEqual(ee.CAMPUSES, {"Indira Gandhi Institute of Medical Sciences": "Patna",
                                       "Chanakya National Law University": "Patna"})
        self.assertTrue(set(ee.CAMPUSES.values()) <= set(ee.DISTRICTS))
        text = (ROOT / "live" / "eproc2_export.py").read_text(encoding="utf-8")
        self.assertIn("education.gov.in", text)
        self.assertIn("https://cnlu.ac.in/", text)

    def test_a_buyer_with_one_campus_and_no_named_district_gets_the_campus_district(self):
        self.assertEqual(district("Group A: Microbiology Automated Blood Culture System", 2), ("Patna", [CAMPUS_NOTE.format("Patna", IGIMS)]))
        self.assertEqual(district("ANNUAL MAINTENANCE CONTRACT (CAMC) FOR WATER COOLERS", 3), ("Patna", [CAMPUS_NOTE.format("Patna", IGIMS)]))
        self.assertEqual(district("Vehicle Parking Shed Cover near Gate No. 03", 5), ("Patna", [CAMPUS_NOTE.format("Patna", CNLU)]))
        self.assertEqual(district("Vehicle Parking Shed", 4), ("Patna", [CAMPUS_NOTE.format("Patna", CNLU)]))

    def test_the_record_is_valid_and_renders(self):
        record = tender("Group B: Hematology Multipurpose Centrifuge", 2)
        self.assertEqual(record["lots"][0]["district"], "Patna")
        self.assertTrue(ee.valid(record))
        ee.render([record])

    def test_a_title_naming_one_district_keeps_the_title_rule(self):
        self.assertEqual(district("Repair of hostel at Gaya", 2), ("Gaya", [TITLE_NOTE.format("Gaya")]))

    def test_a_title_naming_two_districts_gives_none(self):
        self.assertEqual(district("Ambulance service between Gaya and Patna", 2), (None, []))
        self.assertEqual(ee.district_of("Road from Gaya to Patna", None, IGIMS), (None, None))

    def test_an_office_naming_districts_is_never_overruled(self):
        self.assertEqual(district("Repair", 10)[0], "Gaya")  # the office names one district: the office rule
        self.assertEqual(ee.district_of("Repair", "Works Division Gaya and Patna", IGIMS), (None, None))

    def test_an_urban_local_body_office_keeps_the_body_rule(self):
        self.assertEqual(district("Repair", 9), ("Supaul", [BODY_NOTE.format("Supaul", "PIPRA NAGAR PANCHAYAT")]))

    def test_bodies_with_more_than_one_campus_or_a_longer_name_get_none(self):
        self.assertEqual(district("Supply of AFFS machine", 7), (None, []))
        self.assertEqual(district("Supply of milk powder", 8), (None, []))
        self.assertEqual(ee.district_of("X", None, "Chanakya National Law University Extension Centre"), (None, None))
        self.assertEqual(ee.district_of("X", None, "Indira Gandhi Institute"), (None, None))
        self.assertEqual(ee.district_of("X", None, None), (None, None))
        self.assertEqual(ee.district_of("X", None, ""), (None, None))

    def test_case_and_punctuation_are_ignored(self):
        self.assertEqual(ee.district_of("X", None, "INDIRA GANDHI INSTITUTE OF MEDICAL SCIENCES.")[0], "Patna")
        self.assertEqual(ee.district_of("X", None, "chanakya  national-law university")[0], "Patna")

    def test_the_old_two_argument_call_is_unchanged(self):
        self.assertEqual(ee.district_of("Road at Gaya", None), ("Gaya", TITLE_NOTE.format("Gaya")))
        self.assertEqual(ee.district_of("Road", None), (None, None))

    def test_a_row_with_no_match_carries_no_district_and_no_extra_note(self):
        lot = tender("Supply of milk powder", 8)["lots"][0]
        self.assertNotIn("district", lot)
        self.assertEqual(len(lot["notes"]), 2)


if __name__ == "__main__":
    unittest.main()
