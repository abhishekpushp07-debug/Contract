"""L04.01 Map: one stored GePNIC tender becomes one Tender record (lib/catalogue.ts) with its
IST deadline, the portal origin as its source and never a worksite."""
from copy import deepcopy

import _l04_support as f
from live import gepnic_export as ex
from live import gepnic_store as st

NOTE = "Portal tender ID {}. Search this ID on the portal; it has no stable public link to one tender."
RECORD_A = {
    "id": "gepnic-demo-2026_DEMO_100001_1", "reference": "DWB/SWD/001/2026-27",
    "title": "Desilting of Storm Water Drain Reach 1", "buyer": "Demo Water Board", "division": "Works Division",
    "category": "Water systems", "source": "https://etenders.demo.example/", "checked": "2026-12-19T08:00:00+00:00",
    "issued": "2026-12-14",
    "lots": [{"id": "notice", "title": "Desilting of Storm Water Drain Reach 1", "deadline": "2026-12-22T09:00",
              "timeZone": "IST", "evidence": [], "changes": [], "notes": [NOTE.format(f.A)],
              "aliases": [f.A, "DWB/SWD/001/2026-27"]}]}


class Map(f.Offline):
    def stored(self, code="demo", tender_id=f.A):
        return st.load(self.state / "store.json", "store")[code][tender_id]

    def test_a_stored_tender_maps_to_the_exact_record(self):
        self.assertEqual(ex.to_tender("demo", f.ORIGIN, f.A, self.stored()), RECORD_A)

    def test_no_reference_falls_back_to_the_tender_id_and_a_one_part_chain_has_no_division(self):
        record = ex.to_tender("demo", f.ORIGIN, f.B, self.stored(tender_id=f.B))
        self.assertEqual((record["reference"], record["lots"][0]["aliases"]), (f.B, [f.B]))
        self.assertNotIn("division", record)
        # 19:00 UTC on 13 December is 00:30 IST on the 14th; 12:00 UTC closing is 17:30 IST.
        self.assertEqual((record["issued"], record["lots"][0]["deadline"]), ("2026-12-14", "2026-12-21T17:30"))
        self.assertEqual(record["category"], "Goods supply")  # L10.28: a plain supply (laptops is not the word laptop)

    def test_the_listing_wins_over_the_detail_and_no_worksite_or_deep_link_is_made(self):
        entry = self.stored()
        entry["fields"]["page"]["title"] = "Desilting of Storm Water Drain Reach 1 (corrigendum)"
        record = ex.to_tender("demo", f.ORIGIN, f.A, entry)
        self.assertEqual(record["title"], record["lots"][0]["title"])
        self.assertTrue(record["title"].endswith("(corrigendum)"))
        self.assertEqual(record["source"], f.ORIGIN + "/")
        self.assertFalse({"state", "district", "city", "workDistricts"} & (set(record) | set(record["lots"][0])))

    def test_categories_follow_import_archive(self):
        from scripts import import_archive as ia
        self.assertEqual(list(ex.LABELS), [(label, pattern) for label, (pattern, _) in ia.LABELS.items()])
        for title in ("Supply of laptop", "Desilting of drain", "Road and water works", "Hiring of vehicles",
                      "Annual maintenance", "Design of a school building"):
            self.assertEqual(ex.categorize(title), ia.categorize(title, {}, "etenders.demo.example")[0])

    def test_a_buyer_over_the_limit_refuses_that_row_and_changes_nothing(self):
        before, entry = f.files(self.state), self.stored()
        entry["fields"]["page"]["org_chain"] = ["\U0001d505" * 129]  # 129 characters, 258 UTF-16 units
        kept = deepcopy(entry)
        record = ex.to_tender("demo", f.ORIGIN, f.A, entry)
        self.assertEqual(ex._row_refusal(record), "buyer-invalid")
        self.assertEqual((entry, f.files(self.state)), (kept, before))
        entry["fields"]["page"]["org_chain"] = ["\U0001d505" * 128]  # exactly at the limit
        self.assertIsNone(ex._row_refusal(ex.to_tender("demo", f.ORIGIN, f.A, entry)))
        self.assertEqual(ex._row_refusal(ex.to_tender("demo", f.ORIGIN, "2026_DEMO/1_1", entry)), "id-invalid")
        self.assertEqual(ex._row_refusal(ex.to_tender("demo", f.ORIGIN, "2026_" + "D" * 120 + "_1_1", entry)),
                         "id-invalid")

    def test_mapping_the_same_row_again_gives_the_same_bytes(self):
        before = f.files(self.state)
        first = st.canon(ex.to_tender("demo", f.ORIGIN, f.A, self.stored()))
        self.assertEqual(st.canon(ex.to_tender("demo", f.ORIGIN, f.A, self.stored())), first)
        self.assertEqual(f.files(self.state), before)
