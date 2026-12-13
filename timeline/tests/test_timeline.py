"""Independent histories and failure cases for the public caller and CLI."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
from itertools import permutations
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cancellations.fixtures import order
from identity.model import encode
from timeline import audit, compare, project, refresh, validate
from timeline.cli import CASES, REPORT, main
from timeline.fixtures import AFTER, TODAY, active, award, cancel, close, extend, panel, statement
from timeline.proofs import replay


def replace_body(item, **changes):
    capture = item["capture"]
    body = encode(dict(json.loads(capture["body"]), **changes))
    capture.update(body=body, sha256=sha256(body.encode()).hexdigest())


class Projection(unittest.TestCase):
    def test_reversed_listing_does_not_resurrect_lot(self):
        source = panel("NIT-75", ("3", "03", "33"))
        before = project(source, TODAY)
        cancel(source, lot="03")
        statement(source, "page", "active", "03", "2026-04-20T09:00:00Z", TODAY,
                  "Earlier invitation remains posted", role="portal_listing")
        close(source, "33")
        views = [project(dict(source, records=list(ordering)), TODAY)
                 for ordering in permutations(source["records"])]
        self.assertEqual(len(set(map(encode, views))), 1)
        view = views[0]
        self.assertEqual(view["lots"]["3"], before["lots"]["3"])
        self.assertEqual(view["lots"]["03"]["status"], "cancelled")
        self.assertEqual(view["lots"]["33"]["status"], "closed")
        cancel_row = next(r for r in view["timeline"] if r["id"] == "C2")
        self.assertEqual(cancel_row["assertion"], "Cancel only Lot 03")
        self.assertEqual(cancel_row["reason"]["excerpt"], "Administrative sanction has been withdrawn.")
        self.assertFalse(any(view[k] for k in view if k.endswith("_allowed")))

    def test_time_precision_and_knowledge(self):
        source = panel("R-3", ("W", "E"))
        pending = order(source["invitation"], ["E"], "Cancel only Lot E", effective="2026-05-20")
        source["records"].append(dict(type="cancellation", order=pending))
        before = project(source, "2026-05-19T18:29:59Z")
        at = project(source, "2026-05-19T18:30:00Z")
        delayed = project(dict(source, known_at="2026-05-16T11:00:00Z"), "2026-05-19T18:30:00Z")
        self.assertTrue(before["timeline"][-1]["pending"])
        self.assertEqual(before["lots"]["E"]["status"], "open")
        self.assertEqual(at["timeline"][-1]["precision"], "day")
        self.assertEqual(at["lots"]["E"]["status"], "cancelled")
        self.assertEqual(at["lots"]["W"], before["lots"]["W"])
        self.assertEqual(delayed["lots"]["E"]["status"], "open")
        self.assertEqual(delayed["deferred"], 1)

    def test_late_award_and_conflicting_window(self):
        source = panel()
        award(source, signed="2026-06-11T09:00:00Z")
        before, after = (project(source, at) for at in ("2026-06-16T13:00:00Z", AFTER))
        self.assertEqual(before["lots"]["A"]["status"], "estimated_closed")
        self.assertEqual(after["lots"]["A"]["status"], "awarded")
        extend(source)
        revised = project(source, AFTER)
        self.assertEqual(revised["lots"]["A"]["status"], "unknown")
        self.assertEqual(revised["conflict_queue"][0]["events"], ["C1", "contract"])
        close(source, at="2026-06-10T09:30:00Z")
        self.assertEqual(project(source, AFTER)["lots"]["A"]["status"], "awarded")

    def test_no_implicit_reopening_or_automatic_conflict_resolution(self):
        source = panel()
        cancel(source)
        active(source, at="2026-05-18T12:00:00Z")
        close(source, at="2026-05-18T13:00:00Z")
        decision = project(source, TODAY)
        self.assertEqual(decision["lots"]["A"]["status"], "unknown")
        self.assertEqual(audit([decision])["contradictions"], 1)
        with self.assertRaises(ValueError):
            audit([decision, decision])
        with self.assertRaises(ValueError):
            audit([])

    def test_adjudication_must_name_exact_dispute(self):
        source = panel()
        cancel(source)
        active(source)
        statement(source, "ruling", "adjudicate", "A", "2026-05-18T15:00:00Z", TODAY,
                  "The order governs the east wing", citation="Signed determination, p. 9",
                  winner="C2", contested=["C2", "wrong"], operator="desk-7", page=9)
        with self.assertRaises(ValueError):
            project(source, TODAY)
        replace_body(source["records"][-1], contested=["C2", "active-A"])
        verdict = project(source, TODAY)
        self.assertEqual(verdict["lots"]["A"]["reason"]["events"], ["C2", "ruling"])
        self.assertEqual(verdict["conflict_queue"], [])
        self.assertEqual(verdict["lots"]["A"]["adjudications"][0]["page"], 9)

    def test_scope_ruling_does_not_restore_an_expired_window(self):
        boundary = "2026-06-10T09:30:00Z"
        for disputed_on, ruled_at in (("2026-06-11", "2026-06-12T10:00:00Z"),
                                      ("2026-06-09", boundary)):
            with self.subTest(disputed_on=disputed_on):
                source = panel()
                seen = disputed_on + "T12:00:00Z"
                notice = order(source["invitation"], ["A"], "Cancel only Lot A", native="C2",
                               day=disputed_on, effective=disputed_on + "T14:30", seen=seen)
                source["records"].append(dict(type="cancellation", order=notice))
                active(source, at=disputed_on + "T09:00:00Z", seen=seen)
                before = project(source, seen)
                statement(source, "ruling", "adjudicate", "A", ruled_at, ruled_at,
                          "The cancellation covers another unit", citation="Signed ruling p. 6",
                          operator="desk-3", contested=["C2", "active-A"], winner="active-A", page=6)
                decision = project(source, ruled_at)
                state = decision["lots"]["A"]
                prior = before["lots"]["A"]["history"]
                self.assertEqual(state["history"][:-1], prior)
                self.assertEqual(state["history"][-1]["at"], ruled_at)
                self.assertEqual(state["history"][-1]["status"], "unknown")
                self.assertEqual(state["reason"]["events"], ["active-A", "ruling"])
                self.assertEqual(state["original_deadline"]["reading"]["utc"], boundary)
                self.assertIsNone(state["deadline"])
                self.assertEqual(state["conflicts"][0]["resolved_by"], "ruling")
                self.assertEqual(decision["conflict_queue"], [])
                self.assertTrue(state["review_required"])
                self.assertFalse(decision["bid_allowed"])

    def test_independent_extension_after_scope_ruling(self):
        source = panel()
        cancel(source, seen="2026-06-11T14:07:00Z", effective="2026-06-11T14:30")
        active(source, at="2026-06-11T09:00:00Z", seen="2026-06-11T14:10:00Z")
        statement(source, "review", "adjudicate", "A", "2026-06-12T10:00:00Z",
                  "2026-06-12T10:10:00Z", "Lot A was outside the cancellation",
                  operator="desk-8", contested=["C2", "active-A"], winner="active-A", page=3)
        extend(source)
        activation = "2026-06-13T09:00:00Z"
        source["records"][-1].update(effective_at=activation, citation="New window, p. 7")
        prior = project(source, "2026-06-13T08:59:59Z")
        current = project(source, activation)
        self.assertEqual(prior["lots"]["A"]["status"], "unknown")
        self.assertIsNone(prior["lots"]["A"]["deadline"])
        renewed = current["lots"]["A"]
        self.assertEqual(renewed["history"][:-1], prior["lots"]["A"]["history"])
        self.assertEqual(renewed["status"], "open")
        self.assertEqual(renewed["reason"]["events"], ["C1"])
        self.assertEqual(renewed["deadline"], "2026-06-15T09:30:00Z")
        self.assertEqual(renewed["warnings"], [])
        self.assertEqual(renewed["conflicts"][0]["resolved_by"], "review")
        self.assertEqual(current["lots"]["B"], prior["lots"]["B"])
        expired = project(source, renewed["deadline"])["lots"]["A"]
        self.assertEqual(expired["status"], "estimated_closed")
        self.assertEqual(expired["history"][-1]["events"], ["C1"])
        self.assertEqual(expired["history"][-1]["at"], renewed["deadline"])
        source["records"].reverse()
        self.assertEqual(project(source, activation), current)
        replace_body(source["records"][1], winner="C2", assertion="The cancellation covers A")
        cancelled = project(source, activation)["lots"]["A"]
        self.assertEqual(cancelled["adjudications"][0]["winner"], "C2")
        self.assertEqual(cancelled["conflicts"][-1]["cause"], "extension_against_final_decision")
        self.assertIsNone(cancelled["deadline"])
        del source["records"][1]
        disputed = project(source, activation)
        self.assertEqual(disputed["lots"]["A"]["status"], "unknown")
        self.assertIsNone(disputed["lots"]["A"]["deadline"])
        self.assertEqual(disputed["conflict_queue"][0]["events"], ["C2", "active-A"])

    def test_detail_precedence_compares_actual_ranks(self):
        source = dict(panel(deadline=None), policy="V3")
        for i in (1, 2):
            at = f"2026-05-1{i}T12:00:00Z"
            statement(source, f"D{i}", "active", "A", at, at, "Submission in progress",
                      role="issuer_detail")
        state = project(source, TODAY)["lots"]["A"]
        self.assertEqual(state["reason"]["events"], ["D2"])
        self.assertEqual(state["comparisons"], [])
        close(source)
        statement(source, "D3", "active", "A", "2026-05-18T15:00:00Z", TODAY,
                  "Submission in progress", role="issuer_detail")
        held = project(source, TODAY)["lots"]["A"]
        self.assertEqual(held["status"], "closed")
        self.assertEqual(held["reason"]["events"], ["close-A"])
        self.assertEqual(held["comparisons"][0]["reason"], "higher_authority_present")

    def test_changed_authority_or_unregistered_code(self):
        source = panel("T-19", ("A", "B"))
        active(source, role="official_mirror")
        for changed in (dict(tenant="west"), dict(buyer="mines"), dict(role="issuer_notice"),
                        dict(source_id="issuer"), dict(lot="a"), dict(kind="close"),
                        dict(scope=panel("T-20")["invitation"]["events"][0]["scope"])):
            with self.subTest(changed=changed):
                bad = deepcopy(source)
                replace_body(bad["records"][0], **changed)
                with self.assertRaises(ValueError):
                    project(bad, TODAY)

    def test_cross_register_actions_and_duplicate_ids(self):
        source = panel()
        cancel(source)
        other = panel("T-12")
        other["records"] = source["records"]
        with self.assertRaises(ValueError):
            project(other, TODAY)
        active(source)
        replace_body(source["records"][-1], id="C2")
        with self.assertRaises(ValueError):
            project(source, TODAY)

    def test_bad_body_skew_and_duplicate_members(self):
        source = panel()
        active(source)
        for broken in (dict(body="{}"), dict(url="https://issuer.example/north/page?token=redacted"),
                       dict(processed_at="2026-05-18T08:00:00Z")):
            bad = deepcopy(source)
            bad["records"][0]["capture"].update(broken)
            with self.assertRaises(ValueError):
                project(bad, TODAY)
        receipt = source["records"][0]["capture"]
        body = '{"id":"new",' + receipt["body"][1:]
        receipt.update(body=body, sha256=sha256(body.encode()).hexdigest())
        with self.assertRaises(ValueError):
            project(source, TODAY)

    def test_result_scope_and_restricted_receipt(self):
        source = panel()
        award(source)
        item, = source["records"]
        replace_body(item, document=dict(url="https://issuer.example/north/contract.pdf",
                                         access="bidder_sign_in"))
        view = project(source, AFTER)
        self.assertEqual(view["timeline"][-1]["document"]["proof"], "restricted")
        self.assertFalse(view["download_allowed"])
        self.assertIn(dict(lot="A", code="restricted_access"), view["source_warnings"])
        replace_body(item, selector="other")
        with self.assertRaises(ValueError):
            project(source, AFTER)

    def test_bad_clocks_and_oversized_panels(self):
        source = panel()
        for bad in (dict(source, known_at="2026-07-04"), dict(source, policy="V5"),
                    dict(source, records=[{}] * 129), dict(source, text="x" * 4194304)):
            with self.assertRaises(ValueError):
                project(bad, TODAY)
        with self.assertRaises(ValueError):
            project(source, "2026-05-18T20:01:04+05:30")

    def test_unrelated_replacement_not_accepted(self):
        source = panel()
        old = project(source, TODAY)
        board = {old["parent"]: old, "other": None}
        cancel(source)
        patch = refresh(board, source, TODAY)
        self.assertEqual(patch["recomputed"], [old["parent"]])
        self.assertEqual(old["lots"]["A"]["status"], "open")
        self.assertTrue(validate(source, TODAY, patch["replacement"]))
        patch["replacement"]["lots"]["B"]["status"] = "cancelled"
        with self.assertRaises(ValueError):
            validate(source, TODAY, patch["replacement"])
        with self.assertRaises(ValueError):
            compare(old, project(panel("T20"), TODAY))

    def test_cli_preserves_private_proofs(self):
        self.assertEqual(CASES["C069.03"], (3, 4))
        with TemporaryDirectory() as directory, redirect_stderr(StringIO()), redirect_stdout(StringIO()):
            base = Path(directory)
            args = ["timeline", "project", "--out", directory]
            self.assertEqual(main(args + ["--case", "P069.19"]), 0)
            report = base / "P069.19" / REPORT
            self.assertEqual(report.stat().st_mode & 0o777, 0o600)
            saved = json.loads(report.read_bytes(), object_pairs_hook=lambda pairs: dict(reversed(pairs)))
            self.assertEqual(replay(saved["fixture"]), saved["decision"])
            path = base / "input"
            path.write_text(encode(dict(events=panel(), as_of=TODAY)))
            run = args + ["--input", str(path)]
            self.assertEqual(main(run), 0)
            output = (base / REPORT).read_bytes()
            self.assertEqual(main(run), 1)
            self.assertEqual(output, (base / REPORT).read_bytes())
            path.write_text('{"events": {}, "events": {}}')
            self.assertEqual(main(run + ["--out", str(base / "failed")]), 1)
            self.assertFalse((base / "failed").exists())
