"""Exercise real caller requests, sealed partitions, persisted examples and private output."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from recall import replay, score_matches
from recall.cli import main, REPORT
from recall.examples import appearance, export, fixture, reference
from recall.proofs import verify
from registry.model import encode
from sampling.design import digest
from sampling.examples import design, source


def reverse(obj):
    if isinstance(obj, dict):
        return {k: reverse(v) for k, v in reversed(obj.items())}
    if isinstance(obj, list):
        return [reverse(v) for v in obj]
    return obj


def rebind(panel):
    truth = panel["truth"]
    for r in truth["registers"]:
        r["sha256"] = digest({k: v for k, v in r.items() if k != "sha256"})
    panel["observed"]["corpus_sha256"] = digest(truth)


class CompareTests(unittest.TestCase):
    def test_exit_with_repeated_valid_and_false_rows(self):
        truth = reference(design(source("pipes")), [10])
        observed = export(truth, [8], false=2)
        for row in (observed["rows"][7], observed["rows"][-1]):
            observed["rows"].append(dict(row, via="copy"))
        saved = deepcopy(observed)
        result = score_matches(truth, observed)
        self.assertEqual(saved, observed)
        self.assertEqual(result["repeated_rows"], 2)
        for metric in ("recall", "precision"):
            self.assertEqual(result["overall"][metric],
                             dict(numerator=8, denominator=10, percent=80.0, pending=0, caveat=None))
        self.assertEqual([f["identity"]["id"] for f in result["false_negatives"]], ["T10", "T9"])
        self.assertEqual(len(result["false_positives"]), 2)
        self.assertIsNone(result["national_rate"])
        result["displays"][0]["appearances"][0]["identity"]["id"] = "other"
        self.assertEqual(saved, observed)

    def test_displayed_private_tenders_are_false_positives(self):
        truth = reference(design(source("public")), [20])
        for row in truth["registers"][0]["notices"][18:]:
            row.update(status="excluded", reason="private")
        for judgment in ("notice", "not_notice", "news"):
            with self.subTest(judgment=judgment):
                observed = export(truth, [20])
                if judgment != "notice":
                    for row in observed["rows"][18:]:
                        row.update(judgment=judgment, reviewer="judge")
                observed["rows"].append(dict(observed["rows"][-1], via="second"))
                observed["previous"] = dict(export(truth, [18]), version="v1", reference="export1")
                result = score_matches(truth, observed)
                self.assertEqual(result["repeated_rows"], 1)
                self.assertEqual({r["id"] for r in result["false_positives"]}, {"T19", "T20"})
                self.assertEqual(result["excluded_displays"], [])
                self.assertEqual(result["comparison"]["old"]["displayed"], 18)
                for group in (result["overall"], result["source_type"]["NIC"],
                              result["comparison"]["new"], result["source_day"]["public@2026-01-25"]):
                    self.assertEqual((group["eligible"], group["excluded"], group["displayed"],
                                      group["false_positive"]), (18, 2, 20, 2))
                    self.assertEqual(group["precision"], dict(numerator=18, denominator=20,
                                                              percent=90.0, pending=0, caveat=None))
                    self.assertEqual(group["recall"]["percent"], 100.0)
                self.assertEqual(result["weighted"]["precision"]["percent"], 90.0)
                self.assertEqual(result["macro"]["precision"]["percent"], 90.0)

    def test_scope_exclusions_do_not_dismiss_private_results(self):
        truth = reference(design(source()), [4])
        rows = truth["registers"][0]["notices"]
        rows[1].update(status="excluded", reason="private")
        rows[2].update(status="excluded", reason="out_of_scope")
        rows[3].update(status="excluded", reason="private")
        report = score_matches(truth, export(truth, [3]))
        self.assertEqual(report["overall"]["eligible"], 1)
        self.assertEqual(report["overall"]["excluded"], 3)
        self.assertEqual(report["overall"]["displayed"], 2)
        self.assertEqual(report["overall"]["precision"]["percent"], 50.0)
        self.assertEqual(report["false_positives"], [rows[1]["identity"]])
        self.assertEqual(report["excluded_displays"], [rows[2]["identity"]])
        observed = export(truth, [2])
        observed["rows"][0].update(judgment="not_notice", reviewer="judge")
        with self.assertRaisesRegex(ValueError, "Negative conflicts"):
            score_matches(truth, observed)

    def test_exact_identifier_not_title_or_suffix(self):
        for field, new in (("id", "T01"), ("round", "next"), ("year", "2024-25")):
            panel = fixture(1)
            row = panel["observed"]["rows"][0]
            row["title"] = "Canal repair T1"
            row["identity"][field] = new
            out = replay(panel)
            self.assertEqual(out["overall"]["correct"], 0)
            self.assertEqual(out["overall"]["missed"], 1)
            self.assertEqual(out["overall"]["precision"]["pending"], 1)
            self.assertIsNone(out["overall"]["precision"]["percent"])

    def test_empty_register_and_export(self):
        truth = reference(design(source()), [0])
        d = score_matches(truth, export(truth, [0]))
        for name in ("recall", "precision"):
            self.assertIsNone(d["overall"][name]["percent"])
            self.assertIsNone(d["weighted"][name]["percent"])

    def test_without_link_cross_posts_stay_separate(self):
        panel = fixture(5)
        panel["truth"]["links"] = []
        rebind(panel)
        d = replay(panel)
        self.assertEqual((d["overall"]["eligible"], d["overall"]["correct"]), (2, 1))
        panel = fixture(5)
        panel["observed"]["rows"].append(appearance(panel["truth"]["links"][0]["primary"]))
        d = replay(panel)
        self.assertEqual((d["overall"]["displayed"], d["repeated_rows"]), (1, 1))
        panel["truth"]["links"] *= 2
        rebind(panel)
        with self.assertRaisesRegex(ValueError, "multiply linked"):
            replay(panel)

    def test_cross_portal_scope_conflict(self):
        panel = fixture(5)
        for obj in (panel["truth"]["links"][0]["alternate"],
                    panel["truth"]["registers"][1]["notices"][0]["identity"]):
            obj["round"] = "second"
        rebind(panel)
        with self.assertRaisesRegex(ValueError, "Conflicting cross-post"):
            replay(panel)

    def test_independent_proof(self):
        for changes in (dict(route="https://wrong.example"), dict(confirmed_count=0), dict(complete=False),
                        dict(saved_at="2026-01-25T01:00:00Z"), dict(frame_sha256="bad")):
            p = fixture(3)
            p["truth"]["registers"][0].update(changes)
            rebind(p)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replay(p)
        p = fixture(3)
        signed = p["truth"]["registers"][0]["notices"][0]["signature"]
        signed["signed_sha256"] = "broken"
        with self.assertRaisesRegex(ValueError, "Register changed"):
            replay(p)
        rebind(p)
        with self.assertRaisesRegex(ValueError, "signature"):
            replay(p)
        p = fixture(11)
        p["observed"]["rows"][0]["citation"] = "official-0"
        with self.assertRaisesRegex(ValueError, "Reused"):
            replay(p)

    def test_fail_closed_on_gaps_and_conflicting_rows(self):
        p = fixture(15)
        p["truth"]["registers"].pop()
        rebind(p)
        with self.assertRaisesRegex(ValueError, "Missing selected"):
            replay(p)
        p = fixture(7)
        p["observed"]["rows"][0].update(judgment="uncertain", reviewer="judge")
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            replay(p)
        p = fixture(24)
        p["observed"].pop("traces")
        row = appearance(p["truth"]["registers"][0]["notices"][0]["identity"])
        row["closing_at"] = "2026-02-01T05:00:00Z"
        p["observed"]["rows"].append(row)
        with self.assertRaisesRegex(ValueError, "Closing conflict"):
            replay(p)
        row.update(judgment="uncertain", reviewer="judge")
        self.assertIsNone(replay(p)["overall"]["recall"]["percent"])

    def test_zero_probability_exclusion_and_heavy_days(self):
        d = design(source("tiny"), source("denied", permission="denied"), source("dormant"), days=4)
        d["allocation"][0].update(heavy_days=["2026-01-25"], heavy=dict(sample=1, reserve=0))
        d["allocation"][1]["ordinary"]["sample"] = 0
        truth = reference(d, [3, 3])
        result = score_matches(truth, export(truth, [3, 0]))
        self.assertIn("zero_probability_stratum", result["weighted"]["unavailable"])
        self.assertEqual(result["frame_exclusions"][0]["source"], "denied")
        self.assertIsNone(result["weighted"]["recall"])
        d["allocation"][1]["ordinary"]["sample"] = 1
        truth = reference(d, [0, 3, 3])
        result = score_matches(truth, export(truth, [0, 3, 0]))
        self.assertEqual(result["weighted"]["recall"]["percent"], 25.0)

    def test_blind_integrity(self):
        for change in (dict(used_to_tune=True), dict(training_complete=False),
                       dict(locked_at="2026-08-02T07:00:00Z")):
            panel = fixture(25)
            panel["observed"]["blind"].update(change)
            with self.assertRaisesRegex(ValueError, "isolated"):
                replay(panel)
        panel = fixture(25)
        panel["observed"]["blind"]["prior_identities"][0]["id"] = "T2"
        with self.assertRaisesRegex(ValueError, "Known tender"):
            replay(panel)
        panel["truth"]["holdout"]["commitment"] = "different"
        with self.assertRaisesRegex(ValueError, "commitment"):
            replay(panel)

    def test_corpus_and_stage_guards(self):
        p = fixture(22)
        p["observed"]["previous"]["corpus_sha256"] = "different"
        with self.assertRaisesRegex(ValueError, "corpus"):
            replay(p)
        p = fixture(21)
        p["observed"]["traces"][0]["failed"] = "acquisition"
        with self.assertRaisesRegex(ValueError, "trace"):
            replay(p)
        p = fixture(24)
        p["observed"]["traces"][0]["reproduced"] = "trace9"
        with self.assertRaisesRegex(ValueError, "Repeated"):
            replay(p)

    def test_hostile_or_unapproved_requests(self):
        for changes in (dict(tenant="different"), dict(complete=False), dict(national_rate=1),
                        dict(as_of="2026-01-25T03:00:00Z"), dict(rows=[None] * 8193)):
            p = fixture(1)
            p["observed"].update(changes)
            with self.assertRaises(ValueError):
                replay(p)
        for field, value in (("office", "West"), ("id", "login?token=123"), ("unit", "outside")):
            p = fixture(4)
            p["observed"]["rows"][0]["identity"][field] = value
            with self.assertRaises(ValueError):
                replay(p)
        p = fixture(2)
        p["truth"]["origin"] = "collector"
        with self.assertRaisesRegex(ValueError, "independent"):
            replay(p)
        p = fixture(2)
        p["truth"]["frame"]["design"]["directory"]["sources"][0]["permission"] = "denied"
        with self.assertRaises(ValueError):
            replay(p)


class PrivateFiles(unittest.TestCase):
    def cli(self, *arguments):
        return main(["recall", "score-matches", *map(str, arguments)])

    def test_saved_replays_and_pair(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()):
            base = Path(folder)
            self.assertEqual(self.cli("--case", "all", "--out", base), 0)
            for n in range(1, 27):
                name = f"P093.{n:02}"
                report = json.loads((base / name / REPORT).read_bytes())
                self.assertEqual(report["case"], name)
                self.assertEqual(report["pocket"], f"C093.{n - (n > 8):02}")
                self.assertEqual(digest(report["fixture"]), report["input_sha256"])
                self.assertEqual(encode(replay(reverse(report["fixture"]))), encode(report["decision"]))
                verify(n, report["decision"])
            self.assertEqual(self.cli("--case", "C093.08", "--out", base / "pair"), 0)
            self.assertEqual(sorted(p.name for p in (base / "pair").iterdir()), ["P093.08", "P093.09"])

    def test_private_file_handling(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            base = Path(folder)
            inp = base / "input"
            out = base / "dest"
            for data in (b'{"x":1,"x":2}', b'{invalid', b' ' * 1048577, b'{"truth": 1, "observed": NaN}'):
                inp.write_bytes(data)
                self.assertEqual(self.cli("--input", inp, "--out", out), 1)
                self.assertFalse(out.exists())
            panel = fixture(8)
            inp.write_bytes(encode(panel))
            link = base / "link"
            link.symlink_to(inp)
            self.assertEqual(self.cli("--input", link, "--out", out), 1)
            (base / "dir").symlink_to(base)
            self.assertEqual(self.cli("--input", inp, "--out", base / "dir" / "wrong"), 1)
            with ThreadPoolExecutor(2) as pool:
                statuses = list(pool.map(lambda _: self.cli("--input", inp, "--out", out), range(2)))
            self.assertEqual(sorted(statuses), [0, 1])
            self.assertEqual((out / REPORT).stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads((out / REPORT).read_bytes()), replay(panel))
