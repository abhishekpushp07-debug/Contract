from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from documents.fixtures import pdf
from manifest.fixtures import notice
from versions import review_digest
from versions.fixtures import book

from packs import build, publication_digest, validate
from packs.cli import CASES, REPORT
from packs.fixtures import (ORDER, SBD, fixture, panel, publication,
                            register, replacement)


def only(report):
    pack, = report["packs"]
    return pack


def edited(pub):
    pub["sha256"] = publication_digest(pub)


class ContractorPack(unittest.TestCase):
    def reject(self, source):
        deliveries = []
        with self.assertRaises(ValueError):
            build(source, deliver=lambda *record: deliveries.append(record))
        self.assertEqual(deliveries, [])

    def test_leading_zero_and_unrelated_alias(self):
        source = fixture(2)
        self.assertEqual(only(build(source))["current"][0]["source_name"], "plan-02.pdf")
        source["request"]["round"] = "2"
        self.reject(source)
        source = fixture(1)
        source["request"]["aliases"][1]["raw"] = "unknown-portal"
        self.reject(source)
        source = fixture(3)
        source["request"]["lots"] = ["3"]
        self.reject(source)

    def test_atomic_delivery_across_lots(self):
        source = fixture(18)
        source["request"]["lots"].append("no-such-lot")
        self.reject(source)
        source["request"]["lots"] = ["1", "1"]
        self.reject(source)

    def test_cutover_and_prior_publication(self):
        source = replacement(lot="12", before=71, after=10)
        source["generated_at"] = "2026-04-07T13:24:59Z"
        pack = only(build(source))
        row, = pack["current"]
        self.assertTrue(row["verified_in_snapshot"] and row["verified_at_generation"])
        self.assertTrue(row["generation"]["eligible"])
        self.assertFalse(row["verified_current"] or row["delivery"]["eligible"])
        self.assertFalse(row["delivery"]["link"])
        self.assertEqual(row["access"], "historical")
        self.assertIsNone(pack["bundle"])
        source["generated_at"] = "2026-04-07T13:25:00Z"
        pack = only(build(source))
        bill, order = pack["current"]
        self.assertEqual(bill["sha256"], sha256(book(10)).hexdigest())
        self.assertEqual(bill["correction"]["document_id"], order["document_id"])
        self.assertEqual(bill["publication_revision"], order["publication_revision"])
        self.assertTrue(bill["verified_current"] and bill["delivery"]["eligible"])
        source["request"]["revision"] = 6
        historical = only(build(source))["current"][0]
        self.assertFalse(historical["verified_at_generation"])
        self.assertFalse(historical["generation"]["eligible"])
        self.assertIsNone(historical["official_url"])

    def test_effective_date_can_follow_publication(self):
        source = fixture(4)
        del source["request"]["revision"]
        future = source["publications"][-1]
        future["effective_at"] = "2026-04-08T19:30:00Z"
        edited(future)
        self.assertEqual(build(source)["header"]["revision"], 2)
        source["request"]["revision"] = 3
        self.reject(source)

    def test_prior_hash_and_identity_binding(self):
        source = fixture(4)
        latest = source["publications"][-1]
        latest["previous"] = "f" * 64
        edited(latest)
        self.reject(source)
        source = fixture(1)
        source["terms"]["source_key"] = "other-tenant"
        self.reject(source)
        source = fixture(1)
        source["publications"][0]["manifest"]["invitation"]["events"][0]["scope"]["selector"] = "west"
        edited(source["publications"][0])
        self.reject(source)

    def test_mixed_correction_and_changed_predecessor(self):
        source = replacement(lot="3", before=88, after=25)
        first, last = source["publications"]
        last["manifest"]["reviews"][0]["attempts"] = first["manifest"]["reviews"][0]["attempts"]
        edited(last)
        self.reject(source)
        source = replacement(lot="7", before=44, after=60)
        prior = replacement(lot="7", before=55, after=60)["publications"][0]
        source["publications"][0] = prior
        source["publications"][1]["previous"] = prior["sha256"]
        edited(source["publications"][1])
        self.reject(source)

    def test_prior_receipts_survive_absent_timelines_and_intervening_publications(self):
        source = replacement(lot="03", before=35, after=71)
        prior, latest = source["publications"]
        prior["timelines"] = []
        edited(prior)
        latest["previous"] = prior["sha256"]
        edited(latest)
        self.assertTrue(only(build(source))["current"][0]["verified_current"])
        different = replacement(lot="03", before=99, after=71)["publications"][0]
        different["timelines"] = []
        edited(different)
        source["publications"][0] = different
        latest["previous"] = different["sha256"]
        edited(latest)
        self.reject(source)
        middle = publication(register(["03"], common=True), revision=7,
                             when="2026-04-07T13:12:00Z", previous=different)
        source["publications"].insert(1, middle)
        latest.update(previous=middle["sha256"], revision=8)
        edited(latest)
        self.reject(source)
        source["publications"][0] = prior
        middle["previous"] = prior["sha256"]
        edited(middle)
        latest["previous"] = middle["sha256"]
        edited(latest)
        self.assertEqual(build(source)["header"]["revision"], 8)

    def test_same_url_and_instant_on_other_lot_keep_separate_receipts(self):
        source = replacement(lot="03", before=9, after=45)
        different = replacement(lot="3", before=600, after=45)["publications"][0]
        different["timelines"] = []
        edited(different)
        source["publications"][0] = different
        latest = source["publications"][1]
        latest["previous"] = different["sha256"]
        edited(latest)
        pack = only(build(source))
        self.assertEqual(pack["lot"], "03")
        self.assertTrue(pack["current"][0]["verified_current"])

    def test_order_required_and_bound_to_correct_bill(self):
        source = replacement()
        latest = source["publications"][-1]
        del latest["timelines"][0]["orders"]
        edited(latest)
        self.reject(source)
        source = replacement()
        old, new = source["publications"]
        # Deliberately carry the complete old BOQ into the latest order.
        new["manifest"]["details"] = old["manifest"]["details"]
        new["manifest"]["reviews"][0] = old["manifest"]["reviews"][0]
        new["timelines"] = old["timelines"]
        edited(new)
        self.reject(source)

    def test_corrected_bill_with_separate_order_display_denial(self):
        example = replacement(lot="03", before=100, after=170)
        for action in ("metadata", "display_title"):
            with self.subTest(action=action):
                source = deepcopy(example)
                rules = source["terms"]["snapshots"][0]["rules"]
                rule, = [r for r in rules if r["class"] == "amendment" and r["action"] == action]
                rule["effect"] = "deny"
                bundles = []
                result = build(source, deliver=lambda _, data: bundles.append(data))
                self.assertTrue(validate(source, result))
                pack = only(result)
                bill, order = pack["current"]
                self.assertEqual(pack["lot"], "03")
                self.assertEqual(order["access"], "restricted")
                for key in ("title", "role", "source_name", "issuer_role", "official_url", "member"):
                    self.assertIsNone(order[key])
                self.assertEqual(set(order["references"][0]), {"reference_id", "source_sha256"})
                self.assertEqual(bill["correction"], {
                    key: order[key] for key in ("document_id", "revision_id", "publication_revision")})
                self.assertTrue(bill["verified_current"] and bill["delivery"]["eligible"])
                for secret in ("Add02", ORDER, "p2, 7.4", "Order 2"):
                    self.assertNotIn(secret, json.dumps(result))
                raw, = bundles
                with ZipFile(BytesIO(raw)) as z:
                    self.assertEqual(z.namelist(), [bill["member"]])
                    self.assertEqual(z.read(bill["member"]), book(170))

    def test_order_withheld_at_delivery_and_bill_mirror_denied(self):
        source = replacement(lot="03")
        for rule in source["terms"]["snapshots"][0]["rules"]:
            if rule["class"] == "amendment" and rule["action"] == "display_title":
                rule["end"] = source["delivery_at"]
            if rule["class"] == "boq" and rule["action"] == "mirror":
                rule["effect"] = "deny"
        pack = only(build(source))
        self.assertIsNone(pack["bundle"])
        bill, order = pack["current"]
        self.assertEqual(bill["access"], "official_source")
        self.assertEqual(order["access"], "restricted")
        self.assertTrue(order["generation"]["display"])
        self.assertFalse(order["delivery"]["display"])
        self.assertNotIn("Add02", json.dumps(pack))

    def test_restricted_bill_does_not_hide_allowed_correction(self):
        source = replacement()
        for rule in source["terms"]["snapshots"][0]["rules"]:
            if rule["class"] == "boq" and rule["action"] == "display_title":
                rule["effect"] = "deny"
        pack = only(build(source))
        bill, order = pack["current"]
        self.assertIsNone(pack["bundle"])
        self.assertEqual(bill["access"], "restricted")
        self.assertIsNone(bill["correction"])
        self.assertEqual(order["title"], "Corrigendum Add02")
        self.assertEqual(order["official_url"], ORDER)

    def test_content_disagreement_and_unreviewed_version(self):
        manifest = register(["A"], rows=[("A", "SBD", "terms.pdf", SBD)])
        pub = publication(manifest, copies={SBD: [("terms.pdf", pdf(["Letter of award"]))]})
        source = panel([pub], ["A"])
        row, = only(build(source))["current"]
        self.assertEqual(row["access"], "review")
        self.assertFalse(row["delivery"]["eligible"])
        self.assertIn("portal_role_conflict", row["warnings"])
        source = fixture(18)
        pub = source["publications"][0]
        pub["timelines"] = []
        edited(pub)
        row, = only(build(source))["current"]
        self.assertTrue(row["verified_retrieved"])
        self.assertFalse(row["verified_current"])
        self.assertIsNone(row["member"])

    def test_transfer_grant_and_policy_are_independent(self):
        source = fixture(18)
        pub = source["publications"][0]
        observation = pub["timelines"][0]["observations"][0]
        rules = observation["source"]["policy"]["snapshots"][0]["rules"]
        next(r for r in rules if r["action"] == "mirror")["effect"] = "deny"
        observation["review_sha256"] = review_digest(observation)
        edited(pub)
        pack = only(build(source))
        self.assertIsNone(pack["bundle"])
        self.assertEqual(pack["current"][0]["access"], "official_source")

    def test_expiry_rechecked_and_denied_on_gap(self):
        source = fixture(22)
        source["delivery_at"] = "2026-04-07T13:34:59Z"
        self.assertEqual(only(build(source))["bundle"]["expires_at"], "2026-04-07T13:35:00Z")
        source["delivery_at"] = "2026-04-07T13:35:00Z"
        self.assertIsNone(only(build(source))["bundle"])
        first = source["terms"]["snapshots"][0]
        later = deepcopy(first)
        later.update(id="renewal", previous=first["id"], observed_at="2026-04-07T13:36:00Z")
        for rule in later["rules"]:
            rule.pop("withdrawn_at", None)
        source["terms"]["snapshots"].append(later)
        source["delivery_at"] = "2026-04-07T13:37:00Z"
        self.assertIsNone(only(build(source))["bundle"])

    def test_missing_display_never_falls_back_to_link_or_mirror(self):
        source = fixture(18)
        source["terms"]["snapshots"] = []
        pack = only(build(source))
        row, = pack["current"]
        self.assertEqual(row["access"], "restricted")
        for field in ("role", "title", "source_name", "member", "official_url", "sha256", "inspection"):
            self.assertIsNone(row[field])
        self.assertIsNone(pack["bundle"])

    def test_issuer_route_distinct_from_absence(self):
        line = "Group L | Clause 3 | Drawing A :: Mandatory :: Office inspection at Pier 8"
        source = panel([publication(register(["L"], notices=[notice(line)]))], ["L"])
        pack = only(build(source))
        row, = pack["current"]
        self.assertEqual(row["route"], "office_inspection")
        self.assertEqual(row["access"], "restricted")
        self.assertEqual(pack["missing"], [])

    def test_zip_round_trip_canonical_names_and_exact_bytes(self):
        source = fixture(19)
        delivered = []
        pack = only(build(source, deliver=lambda _, body: delivered.append(body)))
        raw, = delivered
        self.assertEqual(sha256(raw).hexdigest(), pack["bundle"]["sha256"])
        with ZipFile(BytesIO(raw)) as z:
            self.assertEqual(len(set(s.casefold() for s in z.namelist())), 2)
            for row in pack["current"]:
                self.assertRegex(row["member"], r"^item-[0-9]+-[a-z-]+\.pdf$")
                self.assertEqual(sha256(z.read(row["member"])).hexdigest(), row["sha256"])
        edited_report = build(source)
        edited_report["packs"][0]["current"][1]["verified_current"] = 1
        with self.assertRaises(ValueError):
            validate(source, edited_report)

    def test_bounds_and_stale_digest(self):
        self.reject(dict(fixture(1), untrusted="x" * 4194304))
        source = fixture(1)
        source["publications"][0]["revision"] = True
        edited(source["publications"][0])
        self.reject(source)
        source = fixture(1)
        source["publications"][0]["citation"] = "Changed"
        self.reject(source)

    def test_saved_cli_decision_and_exclusive_creation(self):
        self.assertEqual(CASES["C049.14"], (14, 15))
        with TemporaryDirectory() as root:
            folder = Path(root)
            command = ["./tenderctl", "packs", "build", "--case", "P049.24", "--out", root]
            with ThreadPoolExecutor(2) as pool:
                codes = list(pool.map(lambda _: run(command, capture_output=True).returncode, range(2)))
            self.assertEqual(sorted(codes), [0, 1])
            proof = json.loads((folder / "P049.24" / REPORT).read_text(),
                               object_pairs_hook=lambda pairs: dict(reversed(pairs)))
            self.assertEqual(build(proof["fixture"]), proof["decision"])
            bad = folder / "duplicate.json"
            bad.write_text('{"started_at":null,"started_at":null}')
            result = run(command[:3] + ["--input", str(bad), "--out", root], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((folder / REPORT).exists())
