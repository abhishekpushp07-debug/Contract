"""Synthetic register observations and checks against the public name directory."""

from copy import deepcopy
from datetime import date, timedelta
import json
import unittest

if __package__:
    from .import_archive import prepare
    from .worksites import CONFLICT, DIRECTORY, ROOT, UNMAPPED, enrich
else:
    from import_archive import prepare
    from worksites import CONFLICT, DIRECTORY, ROOT, UNMAPPED, enrich


REGISTER = "https://bsbccl.bihar.gov.in/new_v/NewTenderDetails.aspx?TenderD=NewTenderDetails.aspx"
FILE = "https://bsbccl.bihar.gov.in/example.pdf"
STAMP = "2026-12-11T18:30:00+00:00"
REFERENCE = "NIT-WORKSITE-TEST"


def example(*places, state="Bihar", district=""):
    sites = [
        dict(state=state, district=name, city="", quote=quote, row_reference=REFERENCE,
             url=REGISTER, basis="Published work subject, named site or district")
        for name, quote in places
    ]
    return dict(
        reference=REFERENCE, title="School renovation", state=state, district=district,
        source_url=REGISTER, observed_at=STAMP, source_body_sha256="a" * 64,
        listing_evidence=[dict(url=REGISTER, fetched_at=STAMP, sha256="a" * 64)],
        work_locations=sites,
        geo_evidence=dict(url=REGISTER, row_reference=REFERENCE,
                          basis="Explicit location in official work subject",
                          quote=" / ".join(s["quote"] for s in sites)),
    )


def imported(row):
    return prepare(row)["lots"][0]


class DirectoryNames(unittest.TestCase):
    def test_nationwide_is_one_region_with_no_state_or_district(self):
        day = DIRECTORY.snapshot
        self.assertEqual(DIRECTORY.coverage(day, "national")["verified_keys"], ["IN"])
        match = DIRECTORY.resolve(dict(id="national", source="scope", date=day,
                                       raw="All India", nationwide=True))
        self.assertEqual((match["key"], match["label"], match["kind"]), ("IN", "India", "national"))
        self.assertTrue(match["verified"])
        for field in ("state_code", "parent", "district"):
            self.assertIsNone(match[field])
        self.assertEqual(DIRECTORY.search("भारत", day)[0]["key"], "IN")

    def test_dated_bilingual_directory(self):
        day = DIRECTORY.snapshot
        self.assertEqual(DIRECTORY.coverage(day, "state")["verified"], 28)
        self.assertEqual(DIRECTORY.coverage(day, "ut")["verified"], 8)
        districts = DIRECTORY.coverage(day)["verified_keys"]
        self.assertEqual(sum(key.startswith("IN-BR-") for key in districts), 38)
        self.assertEqual(len(districts), 54)
        data = json.loads((ROOT / "geo/data/directory.json").read_text(encoding="utf-8"))
        for place in data["regions"]:
            with self.subTest(key=place["key"]):
                self.assertTrue(place["evidence"].startswith("https://"))
                self.assertRegex(place["hi"], "[\u0900-\u097f]")
                for spelling in (place["label"], *place["aliases"]):
                    matches = DIRECTORY.search(spelling, day, place["kind"], place["parent"])
                    self.assertEqual([m["key"] for m in matches], [place["key"]])

    def test_district_aliases_are_limited_to_the_parent_and_snapshot(self):
        day = DIRECTORY.snapshot
        for name in ("Purnia", "  PURNEA  ", "पूर्णिया"):
            rows = DIRECTORY.search(name, day, "district", "IN-BR")
            self.assertEqual([r["key"] for r in rows], ["IN-BR-PURNIA"])
            self.assertFalse(DIRECTORY.search(name, day, "district", "IN-MH"))
            self.assertFalse(DIRECTORY.search(name, day, "city"))
        earlier = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
        self.assertFalse(DIRECTORY.search("दरभंगा", earlier))


class WorksiteImport(unittest.TestCase):
    def test_partial_work_districts_keep_source_precision_and_order_is_stable(self):
        row = example(("Purnea", "Dist.-Purnea"), ("दरभंगा", "दरभंगा जिला"),
                      ("Purnia", "Purnia District"), ("Patna", "Building, Patna"))
        original = deepcopy(row)
        item = prepare(row)
        lot = item["lots"][0]
        self.assertEqual(lot["workDistricts"], ["Darbhanga", "Purnia"])
        self.assertNotIn("district", lot)
        self.assertNotIn("city", lot)
        self.assertIn("Darbhanga, Purnia", lot["notes"][-1])
        saved = deepcopy(item)
        self.assertEqual(enrich(item, row), saved)
        self.assertEqual(row, original)

    def test_single_partial_district_does_not_cover_the_whole_notice(self):
        lot = imported(example(("Gaya", "District - Gaya")))
        self.assertEqual(lot["workDistricts"], ["Gaya"])
        self.assertNotIn("district", lot)
        self.assertNotIn("workDistricts", imported(example(("Gaya", "New building, Gaya"))))

    def test_spelling_on_the_source_is_preserved(self):
        lot = imported(example(("Purnia", "Purnia District"), district="Purnea"))
        self.assertEqual(lot["district"], "Purnea")
        self.assertNotIn("workDistricts", lot)

    def test_no_inference_from_title_buyer_meeting_or_delivery(self):
        row = dict(reference=REFERENCE, title="School construction in Patna District",
                   source_url=REGISTER, source_jurisdiction="Bihar", event_venue="Patna",
                   delivery_district="Patna", buyer_state="Bihar")
        for extra in ({}, {"state": "Bihar", "district": "Patna"}):
            lot = imported({**row, **extra})
            self.assertFalse({"state", "district", "city", "workDistricts"} & lot.keys())
        for role in ("delivery", "meeting", "buyer", "venue", "issuer"):
            row = example(("Patna", "Patna District"), district="Patna")
            row["work_locations"][0]["role"] = role
            self.assertNotIn("state", imported(row))

    def test_unbound_or_contradictory_observations_are_withheld(self):
        for field, value in (("source_body_sha256", "b" * 64), ("reference", "NIT-OTHER"),
                             ("listing_evidence", []), ("geography_evidence", {}),
                             ("state", "Unknown"), ("observed_at", "2026-12-12")):
            row = example(("Patna", "Patna District"), district="Patna")
            row[field] = value
            self.assertNotIn("state", imported(row))
        row = example(("Patna", "Patna District"), ("Gaya", "Gaya District"))
        row["work_locations"][1]["state"] = "Goa"
        self.assertNotIn("state", imported(row))
        row = example(("Patna", "Patna District"), district="Gaya")
        self.assertEqual(imported(row)["notes"][-1], CONFLICT)
        row = example(("Missing", "Missing District"), district="Missing")
        self.assertEqual(imported(row)["notes"][-1], UNMAPPED)

    def test_local_observation_date_is_separate_from_issue_date(self):
        row = example(("Gaya", "Gaya District"), district="Gaya")
        row["issue_date"] = "2022-11-03"
        self.assertEqual(imported(row)["district"], "Gaya")
        row["observed_at"] = row["listing_evidence"][0]["fetched_at"] = "2026-12-11T18:29:59Z"
        self.assertNotIn("district", imported(row))

    def test_longer_name_vetoes_a_shorter_match_without_promoting_the_title(self):
        for prefix in ("South", "Eastern"):
            row = example(("West Khasi Hills", "West Khasi Hills District"),
                          state="Meghalaya", district="West Khasi Hills")
            row["title"] = f"Road work in {prefix} West Khasi Hills District"
            lot = imported(row)
            self.assertEqual(lot["state"], "Meghalaya")
            self.assertEqual(lot["notes"][-1], CONFLICT)
            self.assertNotIn("district", lot)
            self.assertNotIn("workDistricts", lot)

    def test_conflicting_work_district_with_either_word_order_is_held_for_review(self):
        for title in ("Road construction in Patna District", "Renovation in District - Patna"):
            for district in ("Gaya", ""):
                with self.subTest(title=title, district=district):
                    row = example(("Gaya", "Gaya District"), district=district)
                    row["title"] = title
                    original = deepcopy(row)
                    lot = imported(row)
                    self.assertEqual(lot["state"], "Bihar")
                    self.assertEqual(lot["notes"][-1], CONFLICT)
                    self.assertNotIn("district", lot)
                    self.assertNotIn("workDistricts", lot)
                    self.assertEqual(row, original)

    def test_multi_site_reference_alternate_spelling_and_meeting_are_not_conflicts(self):
        row = example(("Gaya", "Gaya District"), ("Patna", "District - Patna"))
        for title in ("Repairs in Patna District and Gaya District", "Construction in District - Patna"):
            row["title"] = title
            self.assertEqual(imported(row)["workDistricts"], ["Gaya", "Patna"])
        row = example(("Purnea", "Purnea District"), district="Purnea")
        for title in ("Construction in Purnia District", "Construction meeting in Gaya District",
                      "Renovation in District - Patna and Purnia"):
            row["title"] = title
            self.assertEqual(imported(row)["district"], "Purnea")

    def test_verified_document_location_requires_matching_reference_digest_and_page(self):
        row = example(district="Patna")
        basis = "Work table row 2 assigns the work to Patna district."
        row["geo_evidence"] = dict(url=FILE + "#page=3", quote="Patna", basis=basis)
        row["documents"] = [dict(url=FILE, sha256="b" * 64)]
        row["verified_page_facts"] = [
            dict(url=FILE, reference=REFERENCE, district="Patna", physical_page=3,
                 location_note=basis, sha256="b" * 64)
        ]
        self.assertEqual(imported(row)["district"], "Patna")
        for field, value in (("reference", "Other"), ("sha256", "d" * 64), ("physical_page", 4)):
            altered = deepcopy(row)
            altered["verified_page_facts"][0][field] = value
            self.assertNotIn("district", imported(altered))

    def test_does_not_apply_notice_fields_to_individual_lots(self):
        row = example(("Gaya", "Gaya District"))
        for lots in ([{"id": "01"}], [{"id": "notice"}, {"id": "02"}]):
            item = {"lots": lots}
            original = deepcopy(item)
            self.assertEqual(enrich(item, row), original)
            self.assertEqual(enrich(item), original)


if __name__ == "__main__":
    unittest.main()
