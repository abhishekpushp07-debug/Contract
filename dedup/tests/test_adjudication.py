from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from dedup import adjudicate, decision_history, verify_projection
from dedup.cli import CASES, REPORT
from dedup.fixtures import BID, NAMED, REVIEW, SCOPE, action, delivery, fixture
from dedup.proofs import prove


def notice(name, source, *, tenant="public", seq=1, **fields):
    return delivery(name, source, dict(SCOPE, title="Maintenance", **fields), tenant=tenant, seq=seq)


class Matching(unittest.TestCase):
    def test_pair_order_and_no_mutation(self):
        panel = fixture(24)
        saved = deepcopy(panel)
        report = adjudicate(panel)
        self.assertEqual(saved, panel)
        panel["pairs"].append(["b", "a"])
        panel["notices"] = dict(reversed(list(panel["notices"].items())))
        self.assertEqual(report, adjudicate(panel))
        self.assertFalse(report["fetch_allowed"] or report["publication_allowed"])

    def test_target_changes(self):
        for tenant, code in (("private", BID), ("public", BID + "A"),
                             ("public", BID.replace("000321","321")), ("public", BID.lower())):
            panel = fixture(4)
            panel["notices"]["b"] = [notice("b", "gem", tenant=tenant, portal_id=code)]
            result = adjudicate(panel)
            self.assertEqual(result["candidates"], {"a": [], "b": []})
            self.assertEqual(result["review_queue"], [["a", "b"]])

    def test_duplicate_official_target(self):
        panel = fixture(4)
        panel["notices"]["c"] = [notice("c", "gem", portal_id=BID)]
        result = adjudicate(panel)
        self.assertIn("ambiguous_or_unmatched_bid", result["comparisons"][0]["holds"])
        self.assertEqual(result["groups"][0], ["a"])

    def test_mirror_shared_listing(self):
        panel = fixture(5)
        panel["notices"]["b"][0]["kind"] = "listing"
        self.assertEqual(adjudicate(panel)["review_queue"], [["a", "b"]])
        panel = fixture(5)
        copy = deepcopy(panel["notices"]["b"][0])
        copy.update(record="c")
        panel["notices"]["c"] = [copy]
        self.assertEqual(adjudicate(panel)["groups"][0], ["a"])

    def test_unlocated_truncated_identifier(self):
        panel = fixture(4)
        fields = panel["notices"]["a"][0]["observation"]["fields"]
        next(f for f in fields if f["name"] == "extra_target_bid")["raw"] = BID[:-1]
        with self.assertRaisesRegex(ValueError, "identifier line"):
            adjudicate(panel)

    def test_missing_year_even_on_named_bid(self):
        panel = fixture(4)
        del panel["notices"]["a"][0]["observation"]["fields"][0]
        report = adjudicate(panel)
        self.assertEqual(report["review_queue"], [["a","b"]])
        self.assertIn("missing_financial_year", report["comparisons"][0]["holds"])

    def test_no_indirect_link(self):
        # A points to B. Only B and C share an issuer reference.
        # Neither edge may force A into C's group.
        panel = dict(notices=dict(a=[notice("a", "board", **NAMED)],
                                  b=[notice("b", "gem", reference="NIT-2", portal_id=BID)],
                                  c=[notice("c", "register", reference="NIT-2")]))
        result = adjudicate(panel)
        self.assertEqual(result["groups"], [["a"], ["b"], ["c"]])
        self.assertEqual(result["review_queue"], [["a","b"], ["b","c"]])

    def test_same_namespace_vetoes_competing_official_ids(self):
        for field, common in (("publication_id", dict(reference="NIT/4", bulletin="July")),
                              ("portal_id", dict(reference="NIT/4")),
                              ("reference", dict(portal_id="BOARD-17"))):
            with self.subTest(alias=field):
                records = {name: [notice(name, "board", **common, **{field: name})]
                           for name in ("a", "b")}
                result = adjudicate(dict(notices=records))
                self.assertEqual(result["groups"], [["a"], ["b"]])
                pair, = result["comparisons"]
                self.assertEqual(pair["conflicts"], [field])
                self.assertEqual(pair["effective"], "reject")

    def test_historical_bulletins_remain_bound(self):
        records = {}
        for name in ("a", "b"):
            records[name] = [
                notice(name, "board", reference="R-6", bulletin="July", publication_id=name),
                notice(name, "board", seq=2, reference="R-6", bulletin="August", publication_id="7")]
        result = adjudicate(dict(notices=records))
        self.assertEqual(result["comparisons"][0]["conflicts"], ["publication_id"])
        self.assertEqual(result["groups"], [["a"], ["b"]])

    def test_bulletin_scope_and_weak_publication_match(self):
        first = notice("a", "board", reference="R-6", bulletin="July", publication_id="A")
        for source, tenant, bulletin in (("board", "public", "August"),
                                         ("board", "regional", "July"),
                                         ("another", "public", "July")):
            other = notice("b", source, tenant=tenant, reference="R-6", bulletin=bulletin,
                           publication_id="B")
            result = adjudicate(dict(notices=dict(a=[first], b=[other])))
            self.assertEqual(result["groups"], [["a", "b"]])
        records = {k: [notice(k, "board", bulletin="July", publication_id="A")] for k in ("a", "b")}
        result = adjudicate(dict(notices=records, pairs=[["a", "b"]]))
        self.assertEqual(result["review_queue"], [["a", "b"]])

    def test_spacing_lookup_does_not_reassign_official_aliases(self):
        records = dict(a=[notice("a", "gem", portal_id=BID)],
                       b=[notice("b", "gem", portal_id=BID.replace("/", " / "))])
        row, = adjudicate(dict(notices=records))["comparisons"]
        self.assertEqual(row["effective"], "reject")
        self.assertEqual(row["conflicts"], ["portal_id"])

    def test_reversal_queue_is_actionable_and_does_not_relink(self):
        panel = dict(notices={k: [notice(k, k, reference="NIT/4")] for k in "abc"},
                     watches={k: k for k in "abc"})
        before = adjudicate(panel)
        self.assertEqual(before["groups"], [["a", "b", "c"]])
        action(panel, "reverse", "Check three related notices")
        split = adjudicate(panel)
        self.assertEqual(split["review_queue"], [["a", "c"], ["b", "c"]])
        self.assertEqual(split["watch_records"], {k: [k] for k in "abc"})
        trigger = decision_history(split, ["a", "b"])[-1]["id"]
        queued = [r for r in split["comparisons"] if r["effective"] == "review"]
        for idx, row in enumerate(queued, 1):
            original, hold = decision_history(split, row["pair"])
            self.assertEqual(hold["predecessor"], original["id"])
            self.assertEqual(hold["trigger"], trigger)
            self.assertEqual(hold["outcome"], "review")
            self.assertEqual(row["latest"], hold["id"])
            self.assertNotEqual(row["latest"], before["comparisons"][idx]["latest"])
            if idx == 1:
                stale = dict(REVIEW, pair=row["pair"], predecessor=original["id"],
                             kind="reject", reason="Stale decision")
                with self.assertRaisesRegex(ValueError, "predecessor"):
                    adjudicate(dict(panel, actions=panel["actions"] + [stale]))
            panel["actions"].append(dict(REVIEW, pair=row["pair"], predecessor=row["latest"],
                                         kind="reject", reason="Independent works"))
            after = adjudicate(panel)
            self.assertEqual(after["review_queue"], split["review_queue"][idx:])
            self.assertEqual(after["watch_records"], split["watch_records"])
            self.assertEqual(after["groups"], [["a"], ["b"], ["c"]])
            self.assertEqual(decision_history(after, row["pair"])[-1]["outcome"], "reject")
            verify_projection(panel, after)

    def test_weaker_latest_extract(self):
        panel = fixture(4)
        panel["notices"]["a"].append(notice("a", "board", reference="NIT-1", seq=2))
        panel["notices"]["b"] = [notice("b", "register", reference="NIT-1")]
        result = adjudicate(panel)
        self.assertIn("missing_prior_identifier", result["comparisons"][0]["holds"])
        self.assertEqual(result["review_queue"], [["a","b"]])

    def test_removal_keeps_history(self):
        panel = fixture(4)
        removed = delivery("a", "board", dict(financial_year="2026-27", round="First",
                                              removed="removed"), seq=2)
        removed["kind"] = "removed"
        panel["notices"]["a"].append(removed)
        del panel["pairs"]
        result = adjudicate(panel)
        self.assertNotIn("a", result["candidates"])
        self.assertEqual(len(result["sources"]["a"]["observations"]), 2)
        self.assertEqual(result["groups"], [["a"],["b"]])

    def test_currency_and_time_boundary(self):
        panel = fixture(10)
        panel["tolerance_days"] = 11
        result = adjudicate(panel)
        self.assertEqual(result["groups"], [["a","b"]])
        self.assertIsNone(result["comparisons"][0]["weak"]["equivalent_amount"])
        for name, amount in (("a","99.00"),("b","99")):
            panel["notices"][name] = [notice(name, name, reference="R", extra_amount=amount,
                                              extra_currency="INR")]
        self.assertTrue(adjudicate(panel)["comparisons"][0]["weak"]["equivalent_amount"])

    def test_bad_metadata(self):
        for changes in (dict(extra_amount="-7"), dict(extra_currency="UNK"),
                        dict(extra_issued="2026-02-29"), dict(extra_target_bid="07"),
                        dict(extra_official_url="https://source.example/x?key=1")):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                adjudicate(dict(notices={"a":[notice("a","board",**changes)]}))

    def test_bounds_and_untrusted_input(self):
        for invalid in (dict(tolerance_days=True), dict(watches={"one":"unknown"}),
                        dict(pairs=[["a","b"]] * 1025), dict(files=dict(c="AA==")),
                        dict(pairs=[["a","a"]]), dict(link_allowed=True)):
            with self.subTest(invalid=list(invalid)), self.assertRaises(ValueError):
                adjudicate(dict(fixture(1), **invalid))
        panel = fixture(4)
        panel["notices"]["a"][0]["observation"]["source_key"] = "forged"
        with self.assertRaisesRegex(ValueError, "profile"):
            adjudicate(panel)

    def test_review_binding(self):
        panel = fixture(22)
        panel["attestations"]["a"]["signed_sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "bind named bid"):
            adjudicate(panel)

    def test_action_cannot_force_a_link(self):
        panel = fixture(20)
        action(panel, "link", "Title seems good")
        with self.assertRaisesRegex(ValueError, "transition"):
            adjudicate(panel)
        panel = fixture(24)
        panel["actions"][0]["at"] = "2026-04-01T00:00:00Z"
        with self.assertRaisesRegex(ValueError, "before evidence"):
            adjudicate(panel)

    def test_reversal_preserves_negative(self):
        panel = fixture(24)
        action(panel, "repeat", "Reviewed again")
        report = adjudicate(panel)
        history = decision_history(report, ["b", "a"])
        self.assertEqual([r["outcome"] for r in history], ["link","reject","reject"])
        self.assertEqual(history[-1]["watch_changes"], {})
        history[1]["reason"] = "Changed"
        with self.assertRaisesRegex(ValueError, "Changed decision"):
            decision_history(report, ["a","b"])
        panel["actions"] = panel["actions"][1:]
        with self.assertRaisesRegex(ValueError, "predecessor"):
            adjudicate(panel)

    def test_negative_bound_to_input(self):
        panel = fixture(21)
        panel["notices"]["a"][0]["envelope"] = "new"
        with self.assertRaisesRegex(ValueError, "predecessor"):
            adjudicate(panel)

    def test_projection_detects_source_tamper(self):
        panel = fixture(23)
        report = adjudicate(panel)
        verify_projection(panel, report)
        report["sources"]["b"]["observations"][0]["fields"]["portal_id"]["raw"] = "changed"
        with self.assertRaisesRegex(ValueError, "differs from evidence"):
            verify_projection(panel, report)

    def test_sample_bounds(self):
        panel = fixture(1)
        self.assertIsNone(adjudicate(panel)["audit"]["percent"])
        finding = dict(REVIEW, pair=["b","a"], correct=False, citation="Review page 4")
        panel["sample"] = [finding]
        self.assertEqual(adjudicate(panel)["audit"]["percent"], 100)
        panel["sample"].append(dict(finding, pair=["a","b"]))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            adjudicate(panel)
        with self.assertRaisesRegex(ValueError, "unlinked"):
            adjudicate(dict(fixture(15), sample=[finding]))


class Replay(unittest.TestCase):
    def test_original_cases(self):
        self.assertEqual(CASES["C032.19"], (19,20))
        for n in range(1,27):
            with self.subTest(number=n):
                proof = prove(n)
                self.assertEqual(proof["case"], f"P032.{n:02}")
                self.assertIn(n, CASES[proof["pocket"]])
                data = json.dumps(proof["fixture"], ensure_ascii=False, sort_keys=True).encode()
                self.assertEqual(proof["input_sha256"], sha256(data).hexdigest())
                self.assertTrue(proof["mutation_detected"])
                self.assertEqual(proof["replay"], "pass")

    def test_private_output_race(self):
        cli = Path(__file__).resolve().parents[2] / "tenderctl"
        with TemporaryDirectory() as temp:
            out = Path(temp) / "results"
            src = Path(temp) / "private.json"
            src.write_text(json.dumps(fixture(4)), encoding="utf-8")
            def invoke(_):
                return subprocess.run([sys.executable, "-B", cli, "dedup", "adjudicate",
                                       "--input", src, "--out", out], capture_output=True).returncode
            with ThreadPoolExecutor(2) as pool:
                self.assertEqual(sorted(pool.map(invoke, (0,1))), [0,1])
            path = out / REPORT
            self.assertEqual(path.stat().st_mode & 0o077, 0)
            verify_projection(fixture(4), json.loads(path.read_bytes()))
            out = Path(temp) / "new"
            src.write_text('{"notices":{},"notices":{}}', encoding="utf-8")
            self.assertEqual(invoke(0), 1)
            self.assertFalse(out.exists())
