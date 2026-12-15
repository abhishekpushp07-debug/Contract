"""L10.16 A data note names its basis and no longer says the worksite is not confirmed. The six location
notes keep where a state or district came from (portal, issuer, title, office, PIN code) and say nothing more.
Synthetic rows only; no test touches a network (the tripwire proves it)."""
import unittest

import _l04_support as l4
import test_l10_10_district as d10
import test_l10_13_pin_area as p13
from live import eproc2_export as ee
from live import gepnic_export as ex

DDA = "Delhi Development Authority"


def notes(lot):
    return lot["notes"][1:]


class Constants(unittest.TestCase):
    def test_each_note_has_its_exact_new_wording(self):
        self.assertEqual(ex.PIN_STATE_NOTE, "Listed under {}: the work item's PIN code {}{} is in {}.")
        self.assertEqual(ex.PIN_DISTRICT_NOTE, "District {0}: from the work item's PIN code {1} (PIN areas © GeoNames, CC BY 4.0).")
        self.assertEqual(ex.PORTAL_STATE_NOTE, "Listed under {0}: published on the Government of {0} portal.")
        self.assertEqual(ex.ORG_STATE_NOTE, "Listed under {}: issued by {}.")
        self.assertEqual(ee.DISTRICT_TITLE_NOTE, "District {}: named in the tender title.")
        self.assertEqual(ee.DISTRICT_OFFICE_NOTE, 'District {}: named in the issuing office "{}".')


class Records(l4.Offline):
    def check(self, lot, *basis):
        text = " ".join(lot["notes"])
        for note in lot["notes"]:
            self.assertNotIn("not confirmed", note.lower())
            self.assertNotIn("unconfirmed", note.lower())
        for word in basis:
            self.assertIn(word, text)

    def test_a_portal_state_record(self):
        lot = p13.lot_of(p13.MAH, p13.stored())
        self.assertEqual(lot["state"], "Maharashtra")
        self.check(lot, "portal")

    def test_an_org_state_record(self):
        lot = p13.lot_of(p13.CENTRAL, p13.stored(chain=[DDA, "Division"]))
        self.assertEqual(lot["state"], "Delhi")
        self.check(lot, "issued by")

    def test_a_pin_state_and_district_record(self):
        lot = p13.lot_of(p13.CENTRAL, p13.stored("670141", p13.PLACE))
        self.assertEqual((lot["state"], lot["district"]), ("Kerala", "Kannur"))
        self.check(lot, "PIN code", "GeoNames")
        self.assertEqual(len([n for n in lot["notes"] if "PIN code" in n]), 2)

    def test_an_eproc2_title_district_record(self):
        lot = d10.tender("Repair of bridge, Purnea (Bihar)")["lots"][0]
        self.assertEqual(lot["district"], "Purnia")
        self.check(lot, "portal", "tender title")

    def test_an_eproc2_office_district_record(self):
        lot = d10.tender("Repair of school building", dept=3)["lots"][0]
        self.assertEqual(lot["district"], "Saharsa")
        self.check(lot, "portal", "issuing office")


if __name__ == "__main__":
    unittest.main()
