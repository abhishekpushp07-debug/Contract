from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from watches import evaluate, replay
from watches.cli import CASES, REPORT, main
from watches.proofs import fixture, prove


class WatchTests(unittest.TestCase):
    def test_saved_cases_and_double_pocket(self):
        self.assertEqual(CASES["C078.06"], (6, 7))
        self.assertEqual(CASES["C078.25"], (26,))
        with TemporaryDirectory() as directory:
            for n in range(1, 27):
                report = prove(n)
                self.assertEqual(report["pocket"], f"C078.{n - (n > 6):02}")
                path = Path(directory) / report["case"]
                path.write_text(json.dumps(report, sort_keys=True, ensure_ascii=False), encoding="utf-8")
                saved = json.loads(path.read_bytes(), object_pairs_hook=lambda pairs: dict(reversed(pairs)))
                self.assertEqual(replay(saved["fixture"]), saved["decision"])

    def test_independent_scopes_and_missing_consent_fail_closed(self):
        p = fixture(3)
        rule, event = p["rules"][0], p["events"][0]
        self.assertTrue(evaluate(rule, event)["matched"])
        for patch in [dict(access="restricted"), dict(source="other"), dict(tenant="district"),
                      dict(evidence=""), dict(origin="unclear"), dict(password="redacted"),
                      dict(at="2026-01-01")]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                evaluate(rule, dict(event, **patch))
        for patch in [dict(version=3), dict(paused=1), dict(filters={}), dict(filters={"lot": "A"}),
                      dict(route={"channel": "email", "offset": 0}), dict(route=dict(rule["route"], email="x")),
                      dict(kinds=[]), dict(filters=dict(min_lakh=3, min_rupees=300000))]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                evaluate(dict(rule, **patch), event)
        with self.assertRaises(ValueError):
            replay(dict(p, rules=[rule, dict(rule, watch="W4", subscriber="other")]))
        with self.assertRaises(ValueError):
            replay(dict(p, events=p["events"] * 400))
        with self.assertRaises(ValueError):
            replay(dict(p, label="_" * 9000))

    def test_keyword_amount_and_worksite_are_joint(self):
        p = fixture(2)
        rule, event = p["rules"][0], p["events"][0]
        rule.update(filters=dict(keyword="नाली काम", sites=["V3", "V2"], min_rupees=0))
        after = dict(event["after"], title="काम – नाली", sites=["V2"], estimate=0)
        hit = evaluate(rule, dict(event, after=after))
        self.assertTrue(hit["matched"])
        self.assertEqual(hit["reason"]["worksites"], ["V2"])
        for patch in [dict(sites=[], issuer_site="V3"), dict(title="काम"), dict(estimate=None)]:
            self.assertFalse(evaluate(rule, dict(event, after=dict(after, **patch)))["matched"])

    def test_digest_after_cutoff_quiet_end_and_calendar(self):
        p = fixture(12)
        rule, event = p["rules"][0], p["events"][0]
        rule["route"].update(digest="23:30", quiet=["22:00", "06:30"], offset=-240)
        event["at"] = "2026-03-01T03:45:00Z"
        hit = evaluate(rule, event)
        self.assertEqual(hit["local_day"], "2026-02-28")
        self.assertEqual(hit["due_at"], "2026-03-02T10:30:00Z")
        self.assertEqual(hit["holds"], ["digest", "quiet"])
        del rule["route"]["digest"]
        event["at"] = "2026-03-01T10:30:00Z"
        self.assertEqual(evaluate(rule, event)["holds"], [])
        rule["route"]["quiet"] = ["12:00", "12:00"]
        with self.assertRaises(ValueError):
            evaluate(rule, event)

    def test_two_sources_two_changes_and_reordered_duplicates(self):
        p = fixture(3)
        rule, event = p["rules"][0], p["events"][0]
        rule.update(sources=["a", "b"], kinds=["submission"])
        after = dict(event["after"], submission="2026-04-18T11:00:00Z")
        next_event = dict(event, evidence="C3", at="2026-03-01T11:01:00Z", before=event["after"], after=after)
        p.update(events=[dict(row, source=s) for row in [event, next_event] for s in ("b", "a", "a")])
        report = replay(p)
        self.assertEqual(len(report["alerts"]), 2)
        self.assertEqual(len({a["id"] for a in report["alerts"]}), 2)
        self.assertTrue(all(len(a["sources"]) == 2 and a["matches"][0]["reason"] ==
                            dict(keyword="drain", category="civil works") for a in report["alerts"]))
        self.assertEqual(report["decisions"][0]["source"], "a")
        self.assertEqual(replay(dict(p, events=list(reversed(p["events"])))), report)
        two = p["events"][:2]
        self.assertEqual(replay(dict(p, events=two)), replay(dict(p, events=two[::-1])))
        p["events"][1]["after"] = after
        with self.assertRaisesRegex(ValueError, "Conflicting observations"):
            replay(p)

    def test_duplicate_publication_and_no_effective_change(self):
        p = fixture(21)
        notice, revision = p["events"]
        revision["after"] = dict(revision["before"])
        self.assertEqual(replay(p)["decisions"][-1]["status"], "no_change")
        revision["before"] = None
        with self.assertRaisesRegex(ValueError, "Broken lot history"):
            replay(p)

    def test_channel_rechecks_resume_and_deletion(self):
        p = fixture(17)
        paused = p["rules"][0]
        resumed = dict(paused, since="2026-03-01T11:01:00Z", paused=False, revision=2)
        p["rules"].append(resumed)
        self.assertEqual(replay(p)["alerts"], [])
        p["events"][0]["at"] = resumed["since"]
        self.assertEqual(replay(p)["alerts"][0]["matches"][0]["revision"], 2)
        p["rules"].append(dict(resumed, watch="W4", revision=1))
        p.update(delete="W3")
        self.assertEqual([a["watch"] for a in replay(p)["watches"]], ["W4"])
        with self.assertRaises(ValueError):
            replay(dict(p, delete="W9"))
        q = fixture(18)
        early = replay(dict(q, as_of="2026-03-01T11:00:01Z"))
        self.assertEqual(len(early["alerts"]), 1)
        self.assertEqual(replay(q)["alerts"], [])

    def test_cohort_counts_unique_opt_outs_in_period(self):
        p = fixture(25)
        m = p["metrics"]
        m["opt_outs"].extend([deepcopy(m["opt_outs"][0]), dict(recipient="R8", at=m["end"])])
        self.assertEqual(replay(p)["metrics"]["rate"], "5/100")
        m["opt_outs"].append(dict(recipient="outsider", at=m["start"]))
        with self.assertRaises(ValueError):
            replay(p)

    def test_cli_bounds_atomic_creation_and_private_failures(self):
        with TemporaryDirectory() as directory, redirect_stdout(StringIO()), redirect_stderr(StringIO()) as err:
            path = Path(directory) / "panel.json"
            out = Path(directory) / "reports"
            argv = ["watches", "evaluate", "--input", str(path), "--out", str(out)]
            for data in ['{"private":0,"private":1}', " " * 1_048_577, '{"rules":null}']:
                path.write_text(data)
                self.assertEqual(main(argv), 1)
                self.assertFalse(out.exists())
            self.assertNotIn("private\":0", err.getvalue())
            p = fixture(10)
            path.write_text(json.dumps(p))
            link = Path(directory) / "link"
            link.symlink_to(path)
            self.assertEqual(main([*argv[:3], str(link), *argv[4:]]), 1)
            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertEqual(sorted(pool.map(main, [argv, argv])), [0, 1])
            decision = out / REPORT
            self.assertEqual(json.loads(decision.read_bytes()), replay(p))
            self.assertEqual(decision.stat().st_mode & 0o777, 0o600)
            self.assertEqual(main(argv), 1)
