"""Exercise callers, access boundaries, traceability and negative controls."""
from base64 import b64decode, b64encode
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from taxonomy import classify_work
from taxonomy.cli import CASES, REPORT
from taxonomy.fixtures import example_detail, fixture
from taxonomy.proofs import corrupt, prove, verify


def order(title, *rows, **scope):
    return dict(detail=example_detail(title, *rows, **scope))


def current(title, *rows, **scope):
    return classify_work(dict(records=[order(title, *rows, **scope)]))["tenders"][0]["current"]


class ClassificationTests(unittest.TestCase):
    def test_service_engagement_excludes_construction_project(self):
        for title in ("Hiring of an architect for construction of staff quarters",
                      "Selection of architectural & engineering consultancy for road construction",
                      "Consultancy services for architectural planning and construction supervision",
                      "RFP for architectural design services for a new stadium",
                      "Consultant for comprehensive architectural and engineering services for lot no. 7"):
            with self.subTest(title=title):
                service = order(title, ("Procurement Category", "Civil Construction"))
                build = order("Construction of buildings", identifier="B-08")
                decision = classify_work(dict(records=[service, build], query=["construction"]))
                self.assertEqual(["B-08"], [m["official_id"] for m in decision["query"]["matches"]])
                assigned = decision["tenders"][0]["current"]
                self.assertEqual("architectural_services", assigned["primary"])
                self.assertEqual(["publisher_scope_conflict"], [w["code"] for w in assigned["warnings"]])
                self.assertEqual("Civil Construction", assigned["publisher_label"]["raw"])

    def test_service_after_a_project_name(self):
        examples = (
            ("Road construction supervision services", "services"),
            ("Building construction supervision consultancy", "consultancy"),
            ("Road construction consultancy services", "consultancy"),
            ("Highway repair project management consultancy for a northern district", "consultancy"),
            ("Building renovation architectural design services", "architectural_services"),
            ("Drainage works independent inspection", "services"),
            ("Building construction supervision services (Phase II)", "services"),
            ("Road construction consulting services, Eastern District", "consultancy"),
            ("Supervision of road construction", "services"),
            ("Road and drainage construction monitoring services", "services"),
            ("Road construction supervision and consulting services", "consultancy"),
        )
        records = [order("Infrastructure programme", ("Principal Scope", clause),
                         ("Procurement Category", "Services"), identifier=f"S-{i}")
                   for i, (clause, _) in enumerate(examples)]
        records.append(order("Construction of buildings", identifier="Genuine"))
        decision = classify_work(dict(records=records, query=["construction"]))
        self.assertEqual(["Genuine"], [m["official_id"] for m in decision["query"]["matches"]])
        for (clause, expected), row in zip(examples, decision["tenders"]):
            with self.subTest(clause=clause):
                assigned = row["current"]
                self.assertEqual(["services"], assigned["roots"])
                self.assertEqual(expected, assigned["primary"])
                support = assigned["assignments"][0]["support"][0]
                self.assertEqual(("principal", clause), (support["role"], support["excerpt"]))
                self.assertEqual([], assigned["warnings"])
                self.assertEqual(expected, current(clause)["primary"])

    def test_consultant_in_construction_context(self):
        for text in ("Road construction under the supervision of a consultant",
                     "Building construction for a consultancy office",
                     "Drain construction as per architectural design",
                     "Road renewal subject to inspection",
                     "Construction of buildings under the supervision of an architect",
                     "Highway construction by a contractor under independent supervision"):
            with self.subTest(scope=text):
                result = current(text)
                self.assertEqual(["works"], result["roots"])
                self.assertIn("construction", result["categories"])

    def test_service_and_work_have_independent_support(self):
        service = "Road construction supervision consultancy"
        scopes = [order("Building construction", ("Principal Scope", service),
                        ("Schedule", "Drain construction"), identifier="Separate"),
                  order("Road construction plus supervision services", identifier="Together"),
                  order(service, identifier="Service")]
        result = classify_work(dict(records=scopes, query=["services", "construction"]))
        self.assertEqual(["Separate", "Together"], [m["official_id"] for m in result["query"]["matches"]])
        separate, together, _ = [t["current"] for t in result["tenders"]]
        self.assertEqual(["consultancy", "drainage"], [a["category"] for a in separate["assignments"]])
        self.assertEqual(["principal", "schedule"],
                         [a["support"][0]["role"] for a in separate["assignments"]])
        self.assertNotIn("road", separate["categories"])
        self.assertEqual("road", together["primary"])
        self.assertTrue(together["mixed"])

    def test_building_subjects_and_articles(self):
        for phrase in ("Construction of school buildings", "Construction of a school building",
                       "Construction of office building", "Construction of an office building",
                       "Construction of new hospital buildings", "Construction of a new primary school building",
                       "District hospital building construction", "Municipal office building repair",
                       "Construction of the general hospital building under a consultant's supervision"):
            with self.subTest(phrase=phrase):
                result = current("Facilities programme", ("Principal Scope", phrase))
                self.assertEqual("building", result["primary"])
                self.assertEqual(["works", "construction", "civil", "building"],
                                 result["assignments"][0]["path"])
                self.assertEqual(phrase, result["assignments"][0]["support"][0]["excerpt"])

    def test_explicit_services_and_work_in_either_order(self):
        for service, join, work, work_code in (
                ("Architectural design services", " and ", "construction of buildings", "building"),
                ("Architectural services", " & ", "construction of a school building", "building"),
                ("Architectural and engineering services", " and ", "office building construction", "building"),
                ("Architectural consultancy", " plus ", "construction of a hospital building", "building"),
                ("Architectural design services", " and ", "road construction", "road")):
            with self.subTest(work=work):
                phrases = [service + join + work, work + join + service]
                records = [order(value, identifier=str(i)) for i, value in enumerate(phrases)]
                decision = classify_work(dict(records=records, query=["architectural_services", "construction"]))
                self.assertEqual(2, decision["query"]["total"])
                self.assertEqual(2, decision["query"]["facets"][work_code])
                for i, row in enumerate(decision["tenders"]):
                    assigned = row["current"]
                    self.assertTrue(assigned["mixed"])
                    self.assertEqual(["services", "works"], assigned["roots"])
                    self.assertEqual(["architectural_services", work_code][i], assigned["primary"])
                    self.assertEqual(["primary", "secondary"], [a["role"] for a in assigned["assignments"]])
                    for label in assigned["assignments"]:
                        self.assertEqual(phrases[i], label["support"][0]["excerpt"])
                        self.assertEqual(assigned["capture_sha256"], label["support"][0]["evidence"]["sha256"])

    def test_procurement_introduction_before_independent_obligations(self):
        service = "architectural design services"
        work = "construction of a school building"
        for intro in ("Procurement of ", "Tender for procurement of "):
            records = [order("Civic facilities", ("Principal Scope", intro + a + " and " + b),
                             identifier=str(i)) for i, (a, b) in enumerate(((service, work), (work, service)))]
            result = classify_work(dict(records=records, query=["architectural_services", "construction"]))
            self.assertEqual(2, result["query"]["total"])
            self.assertEqual(["architectural_services", "building"],
                             [t["current"]["primary"] for t in result["tenders"]])
            for row in result["tenders"]:
                self.assertTrue(row["current"]["mixed"])
                for label in row["current"]["assignments"]:
                    self.assertTrue(label["support"][0]["excerpt"].startswith(intro))
        self.assertEqual("building", current("Procurement of " + work)["primary"])

    def test_procurement_introduction_preserves_goods_and_service_boundaries(self):
        for item, expected in (("steel", "steel"), ("vehicles", "transport"), ("generator sets", "generator"),
                               ("laptops for the construction of a school building", "it")):
            result = current("Procurement of " + item)
            self.assertEqual(["goods"], result["roots"])
            self.assertEqual(expected, result["primary"])
        for service in ("architectural design services for construction of a school building",
                        "hospital building construction supervision services",
                        "architectural consultancy for planning and construction of school buildings"):
            result = current("Procurement of " + service)
            self.assertEqual(["services"], result["roots"])
        for unsupported in ("construction materials", "road construction materials", "school furniture",
                            "architectural services and construction of buildings by others"):
            self.assertNotIn("construction", current("Procurement of " + unsupported)["categories"])

    def test_shared_design_wording_does_not_establish_architecture(self):
        result = current("Design and construction of a school building")
        self.assertNotIn("architectural_services", result["categories"])

    def test_building_as_project_context_and_excluded_work(self):
        for phrase in ("Architectural design services for construction of a school building",
                       "Architectural services for planning and construction of office buildings",
                       "Architectural services and supervision of hospital building construction",
                       "Architectural design services and construction supervision of an office building",
                       "School building construction supervision services",
                       "Construction supervision of a school building",
                       "Hospital building construction consultancy"):
            with self.subTest(services=phrase):
                self.assertEqual(["services"], current(phrase)["roots"])
        for phrase in ("Construction of an unsupported facility", "School building",
                       "School building construction materials", "Supply of school building plans",
                       "Inspection report on a hospital building", "Construction of office furniture",
                       "Architectural services and construction of exhibition models"):
            with self.subTest(unsupported=phrase):
                self.assertNotIn("construction", current(phrase)["categories"])
        for phrase in ("Construction of school buildings excluded", "No construction of a school building",
                       "School building construction by others", "Architectural services without construction",
                       "Architectural services and construction of a hospital building under a separate contract"):
            with self.subTest(negative=phrase):
                result = current(phrase, ("Procurement Category", "Civil Construction"))
                self.assertFalse(result["assignments"])
                self.assertIn("uncertain_scope", [warning["code"] for warning in result["warnings"]])

    def test_principal_beats_project_title(self):
        outcome = current("Building construction", ("Scope of Work", "Appointment of architects"))
        self.assertEqual(["services"], outcome["roots"])
        self.assertEqual("scope", outcome["assignments"][0]["support"][0]["role"])

    def test_unfamiliar_buyer_never_furnishes_work(self):
        for text in ("New invitation", "Road Department", "Administration services circular"):
            self.assertEqual([], current(text, ("Issuing Organization", "Building construction"),
                                         ("Inviting Authority", "Laptop purchase"))["assignments"])

    def test_negation_and_uncertainty(self):
        for title in ("Road or drain construction", "Not road construction", "Drain repair excluded",
                      "Supply of pumps without installation", "Cancelled bus purchase"):
            assigned = current(title, ("Procurement Category", "Works"))
            self.assertEqual("unclassified", assigned["status"])
            self.assertIn("uncertain_scope", {w["code"] for w in assigned["warnings"]})

    def test_equipment_and_installation(self):
        for text, expected in (("Purchase of laptops", "it"), ("Supply of diesel generators", "generator"),
                               ("Procurement of vehicles", "transport"), ("Desktop purchase", "it"),
                               ("Installation of pump sets", "pump_installation")):
            self.assertEqual(expected, current(text)["primary"])
        result = current("Supply & installation of water pumps")
        self.assertEqual(["pump", "pump_installation"], [item["category"] for item in result["assignments"]])

    def test_secondary_only_does_not_become_principal(self):
        result = current("Package", ("Secondary Scope", "Culvert works"))
        self.assertIsNone(result["primary"])
        self.assertEqual("secondary", result["assignments"][0]["role"])
        self.assertIn("missing_primary", {w["code"] for w in result["warnings"]})

    def test_unknown_principal_and_unresolved_amendment(self):
        held = current("Road repair", ("Principal Scope", "Refer to notice"), ("Schedule", "Drain works"))
        self.assertIsNone(held["primary"])
        self.assertEqual("secondary", held["assignments"][0]["role"])
        unknown = order("Road works", ("Amendment", "See revised tender"))
        old = example_detail("Road works", date="2026-04-01")
        with self.assertRaisesRegex(ValueError, "Previous snapshot"):
            classify_work(dict(records=[dict(unknown, previous=old)]))

    def test_facet_deduplication_including_multiple_scopes(self):
        records = [order("Road and drainage works", ("Schedule", "नाली निर्माण"), tenant=tenant)
                   for tenant in ("south", "north")]
        records.append(order("Road repair", tenant="east"))
        result = classify_work(dict(records=records, query=["drainage", "road"]))
        self.assertEqual(2, result["query"]["total"])
        self.assertEqual(2, result["query"]["facets"]["civil"])
        self.assertEqual(2, result["query"]["facets"]["drainage"])
        self.assertEqual(2, len({m["source_key"] for m in result["query"]["matches"]}))

    def test_alias_selector_binding_and_revocation(self):
        left, right = [order("Depot refit", ("Procurement Category", "  Power Group  "), selector=k)
                       for k in ("workshop", "yard")]
        alias = dict(source_key=left["detail"]["capture"]["source_key"], selector="yard",
                     label="power group", category="electrical", review="Register 4")
        data = dict(records=[left, right], aliases=[alias], query=["electrical"])
        self.assertEqual(["yard"], [m["selector"] for m in classify_work(data)["query"]["matches"]])
        alias.update(revoked_by="Correction 3")
        changed = classify_work(data)
        self.assertFalse(changed["query"]["matches"])
        self.assertEqual(["yard"], [x["ref"]["selector"] for x in changed["reindex"]])
        self.assertEqual("  Power Group  ", changed["reindex"][0]["source_label"])
        for extra in (dict(selector="absent"), dict(category="mystery"), dict(review="")):
            with self.assertRaises(ValueError):
                classify_work(dict(data, aliases=[dict(alias, **extra)]))
        with self.assertRaises(ValueError):
            classify_work(dict(data, aliases=[alias, dict(alias, label="POWER GROUP")]))

    def test_version_split_is_evidence_dependent(self):
        records = [order("Drinking water works"), order("Water works", identifier="W-03")]
        old = classify_work(dict(records=records, version="T2"))
        new = classify_work(dict(records=records, compare_t2=True, query=["potable"]))
        self.assertEqual("pending_review", new["hierarchy_change"]["split"]["status"])
        self.assertEqual(1, new["query"]["total"])
        for before, after in zip(old["tenders"], new["tenders"]):
            self.assertEqual("water", before["current"]["primary"])
            self.assertEqual(before["current"], after["t2"])
        with self.assertRaises(ValueError):
            classify_work(dict(records=records, version="T2", query=["potable"]))

    def test_sample_scope_and_zero_denominators(self):
        records = [dict(order("Printer purchase"), review=dict(labels=["drilling"], citation="Review 4")),
                   order("Borewell drilling", identifier="B-09")]
        metrics = classify_work(dict(records=records))["metrics"]
        self.assertEqual(1, metrics["size"])
        by_category = {row["category"]: row for row in metrics["by_category"]}
        self.assertIsNone(by_category["drilling"]["precision"])
        self.assertEqual(0, by_category["drilling"]["recall"])
        self.assertIsNone(by_category["it"]["recall"])
        self.assertEqual(0, by_category["it"]["precision"])

    def test_prior_capture_scope_and_chronology(self):
        record = order("Road works", ("Amendment", "Drain construction"))
        for change in (dict(tenant="elsewhere"), dict(identifier="B-7"), dict(selector="other"),
                       dict(date="2026-04-12"), dict(date="2026-06-01")):
            old = example_detail("Road works", **{"date": "2026-04-01", **change})
            with self.assertRaisesRegex(ValueError, "Previous snapshot"):
                classify_work(dict(records=[dict(record, previous=old)]))
        previous = example_detail("Road works", date="2026-04-01")
        changed = classify_work(dict(records=[dict(record, previous=previous)]))["tenders"][0]
        self.assertEqual(["drainage"], changed["scope_change"]["added"])
        self.assertNotEqual(changed["current"]["capture_sha256"],
                            changed["previous"]["assignment"]["capture_sha256"])

    def test_source_citations_and_limits(self):
        panel = example_detail("Invitation", ("Item list p17", "Steel supply"))
        capture = panel["capture"]
        digest = sha256(b64decode(capture["body_b64"])).hexdigest()
        result = classify_work(dict(records=[dict(detail=panel)]))
        reason = result["tenders"][0]["current"]["assignments"][0]["support"][0]
        self.assertEqual((17, digest, 3), (reason["page"], reason["evidence"]["sha256"],
                                         reason["evidence"]["cell"]["row"]))
        for change in (dict(sha256="0" * 64), dict(source_key="other"), dict(observed_at=None),
                       dict(body_b64=b64encode(b"<table>Access denied</table>").decode()),
                       dict(url="https://borough.example/another"), dict(mime="text/plain")):
            with self.assertRaises(ValueError):
                classify_work(dict(records=[dict(detail=dict(panel, capture=dict(capture, **change)))]))
        outsider = deepcopy(panel)
        outsider["request"]["tenant"] = "different"
        with self.assertRaises(ValueError):
            classify_work(dict(records=[dict(detail=outsider)]))
        for data in (dict(records=[]), dict(records=[dict(detail=panel)] * 2),
                     dict(records=[dict(detail=panel)] * 65), dict(records=[dict(detail=panel)], query=["wrong"]),
                     dict(records=[dict(detail=panel)], version="T4"), dict(records=[dict(detail=panel)], fetch=True),
                     dict(records=[dict(detail=panel)], query=["goods", "goods"]),
                     dict(records=[dict(detail=panel)], query=[False])):
            with self.assertRaises(ValueError):
                classify_work(data)
        cycle = {}
        cycle["records"] = cycle
        with self.assertRaises(ValueError):
            classify_work(cycle)

    def test_originals_and_precise_controls(self):
        for n in range(1, 27):
            with self.subTest(n=n):
                example = prove(n)
                self.assertEqual(f"C073.{n - (n > 12):02}", example["pocket"])
                self.assertEqual(fixture(n), example["fixture"])
                with TemporaryDirectory() as folder:
                    saved = Path(folder) / REPORT
                    saved.write_text(json.dumps(example, ensure_ascii=False, sort_keys=True), encoding="utf-8")
                    reloaded = json.loads(saved.read_bytes())
                    self.assertEqual(reloaded["decision"], classify_work(reloaded["fixture"]))
                damaged, action, failure = corrupt(n, example["decision"])
                with self.assertRaises(AssertionError) as caught:
                    verify(n, damaged)
                self.assertEqual(failure, str(caught.exception))
                self.assertIn(action, example["mutation_detected"])
        self.assertEqual((12, 13), CASES["C073.12"])
        self.assertEqual(CASES["all"], tuple(i for n in range(1, 26) for i in CASES[f"C073.{n:02}"]))


class CliTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.file = self.root / "orders.json"
        self.out = self.root / "results"

    def invoke(self):
        return subprocess.run([sys.executable, "-B", "tenderctl", "taxonomy", "classify-work",
                               "--input", self.file, "--out", self.out],
                              cwd=Path(__file__).resolve().parents[2], capture_output=True, check=False)

    def test_race_and_protection(self):
        data = dict(records=[order("Purchase of desktop computers")])
        self.file.write_text(json.dumps(data))
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.invoke().returncode, range(2)))
        self.assertEqual([0, 1], sorted(results))
        target = self.out / REPORT
        self.assertEqual(classify_work(data), json.loads(target.read_bytes()))
        self.assertEqual(0o600, target.stat().st_mode & 0o777)
        self.assertEqual([target], list(self.out.iterdir()))
        original = target.read_bytes()
        self.file.write_text(json.dumps(fixture(1)))
        self.assertNotEqual(0, self.invoke().returncode)
        self.assertEqual(original, target.read_bytes())

    def test_bad_json_size_and_links(self):
        for raw in (b'{"records":[],"records":[]}', b'{"x":NaN}', b'\xff', b"x" * (2**20 + 1)):
            self.file.write_bytes(raw)
            self.assertNotEqual(0, self.invoke().returncode)
            self.assertFalse(self.out.exists())
        original = self.root / "original"
        original.write_text(json.dumps(fixture(5)))
        self.file.unlink()
        self.file.symlink_to(original)
        self.assertNotEqual(0, self.invoke().returncode)
        self.file = original
        self.out.symlink_to(self.root, target_is_directory=True)
        self.assertNotEqual(0, self.invoke().returncode)
        self.assertFalse((self.root / REPORT).exists())
