"""L10.18 A GePNIC lot with a state and no PIN district takes the one district of that state its issuing office, else its
title, names; the PIN table carries current district names with the old ones as aliases. Synthetic rows only; no test
touches a network (the tripwire proves it)."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest

import _l04_support as l4
import test_l10_13_pin_area as p13
from live import eproc2_export as ee
from live import gepnic_export as ex
from live import pin_areas

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "pin_areas.py"
_spec = importlib.util.spec_from_file_location("pin_areas_script_l1018", SCRIPT)
gen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gen)

UP = "https://etender.up.nic.in/nicgep/app"
CENTRAL = "https://etenders.gov.in/eprocure/app"
TITLE_NOTE = "District {}: named in the tender title."
OFFICE_NOTE = 'District {}: named in the issuing office "{}".'
STATE_NOTE = "Listed under {0}: published on the Government of {0} portal."
PIN_DISTRICT = "District {0}: from the work item's PIN code {1} (PIN areas © GeoNames, CC BY 4.0)."
GEONAMES = Path(os.environ.get("GEONAMES_IN", "/tmp/claude-0/s/859558405167/scratchpad/pin/x/IN.txt"))


def lot_of(origin, title, chain, pin=None, buyer_chain=None):
    same = {"title": title, "reference": "R/1", "org_chain": chain}
    extra = {"pincode": pin, "worksite_read": True} if pin else {}
    entry = l4.entry(l4.fields(100001, **same), l4.detail(100001, **same, **extra))
    return ex.to_tender("demo", origin, l4.A, entry)["lots"][0]


class Names(unittest.TestCase):
    def test_a_rename_is_current_and_the_old_name_still_finds_it(self):
        self.assertEqual(pin_areas.area("211001"), ("Uttar Pradesh", "Prayagraj"))
        table = pin_areas.districts("Uttar Pradesh")
        self.assertEqual((table[("prayagraj",)], table[("allahabad",)]), ("Prayagraj", "Prayagraj"))
        self.assertEqual(pin_areas.districts("Maharashtra")[("ahmed", "nagar")], "Ahilyanagar")
        self.assertEqual(pin_areas.districts("Haryana")[("gurgaon",)], "Gurugram")
        self.assertEqual(pin_areas.districts("Nowhere"), {})
        self.assertNotIn(("allahabad",), pin_areas.districts("Bihar"))

    def test_bihar_keeps_the_directory_labels_and_aliases(self):
        bihar = pin_areas.districts("Bihar")
        self.assertEqual((bihar[("kaimur",)], bihar[("kaimur", "bhabua")], bihar[("purnea",)]), ("Kaimur", "Kaimur", "Purnia"))
        self.assertEqual({r[1] for r in pin_areas._DISTRICTS if r[0] == "Bihar"} - set(bihar.values()), set())

    def test_every_rename_target_is_a_label_and_no_old_name_is(self):
        for (state, old), new in gen.RENAMED.items():
            with self.subTest(old):
                labels = {d for s, d, _ in pin_areas._DISTRICTS if s == state}
                self.assertIn(new, labels)
                self.assertNotIn(old, labels)
                self.assertEqual(pin_areas.districts(state)[pin_areas.words(old)], new)

    def test_words_are_casefolded_runs_of_letters_and_digits(self):
        self.assertEqual(pin_areas.words("Nagar-Palika, GHAZIABAD (UP)"), ("nagar", "palika", "ghaziabad", "up"))


class Generator(l4.Offline):
    FIXTURE = p13.text(
        p13.line("211001", "Uttar Pradesh", "Allahabad"), p13.line("224001", "Uttar Pradesh", "Faizabad"),
        p13.line("414001", "Maharashtra", "Ahmed Nagar"), p13.line("431001", "Maharashtra", "Aurangabad"),
        p13.line("800001", "Bihar", "Purnea"), p13.line("122001", "Haryana", "Gurgaon"),
        p13.line("201001", "Uttar Pradesh", "Ghaziabad"))

    def build(self, raw):
        return gen.build(raw, p13.DIRECTORY)

    def test_the_renames_are_applied_and_the_old_names_become_aliases(self):
        scope = p13.load(self.build(self.FIXTURE))
        self.assertEqual((scope["area"]("211001"), scope["area"]("224001"), scope["area"]("414001"), scope["area"]("431001")),
                         (("Uttar Pradesh", "Prayagraj"), ("Uttar Pradesh", "Ayodhya"), ("Maharashtra", "Ahilyanagar"),
                          ("Maharashtra", "Aurangabad")))
        up = scope["districts"]("Uttar Pradesh")
        self.assertEqual((up[("allahabad",)], up[("faizabad",)], up[("ghaziabad",)]), ("Prayagraj", "Ayodhya", "Ghaziabad"))
        mh = scope["districts"]("Maharashtra")
        self.assertEqual((mh[("ahmednagar",)], mh[("ahmed", "nagar")], mh[("aurangabad",)]), ("Ahilyanagar",) * 2 + ("Aurangabad",))
        self.assertEqual(scope["districts"]("Bihar")[("purnea",)], "Purnia")

    def test_the_output_is_deterministic_aliases_included(self):
        self.assertEqual(self.build(self.FIXTURE), self.build(self.FIXTURE))
        self.assertIn("_ALIASES", self.build(self.FIXTURE))

    @unittest.skipUnless(GEONAMES.is_file(), "GeoNames IN.txt not present (set GEONAMES_IN)")
    def test_the_committed_table_equals_the_generator_output_for_the_source_file(self):
        raw = GEONAMES.read_bytes()
        committed = (ROOT / "live" / "pin_areas.py").read_bytes()
        self.assertIn(gen.sha256(raw).hexdigest().encode(), committed)
        run = [sys.executable, "-B", "-I", str(SCRIPT), str(GEONAMES)]
        first = subprocess.run(run, capture_output=True, check=True).stdout
        self.assertEqual(first, subprocess.run(run, capture_output=True, check=True).stdout)
        self.assertEqual(first, committed)


class Match(l4.Offline):
    def test_the_office_beats_the_title(self):
        lot = lot_of(UP, "Road at Lucknow", ["Directorate of Local Bodies UP", "Nagar Palika Parishad Khoda Makanpur Ghaziabad"])
        self.assertEqual(lot["district"], "Ghaziabad")
        self.assertEqual(lot["notes"][1:], [STATE_NOTE.format("Uttar Pradesh"),
                                           OFFICE_NOTE.format("Ghaziabad", "Nagar Palika Parishad Khoda Makanpur Ghaziabad")])
        self.assertTrue(ex.valid(ex.to_tender("up", UP, l4.A, l4.entry(l4.fields(100001, org_chain=["A", "Ghaziabad"])))))

    def test_the_title_is_used_when_the_office_names_none(self):
        lot = lot_of(UP, "Repair of road in Kanpur Nagar", ["Directorate of Local Bodies UP", "Division One"])
        self.assertEqual((lot["state"], lot["district"]), ("Uttar Pradesh", "Kanpur Nagar"))
        self.assertEqual(lot["notes"][2], TITLE_NOTE.format("Kanpur Nagar"))

    def test_a_single_element_chain_has_no_office(self):
        lot = lot_of(UP, "Road at Agra", ["Agra Development Authority"])
        self.assertEqual((lot["district"], lot["notes"][2]), ("Agra", TITLE_NOTE.format("Agra")))

    def test_an_old_name_gives_the_current_district(self):
        lot = lot_of(UP, "Work", ["Board", "Allahabad Division"])
        self.assertEqual((lot["district"], lot["notes"][2]), ("Prayagraj", OFFICE_NOTE.format("Prayagraj", "Allahabad Division")))

    def test_two_districts_in_one_text_give_none_from_that_text(self):
        both = lot_of(UP, "Road at Lucknow", ["Board", "Agra and Meerut Division"])
        self.assertEqual((both["district"], both["notes"][2]), ("Lucknow", TITLE_NOTE.format("Lucknow")))
        none = lot_of(UP, "Road at Lucknow and Kanpur Nagar", ["Board", "Agra and Meerut Division"])
        self.assertNotIn("district", none)
        self.assertEqual(none["notes"][1:], [STATE_NOTE.format("Uttar Pradesh")])

    def test_names_are_whole_words_and_multi_word_names_are_consecutive(self):
        for title in ("Work at Lucknowi", "Work at Gautam Buddha and Nagar", "Work at Agrawal"):
            self.assertNotIn("district", lot_of(UP, title, ["Board"]), title)
        self.assertEqual(lot_of(UP, "work at AGRA.", ["Board"])["district"], "Agra")

    def test_a_district_of_another_state_is_not_taken(self):
        self.assertNotIn("district", lot_of(UP, "Work at Pune", ["Board", "Pune Division"]))

    def test_a_lot_without_a_state_gets_no_district_from_names(self):
        lot = lot_of(CENTRAL, "Road at Lucknow", ["Some Ministry", "Lucknow Division"])
        self.assertNotIn("state", lot)
        self.assertNotIn("district", lot)
        self.assertEqual(lot["notes"], [p13.NOTE.format(l4.A)])

    def test_a_pin_district_wins_and_suppresses_names(self):
        lot = lot_of(UP, "Road at Lucknow", ["Board", "Agra Division"], pin="211001")
        self.assertEqual(lot["district"], "Prayagraj")
        self.assertEqual(lot["notes"][1:], [STATE_NOTE.format("Uttar Pradesh"), PIN_DISTRICT.format("Prayagraj", "211001")])

    def test_a_pin_without_a_district_still_allows_names(self):
        lot = lot_of(UP, "Work", ["Board", "Agra Division"], pin="201301")  # in two districts: state only
        self.assertEqual(lot["district"], "Agra")

    def test_a_central_portal_lot_with_an_issuer_state_takes_names(self):
        lot = lot_of(CENTRAL, "Work", ["Delhi Development Authority", "Division of North West Delhi"])
        self.assertEqual((lot["state"], lot["district"]), ("Delhi", "North West Delhi"))
        self.assertEqual(lot["notes"][1:], [ex.ORG_STATE_NOTE.format("Delhi", "Delhi Development Authority"),
                                           OFFICE_NOTE.format("North West Delhi", "Division of North West Delhi")])

    def test_notes_come_before_the_value_notes(self):
        same = {"title": "Road at Agra", "reference": "R/1", "org_chain": ["Board"]}
        entry = l4.entry(l4.fields(100001, **same), l4.detail(100001, **same, estimate=500000, fee=1000))
        notes = ex.to_tender("up", UP, l4.A, entry)["lots"][0]["notes"]
        self.assertEqual(notes[1:4], [STATE_NOTE.format("Uttar Pradesh"), TITLE_NOTE.format("Agra"), ex.ESTIMATE_NOTE])

    def test_a_title_unsafe_name_is_taken_from_the_office_only(self):
        self.assertEqual(ex.TITLE_UNSAFE, {"Delhi": frozenset({"New Delhi"})})
        title = lot_of("https://govtprocurement.delhi.gov.in/nicgep/app", "Lifts at Janakpuri, New Delhi.", ["PWD", "EE M151"])
        self.assertNotIn("district", title)
        office = lot_of("https://govtprocurement.delhi.gov.in/nicgep/app", "Lifts at Janakpuri", ["PWD", "New Delhi Division"])
        self.assertEqual(office["district"], "New Delhi")
        other = lot_of("https://govtprocurement.delhi.gov.in/nicgep/app", "Lifts at South Delhi, New Delhi.", ["PWD", "EE"])
        self.assertEqual(other["district"], "South Delhi")


class Bihar(unittest.TestCase):
    def test_eproc2_uses_the_shared_notes_and_the_matcher(self):
        self.assertIs(ee.DISTRICT_TITLE_NOTE, ex.DISTRICT_TITLE_NOTE)
        self.assertIs(ee.DISTRICT_OFFICE_NOTE, ex.DISTRICT_OFFICE_NOTE)
        self.assertEqual(ee.districts_in("Works Division Gaya and Pashchim Champaran"), {"Gaya", "West Champaran"})


if __name__ == "__main__":
    unittest.main()
