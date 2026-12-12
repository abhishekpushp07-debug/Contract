"""Exercise the public query and CLI with local, synthetic data."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from buyers import evaluate
from buyers.cli import case_numbers
from buyers.proofs import corrupt, fixture, prove, verify


def panel():
    return dict(
        legal_buyers=[
            dict(id="A", name="Example Lake University", evidence="charter/a"),
            dict(id="B", name="Example Lakes University", evidence="charter/b"),
        ],
        offices=[
            dict(id="D1", name="Branch", buyer_id="A", evidence="register/a/1"),
            dict(id="D2", name="Branch", buyer_id="A", evidence="register/a/2"),
            dict(id="D3", name="Branch", buyer_id="B", evidence="register/b/1"),
        ],
        observations=[
            dict(id=str(i), printed_name="  शाखा  ", source=f"sample/{i}", office_id=key)
            for i, key in enumerate(("D3", "D1", "D2", "D3"))
        ],
    )


class Lookup(unittest.TestCase):
    def test_same_label_distinct_divisions_and_legal_buyers(self):
        request = panel()
        original = deepcopy(request)
        decision = evaluate(request)
        self.assertEqual(request, original)
        self.assertEqual([b["id"] for b in decision["legal_buyers"]], ["B", "A"])
        self.assertEqual([o["id"] for o in decision["offices"]], ["D3", "D1", "D2"])
        self.assertEqual([r["buyer_id"] for r in decision["results"]], ["B", "A", "A", "B"])
        self.assertEqual([r["observation"] for r in decision["results"]], request["observations"])
        request["offices"][2]["buyer_id"] = "A"
        self.assertEqual(decision["offices"][0], original["offices"][2])
        self.assertEqual([b["id"] for b in evaluate(request)["legal_buyers"]], ["A"])
        self.assertEqual(evaluate(original), decision)

    def test_no_inference_from_name_or_unsupported_parent(self):
        request = panel()
        del request["offices"][0]["buyer_id"]
        request["offices"][1]["buyer_id"] = "absent"
        request["observations"] = [
            dict(id=str(i), printed_name="Branch", source=f"notice/{i}", **refs)
            for i, refs in enumerate([
                {}, dict(office_id="unknown"), dict(office_id="D1", buyer_id="A"),
                dict(office_id="D2"), dict(office_id="D3", buyer_id="A"),
            ])
        ]
        decision = evaluate(request)
        self.assertEqual(decision["legal_buyers"], [])
        self.assertEqual(decision["offices"], [])
        self.assertEqual([r["reason"] for r in decision["results"]],
                         ["missing_office", "unknown_office", "missing_parent",
                          "unknown_parent", "conflicting_parent"])
        for row, source in zip(decision["results"], request["observations"], strict=True):
            self.assertEqual(row, dict(observation=source, status="unresolved",
                                       office_id=None, buyer_id=None, reason=row["reason"]))

    def test_invalid_or_duplicate_rows_fail_closed(self):
        for table in ("offices", "legal_buyers", "observations"):
            request = panel()
            request[table].append(request[table][0])
            with self.subTest(table=table), self.assertRaisesRegex(ValueError, "Duplicate"):
                evaluate(request)
        for table, field, value in (
            ("legal_buyers", "evidence", " "), ("offices", "evidence", None),
            ("offices", "id", "A"), ("offices", "buyer_id", ["A"]),
            ("observations", "office_id", " D3"), ("observations", "source", ""),
            ("observations", "printed_name", 1), ("observations", "unrecognized", "extra"),
        ):
            request = panel()
            request[table][0][field] = value
            with self.subTest(table=table, field=field), self.assertRaises(ValueError):
                evaluate(request)


class Acceptance(unittest.TestCase):
    def test_receipts_replay_and_mutations(self):
        for number in (1, 2):
            self.assertEqual(case_numbers(f"C003.{number:02}"), (number,))
            self.assertEqual(case_numbers(f"P003.{number:02}"), (number,))
            proof = prove(number)
            self.assertEqual(proof["result"], "pass")
            self.assertEqual(proof["replay"], "pass")
            frozen = json.dumps(fixture(number), ensure_ascii=False, sort_keys=True, allow_nan=False)
            self.assertEqual(proof["input_sha256"], sha256(frozen.encode()).hexdigest())
            self.assertEqual(proof["decision"], evaluate(json.loads(frozen)))
            mutant = corrupt(number, proof["decision"])
            with self.assertRaisesRegex(AssertionError, "legal_buyer_ids" if number == 1 else "office_parents"):
                verify(number, mutant)
            self.assertEqual(proof, prove(number))
        duplicate = evaluate(fixture(1))
        duplicate["results"].append(duplicate["results"][0])
        with self.assertRaisesRegex(AssertionError, "notice_links"):
            verify(1, duplicate)
        for invalid in ("P003.27", "C003.00", "C003.26", "P003.1", "../P003.01", "C002.02"):
            with self.assertRaises(ValueError):
                case_numbers(invalid)

    def test_all_work_pockets_preserve_the_order_of_the_26_cases(self):
        groups = [case_numbers(f"C003.{n:02}") for n in range(1, 26)]
        self.assertEqual(groups[20], (21, 22))
        self.assertEqual(tuple(n for group in groups for n in group), case_numbers("all"))
        self.assertEqual([case_numbers(f"P003.{n:02}") for n in range(1, 27)], [(n,) for n in range(1, 27)])

    def test_phase_exit_rejects_misassignment_even_when_counts_match(self):
        from buyers.exit_check import run, verify
        exit_check = run()
        self.assertEqual(exit_check["result"], "pass")
        self.assertEqual(exit_check["replay"], "pass")
        self.assertEqual(exit_check["missing_references"]["legal_buyers"], [])
        reassigned = deepcopy(exit_check["decision"])
        reassigned["results"][2]["buyer_id"] = "B1"
        with self.assertRaisesRegex(AssertionError, "ownership"):
            verify(reassigned)
        self.assertEqual(exit_check, run())

    def test_cli_defaults_and_local_inputs(self):
        entry = Path(__file__).resolve().parents[2] / "tenderctl"
        with TemporaryDirectory() as folder:
            def invoke(*args):
                return subprocess.run([sys.executable, "-B", str(entry), "buyers", "lookup", *args],
                                      cwd=folder, text=True, capture_output=True)

            result = invoke("--case", "all")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(len(result.stdout.splitlines()), 26)
            root = Path(folder) / "evidence" / "buyers-lookup"
            paths = sorted(root.glob("P*/buyer-hierarchy.json"))
            self.assertEqual([p.parent.name for p in paths], [f"P003.{n:02}" for n in range(1, 27)])
            for number, path in enumerate(paths, 1):
                self.assertEqual(json.loads(path.read_bytes()), prove(number))

            request = Path(folder) / "request.json"
            output = Path(folder) / "buyer-hierarchy.json"
            request.write_text(json.dumps(panel()), encoding="utf-8")
            self.assertEqual(invoke("--input", request, "--out", folder).returncode, 0)
            original = output.read_bytes()
            self.assertEqual(json.loads(original), evaluate(panel()))
            self.assertEqual(invoke("--input", output, "--out", folder).returncode, 1)
            for invalid in ("{", '{"observations": [], "observations": []}', "null"):
                request.write_text(invalid, encoding="utf-8")
                self.assertEqual(invoke("--input", request, "--out", folder).returncode, 1)
                self.assertEqual(output.read_bytes(), original)
