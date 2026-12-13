"""Private register integration and invariants beyond the replay cases."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
from itertools import permutations
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from lifecycle.fixtures import delivery
from lots import inspect
from awards import classify_outcome
from awards.cli import CASES, REPORT
from awards.fixtures import capture, fixture, panel, result
from awards.proofs import prove


def append(source, *rows):
    binding = source["invitation"]["events"][0]["scope"]
    source["results"].extend(capture(binding, row) for row in rows)


def revise(source, index=-1, **updates):
    c = source["results"][index]
    source["results"][index] = capture(c["scope"], dict(json.loads(c["body"]), **updates))


class TestReader(unittest.TestCase):
    def test_ranking_then_acceptance_retains_history_for_exact_lot(self):
        p = panel("2", "02", "WEST")
        append(p, result("prices", "L1 list", 1, "Lowest bids", ranking=["Alpha", "Beta"]))
        before = classify_outcome(p)
        self.assertEqual(before["current_award_count"], 0)
        self.assertEqual(before["lots"]["2"]["outcome"], "provisional_ranking")
        append(p, result("letter", "Letter of acceptance", 3, "Accepted Beta",
                         award_reference="Depot/07-A", allocations=[dict(name="Beta")]))
        p["results"].reverse()
        saved = deepcopy(p)
        after = classify_outcome(p)
        self.assertEqual(p, saved)
        for sibling in ("02", "WEST"):
            self.assertEqual(before["lots"][sibling], after["lots"][sibling])
        lot = after["lots"]["2"]
        self.assertEqual(lot["rankings"], before["lots"]["2"]["rankings"])
        self.assertEqual(lot["current_award"]["allocations"], [dict(name="Beta")])
        self.assertEqual(lot["timeline"], ["posting", "closed", "prices", "letter"])
        self.assertEqual([r["lot"] for r in after["results_index"]], ["2"])
        self.assertEqual(after["opportunities_index"], [])
        self.assertEqual(after["submission_history"], before["submission_history"])
        self.assertNotIn("body_b64", json.dumps(after))

    def test_unknown_letter_and_explicit_pending(self):
        for label, state in [(None, "unknown"), ("Reported award", "unknown"),
                             ("Letter of invitation", "unknown"), ("Decision pending", "pending")]:
            p = panel("2")
            append(p, result("supplement", label, 7, "Article refers to an award notification"))
            lot = classify_outcome(p)["lots"]["2"]
            self.assertEqual(lot["outcome"], state)
            self.assertIsNone(lot["current_award"])

    def test_same_reference_two_lots_and_annulment(self):
        p = fixture(12)
        append(p, result("sibling", "Letter of acceptance", 3, "Acceptance", lot="1",
                         award_reference="LOA/BR/07"))
        d = classify_outcome(p)
        self.assertEqual(d["current_award_count"], 1)
        self.assertEqual(d["results_index"][0]["lot"], "1")
        self.assertEqual(d["lots"]["2"]["submission_status"], "closed")
        self.assertNotEqual(d["lots"]["1"]["award_history"]["award_id"],
                            d["lots"]["2"]["award_history"]["award_id"])
        revise(p, 1, predecessor="sibling")
        with self.assertRaisesRegex(ValueError, "predecessor"):
            classify_outcome(p)

    def test_price_chain_reversed_input_replay(self):
        p = fixture(16)
        append(p, result("new", "Contract value amendment", 8, "Further change",
                         award_reference="CN/46", predecessor="change", previous_amount="₹10m",
                         amount="INR 10100000.0030", tax="includes GST"))
        first = classify_outcome(p)
        p["results"].reverse()
        self.assertEqual(first, classify_outcome(p))
        current = first["lots"]["2"]["current_award"]
        self.assertEqual(current["revisions"], ["order", "change", "new"])
        self.assertEqual(current["amount"]["decimals"], 4)
        self.assertEqual(current["amount"]["basis"], "gross")
        self.assertEqual(first["current_award_count"], 1)

    def test_stale_or_unrelated_amendments(self):
        for change in (dict(award_reference="CN/460"), dict(lot="1"), dict(predecessor="closed"),
                       dict(previous_amount="₹8m"), dict(amount="INR 9000000.0"),
                       dict(amount="USD 1000"), dict(effective_at="2026-06-01T10:00:00Z")):
            p = fixture(16)
            revise(p, **change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                classify_outcome(p)
        p = fixture(16)
        append(p, result("other", "Contract value amendment", 8, "Competing edit",
                         predecessor="order", award_reference="CN/46", previous_amount="₹9m",
                         amount="₹12m"))
        with self.assertRaisesRegex(ValueError, "stale"):
            classify_outcome(p)

    def test_changed_tenant_source_and_selector(self):
        for field in ("buyer", "tenant", "selector", "reference", "round", "financial_year", "lot"):
            p = fixture(1)
            revise(p, **{field: "other"})
            with self.subTest(field=field), self.assertRaises(ValueError):
                classify_outcome(p)
        for field in ("tender_id", "source_key", "selector"):
            p = fixture(1)
            p["results"][0]["scope"] = dict(p["results"][0]["scope"], **{field: "wrong"})
            with self.assertRaisesRegex(ValueError, "Different invitation"):
                classify_outcome(p)
        p = fixture(1)
        p["actions"][0] = delivery("closed", "closing", "2026-05-20T08:00:00Z", "Closing",
                                    source=dict(buyer="parks", source_id="issuer",
                                                tenant="south", selector="works"))
        with self.assertRaises(ValueError):
            classify_outcome(p)

    def test_lot_revision_at_result_time(self):
        p = fixture(16)
        events = p["invitation"]["events"]
        old = events[0]
        receipt = dict(old["evidence"], observed_at="2026-06-04T12:00:00Z")
        events.append(dict(id="update", scope=old["scope"], predecessor="schedule",
                           issued_on="2026-06-04", targets=["2"], evidence=receipt, revise=[
                               dict(lot="2", citation="Scope p. 4", predecessor="schedule",
                                    before=dict(title="Station 2"), after=dict(title="Reservoir"))]))
        history = inspect(p["invitation"])["lots"][1]["history"]
        d = classify_outcome(p)
        self.assertEqual([e["revision_id"] for e in d["timeline"][-2:]],
                         [r["revision_id"] for r in history])
        events[-1]["revise"][0].update(before=dict(status="active"), after=dict(status="withdrawn"))
        held = classify_outcome(p)
        self.assertEqual(held["lots"]["2"]["outcome"], "conflict")
        self.assertFalse(held["results_index"])

    def test_lifecycle_predecessors_are_separate_from_award_revisions(self):
        p = fixture(16)
        notice = delivery("posting", "published", "2026-04-01T08:00:00Z", "Opening notice",
                          deadline="2026-05-27T16:00:00Z")
        p["invitation"]["delivery"] = notice
        p["actions"].append(delivery("extend", "extension", "2026-05-15T14:00:00Z",
                                     "Three extra days", predecessor="posting",
                                     previous_deadline="2026-05-27T16:00:00Z",
                                     deadline="2026-05-30T16:00:00Z"))
        lot = classify_outcome(p)["lots"]["2"]
        self.assertEqual(lot["submission_timeline"], ["posting", "extend", "closed"])
        self.assertEqual(lot["current_award"]["revisions"], ["order", "change"])

    def test_cancellation_conflict_holds_evidence(self):
        p = fixture(1)
        p["actions"].append(delivery("stop", "cancelled", "2026-06-09T10:00:00Z",
                                     "Tender cancelled for this lot", scope="2"))
        d = classify_outcome(p)
        self.assertEqual(d["lots"]["2"]["submission_status"], "cancelled")
        self.assertEqual(d["lots"]["2"]["lifecycle"], "held")
        self.assertEqual(d["lots"]["2"]["award_history"]["initial_event"], "order")
        self.assertFalse(d["results_index"])

    def test_evidence_controls(self):
        for doc in (dict(access="free", url="https://issuer.example/f"),
                    dict(access="deleted", url="https://site.example/f"),
                    dict(access="bidder_sign_in", url="https://issuer.example/f?token=no"),
                    dict(access="official_link_only", url="https://issuer.example/f", sha256="bad")):
            p = fixture(13)
            revise(p, document=doc)
            with self.assertRaises(ValueError):
                classify_outcome(p)
        d = classify_outcome(fixture(19))
        for action in ("fetch", "download", "publication", "mirror"):
            self.assertIs(d[action + "_allowed"], False)
        self.assertEqual(d["lots"]["2"]["audit"][0]["code"], "restricted_access")

    def test_quantity_and_money_bounds(self):
        for allocation in ([dict(name="A", units=True)], [dict(name="A", units=101)],
                           [dict(name="A", units=2), dict(name="A", units=3)], []):
            p = fixture(11)
            revise(p, allocations=allocation)
            with self.assertRaises(ValueError):
                classify_outcome(p)
        for amount in (0, "USD -1", "INR 12e6", "INR 1.1234567", "₹.6"):
            p = fixture(8)
            revise(p, amount=amount)
            with self.assertRaises(ValueError):
                classify_outcome(p)

    def test_premature_acceptance_stays_held_until_evidenced_early_close(self):
        p = fixture(2)
        p["invitation"]["delivery"] = delivery(
            "posting", "published", "2026-04-01T08:00:00Z", "Invitation",
            deadline="2026-06-08T17:00:00Z")
        p["actions"] = []
        for when, status in (("2026-06-05T19:00:00Z", "open"), ("2026-06-12T12:00:00Z", "elapsed")):
            d = classify_outcome(dict(p, as_of=when))
            lot = d["lots"]["A"]
            self.assertEqual(lot["outcome"], "conflict")
            self.assertEqual(lot["submission_status"], status)
            self.assertEqual(lot["conflicts"][0]["deadline_event"], "posting")
            self.assertIn("open_at_signature", lot["warnings"])
            self.assertIsNone(lot["current_award"])
            self.assertFalse(d["results_index"])
        for scope, count in (("B", 0), ("A", 1)):
            close = delivery("early", "closing", "2026-06-01T17:00:00Z", "Desk closed", scope=scope)
            d = classify_outcome(dict(p, actions=[close]))
            self.assertEqual(d["current_award_count"], count)
            self.assertEqual(d["lots"][scope]["submission_status"], "closed")

    def test_deadline_extension_holds_only_applicable_lot_and_survives_amendment(self):
        p = fixture(16)
        deadline = "2026-06-02T09:00:00Z"
        p["invitation"]["delivery"] = delivery(
            "posting", "published", "2026-04-01T08:00:00Z", "Invitation", deadline=deadline)
        p["actions"] = []
        # Exactly at the cutoff C034 projects an elapsed submission window.
        self.assertEqual(classify_outcome(p)["current_award_count"], 1)
        for scope, when, reason in (("1", "2026-06-01T11:00:00Z", None),
                                    ("2", "2026-06-01T11:00:00Z", "open_at_signature"),
                                    ("2", "2026-06-03T11:00:00Z", "extension_after_award")):
            p["actions"] = [delivery("extend", "extension", when, "Two more days", scope=scope,
                                     previous_deadline=deadline, predecessor="posting",
                                     deadline="2026-06-04T09:00:00Z")]
            d = classify_outcome(p)
            lot = d["lots"]["2"]
            self.assertEqual(lot["submission_status"], "elapsed")
            self.assertEqual(lot["award_history"]["revisions"], ["order", "change"])
            if reason:
                self.assertEqual(lot["conflicts"][0]["deadline_event"], "extend")
                self.assertEqual(lot["conflicts"][0]["reason"], reason)
                self.assertEqual(lot["outcome"], "conflict")
                self.assertFalse(d["results_index"])
            else:
                self.assertEqual(d["current_award_count"], 1)

    def test_closing_then_extension_uses_latest_applicable_evidence(self):
        p = panel("2", "02")
        first = "2026-06-19T14:00:00Z"
        new = "2026-07-10T14:00:00Z"
        p["invitation"]["delivery"] = delivery(
            "posting", "published", "2026-04-01T08:00:00Z", "Invitation", deadline=first)
        p.update(as_of="2026-07-12T10:00:00Z", known_at="2026-07-14T10:00:00Z")
        append(p, result("accepted", "Letter of acceptance", 9, "Lot accepted",
                         award_reference="LOA/09", published=9))
        stop = delivery("stop", "closing", "2026-06-05T11:00:00Z", "Early closure", scope="2")
        when = "2026-06-07T10:00:00Z"
        more = delivery("more", "extension", when, "Now accepting until July 10", scope="2",
                        predecessor="posting", previous_deadline=first, deadline=new)
        for as_of in ("2026-06-11T11:00:00Z", "2026-07-12T10:00:00Z"):
            for actions in permutations([stop, more]):
                d = classify_outcome(dict(p, actions=list(actions), as_of=as_of))
                self.assertFalse(d["results_index"])
                lot = d["lots"]["2"]
                self.assertEqual(lot["outcome"], "conflict")
                self.assertEqual(lot["conflicts"][0]["deadline_event"], "more")
                self.assertEqual(lot["conflicts"][0]["closing_event"], "stop")
                self.assertEqual(lot["conflicts"][0]["reason"], "open_at_signature")
                self.assertEqual(d["lots"]["02"]["timeline"], ["posting"])

        for scope, at, count in (("2", when, 0), ("02", "2026-06-08T11:00:00Z", 0),
                                 ("2", "2026-06-08T11:00:00Z", 1)):
            last = delivery("last", "closing", at, "Receipt closed", scope=scope)
            for actions in permutations([stop, more, last]):
                d = classify_outcome(dict(p, actions=list(actions)))
                self.assertEqual(d["current_award_count"], count)
                if at == when:
                    conflict, = d["lots"]["2"]["conflicts"]
                    self.assertEqual(conflict["reason"], "ambiguous_window_at_signature")

        sibling = delivery("sibling", "extension", when, "Only the other lot", scope="02",
                           predecessor="posting", previous_deadline=first, deadline=new)
        d = classify_outcome(dict(p, actions=[sibling, stop]))
        self.assertEqual([r["lot"] for r in d["results_index"]], ["2"])

    def test_continued_extensions_require_close_after_final_change(self):
        p = fixture(2)
        first, second, third = ("2026-06-05T12:00:00Z", "2026-06-07T12:00:00Z",
                                "2026-06-08T12:00:00Z")
        p["invitation"]["delivery"] = delivery(
            "posting", "published", "2026-04-01T08:00:00Z", "Invitation", deadline=first)
        ext = delivery("one", "extension", "2026-05-25T09:00:00Z", "First continuation",
                       predecessor="posting", previous_deadline=first, deadline=second)
        later = delivery("two", "extension", "2026-06-01T13:00:00Z", "Continued for A", scope="A",
                         predecessor="one", previous_deadline=second, deadline=third)
        # The fixture's package closing falls between the two extensions.
        p["actions"] = [later, p["actions"][0], ext]
        d = classify_outcome(p)
        self.assertEqual(d["lots"]["A"]["conflicts"][0]["deadline_event"], "two")
        self.assertFalse(d["results_index"])
        p["actions"].insert(0, delivery("done", "closing", "2026-06-01T15:00:00Z",
                                        "A closed after extension", scope="A"))
        self.assertEqual(classify_outcome(p)["current_award_count"], 1)

    def test_clock_boundaries_and_chronology(self):
        p = fixture(25)
        revise(p, effective_at="2026-06-01T10:59:59Z")
        with self.assertRaisesRegex(ValueError, "opening"):
            classify_outcome(p)
        for field, value in (("as_of", "2026-06-01T15:00:00Z"), ("known_at", "2026-06-05T15:00:00Z")):
            p = fixture(26)
            p[field] = value
            with self.assertRaisesRegex(ValueError, "unavailable"):
                classify_outcome(p)

    def test_tampered_source_and_duplicate_rows(self):
        p = fixture(4)
        c = p["results"][0]
        c["body"] = c["body"].replace("L1 list", "Award notification")
        with self.assertRaisesRegex(ValueError, "digest"):
            classify_outcome(p)
        c["sha256"] = sha256(c["body"].encode()).hexdigest()
        with self.assertRaisesRegex(ValueError, "award_reference"):
            classify_outcome(p)
        c["body"] = '{"id":"other",' + c["body"][1:]
        c["sha256"] = sha256(c["body"].encode()).hexdigest()
        with self.assertRaisesRegex(ValueError, "Repeated member"):
            classify_outcome(p)
        p = fixture(1)
        p["results"] *= 2
        with self.assertRaisesRegex(ValueError, "Duplicate event"):
            classify_outcome(p)

    def test_limits_and_non_issuer_links(self):
        p = fixture(1)
        p["results"] *= 129
        with self.assertRaisesRegex(ValueError, "Too many results"):
            classify_outcome(p)
        for changes in (dict(body=" " * 65537), dict(url="https://other.example/order"),
                        dict(url="https://issuer.example/north/../token")):
            p = fixture(1)
            p["results"][0].update(changes)
            with self.assertRaises(ValueError):
                classify_outcome(p)


class TestExternalInterface(unittest.TestCase):
    def test_all_examples_have_an_independent_replay(self):
        self.assertEqual(CASES["C068.03"], (3, 4))
        self.assertEqual(CASES["C068.25"], (26,))
        for n in range(1, 27):
            with self.subTest(n=n):
                report = prove(n)
                self.assertEqual(report["replay"], "pass")
                self.assertTrue(report["mutation_detected"])
                self.assertIn(n, CASES[report["pocket"]])

    def test_private_cli_contending_writers(self):
        with TemporaryDirectory() as root:
            folder = Path(root)
            source = folder / "source.json"
            source.write_text(json.dumps(fixture(1)))
            command = [sys.executable, "-B", "tenderctl", "awards", "classify-outcome",
                       "--input", str(source), "--out", str(folder)]
            with ThreadPoolExecutor(2) as pool:
                codes = list(pool.map(lambda _: subprocess.run(command, capture_output=True).returncode,
                                      range(2)))
            self.assertEqual(sorted(codes), [0, 1])
            target = folder / REPORT
            self.assertEqual(json.loads(target.read_text()), classify_outcome(fixture(1)))
            self.assertEqual(target.stat().st_mode & 0o077, 0)
            target.unlink()
            source.write_text('{"sensitive":"private", "sensitive":null}')
            result = subprocess.run(command, capture_output=True)
            self.assertEqual(result.returncode, 1)
            self.assertNotIn(b"sensitive", result.stderr)
            self.assertFalse(target.exists())
