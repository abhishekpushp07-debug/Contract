"""Additional caller inputs and controls for historical joins."""

from copy import deepcopy
from datetime import date
import json
import unittest

from geo import DirectoryError
from geo.directory import fingerprint
from gazetteer import apply_reference_release
from gazetteer.examples import fixture
from gazetteer.proofs import prove


def panel():
    scope = dict(tenant="buyer87", source="province2")
    records = [
        dict(key="ut:H", name="Highland"),
        dict(key="ut:H/district:02", name="Summit", parent="ut:H"),
        dict(key="ut:H/district:03", name="Valley", parent="ut:H"),
        dict(key="ut:H/subdistrict:45", name="Lower", parent="ut:H/district:02"),
        dict(key="ut:H/village:019", name="Māla", parent="ut:H/subdistrict:45"),
        dict(key="ut:H/village:020", name="Mala", parent="ut:H/district:03"),
        dict(key="ut:H/city:98", name="Summit", parent="ut:H/district:02"),
    ]
    for i, row in enumerate(records):
        row.update(verified=True, evidence="atlas-" + str(i), start="2010-01-01")
    release = dict(**scope, id="north-22", published="2022-02-15", downloaded="2022-02-16",
                   status="validated", evidence="proof-1", records=records)
    notices = [
        dict(id="a", raw="  MALA ", kind="village", district="Summit"),
        dict(id="b", raw="Mala", kind="village", district="valley"),
        dict(id="c", raw="Summit", kind="district"),
    ]
    for claim in notices:
        claim.update(date="2019-01-01", evidence="letter-" + claim["id"])
    return dict(**scope, releases=[release], queries=notices)


class DatedReads(unittest.TestCase):
    def setUp(self):
        self.panel = panel()
        self.rows = self.panel["releases"][0]["records"]
        self.queries = self.panel["queries"]

    def results(self):
        return apply_reference_release(self.panel)["results"]

    def test_district_statements_and_district_only_claim(self):
        a, b, c = self.results()
        self.assertEqual([a["key"], b["key"]], ["ut:H/village:019", "ut:H/village:020"])
        self.assertEqual([a["district"], b["district"]], ["ut:H/district:02", "ut:H/district:03"])
        self.assertEqual(a["assertion"]["raw"], "  MALA ")
        self.assertEqual([p["name"] for p in a["candidates"][0]["ancestors"]],
                         ["Lower", "Summit", "Highland"])
        self.assertEqual((c["key"], c["precision"], c["city"], c["point"]),
                         ("ut:H/district:02", "district", None, None))

    def test_conflicting_scope_never_falls_back(self):
        self.queries[0]["parent"] = "ut:H/district:03"
        self.queries[1]["key"] = "ut:H/village:019"
        self.queries[2]["raw"] = "Unknown"
        self.assertEqual([q["status"] for q in self.results()], ["unmapped"] * 3)

    def test_unverified_ancestor_withholds_match_and_suggestion(self):
        del self.rows[1]["verified"]
        self.queries[2]["mode"] = "suggest"
        a, b, c = self.results()
        self.assertEqual((a["key"], a["withheld"][0]["reason"]), (None, "unverified"))
        self.assertEqual(b["status"], "resolved")
        self.assertFalse(c["candidates"])

    def test_unknown_homonym_blocks_implicit_first_choice(self):
        del self.queries[0]["district"]
        del self.rows[5]["parent"]
        a = self.results()[0]
        self.assertEqual((a["status"], a["key"]), ("incomplete", None))
        self.assertEqual(len(a["candidates"]), 1)

    def test_parent_expiring_inside_interval_quarantines_child(self):
        self.rows[3]["end"] = "2023-02-11"
        result = self.results()[0]
        self.assertEqual((result["status"], result["withheld"][0]["reason"]), ("review", "quarantined"))

    def test_rename_and_alias_intervals(self):
        prior = self.rows[1]
        self.rows.append(dict(prior, start="2019-01-01", name="Ridge"))
        prior.update(end="2018-12-31", names=[dict(form="historical", text="Peak", evidence="gaz-1")])
        self.queries[0]["date"] = prior["end"]
        self.queries[1].update(raw="Peak", kind="district", district="Peak", date=prior["end"])
        self.queries[2]["raw"] = "Peak"
        a, b, c = self.results()
        self.assertEqual((a["district"], b["district"], c["key"]),
                         ("ut:H/district:02", "ut:H/district:02", None))

    def test_mixed_sources_or_tenants_at_any_level(self):
        for obj in (self.panel["releases"][0], self.rows[2], self.queries[1]):
            for field in ("source", "tenant"):
                before = obj.copy()
                obj[field] = "other"
                with self.assertRaisesRegex(DirectoryError, "scope_mismatch"):
                    self.results()
                obj.clear()
                obj.update(before)

    def test_evidence_required_and_checks_strict(self):
        for field, bad in (("verified", "true"), ("start", "2025-02-29"), ("evidence", ""),
                           ("verified", 1), ("url", "unrequested"), ("parent", "ut:H"),
                           ("parent", "ut:Q/district:03"), ("key", "020"), ("key", "ut:H/bogus:9"),
                           ("name", "\u0000bad"), ("names", [dict(form="hi", text="ठ")])):
            with self.subTest(field=field, value=bad):
                altered = deepcopy(self.panel)
                altered["releases"][0]["records"][5][field] = bad
                with self.assertRaises(ValueError):
                    apply_reference_release(altered)

    def test_no_date_inference(self):
        self.queries[0]["date"] = "2009-12-31"
        self.assertEqual(self.results()[0]["status"], "unmapped")
        del self.queries[0]["date"]
        with self.assertRaisesRegex(ValueError, "invalid_date"):
            self.results()

    def test_invalid_duplicate_and_discontinuous_keys(self):
        self.rows.append(self.rows[5].copy())
        with self.assertRaisesRegex(ValueError, "overlap"):
            self.results()
        self.rows[5]["end"], self.rows[-1]["start"] = "2019-12-31", "2020-01-02"
        with self.assertRaisesRegex(ValueError, "recycled_code"):
            self.results()

    def test_duplicate_queries_and_releases(self):
        self.queries.append(self.queries[0].copy())
        with self.assertRaisesRegex(ValueError, "duplicate_query"):
            self.results()
        self.queries.pop()
        self.panel["releases"].append(dict(self.panel["releases"][0], id="copy"))
        with self.assertRaisesRegex(ValueError, "duplicate_release"):
            self.results()

    def test_retirement_and_successor_validation(self):
        snapshot = fixture(12)
        retired = snapshot["releases"][0]["records"][2]
        retired["successors"] = ["state:11/village:404"]
        with self.assertRaisesRegex(ValueError, "invalid_successor"):
            apply_reference_release(snapshot)
        snapshot = fixture(12)
        second = deepcopy(snapshot["releases"][0])
        second.update(id="B", published="2025-07-04")
        second["records"][2].update(successors=[], end=None)
        snapshot["releases"].append(second)
        with self.assertRaisesRegex(ValueError, "recycled_code"):
            apply_reference_release(snapshot)

    def test_boundary_changing_ancestor_and_review(self):
        release = deepcopy(self.panel["releases"][0])
        release.update(id="north-23", published="2023-01-04", downloaded="2023-01-04")
        release["records"][3]["parent"] = "ut:H/district:03"
        self.panel["releases"].insert(0, release)
        self.queries[0].update(district="Valley", key="ut:H/village:019")
        self.assertEqual(self.results()[0]["withheld"][0]["reason"], "boundary_review")
        release["records"][3]["boundary_review"] = "decision-c12"
        self.assertEqual(self.results()[0]["district"], "ut:H/district:03")

    def test_no_baseline_does_not_authorize_split(self):
        snapshot = fixture(20)
        snapshot["releases"].pop(0)
        result = apply_reference_release(snapshot)["results"]
        self.assertEqual([r["status"] for r in result], ["resolved", "review"])
        snapshot["releases"][0]["records"][-1]["boundary_review"] = "split-order"
        self.assertEqual(apply_reference_release(snapshot)["results"][1]["city"], "state:11/municipality:M2")

    def test_faulty_alias_withdrawal_and_replay(self):
        snapshot = fixture(26)
        del snapshot["pin"]
        bad = snapshot["releases"][1]
        bad["status"] = "validated"
        prior = apply_reference_release(snapshot)
        self.assertEqual(prior["results"][0]["key"], "state:11/district:R")
        bad["status"] = "withdrawn"
        restored = apply_reference_release(snapshot)
        self.assertEqual(restored["release"], "r6")
        self.assertEqual(restored["results"][0]["status"], "unmapped")
        self.assertEqual(restored["results"][0]["assertion"], prior["results"][0]["assertion"])
        snapshot["pin"] = "r7"
        with self.assertRaisesRegex(ValueError, "invalid_pin"):
            apply_reference_release(snapshot)

    def test_originals_and_revision_stay_detached(self):
        snapshot = fixture(9)
        original = deepcopy(snapshot)
        result = apply_reference_release(snapshot)
        self.assertEqual(result["revision"], fingerprint(original["releases"][0]))
        result["directory"][2]["names"].clear()
        result["results"][0]["assertion"]["raw"] = "edited"
        self.assertEqual(snapshot, original)
        self.assertEqual(result["archive"], original["releases"])
        self.assertEqual(apply_reference_release(snapshot)["snapshot_sha256"], fingerprint(snapshot))

    def test_bounded_objects(self):
        for value in (["X"] * 513, "t" * 513, float("nan"), date(2024, 1, 1), "\udfff"):
            with self.assertRaises(ValueError):
                apply_reference_release(dict(self.panel, queries=value))
        self.queries.extend(deepcopy(self.queries) * 21)
        with self.assertRaisesRegex(ValueError, "invalid_count"):
            self.results()
        self.queries.append(self.panel)
        with self.assertRaisesRegex(ValueError, "nesting_limit"):
            self.results()

    def test_all_proofs_recompute(self):
        for n in range(1, 27):
            with self.subTest(case=n):
                record = prove(n)
                self.assertEqual(record["pocket"], f"C071.{n - (n > 8):02}")
                self.assertEqual(record["replay"], "pass")
                self.assertIn(next(iter(record["expected"])), record["mutation_detected"])
                panel_copy = json.loads(json.dumps(record["fixture"]))
                self.assertEqual(record["decision"], apply_reference_release(panel_copy))
