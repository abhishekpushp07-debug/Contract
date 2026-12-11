"""Offline checks using synthetic notice rows and the checked-in catalogue."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

if __package__:
    from .import_archive import DATA, load_archive, official, prepare
else:
    from import_archive import DATA, load_archive, official, prepare


REGISTER = "https://bsbccl.bihar.gov.in/new_v/NewTenderDetails.aspx?TenderD=NewTenderDetails.aspx"
FILE = "https://bsbccl.bihar.gov.in/New_V/UploadedImage/PDF/synthetic.pdf"


def notice(**updates):
    return {
        "source_url": REGISTER,
        "reference": "NIT-TEST/2030",
        "title": "Construction of a public school",
        "documents": [{"url": FILE, "role": "NIT"}],
        **updates,
    }


class ImportChecks(unittest.TestCase):
    def import_rows(self, *rows):
        with TemporaryDirectory() as local:
            directory = Path(local) / "india_v3"
            directory.mkdir()
            (directory / "explorer.json").write_text(
                json.dumps({"notices": rows}), encoding="utf-8"
            )
            return load_archive(Path(local))

    def test_empty_or_filtered_files_do_not_turn_register_into_a_document(self):
        for files in [[], [{"url": REGISTER}], [{"url": "https://example.invalid/file.pdf"}]]:
            with self.subTest(files=files):
                item = prepare(notice(documents=files, page=2, ordinal=35))
                self.assertEqual(item["source"], REGISTER)
                lot = item["lots"][0]
                self.assertEqual(lot["evidence"], [])
                self.assertIn("No document link", lot["notes"][0])
                self.assertIn("page 2, row 35", " ".join(lot["notes"]))

    def test_register_and_attachments_are_separate(self):
        item = prepare(notice(documents=[{"url": FILE}, {"url": FILE}], page=2, ordinal=5))
        self.assertEqual([e["url"] for e in item["lots"][0]["evidence"]], [FILE])

    def test_unrelated_urls_and_contact_fields_are_not_imported(self):
        self.assertTrue(official(FILE + "#page=2", document=True))
        for link in [
            "http://bsbccl.bihar.gov.in/file.pdf",
            "https://bsbccl.bihar.gov.in.invalid/file.pdf",
            "https://someone@bsbccl.bihar.gov.in/file.pdf",
            FILE + "?token=example", FILE + "#go", FILE.replace("PDF", "%2e%2e"),
        ]:
            with self.subTest(link=link):
                self.assertIsNone(official(link, document=True))
        self.assertIsNone(prepare(notice(title="Works near Mrs Example residence")))
        self.assertIsNone(prepare(notice(title="Write to contact@example.invalid")))
        item = prepare(notice(title="Computer with MS Office", email="contact@example.invalid"))
        self.assertNotIn("email", item)

    def test_only_documented_disposal_invitations_are_included(self):
        for ref in ["RFP-90", "EOI-90", "NIT-90"]:
            item = prepare(notice(reference=ref, title="Vehicle auction"))
            self.assertEqual(item["category"], "Disposal and auction")
        item = prepare(notice(title="Sealed tenders invited for disposal of boats", reference="ABC"))
        self.assertEqual(item["category"], "Disposal and auction")
        self.assertIsNone(prepare(notice(title="Auction of vehicles", reference="Auction notice 90")))
        self.assertIsNone(prepare(notice(title="Sale of equipment", reference="Notice 90")))
        self.assertIsNone(prepare(notice(title="Vehicle auction", reference="RFP-90", documents=[])))

    def test_disposal_of_waste_is_a_service_and_reverse_auction_can_be_a_purchase(self):
        service = prepare(notice(title="Tender for collection and disposal of municipal waste"))
        self.assertEqual(service["category"], "Waste management services")
        for title in ["Reverse auction for laptops", "Tender for disposal services"]:
            self.assertNotEqual(prepare(notice(title=title))["category"], "Disposal and auction")

    def test_unsupported_fields_stay_unknown(self):
        item = prepare(notice(
            source_jurisdiction="Bihar", listing_end="2030-11-30",
            original_bid_deadline="2030-11-29T17:00", observed_at="2030-11-29",
        ))
        self.assertNotIn("checked", item)
        lot = item["lots"][0]
        for field in ["deadline", "estimate", "emd", "state", "city", "district"]:
            self.assertNotIn(field, lot)
        self.assertIsNone(prepare(notice(primary_type="amendment")))
        self.assertIsNone(prepare(notice(reference=None)))

    def test_curated_lots_take_precedence_over_flat_duplicate(self):
        records, counts = self.import_rows(notice(reference="NIT-04/2026-27"))
        matches = [r for r in records if r["reference"] == "NIT-04/2026-27"]
        self.assertEqual(len(matches), 1)
        self.assertEqual(counts["curated"], 1)
        first, second = matches[0]["lots"]
        self.assertEqual((first["id"], second["id"]), ("01", "02"))
        self.assertEqual(first["changes"], [])
        self.assertEqual(second["changes"][-1]["to"], second["deadline"])

    def test_ambiguous_twins_are_both_withheld_but_reused_numbers_survive(self):
        records, counts = self.import_rows(
            notice(), notice(documents=[]), notice(issue_date="2030-02-18"),
            notice(issue_date="2030-04-25"),
        )
        matches = [r["id"] for r in records if r["reference"] == "NIT-TEST/2030"]
        self.assertEqual(len(set(matches)), 2)
        self.assertEqual(counts["ambiguous"], 1)

    def test_sample_files_are_links_to_documents_and_never_registers(self):
        for tender in json.loads((DATA / "sample.json").read_text(encoding="utf-8")):
            self.assertTrue(official(tender["source"]))
            for lot in tender["lots"]:
                with self.subTest(reference=tender["reference"], lot=lot["id"]):
                    if lot.get("status"):
                        self.assertNotIn("deadline", lot)
                    if not lot["evidence"]:
                        self.assertIn("No document link", " ".join(lot["notes"]))
                    for entry in lot["evidence"] + [c["evidence"] for c in lot["changes"]]:
                        self.assertTrue(official(entry["url"], document=True))
                        self.assertNotEqual(entry["url"].split("#")[0], tender["source"])

    def test_empty_input_does_not_replace_the_archive(self):
        with TemporaryDirectory() as local, self.assertRaises(ValueError):
            load_archive(Path(local))


if __name__ == "__main__":
    unittest.main()
