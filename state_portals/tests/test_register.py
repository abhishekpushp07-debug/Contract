from copy import deepcopy
import unittest

from state_portals import find_invitation, inspect
from state_portals.fixtures import bundle, fixture, portal, sample


class RegisterTests(unittest.TestCase):
    def test_distinct_tenants_do_not_share_lots_or_amendments(self):
        a = fixture(25)["portals"][0]
        b = portal("ridge")
        sample(b, ["Lot", "Deadline"], [("0042", "Lighting", "2", "20-09-2026")])
        report = inspect(bundle(a, b))
        left, right = [p["source_key"] for p in report["profiles"]]
        self.assertEqual(find_invitation(report, left, "0042", "2")["deadline"], "2026-08-08")
        self.assertEqual(find_invitation(report, right, "0042", "2")["deadline"], "2026-09-20")
        self.assertIsNone(find_invitation(report, right, "0042", "1"))
        self.assertIsNone(find_invitation(report, left, "42", "2"))
        self.assertIsNone(find_invitation(report, right, "0042", None))

    def test_conflicting_samples_and_wrong_capture(self):
        a = portal()
        sample(a)
        sample(a, records=[("0042", "Bridge work")])
        with self.assertRaises(ValueError):
            inspect(bundle(a))
        b = portal("ridge")
        sample(b)
        b["pages"][0]["identity"] = a["identity"]
        with self.assertRaises(ValueError):
            inspect(bundle(b))

    def test_support_requires_citation_and_excludes_training_systems(self):
        for name in ("uat2", "sandbox", "training", "test"):
            a = portal(name)
            sample(a)
            report = inspect(bundle(a))
            self.assertEqual(report["profiles"], [])
            self.assertEqual(report["excluded"][0]["reason"], "nonproduction")
        a = portal()
        sample(a)
        a["rules"]["evidence"]["kind"] = "third_party"
        with self.assertRaises(ValueError):
            inspect(bundle(a))

    def test_section_conflicts_and_substituted_detail_ids(self):
        p = fixture(12)
        detail = p["portals"][0]["pages"][1]
        detail["request"]["official_id"] = "42"
        with self.assertRaises(ValueError):
            inspect(p)
        a = portal(default_status="active")
        sample(a, ["Status"], [("52", "Drain repair", "closed")])
        with self.assertRaises(ValueError):
            inspect(bundle(a))

    def test_unprinted_location_roles_stay_unknown(self):
        a = portal()
        sample(a, ["City", "District", "Town 3", "Basin"],
               [("0", "Work", "Harbour", "North", "Lakeside", "Delta")])
        profile, = inspect(bundle(a))["profiles"]
        item, = profile["invitations"]
        self.assertIsNone(item["work_city"])
        self.assertIsNone(item["work_district"])
        self.assertIsNone(item["deliveries"][0]["quantity"])
        self.assertEqual({w["code"] for w in profile["warnings"]},
                         {"unverified_district_role", "unverified_city_role", "incomplete_delivery",
                          "unknown_column"})

    def test_worksite_and_source_fields(self):
        a = portal(district_role="worksite", city_role="worksite", first_page=1)
        sample(a, ["City", "District", "Estimate (lakh)", "Processing Fee", "Deadline"],
               [("10", "Pipe fitting", "Site A", "East", "0.03", "0.2", "29-02-2028")],
               page=1, last_page=1)
        profile, = inspect(bundle(a))["profiles"]
        item, = profile["invitations"]
        self.assertEqual(item["work_city"], "Site A")
        self.assertEqual(item["work_district"], "East")
        self.assertEqual(item["estimate"]["paise"], 300000)
        self.assertEqual(item["fees"][0]["paise"], 20)
        self.assertEqual(item["deadline"], "2028-02-29")
        self.assertEqual(profile["pages"][0]["page_basis"], "caller")

    def test_estimate_points_to_exact_page_row_and_original_header(self):
        a = portal()
        sample(a)
        sample(a, ["City", " Estimate (lakh) "],
               [("0500", "Desk repair", "Site A", "5.5"), ("0501", "New desks", "Site B", " 4.20 ")])
        profile, = inspect(bundle(a))["profiles"]
        item = profile["invitations"][2]
        estimate = item["estimate"]
        observation, = item["observations"]
        self.assertEqual(estimate["sample"], 1)
        self.assertEqual(estimate["sample"], observation["sample"])
        self.assertEqual(estimate["reference"], observation["reference"])
        self.assertEqual(estimate["cell"], dict(table="register", row=3, column=4))
        self.assertEqual(estimate["label"], " Estimate (lakh) ")
        self.assertEqual(estimate["raw"], " 4.20 ")
        self.assertEqual(estimate["paise"], 42000000)
        for key in ("label", "raw", "cell"):
            self.assertEqual(estimate[key], observation["fields"][3][key])

    def test_invalid_currency_and_dates_are_not_estimates(self):
        a = portal()
        sample(a, ["Tender Fee", "Estimate (lakh)", "Deadline"],
               [("11", "Repairs", "free", "1.555", "31-09-2026")])
        profile, = inspect(bundle(a))["profiles"]
        item, = profile["invitations"]
        self.assertIsNone(item["fees"][0]["paise"])
        self.assertIsNone(item["estimate"]["paise"])
        self.assertIsNone(item["deadline"])
        self.assertEqual(len(profile["warnings"]), 3)

    def test_missing_or_conflicting_page_indices(self):
        panel = fixture(8)
        pages = panel["portals"][0]["pages"]
        pages[0].update(page=1, last_page=1)
        with self.assertRaises(ValueError):
            inspect(panel)
        del pages[0]
        with self.assertRaises(ValueError):
            inspect(panel)
        pages.append(deepcopy(pages[0]))
        with self.assertRaises(ValueError):
            inspect(panel)

    def test_missing_mapping_and_no_digest_override(self):
        panel = fixture(16)
        site = panel["portals"][0]
        del site["rules"]["bilingual"]
        with self.assertRaises(ValueError):
            inspect(panel)
        site["rules"]["bilingual"] = "hi-en"
        site["pages"][0]["capture"]["sha256"] = "f" * 64
        with self.assertRaises(ValueError):
            inspect(panel)

    def test_no_unlisted_document_or_cross_origin_access(self):
        panel = fixture(12)
        page = panel["portals"][0]["pages"][1]
        page["authorized_documents"] = []
        profile, = inspect(panel)["profiles"]
        self.assertEqual(profile["details"][0]["documents"], [])
        self.assertEqual(len(profile["warnings"]), 2)
        page["authorized_documents"] = ["https://other.example/annex.pdf"]
        with self.assertRaises(ValueError):
            inspect(panel)

    def test_unmatched_history_and_change_remain_unapplied(self):
        a = portal()
        sample(a, ["Lot"], [("0001", "Work", "A")])
        sample(a, ["Lot"], [("0001", "Work", "A")], section="history")
        sample(a, ["Lot", "Corrigendum", "Deadline"],
               [("0001", "Work", "B", "Amendment", "28-05-2026")], section="corrigenda")
        profile, = inspect(bundle(a))["profiles"]
        item, = profile["invitations"]
        self.assertIsNone(item["deadline"])
        self.assertNotIn("predecessors", item)
        self.assertEqual({w["code"] for w in profile["warnings"]},
                         {"unmatched_history", "unapplied_amendment"})

    def test_ambiguous_multiple_amendments_rejected(self):
        panel = fixture(25)
        pages = panel["portals"][0]["pages"]
        pages.append(deepcopy(pages[-1]))
        with self.assertRaises(ValueError):
            inspect(panel)
