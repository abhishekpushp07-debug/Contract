"""Boundary tests for approval, comparability and independent CLI reproduction."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from boq.fixtures import book, edition, line, schedule
from budget.model import digest
from extraction import evaluate, review_key, validate
from extraction.cli import CASES, REPORT
from extraction.fixtures import (_archive, _book, _clause, _item, _make, blind_example,
                                 fixture, hindi_notice, label, notice, seal)
from extraction.proofs import prove
from identity.cli import _write
from pdftext import Reader


class Quality(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = blind_example()

    def test_group_veto_even_when_sample_rate_gate_is_low(self):
        batch = deepcopy(self.base)
        batch["frozen"]["gate"].update(accuracy_bp=5000, deadline_bp=1)
        seal(batch)
        self.assertEqual([g["release"] for g in evaluate(batch)["groups"]], ["approved", "approved"])
        batch["run"]["predictions"]["H"]["closing"]["value"] = "३०/११/२०२६ १५:०१ IST"
        with self.assertRaisesRegex(ValueError, "Approval"):
            evaluate(batch)
        batch["approval"]["batch_sha256"] = review_key(batch)
        before = deepcopy(batch)
        result = evaluate(batch)
        self.assertEqual(batch, before)
        en, hi = result["groups"]
        self.assertEqual((en["language"], en["scores"]["exact"], en["release"]), ("en", 1, "approved"))
        self.assertEqual((hi["language"], hi["critical_errors"], hi["release"]), ("hi", 1, "held"))
        self.assertIn("critical_error", hi["reasons"])
        self.assertFalse(result["production_changed"] or result["publication_allowed"])
        hi["release"] = "approved"
        with self.assertRaisesRegex(ValueError, "groups.1.release"):
            validate(batch, result)

    def test_repeated_phrase_on_wrong_page(self):
        proof = prove(11)
        batch = proof["fixture"]
        doc, = batch["frozen"]["documents"]
        reader = Reader(doc["request"]["source"])
        for page in (1, 2):
            span = reader.extract_page(doc["sha256"], page)["spans"][0]
            self.assertEqual((span["id"], span["text"]), (1, "Closing: 30/11/2026 15:00 IST"))
        result = proof["decision"]
        row, = result["documents"][0]["labels"]
        self.assertEqual(row["reasons"], ["bad_locator"])
        self.assertTrue(row["value_match"])
        self.assertFalse(row["locator_match"] or row["exact"])
        self.assertEqual(result["groups"][0]["release"], "held")
        self.assertTrue(validate(batch, result))
        batch["run"]["predictions"]["A"]["closing"]["locator"] = "p1.s1"
        self.assertEqual(evaluate(seal(batch))["scores"]["exact"], 1)

    def test_numeric_normalization_and_unknowns(self):
        batch = deepcopy(self.base)
        pred = batch["run"]["predictions"]
        pred["H"]["closing"]["value"] = "30/11/2026 09:30 UTC"
        pred["E"]["closing"]["value"] = "30/11/2026"
        en, hi = evaluate(seal(batch))["groups"]
        self.assertEqual(en["critical_errors"], 1)
        self.assertEqual(hi["release"], "approved")
        batch = fixture(8)
        for value, exact in [("₹1,00,000.00", 1), ("USD 100000", 0), ("100000", 0)]:
            batch["run"]["predictions"]["A"]["emd"]["value"] = value
            self.assertEqual(evaluate(seal(batch))["scores"]["exact"], exact)

    def test_source_and_permission_binding(self):
        for key, value in [("tenant", "west"), ("source_key", "other"), ("family", "unknown")]:
            batch = deepcopy(self.base)
            batch["frozen"]["source"][key] = value
            with self.assertRaises(ValueError):
                evaluate(seal(batch))
        batch = deepcopy(self.base)
        batch["frozen"]["documents"][0]["request"]["source"]["manifest"]["grants"].clear()
        with self.assertRaises(ValueError):
            evaluate(seal(batch))
        batch = deepcopy(self.base)
        batch["frozen"]["documents"][1]["request"]["page_image"]["pages"][0]["truth"] = "hidden answer"
        with self.assertRaises(ValueError):
            evaluate(seal(batch))

    def test_changed_kind_and_matching_register_still_fail(self):
        for item in (notice("N"), hindi_notice(), _book("W"), _clause("S"), _archive("D"), self._bill("A", "m")):
            with self.subTest(route=item[0]["route"]):
                batch = _make([item])
                batch["frozen"]["documents"][0]["kind"] = "annexure"
                batch["frozen"]["register"]["reference"]["files"][0]["kind"] = "annexure"
                with self.assertRaisesRegex(ValueError, "reviewed role"):
                    evaluate(seal(batch))

    @staticmethod
    def _bill(lot, unit):
        bill = book([line("1", "H/8", "Stone finish", unit, 20, "2.50", 50)], lot=lot)
        return _item(lot, "boq", "boq", schedule(edition(bill)),
                     [label("finish", "unit", "BOQ!D2", unit)], packet="Works")

    def test_same_field_in_two_lots_is_not_a_conflict(self):
        batch = seal(_make([self._bill("A", "m"), self._bill("B", "m²")]))
        report = evaluate(batch)
        lot_ids = {doc["scope"]["scope"]["lot_id"] for doc in report["documents"]}
        self.assertEqual(len(lot_ids), 2)
        self.assertEqual(report["conflicts"], [])
        self.assertEqual(report["groups"][0]["release"], "approved")
        same_lot = prove(13)["decision"]
        self.assertEqual(len(same_lot["conflicts"]), 1)
        self.assertIn("conflicting_evidence", same_lot["groups"][0]["reasons"])

    def test_register_split_and_missing_predictions(self):
        batch = deepcopy(self.base)
        batch["frozen"]["train_sha256"].append(batch["frozen"]["documents"][1]["sha256"])
        result = evaluate(seal(batch))
        self.assertEqual((result["sample_n"], result["groups"], result["status"]), (0, [], "rejected"))
        batch = deepcopy(self.base)
        batch["frozen"]["register"]["reference"]["files"].pop()
        with self.assertRaisesRegex(ValueError, "sample"):
            evaluate(seal(batch))
        batch = deepcopy(self.base)
        del batch["run"]["predictions"]["H"]["closing"]
        with self.assertRaises(ValueError):
            evaluate(seal(batch))
        batch["run"]["predictions"]["H"]["closing"] = None
        self.assertEqual(evaluate(seal(batch))["scores"]["abstentions"], 1)

    def test_freeze_and_adjudication(self):
        batch = fixture(6)
        label = batch["frozen"]["documents"][0]["labels"][0]
        label["adjudication"] = dict(reviewer="Anu", citation="Note8", value=label["readings"]["Anu"])
        with self.assertRaisesRegex(ValueError, "Frozen"):
            evaluate(batch)
        with self.assertRaisesRegex(ValueError, "adjudication"):
            evaluate(seal(batch))
        label["adjudication"]["reviewer"] = "Eva"
        self.assertEqual(evaluate(seal(batch))["scores"]["exact"], 1)
        label["adjudication"]["value"] = label["readings"]["Bala"]
        with self.assertRaisesRegex(ValueError, "source locator"):
            evaluate(seal(batch))

    def test_threshold_and_scope(self):
        batch = deepcopy(self.base)
        batch["frozen"]["gate"]["min_documents"] = 2
        for group in evaluate(seal(batch))["groups"]:
            self.assertEqual(group["release"], "held")
            self.assertIn("undersampled", group["reasons"])
        batch["frozen"]["gate"]["min_documents"] = True
        with self.assertRaises(ValueError):
            evaluate(seal(batch))

    def test_manifest_and_reindex_integrity(self):
        batch = fixture(25)
        result = evaluate(batch)["history"]
        self.assertEqual(result["recomputed"], ["A", "C"])
        original = batch["run"]["history"]["files"]["B"]
        self.assertEqual(result["manifest"]["B"]["after_sha256"], digest(original))
        batch["run"]["history"]["files"]["B"]["sha256"] = "c"*64
        with self.assertRaisesRegex(ValueError, "lineage"):
            evaluate(seal(batch))
        batch = fixture(18)
        batch["run"]["links"][0]["sha256"] = batch["frozen"]["documents"][0]["sha256"]
        with self.assertRaisesRegex(ValueError, "pointer"):
            evaluate(seal(batch))

    def test_cli_round_trip(self):
        self.assertEqual(CASES["C060.24"], (24, 25))
        self.assertEqual(CASES["C060.25"], (26,))
        root = Path(__file__).resolve().parents[2]
        with TemporaryDirectory() as folder:
            path = Path(folder)
            exe = [str(root/"tenderctl"), "extraction", "evaluate", "--out", folder]
            subprocess.run(exe+["--case", "P060.09"], check=True, cwd=root, capture_output=True)
            proof = json.loads((path/"P060.09"/REPORT).read_bytes())
            self.assertTrue(validate(proof["fixture"], proof["decision"]))
            panel = path/"batch.json"
            panel.write_text(json.dumps(self.base, sort_keys=True))
            cmd = exe+["--input", str(panel)]
            subprocess.run(cmd, check=True, cwd=root, capture_output=True)
            saved = (path/REPORT).read_bytes()
            self.assertTrue(validate(self.base, json.loads(saved)))
            self.assertNotEqual(subprocess.run(cmd, cwd=root, capture_output=True).returncode, 0)
            self.assertEqual((path/REPORT).read_bytes(), saved)
            panel.write_text('{"token":"do-not-echo","token":"repeated"}')
            failure = subprocess.run(cmd+["--out", str(path/"second")], cwd=root, capture_output=True)
            self.assertNotEqual(failure.returncode, 0)
            self.assertNotIn(b"do-not-echo", failure.stderr+failure.stdout)
            self.assertFalse((path/"second"/REPORT).exists())

    def test_no_concurrent_overwrite(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/REPORT
            def publish(n):
                try:
                    _write(path, {"n": n})
                    return n
                except FileExistsError:
                    return None
            with ThreadPoolExecutor(max_workers=4) as pool:
                wins = list(pool.map(publish, range(8)))
            self.assertEqual([x for x in wins if x is not None], [json.loads(path.read_bytes())["n"]])
            self.assertEqual(path.stat().st_mode & 0o077, 0)
