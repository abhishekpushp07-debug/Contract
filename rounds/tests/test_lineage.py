from copy import deepcopy
from hashlib import sha256
import json
import unittest

from rounds import history, search_open, trace
from rounds.cli import CASES
from rounds.fixtures import fixture, road, resolution, sighting
from rounds.proofs import prove


def panel():
    first = road("north", "Harbor-03", "First call", ["1", "2"],
                 deadline="2026-10-29T10:00", original=True)
    second = road("opening", "Harbor-03", "Second call", ["2"], issued="2026-10-09",
                  deadline="2026-11-26T11:00",
                  clause="Replaces Harbor-03 | First call | 2026-27 | Package 2")
    return dict(invitations=[first, second], orders=[resolution(first, action="Cancel only Package 2")],
                as_of="2026-10-15T10:30", known_at="2026-10-16T11:00:00Z")


def get_round(report, marker):
    result, = [r for r in report["rounds"] if r["round"] == marker]
    return result


class LineageTests(unittest.TestCase):
    def test_package_replaced_while_sibling_open(self):
        source = panel()
        pristine = deepcopy(source)
        report = trace(source)
        self.assertEqual(source, pristine)
        old, new = [get_round(report, call) for call in ("First call", "Second call")]
        self.assertNotEqual(old["tender_id"], new["tender_id"])
        current = history(report, new["tender_id"], "2")
        self.assertEqual([r["status"] for r in current], ["cancelled", "open"])
        self.assertEqual(current[0]["replacements"], [new["tender_id"]])
        self.assertEqual(current[1]["predecessor"]["predecessor"], old["tender_id"])
        self.assertEqual(history(report, old["tender_id"], "1")[0]["replacements"], [])
        self.assertEqual({(r["lot"], r["round"]) for r in search_open(report)},
                         {("1", "First call"), ("2", "Second call")})
        self.assertEqual(search_open(report, buyer="unrelated"), [])
        self.assertFalse(current[0]["documents"][0]["current"])
        self.assertTrue(current[1]["documents"][0]["current"])
        self.assertFalse(report["download_allowed"] or report["publication_allowed"])
        current[1]["predecessor"].clear()
        self.assertEqual(report, trace(source))

    def test_earlier_reads_omit_future_links_and_order(self):
        source = panel()
        for dates in (dict(as_of="2026-10-08T23:59:59"),
                      dict(known_at="2026-10-09T10:14:59Z")):
            earlier = trace(dict(source, **dates))
            only, = earlier["rounds"]
            self.assertEqual(only["lots"]["2"]["status"], "cancelled")
            self.assertNotIn("https://board.example/works/opening", json.dumps(earlier))
        prior = trace(dict(source, known_at="2026-10-06T10:59:59Z"))
        self.assertEqual(len(search_open(prior)), 2)

    def test_third_call_and_deterministic_order(self):
        source = panel()
        source["orders"].append(resolution(source["invitations"][1], number="C-8",
            issued="2026-10-11", effective="2026-10-12", seen="2026-10-13"))
        source["invitations"].append(road("third", "Harbor-08", "Third call", ["2"],
            issued="2026-10-14", deadline="2026-12-01T11:00",
            clause="Replaces Harbor-03 | Second call | 2026-27 | Package 2"))
        report = trace(source)
        latest = get_round(report, "Third call")
        past = history(report, latest["tender_id"], "2")
        self.assertEqual([r["status"] for r in past], ["cancelled", "cancelled", "open"])
        self.assertEqual(len(report["watch_events"]), 2)
        self.assertEqual(len(search_open(report, code="2")), 1)
        source["invitations"].reverse()
        source["orders"].reverse()
        self.assertEqual(trace(source), report)

    def test_revocation_cannot_reopen_expired_or_other_cancelled_lot(self):
        source = fixture(19)
        overdue = trace(dict(source, as_of="2026-11-06T11:00"))
        self.assertEqual(overdue["rounds"][0]["lots"]["2"]["status"], "elapsed")
        source["orders"].append(resolution(source["invitations"][0], action="Cancel only Package 2",
                                           number="OTHER"))
        result = trace(source)
        self.assertEqual(result["rounds"][0]["lots"]["2"]["status"], "cancelled")
        self.assertEqual(result["rounds"][0]["lots"]["1"]["status"], "open")
        original = source["invitations"][0]
        source["orders"].append(resolution(original, number="REPEAT", action="Revoke cancellation STOP",
                                           issued="2026-10-11", effective="2026-10-11",
                                           seen="2026-10-12"))
        with self.assertRaisesRegex(ValueError, "already revoked"):
            trace(source)

    def test_late_cancellation_preserves_link_to_expired_lot(self):
        source = fixture(11)
        first = source["invitations"][0]
        source["orders"].append(resolution(first, action="Cancel only Package 2",
            issued="2026-10-11", effective="2026-10-11T09:00", seen="2026-10-12"))
        early = trace(dict(source, as_of="2026-10-10T12:00"))
        late = trace(dict(source, as_of="2026-10-14T12:00"))
        self.assertEqual(len(late["rounds"]), 2)
        self.assertEqual(len(late["watch_events"]), 1)
        self.assertEqual(late["watch_events"], early["watch_events"])
        second = get_round(late, "Second call")["tender_id"]
        for report, expected in ((early, "elapsed"), (late, "cancelled")):
            previous, current = history(report, second, "2")
            self.assertEqual(previous["deadline"], "2026-10-05T11:00")
            self.assertEqual([previous["status"], current["status"]], [expected, "open"])
            self.assertEqual(previous["replacements"], [second])
            self.assertEqual(get_round(report, "First call")["lots"]["1"]["status"], "elapsed")
        self.assertEqual(search_open(early), search_open(late))

    def test_late_order_cannot_supply_missing_prior_closure(self):
        for deadline in (None, "2026-10-09T00:00", "2026-10-10T11:00", "2026-10-29T11:00"):
            source = fixture(11)
            first = source["invitations"][0]
            # Package 1 elapsed before the second call. Only package 2 is cited.
            targeted = first["events"][0]["add"][1]
            if deadline is None:
                del targeted["deadline"]
            else:
                targeted["deadline"] = deadline
            source["orders"].append(resolution(first, action="Cancel only Package 2",
                issued="2026-10-11", effective="2026-10-11T09:00", seen="2026-10-12"))
            with self.subTest(deadline=deadline), self.assertRaisesRegex(ValueError, "still active"):
                trace(source)

    def test_elapsed_deadline_never_resolves_disputed_orders(self):
        source = fixture(11)
        first = source["invitations"][0]
        source["orders"] = [resolution(first, number="STOP"),
                            resolution(first, number="W", action="Administrative withdrawal of entire NIT")]
        with self.assertRaisesRegex(ValueError, "disputed"):
            trace(source)

    def test_no_link_to_open_or_reactivated_lot(self):
        source = panel()
        with self.assertRaisesRegex(ValueError, "still active"):
            trace(dict(source, orders=[]))
        source["orders"].append(resolution(source["invitations"][0], number="UNDO",
            action="Revoke cancellation STOP", issued="2026-10-12", effective="2026-10-13",
            seen="2026-10-14"))
        with self.assertRaisesRegex(ValueError, "still active"):
            trace(source)

    def test_no_title_or_cross_scope_authority(self):
        source = panel()
        latest = source["invitations"][1]
        latest["delivery"]["profile"]["selector"] = "other"
        latest["events"][0]["scope"]["selector"] = "other"
        with self.assertRaisesRegex(ValueError, "Unknown or ambiguous"):
            trace(source)
        ambiguous = trace(fixture(22))
        self.assertFalse(ambiguous["watch_events"])
        self.assertEqual(len(ambiguous["review_queue"][0]["candidates"]), 2)
        self.assertTrue(ambiguous["review_required"])

    def test_reject_wrong_lots_prior_round_year_or_competing_edge(self):
        for prefix in ("Harbor-3 | First call | 2026-27 | Package 2",
                       "Harbor-03 | Another call | 2026-27 | Package 2",
                       "Harbor-03 | First call | 2025-26 | Package 2",
                       "Harbor-03 | First call | 2026-27 | Package 02",
                       "Harbor-03 | First call | 2026-27 | Package 2"):
            source = panel()
            source["invitations"].append(road("extra", "H-1", "Additional call", ["2"],
                issued="2026-10-11", deadline="2026-11-14T11:00", clause="Replaces " + prefix))
            with self.subTest(prefix=prefix), self.assertRaises(ValueError):
                trace(source)

    def test_mirror_retry_observations_have_no_new_watch_effect(self):
        source = fixture(23)
        source["sightings"].extend([deepcopy(source["sightings"][0]),
                                    sighting(source["invitations"][1], "archive")])
        report = trace(source)
        event, = report["watch_events"]
        self.assertEqual(len(event["sightings"]), 2)
        source["sightings"].reverse()
        self.assertEqual(report, trace(source))
        with self.assertRaisesRegex(ValueError, "Unconfirmed replacement"):
            trace(dict(fixture(21), sightings=source["sightings"]))

    def test_history_rejects_detached_citation_or_changed_schedule(self):
        for target in ("citation", "deadline", "file"):
            report = trace(panel())
            replacement = get_round(report, "Second call")
            prior = get_round(report, "First call")
            if target == "citation":
                replacement["predecessor"]["citation"]["raw"] = "unrelated"
            elif target == "deadline":
                prior["lots"]["2"]["schedule"]["deadline"] = "2099-10-10T10:00"
            else:
                prior["manifest"][0]["current"] = True
            with self.subTest(target=target), self.assertRaises(ValueError):
                history(report, replacement["tender_id"], "2")

    def test_reused_url_and_old_file_pointer_are_unsafe(self):
        source = fixture(14)
        old, fresh = [r["events"][0] for r in source["invitations"]]
        fresh["documents"][0]["url"] = old["documents"][0]["url"]
        result = trace(source)
        self.assertTrue(result["review_required"])
        self.assertFalse(get_round(result, "Second call")["manifest"][0]["current"])
        fresh["add"][0]["extra"] = {"current_boq": old["documents"][0]["id"]}
        with self.assertRaisesRegex(ValueError, "Unbound current BOQ"):
            trace(source)

    def test_all_original_controls_and_pair_mapping(self):
        self.assertEqual(CASES["C036.09"], (9, 10))
        self.assertEqual(CASES["C036.25"], (26,))
        for n in range(4, 27):
            with self.subTest(case=n):
                proof = prove(n)
                self.assertEqual(CASES[proof["case"]], (n,))
                self.assertIn(n, CASES[proof["pocket"]])
                self.assertTrue(proof["expected"] and proof["mutation_detected"])
                frozen = json.dumps(proof["fixture"], ensure_ascii=False, sort_keys=True)
                self.assertEqual(sha256(frozen.encode()).hexdigest(), proof["input_sha256"])
                self.assertEqual((proof["result"], proof["replay"]), ("pass", "pass"))
