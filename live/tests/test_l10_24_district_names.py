"""L10.24 Every district of the main states is found under its current name and its common spellings: new RENAMED
entries, ALIASES for the spellings the portals use, and NAMED districts that GeoNames has no PIN for (found by name,
never by PIN). Synthetic rows and the checked-in table only; no test touches a network."""
import importlib.util
import os
from pathlib import Path
import unittest
from unittest import mock

import test_l10_13_pin_area as p13
from live import gepnic_export as ex
from live import pin_areas

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("pin_areas_script_l1024", ROOT / "scripts" / "pin_areas.py")
gen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gen)

UP, MP, MH, WB, JH = "Uttar Pradesh", "Madhya Pradesh", "Maharashtra", "West Bengal", "Jharkhand"
RENAMED = [(MP, "East Nimar", "Khandwa"), (MP, "West Nimar", "Khargone"), (UP, "Kheri", "Lakhimpur Kheri"),
           (UP, "Sant Ravidas Nagar", "Bhadohi"), (MH, "Raigarh", "Raigad"), (WB, "Darjiling", "Darjeeling"),
           (WB, "West Midnapore", "Paschim Medinipur"), (WB, "East Midnapore", "Purba Medinipur"),
           (WB, "North Dinajpur", "Uttar Dinajpur")]
NAMED = [(UP, "Amethi"), (UP, "Hapur"), (UP, "Kasganj"), (UP, "Sambhal"), (UP, "Shamli"), (MP, "Agar Malwa"), (MP, "Harda"),
         (MP, "Maihar"), (MP, "Mauganj"), (MP, "Niwari"), (MP, "Pandhurna"), (MH, "Palghar"), (WB, "Jhargram"), (JH, "Khunti"),
         ("Bihar", "Arwal"), ("Bihar", "Sheohar")]
# (state, issuing office as the portals write it, district)
OFFICES = [
    (UP, "Nagar Palika Parishad Akbarpur Ambedkarnagar", "Ambedkar Nagar"),
    (UP, "Nagar Palika Parishad Jahangirabad Bulandshahar", "Bulandshahr"),
    (UP, "Nagar Palika Parishad Kairana Shamli", "Shamli"),
    (UP, "Nagar Panchayat Mehdawal Santkabirnagar", "Sant Kabir Nagar"),
    (UP, "Nagar Palika Parishad Kasganj Kasganj", "Kasganj"),
    (UP, "Nagar Palika Parishad Sambhal Sambhal", "Sambhal"),
    (UP, "Jal kal Vibhag Nagar Nigam Kanpur", "Kanpur Nagar"),
    (UP, "Nagar Palika Parishad Kanpur Dehat", "Kanpur Dehat"),
    (UP, "Nagar Palika Parishad Baghpat Baghpat", "Bagpat"),
    (UP, "Nagar Palika Parishad Ujhani Badaun", "Budaun"),
    (UP, "Nagar Palika Parishad Hapur Hapur", "Hapur"),
    (UP, "Nagar Panchayat Mailani Lakhimpur", "Lakhimpur Kheri"),
    (UP, "Nagar Panchayat Bansdih Baliya", "Ballia"),
    (UP, "Nagar Panchayat Lalganj Raibareilly", "Raebareli"),
    (UP, "Nagar Panchayat Jayas Amethi", "Amethi"),
    (UP, "Nagar Panchayat Ghisiyabazar Santravidas Nagar", "Bhadohi"),
    (UP, "Nagar Panchayat Kaimganj Farukhabad", "Farrukhabad"),
    (UP, "Nagar Palika Parishad Fatehpur Sikri Agra", "Agra"),
    (UP, "Nagar Palika Parishad Fatehpur Sikri", "Agra"),
    (UP, "Nagar Palika Parishad Bisalpur Pilibheet", "Pilibhit"),
    (MP, "Revenue Deptt. - MC Khandwa - UAD", "Khandwa"),
    (MP, "Ashoknagar-Nagar Parishad Mungaoli - UAD", "Ashok Nagar"),
    (MP, "Khargone-Nagar Palika Khargone  - UAD", "Khargone"),
    (MP, "Aagar-Nagar Palika Aagar Malwa - UAD", "Agar Malwa"),
    (MP, "Harda-Nagar Palika Harda  - UAD", "Harda"),
    (MP, "Niwari-Nagar Parishad Orchha  - UAD", "Niwari"),
    (MP, "Hoshangabad-Nagar Palika Seoni-Malwa  - UAD", "Narmadapuram"),
    (MP, "Nagar Palika Seoni Malwa", "Narmadapuram"),
    (MH, "Collector Chhatrapati Sambhajinagar", "Aurangabad"),
    (MH, "Collector Dharashiv", "Osmanabad"),
]


class Renamed(unittest.TestCase):
    def test_the_current_name_is_the_pins_area_and_the_old_name_finds_it(self):
        for state, old, new in RENAMED:
            with self.subTest(new):
                self.assertEqual(gen.RENAMED[(state, old)], new)
                pins = [pin for s, d, text in pin_areas._DISTRICTS if (s, d) == (state, new) for pin in text.split()]
                self.assertTrue(pins)
                self.assertEqual({pin_areas.area(pin) for pin in pins}, {(state, new)})
                table = pin_areas.districts(state)
                self.assertEqual((table[pin_areas.words(new)], table[pin_areas.words(old)]), (new, new))
                self.assertNotIn(old, {d for s, d, _ in pin_areas._DISTRICTS if s == state})

    def test_each_new_rename_has_a_source(self):
        text = (ROOT / "scripts" / "pin_areas.py").read_text(encoding="utf-8")
        for state, old, new in RENAMED:
            entry = next(line for line in text.splitlines() if f'("{state}", "{old}"): "{new}"' in line)
            self.assertIn("https://", entry, new)


class Spellings(unittest.TestCase):
    def test_an_office_as_the_portals_write_it_gives_the_district(self):
        for state, office, district in OFFICES:
            with self.subTest(office):
                found, note = ex.district_named(state, "Work", office)
                self.assertEqual(found, district)
                self.assertEqual(note, ex.DISTRICT_OFFICE_NOTE.format(district, office))

    def test_kanpur_dehat_wins_over_kanpur(self):
        self.assertEqual(ex.district_named(UP, "Road in Kanpur Dehat", None)[0], "Kanpur Dehat")
        self.assertEqual(ex.district_named(UP, "Road in Kanpur", None)[0], "Kanpur Nagar")

    def test_two_districts_give_none(self):
        self.assertEqual(ex.district_named(UP, "Work", "Nagar Panchayat Maharajganj Azamgarh"), (None, None))

    def test_the_hindi_word_agar_is_not_a_district(self):
        self.assertEqual(ex.district_named(MP, "Agar aap tender bharna chahte hain", None), (None, None))
        self.assertEqual(ex.district_named(MP, "Agar", "Agar"), (None, None))
        self.assertNotIn(("agar",), pin_areas.districts(MP))
        self.assertEqual(ex.district_named(MP, "Road at Aagar", None)[0], "Agar Malwa")

    def test_a_town_holding_a_districts_name_is_its_own_district(self):
        self.assertEqual(ex.district_named(UP, "Road at Fatehpur Sikri", None)[0], "Agra")
        self.assertEqual(ex.district_named(UP, "Road at Fatehpur", None)[0], "Fatehpur")
        self.assertEqual(ex.district_named(MP, "Road at Seoni Malwa", None)[0], "Narmadapuram")
        self.assertEqual(ex.district_named(MP, "Road at Seoni", None)[0], "Seoni")

    def test_spellings_apply_to_their_state_only(self):
        self.assertEqual(ex.district_named(MP, "Road at Kanpur", None), (None, None))
        self.assertEqual(ex.district_named(MH, "Road at Hapur", None), (None, None))


class Named(unittest.TestCase):
    def test_named_districts_are_found_by_name_and_never_by_pin(self):
        listed = set(pin_areas._NAMED)
        self.assertEqual(listed, set(NAMED))
        with_pins = {(s, d) for s, d, _ in pin_areas._DISTRICTS}
        self.assertEqual(listed & with_pins, set())
        for state, label in NAMED:
            with self.subTest(label):
                self.assertEqual(pin_areas.districts(state)[pin_areas.words(label)], label)
        areas = {pin_areas.area(pin) for _, _, text in pin_areas._DISTRICTS for pin in text.split()}
        self.assertEqual({a for a in areas if a in set(NAMED)}, set())

    def test_every_named_entry_of_the_generator_has_an_official_page(self):
        self.assertEqual(set(gen.NAMED), {k for k in NAMED if k[0] != "Bihar"})
        for key, source in gen.NAMED.items():
            self.assertRegex(source, r"^https://[a-z.]+/$", key)

    def test_bihar_has_all_38_districts(self):
        self.assertEqual(len(set(pin_areas.districts("Bihar").values())), 38)
        self.assertEqual(ex.district_named("Bihar", "Work", "Executive Engineer Arwal")[0], "Arwal")
        self.assertEqual(ex.district_named("Bihar", "Road at Sheohar", None)[0], "Sheohar")

    def test_jharkhand_lists_24_districts(self):
        self.assertEqual(len(set(pin_areas.districts(JH).values())), 24)


class Generator(unittest.TestCase):
    FIXTURE = p13.text(p13.line("211001", UP, "Allahabad"), p13.line("800001", "Bihar", "Purnea"))

    def build(self, raw=None):
        return gen.build(raw or self.FIXTURE, p13.DIRECTORY)

    def test_a_pin_listed_under_the_old_and_the_new_name_has_the_one_district(self):
        raw = p13.text(p13.line("450001", MP, "East Nimar"), p13.line("450001", MP, "Khandwa"))
        self.assertEqual(p13.load(self.build(raw))["area"]("450001"), (MP, "Khandwa"))

    def test_the_output_is_deterministic(self):
        self.assertEqual(self.build(), self.build())

    def test_named_districts_are_in_the_name_table_and_not_the_pin_table(self):
        with mock.patch.object(gen, "NAMED", {(UP, "Hapur"): "https://hapur.nic.in/"}):
            scope = p13.load(self.build())
        self.assertEqual(scope["districts"](UP)[("hapur",)], "Hapur")
        self.assertEqual(scope["area"]("211001"), (UP, "Prayagraj"))
        self.assertNotIn("Hapur", {d for _, d, _ in scope["_DISTRICTS"]})

    def test_an_alias_applies_to_a_named_district(self):
        with mock.patch.object(gen, "NAMED", {(MP, "Agar Malwa"): "https://agarmalwa.nic.in/"}):
            scope = p13.load(self.build())
        self.assertEqual(scope["districts"](MP)[("aagar",)], "Agar Malwa")

    def test_a_named_or_renamed_entry_of_an_unknown_state_fails(self):
        with mock.patch.object(gen, "NAMED", {("Nowhere", "Hapur"): "https://hapur.nic.in/"}):
            with self.assertRaises(gen.Failure):
                self.build()
        with mock.patch.object(gen, "RENAMED", {**gen.RENAMED, ("Nowhere", "Old"): "New"}):
            with self.assertRaises(gen.Failure):
                self.build()

    def test_a_named_district_that_has_pins_fails(self):
        with mock.patch.object(gen, "NAMED", {(UP, "Prayagraj"): "https://prayagraj.nic.in/"}):
            with self.assertRaises(gen.Failure):
                self.build()

    def test_the_checked_in_table_is_what_the_generator_writes(self):
        source = Path(os.environ.get("GEONAMES_IN", "/tmp/claude-0/s/859558405167/scratchpad/pin/x/IN.txt"))
        if not source.is_file():
            self.skipTest("GeoNames IN.txt is not available")
        self.assertEqual(gen.build(source.read_bytes(), p13.DIRECTORY).encode("utf-8"),
                         (ROOT / "live" / "pin_areas.py").read_bytes())


if __name__ == "__main__":
    unittest.main()
