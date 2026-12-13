"""Exercise actual end-to-end draws and adversarial input changes."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from datetime import date, timedelta
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from sampling import assign, draw, freeze, open_holdout, replay
from sampling.cli import main, REPORT
from sampling.design import digest
from sampling.examples import design, fixture, source
from sampling.proofs import prove, verify


def rebind(record):
    record["snapshot_sha256"] = digest({k: record[k] for k in ("unit", "frame_sha256", "snapshot")})


class DrawTests(unittest.TestCase):
    def test_custom_rank_and_stable_subsets(self):
        def selected(seed, *publishers):
            d = design(*publishers, days=18, sample=6)
            result = draw(freeze(d, seed), seed)
            return [u["day"] for u in result["units"] if u["source"] == "x"]

        days = [(date(2026, 1, 25) + timedelta(days=i)).isoformat() for i in range(18)]
        ranked = sorted(days, key=lambda d: sha256(
            f'["sha256-rank-v1", 87, "demo", "x", "{d}"]'.encode()).digest())
        actual = selected(87, source("x"))
        self.assertEqual(actual, sorted(ranked[:6]))
        self.assertNotEqual(actual, selected(88, source("x")))
        self.assertEqual(actual, selected(87, source("other"), source("x")))

    def test_freeze_detaches_and_refuses_drift(self):
        d = design(source(), days=10, sample=3)
        frame = freeze(d, 5)
        d["directory"]["sources"].append(source("extra"))
        self.assertEqual(len(draw(frame, 5)["selected_ids"]), 3)
        with self.assertRaisesRegex(ValueError, "Frame or seed"):
            draw(frame, 6)
        frame["design"]["allocation"][0]["ordinary"]["sample"] = 2
        with self.assertRaisesRegex(ValueError, "Frame or seed"):
            draw(frame, 5)
        frame["design"]["directory"]["sources"][0]["reference"] = "new-ref"
        with self.assertRaisesRegex(ValueError, "Directory changed"):
            draw(frame, 5)

    def test_fail_closed_scope(self):
        for row in (dict(unapproved=1), dict(route="https://portal.example/files?ticket=private"),
                    dict(until="2026-01-24"), dict(prior_availability=None), dict(level="district"),
                    dict(monthly=False), dict(reviewed_on="2026-01-19")):
            with self.subTest(row=row), self.assertRaises(ValueError):
                freeze(design(dict(source(), **row)), 2)
        d = design(source(), source("other"))
        d["directory"]["sources"][1]["route"] = "https://road.example/notices"
        with self.assertRaisesRegex(ValueError, "Repeated"):
            freeze(d, 2)
        d = design(source())
        d["directory"]["sources"][0] = source(permission="unknown")
        with self.assertRaisesRegex(ValueError, "ineligible"):
            freeze(d, 2)
        for field in ["product_rows", "captures", "products"]:
            with self.assertRaises(ValueError):
                replay(dict(fixture(1), **{field: []}))

    def test_quotas_and_weekends(self):
        d = design(source(), days=8, sample=8)
        out = draw(freeze(d, 0), 0)
        self.assertEqual([u["day"] for u in out["units"] if u["weekend"]],
                         ["2026-01-25", "2026-01-31", "2026-02-01"])
        d["allocation"][0]["heavy_days"] = ["2026-01-25"]
        with self.assertRaises(ValueError):
            freeze(d, 0)
        d["allocation"] = []
        with self.assertRaises(ValueError):
            freeze(d, 0)
        d = design(source())
        d["window"]["start"] = "2026-01-25T00:00:00Z"
        with self.assertRaisesRegex(ValueError, "complete IST"):
            freeze(d, 0)

    def test_wholly_unsampled_and_excluded(self):
        d = design(source(), source("town", permission="unknown"), sample=0)
        out = draw(freeze(d, 0), 0)
        self.assertEqual((out["eligible"], out["sampled"]), (1, 0))
        self.assertIsNone(out["strata"][0]["weight"])
        self.assertEqual(out["exclusions"][0]["source"], "town")
        self.assertEqual(out["states"]["unsampled"], ["Bihar"])

    def test_holdout_isolation(self):
        request = fixture(23)
        out = replay(request)
        f, seed = request["frame"], request["seed"]
        ids = open_holdout(f, seed, out["holdout"]["sha256"])
        self.assertEqual(len(set(ids)), 10)
        self.assertTrue(set(ids).isdisjoint(out["selected_ids"]))
        self.assertEqual(out["strata"][0]["development_weight"], 5)
        blind = assign(f, seed, "enumerator")
        self.assertEqual(blind, out["assignment"])
        self.assertEqual([t["id"] for t in blind["tasks"]], out["selected_ids"])
        for uid in ids:
            self.assertNotIn(uid, json.dumps(blind))
        with self.assertRaises(ValueError):
            open_holdout(f, seed, "wrong")
        with self.assertRaisesRegex(ValueError, "outside draw"):
            replay(dict(request, observations=[dict(unit=ids[0], frame_sha256=f["frame_sha256"])]))

    def test_apriori_target(self):
        d = design(source())
        d["precision"] = dict(confidence=95, margin_bp=500, prevalence_bp=5000, effect_percent=100)
        self.assertEqual(draw(freeze(d, 8), 8)["planning"]["source_days"], 385)
        d["precision"]["margin_bp"] = 0
        with self.assertRaises(ValueError):
            freeze(d, 8)

    def test_bounds(self):
        for seed in [True, -1, 1.1, 2**64, None]:
            with self.assertRaises(ValueError):
                freeze(design(source()), seed)
        tree = []
        tree.append(tree)
        for bad in (tree, "x"*1_048_577, [0]*8193, float("nan"), {(1,): 2}):
            with self.assertRaises(ValueError):
                replay(bad)
        with self.assertRaisesRegex(ValueError, "frame size"):
            freeze(design(*(source(f"s{x}") for x in range(24)), days=366), 123)


class ReviewTests(unittest.TestCase):
    def test_missing_and_confirmed_empty(self):
        request = fixture(15)
        obs = request["observations"][0]
        obs["snapshot"]["pages"][0]["entries"] = []
        obs["reviews"][0]["count"] = 0
        rebind(obs)
        self.assertIsNone(replay(request)["observations"][0]["count"])
        obs["snapshot"]["zero_confirmed"] = True
        rebind(obs)
        self.assertEqual(replay(request)["observations"][0]["count"], 0)
        obs["snapshot"]["page_count"] = 2
        rebind(obs)
        with self.assertRaisesRegex(ValueError, "Unsupported zero"):
            replay(request)
        request["observations"].clear()
        self.assertEqual(replay(request)["unobserved_ids"], ["road@2026-01-25"])

    def test_corrupt_snapshot_and_replayed_scope(self):
        request = fixture(15)
        obs = request["observations"][0]
        obs["snapshot"]["route"] = "https://other.example/notices"
        with self.assertRaisesRegex(ValueError, "Snapshot changed"):
            replay(request)
        rebind(obs)
        with self.assertRaisesRegex(ValueError, "Wrong source"):
            replay(request)
        obs["frame_sha256"] = "stale"
        with self.assertRaisesRegex(ValueError, "outside draw"):
            replay(request)

    def test_clocks_and_pages(self):
        request = fixture(17)
        request["observations"][0]["outage"]["start"] = "2026-01-24T18:31:00Z"
        with self.assertRaisesRegex(ValueError, "Outage"):
            replay(request)
        for name, stamp in (("captured_at", "2026-01-25T18:29:59Z"), ("published_at", "2026-01-25T18:30:00Z")):
            request = fixture(10)
            obs = request["observations"][0]
            snapshot = obs["snapshot"]
            target = snapshot if name == "captured_at" else snapshot["pages"][0]["entries"][0]
            target[name] = stamp
            rebind(obs)
            with self.assertRaises(ValueError):
                replay(request)
        request = fixture(16)
        obs = request["observations"][0]
        obs["snapshot"]["pages"] *= 2
        rebind(obs)
        with self.assertRaisesRegex(ValueError, "Repeated page"):
            replay(request)

    def test_dispute_not_automatically_resolved(self):
        for bad in (dict(by="Reader-B"), dict(count=9), dict(count=10), dict(rationale="")):
            request = fixture(19)
            request["observations"][0]["resolution"].update(bad)
            with self.assertRaises(ValueError):
                replay(request)
        request = fixture(18)
        request["observations"][0]["reviews"][1]["reviewer"] = "READER-A"
        with self.assertRaisesRegex(ValueError, "Repeated reviewer"):
            replay(request)

    def test_proposed_ids_cannot_rewrite_sample(self):
        request = fixture(24)
        self.assertEqual(replay(request)["rejection"], "Duplicate source-day")
        request["proposed_ids"] = ["late@2026-01-25"]
        self.assertEqual(replay(request)["rejection"], "Different source-days")
        request["proposed_ids"] = replay(request)["selected_ids"]
        self.assertEqual(replay(request)["proposal_status"], "accepted")


class CommandTests(unittest.TestCase):
    def test_cases_and_file_replay(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()):
            self.assertEqual(main(["sampling", "draw", "--case", "all", "--out", folder]), 0)
            for n in range(1, 27):
                path = Path(folder) / f"P092.{n:02}" / REPORT
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                receipt = json.loads(path.read_bytes(), object_pairs_hook=lambda kv: dict(reversed(kv)))
                self.assertEqual(receipt, prove(n))
                self.assertEqual(receipt["decision"], replay(receipt["fixture"]))
                bad = deepcopy(receipt["decision"])
                bad.clear()
                with self.assertRaises(ValueError):
                    verify(n, bad)
            pair = Path(folder) / "pair"
            self.assertEqual(main(["sampling", "draw", "--case", "C092.18", "--out", str(pair)]), 0)
            self.assertEqual(sorted(x.name for x in pair.iterdir()), ["P092.18", "P092.19"])

    def test_private_paths_and_concurrency(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            base = Path(folder)
            file = base / "request.json"
            file.write_text(json.dumps(fixture(19)))
            args = ["sampling", "draw", "--input", str(file), "--out", folder]
            with ThreadPoolExecutor(max_workers=4) as pool:
                results = list(pool.map(main, [args]*4))
            self.assertEqual(sorted(results), [0, 1, 1, 1])
            self.assertEqual(json.loads((base / REPORT).read_bytes()), replay(fixture(19)))
            fresh = str(base / "other")
            link = base / "link"
            link.symlink_to(base)
            self.assertEqual(main(args[:-1]+[str(link / "elsewhere")]), 1)
            self.assertEqual(main(args[:3]+[str(link / file.name), "--out", fresh]), 1)
            for data in ('{"seed":2,"seed":3}', '{"seed":Infinity}', "x"*1_048_577):
                file.write_text(data)
                self.assertEqual(main(args[:-1]+[fresh]), 1)
            self.assertFalse(Path(fresh).exists())
