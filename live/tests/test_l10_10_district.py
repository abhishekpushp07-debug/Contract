"""L10.10 District: a Bihar lot names its district when the tender's title, or else the issuing office, names
exactly one of the 38 districts as whole words. Synthetic rows only; no test touches a network."""
import json
from pathlib import Path
from unittest.mock import patch

import _l06_support as f
from live import eproc2 as p
from live import eproc2_export as ee
from live import gepnic_export as ex

ROOT = Path(__file__).resolve().parents[2]
CHECKED = ee.ex._instant("2026-12-20T06:00:00Z")
TITLE_NOTE = "District {}: named in the tender title. The exact worksite is not confirmed."
OFFICE_NOTE = 'District {}: named in the issuing office "{}". The exact worksite is not confirmed.'
# the root, the department, and an issuing division
DEPTS = {1: ("Government of Bihar", 0), 2: ("Demo Roads Department", 1), 3: ("Building Division, Saharsa", 2),
         4: ("Building Division, Gaya and Patna", 2), 5: ("Patna Roads Department", 1), 6: ("Government of Patna", 0),
         7: ("Road Construction Department", 1), 8: ("Works Division Gaya", 7)}


def tender(title, dept=2, detail=None):
    row = p.Row(id=900100, ref="DEMO/REF/1", title=title, dept=dept, published=1797309000000, end=1798111800000,
                status=3, cancelled=False)
    return ee.to_tender(row, DEPTS, CHECKED, detail)


def district(title, dept=2, detail=None):
    lot = tender(title, dept, detail)["lots"][0]
    return lot.get("district"), lot["notes"][2:]


class Table(f.Offline):
    def test_the_constant_equals_what_the_directory_gives(self):
        directory = json.loads((ROOT / "geo" / "data" / "directory.json").read_text(encoding="utf-8"))
        snapshot = directory["snapshot"]
        bihar = [r["key"] for r in directory["regions"] if r["kind"] == "state" and r["label"] == "Bihar"]
        self.assertEqual(len(bihar), 1)
        mine = {r["label"]: tuple([r["label"]] + [a for a in r["aliases"] if a.isascii() and a != r["label"]])
                for r in directory["regions"]
                if r["kind"] == "district" and r["parent"] == bihar[0] and r["verified"] and r["start"] <= snapshot
                and (r["end"] is None or r["end"] > snapshot)}
        self.assertEqual(len(mine), 38)
        self.assertEqual(ee.DISTRICTS, mine)
        self.assertEqual(list(ee.DISTRICTS), sorted(ee.DISTRICTS))


class Fixed(f.Offline):
    def test_a_title_naming_one_district_gives_it_with_the_title_note(self):
        cases = (("CONSTRUCTION OF PCC ROAD IN MANDAL KARA MADHEPURA.", "Madhepura"),
                 ("Repair of bridge, Purnea (Bihar)", "Purnia"),
                 ("Drain works at East Champaran-Motihari", "East Champaran"),
                 ("Supply at west  CHAMPARAN, ward 3", "West Champaran"),
                 ("Paschim Champaran school building", "West Champaran"),
                 ("Works at Kaimur (Bhabua)", "Kaimur"),
                 ("Road Gaya.Patna.Gaya", None))
        for title, want in cases:
            with self.subTest(title):
                self.assertEqual(district(title)[0], want)
                if want:
                    self.assertEqual(district(title), (want, [TITLE_NOTE.format(want)]))

    def test_the_lot_gets_the_label_and_the_note_last_and_nothing_else_changes(self):
        plain, named = tender("Construction of road at Demo Ward 4"), tender("Construction of road at Demo Ward 4 Madhepura")
        lot = named["lots"][0]
        self.assertEqual((lot.pop("district"), lot["notes"].pop()), ("Madhepura", TITLE_NOTE.format("Madhepura")))
        plain["title"] = named["title"] = lot["title"] = plain["lots"][0]["title"] = "T"
        self.assertEqual(named, plain)
        self.assertNotIn("district", tender("Construction of road at Demo Ward 4")["lots"][0])

    def test_the_issuing_office_names_it_when_the_title_names_none(self):
        self.assertEqual(district("Repair of school building", dept=3), ("Saharsa", [OFFICE_NOTE.format("Saharsa", "Building Division, Saharsa")]))
        detail = {"estimate": None, "offices": ["Government of Bihar", "Demo Roads Department", "Works Division Gaya"]}
        self.assertEqual(district("Repair of school building", dept=3, detail=detail),
                         ("Gaya", [OFFICE_NOTE.format("Gaya", "Works Division Gaya")]))  # the detail's office beats the tree's
        self.assertEqual(district("Repair near Siwan", dept=3)[0], "Siwan")  # the title first

    def test_a_district_inside_another_word_is_not_a_match(self):
        for title in ("Gayatri temple repair", "Supply to Gayas", "Patnawala road", "Sarangarh road", "Airan Saran1", "Bansaran"):
            with self.subTest(title):
                self.assertIsNone(district(title, dept=2)[0])
        self.assertEqual(district("Road at Saran")[0], "Saran")
        self.assertEqual(district("Road at Saran1")[0], None)

    def test_the_root_or_the_state_seat_in_a_department_name_is_no_district(self):
        self.assertEqual(district("Repair of school building", dept=6), (None, []))      # a chain of only the root
        self.assertEqual(district("Repair of school building", dept=1), (None, []))
        self.assertEqual(district("Repair of school building", dept=5)[0], "Patna")      # a level below the root is an issuing office
        detail = {"estimate": None, "offices": ["Patna Roads Department"]}
        self.assertEqual(district("Repair", dept=2, detail=detail), (None, []))          # one office: not a division
        self.assertEqual(district("Repair", dept=6, detail={"estimate": None, "offices": ["Patna HQ"]}), (None, []))

    def test_two_districts_in_the_title_fall_to_the_office_then_to_none(self):
        self.assertEqual(district("Road from Gaya to Patna", dept=3),
                         ("Saharsa", [OFFICE_NOTE.format("Saharsa", "Building Division, Saharsa")]))
        self.assertEqual(district("Road from Gaya to Patna", dept=4), (None, []))
        self.assertEqual(district("Road from Gaya to Purnea", dept=2), (None, []))
        # an office that is ambiguous does not fall back to the department chain
        detail = {"estimate": None, "offices": ["Government of Bihar", "Division Gaya Patna"]}
        self.assertEqual(district("Repair", dept=3, detail=detail), (None, []))
        # the same district twice, or by two spellings, is still one district
        self.assertEqual(district("Purnia and Purnea roads")[0], "Purnia")

    def test_the_stored_detail_estimate_notes_come_before_the_district_note(self):
        detail = {"estimate": 5000, "offices": ["Government of Bihar", "Demo Roads Department"], "docs": [["A", "pdf", 10, "r"]]}
        notes = tender("Road at Gaya", detail=detail)["lots"][0]["notes"]
        self.assertEqual(len(notes), 5)
        self.assertTrue(notes[3].startswith("Documents published"))
        self.assertEqual(notes[-1], TITLE_NOTE.format("Gaya"))


class Refused(f.Offline):
    def record(self, **lot):
        record = tender("Road at Gaya")
        record["lots"][0].update(lot)
        return record

    def test_the_validator_accepts_each_label_with_bihar_and_nothing_else(self):
        self.assertTrue(all(ee.valid(self.record(district=label)) for label in ee.DISTRICTS))
        for bad in ("Gaya ", "gaya", "Kolkata", "Purnea", "बिहार", "", None, 7, ["Gaya"]):
            with self.subTest(bad):
                self.assertFalse(ee.valid(self.record(district=bad)))
        for state in ("Delhi", "Jharkhand", None):
            with self.subTest(state):
                self.assertFalse(ee.valid(self.record(state=state, district="Gaya")))
        record = self.record(district="Gaya")
        del record["lots"][0]["state"]
        self.assertFalse(ee.valid(record))
        self.assertTrue(ex.valid(self.record(district="Gaya")))  # L10.13: the general check knows districts, any of the 36 states
        self.assertTrue(ex.valid(self.record(state="Delhi", district="Gaya")))  # and only eproc2_export insists on Bihar's 38
        self.assertFalse(ee.valid(None))

    def test_render_refuses_a_bad_district(self):
        with self.assertRaises(ex.Refused) as r:
            ee.render([self.record(district="Kolkata")])
        self.assertEqual(r.exception.args, ("record-invalid",))
        with self.assertRaises(ex.Refused):
            ee.render([self.record(state="Delhi", district="Gaya")])
        self.assertTrue(ee.render([self.record(district="Gaya")]).startswith(b"["))

    def test_an_export_with_a_bad_district_writes_nothing(self):
        f.run(self.state)
        real = ee.to_tender

        def bad(*args, **kw):
            record = real(*args, **kw)
            record["lots"][0]["district"] = "Kolkata"
            return record
        before = f.files(self.dir)
        with patch.object(ee, "to_tender", bad):
            code, out = ee.export(self.state, self.editions, f.NOW)
        self.assertEqual((code, out["reasons"], out["edition"]), (2, ["record-invalid"], None))
        self.assertEqual(f.files(self.dir), before)
        self.assertEqual(list(self.editions.iterdir()), [])

    def test_the_merge_accepts_a_bihar_district_and_the_site_refuses_none_of_them(self):
        from live import editions
        # L10.13: the merge uses the general check, which GePNIC districts need; eproc2_export keeps its Bihar check
        self.assertIs(editions.ex.valid, ex.valid)
        self.assertIs(editions.ex.render, ex.render)
        self.assertFalse(hasattr(editions, "valid"))


class Replay(f.Offline):
    def test_the_same_input_twice_gives_identical_bytes(self):
        titles = ("Road at Madhepura", "Gaya and Patna roads", "Gayatri school")
        once = ee.render([tender(t, dept=3) | {"id": f"bihar-{i}"} for i, t in enumerate(titles)])
        again = ee.render([tender(t, dept=3) | {"id": f"bihar-{i}"} for i, t in enumerate(titles)])
        self.assertEqual(once, again)
        self.assertIn(b'"district":"Madhepura"', once)
        self.assertIn(b'"district":"Saharsa"', once)
        self.assertNotIn(b"Gaya", once.replace(b"Gaya and Patna roads", b"").replace(b"Gayatri school", b""))

    def test_two_exports_of_one_state_write_identical_files(self):
        f.run(self.state)
        first = ee.export(self.state, self.editions, f.NOW)
        data = (self.editions / "bihar" / "current.json").read_bytes()
        second = ee.export(self.state, self.editions, f.NOW)
        self.assertEqual((first[0], second[1]["changed"]), (0, False))
        self.assertEqual((self.editions / "bihar" / "current.json").read_bytes(), data)
