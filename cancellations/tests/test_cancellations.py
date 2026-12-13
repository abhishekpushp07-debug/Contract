from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cancellations import apply_cancellation, validate
from cancellations.cli import main, CASES, REPORT
from cancellations.fixtures import fixture, order
from identity.model import MAX_INPUT, encode
from linking import apply_deadline, parent_key
from linking.fixtures import invitation, request


class DecisionTests(unittest.TestCase):
    def test_caller_package_versus_zero_padded_sibling(self):
        source = invitation("RD/89", ("04", "4", "D-7"), buyer="roads", source="publishing",
                            tenant="bihar", division="North", round="I", financial_year="2026-27")
        panel = dict(candidates=[source], orders=[order(source, ["04"], "Cancel only Lot 04")],
                     as_of="2026-05-18T20:00", known_at="2026-05-18T16:00:00Z")
        original = deepcopy(panel)
        result = apply_cancellation(panel)
        self.assertEqual(original, panel)
        self.assertEqual(result["lots"]["04"]["status"], "cancelled")
        self.assertIsNone(result["lots"]["04"]["submission"])
        self.assertEqual(result["active_lots"], ["4", "D-7"])
        self.assertEqual(result["lots"]["4"]["submission"], "2026-06-10T15:00")
        self.assertEqual(result["profile"]["buyer"], "roads")
        self.assertEqual(result["division"], "North")
        self.assertTrue(validate(panel, result))
        result["lots"]["04"]["bid_enabled"] = True
        with self.assertRaisesRegex(ValueError, "Changed lots"):
            validate(panel, result)

    def test_cancellation_effect_inclusive(self):
        panel = fixture(6)
        before = apply_cancellation(dict(panel, as_of="2026-05-19T09:59:59"))
        after = apply_cancellation(dict(panel, as_of="2026-05-19T10:00:00"))
        self.assertTrue(before["audit"][0]["pending"])
        self.assertEqual(before["status"], "open")
        self.assertFalse(after["audit"][0]["pending"])
        self.assertEqual(after["status"], "cancelled")
        self.assertIsNone(after["audit"][0]["published_at"])
        with self.assertRaisesRegex(ValueError, "Future assessment"):
            apply_cancellation(dict(panel, known_at="2026-05-18T14:06:59Z"))

    def test_exact_order_cannot_expand_scope_or_infer_action(self):
        panel = fixture(10)
        source, = panel["candidates"]
        for action in ("Cancel only Lot A", "Cancel only Package B", "Cancel entire NIT",
                       "B cancelled?", "Cancellation proposed", "Cancel only Lot B unless approved",
                       "Revoke cancellation unknown"):
            with self.subTest(action=action), self.assertRaises(ValueError):
                amendment = order(source, ["B"], action, effective="2026-06-11")
                apply_cancellation(dict(panel, orders=[amendment]))
        with self.assertRaises(ValueError):
            apply_cancellation(dict(panel, orders=[order(source, ["B"], "Cancel only Lot B",
                                                         reason=dict(excerpt="Unknown", page=True))]))

    def test_scope_and_pinned_receipts(self):
        panel = fixture(4)
        with self.assertRaises(ValueError):
            apply_cancellation(dict(panel, candidates=panel["candidates"][:1]))
        for kwargs in (dict(tenant="west"), dict(buyer="mines"), dict(source="publisher"),
                       dict(round="II"), dict(financial_year="2025-26")):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                settings = dict(dict(division="R", financial_year="2026-27"), **kwargs)
                source = invitation("NIT-5", "ABC", **settings)
                apply_cancellation(dict(panel, candidates=[source]))
        for location in ("body_sha256", "capture", "manifest"):
            altered = deepcopy(panel)
            if location == "manifest":
                altered["candidates"][-1]["events"][0]["expected"].pop()
            elif location == "capture":
                altered["orders"][0]["discovery"]["scans"][0]["current"][0]["capture"]["sha256"] = "0" * 64
            else:
                altered["orders"][0]["body_sha256"] = "0" * 64
            with self.subTest(location=location), self.assertRaises(ValueError):
                apply_cancellation(altered)

    def test_reobservation_is_idempotent_but_rewriting_an_order_fails(self):
        panel = fixture(18)
        panel["orders"].reverse()
        panel["orders"].append(deepcopy(panel["orders"][0]))
        result = apply_cancellation(panel)
        event, = result["audit"]
        self.assertEqual(event["observed_at"], "2026-05-18T14:07:00Z")
        self.assertEqual(len(event["evidence"]["repeat_receipts"]), 1)
        panel["orders"].append(order(panel["candidates"][0], "ABC", "Bid opening postponed",
                                     seen="2026-05-23T14:07:00Z", native="Order-18"))
        with self.assertRaisesRegex(ValueError, "Conflicting order ID"):
            apply_cancellation(panel)

    def test_echoes_are_corroboration_only(self):
        panel = fixture(22)
        after = apply_cancellation(panel)
        self.assertEqual(after["lots"], apply_cancellation(dict(panel, echoes=[]))["lots"])
        self.assertEqual(len(after["audit"]), 1)
        primary = panel["orders"][0]["discovery"]["scans"][0]["current"][0]
        panel["echoes"][0]["capture"] = primary
        with self.assertRaisesRegex(ValueError, "syndication"):
            apply_cancellation(panel)
        other = order(panel["candidates"][0], "ABC", "Cancel entire NIT", native="Order-22",
                      portal="gazette", published="2026-05-18T11:21:00Z")
        panel["echoes"][0]["capture"] = other["discovery"]["scans"][0]["current"][0]
        with self.assertRaisesRegex(ValueError, "syndication"):
            apply_cancellation(panel)

    def test_reinstatement_never_extends_a_deadline_or_revives_an_old_alert(self):
        panel = fixture(25)
        record = dict(id="entry", parent=parent_key(panel["candidates"][0]), lot="B")
        panel.update(watches=[record], reminders=[record])
        panel["orders"].reverse()
        result = apply_cancellation(panel)
        self.assertEqual(result["active_count"], 3)
        self.assertEqual(result["reminders"][0]["state"], "invalidated")
        self.assertFalse(result["intents"])
        after = apply_cancellation(dict(panel, as_of="2026-06-10T15:00"))
        self.assertEqual(after["status"], "elapsed")
        self.assertFalse(after["lots"]["B"]["bid_enabled"])
        panel["orders"].pop()
        with self.assertRaises(ValueError):
            apply_cancellation(panel)

    def test_other_order_stands_after_rescission(self):
        panel = fixture(25)
        panel["orders"].append(order(panel["candidates"][0], ["B"], "Cancel only Lot B",
                                     native="Other", seen="2026-05-18T15:00:00Z"))
        self.assertEqual(apply_cancellation(panel)["lots"]["B"]["status"], "cancelled")
        panel["orders"].append(order(panel["candidates"][0], "ABC", "Administrative withdrawal of entire NIT",
                                     native="Another", seen="2026-05-18T16:00:00Z"))
        result = apply_cancellation(panel)
        self.assertEqual(result["lots"]["B"]["status"], "conflict")
        self.assertTrue(result["review_required"])
        self.assertFalse(result["active_lots"])

    def test_no_inferred_lag_and_no_cross_scope_subscriptions(self):
        panel = fixture(14)
        panel["alerts"] = [dict(order="Order-14", at="2026-05-18T15:00:00Z", citation="Alert log record 1")]
        result = apply_cancellation(panel)
        self.assertIsNone(result["audit"][0]["lag_seconds"])
        self.assertEqual(len(result["intents"]), 1)
        for item in (dict(parent="other"), dict(lot="Z")):
            with self.assertRaises(ValueError):
                apply_cancellation(dict(panel, watches=[dict(panel["watches"][0], **item)]))
        panel["alerts"][0]["at"] = "2026-05-18T14:06:00Z"
        with self.assertRaisesRegex(ValueError, "predates"):
            apply_cancellation(panel)

    def test_missing_deadline_confers_no_active_state(self):
        panel = fixture(10)
        panel["candidates"] = [invitation("Canal-9", "ABC", deadline=None, financial_year="2026-27")]
        result = apply_cancellation(panel)
        self.assertEqual(result["lots"]["A"]["status"], "published")
        self.assertEqual(result["active_count"], 0)
        self.assertTrue(result["review_required"])

    def test_archived_nit82_with_extension(self):
        source = Path(__file__).resolve().parents[2] / "data/sample.json"
        archive, = [r for r in json.loads(source.read_text("utf-8")) if r["reference"] == "NIT-82/2025-26"]
        lot, = archive["lots"]
        change, = lot["changes"]
        stop, = [e for e in lot["evidence"] if e["label"] == "Cancellation order, 19 May 2026"]
        self.assertEqual(lot["status"], "withdrawn")
        self.assertEqual(stop["note"], "The issuer withdrew NIT-82/2025-26.")
        self.assertEqual(change["evidence"]["label"], "4 May 2026 extension")
        work = lot["id"]
        notice = invitation(archive["reference"], [work], buyer="bsbccl", tenant="bihar", title=archive["title"],
                            issued_on="2026-04-06", deadline=change["from"], financial_year="2025-26")
        extension = request(notice, [work], native="E-4", issued_on="2026-05-04",
                            observed_at="2026-05-04T14:00:00Z", citation=change["evidence"]["note"],
                            deadline=dict(before=change["from"], after=change["to"]))
        revised, = apply_deadline(extension)
        for action, status in (("Administrative withdrawal of entire NIT", lot["status"]),
                               ("Cancel entire NIT", "cancelled")):
            amendment = order(revised, [work], action, native="W-19", day="2026-05-19",
                              seen="2026-05-19T12:00:00Z", citation=stop["label"] + ". " + stop["note"])
            panel = dict(candidates=[revised], orders=[amendment], as_of="2026-05-20T09:00",
                         known_at="2026-05-20T04:00:00Z")
            prior = apply_cancellation(dict(panel, as_of="2026-05-18T18:00"))
            self.assertEqual(prior["lots"][work]["submission"], "2026-05-27T15:00")
            decision = apply_cancellation(panel)
            self.assertEqual(decision["audit"][0]["issued_on"], "2026-05-19")
            self.assertEqual(decision["status"], status)
            self.assertTrue(decision["visible_in_history"])
            self.assertFalse(decision["active_lots"] or decision["intents"])
            self.assertFalse(any(decision[k] for k in ("bid_allowed", "sent", "send_allowed",
                                  "fetch_allowed", "download_allowed", "publication_allowed")))
            state = decision["lots"][work]
            self.assertFalse(state["active"] or state["bid_enabled"])
            self.assertIsNone(state["submission"])
            submissions = state.pop("submission_history")
            self.assertEqual([s["deadline"] for s in submissions], ["2026-05-05T15:00", "2026-05-27T15:00"])
            self.assertNotIn("2026-05-27", encode(decision))


class ReplayTests(unittest.TestCase):
    def test_proofs_from_disk(self):
        with TemporaryDirectory() as run, redirect_stdout(io.StringIO()):
            self.assertEqual(main(["cancellations", "apply-cancellation", "--case", "all", "--out", run]), 0)
            self.assertEqual(CASES["C065.07"], [7, 8])
            for i in range(1, 27):
                path = Path(run) / f"P065.{i:02}" / REPORT
                record = json.loads(path.read_text(encoding="utf-8"),
                                    object_pairs_hook=lambda pairs: dict(reversed(pairs)))
                self.assertEqual(record["pocket"], f"C065.{i-int(i > 7):02}")
                self.assertEqual(encode(apply_cancellation(record["fixture"])), encode(record["decision"]))
                self.assertTrue(record["mutation_detected"].startswith("Incorrect "))

    def test_cli_rejects_overwrite_symlink_duplicate_invalid_and_oversize(self):
        with TemporaryDirectory() as run, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            root = Path(run)
            source = root / "input.json"
            source.write_text(encode(fixture(3)), "utf-8")
            args = ["cancellations", "apply-cancellation", "--input", str(source), "--out"]
            self.assertEqual(main(args + [str(root / "result")]), 0)
            output = root / "result" / REPORT
            self.assertFalse(output.stat().st_mode & 0o077)
            saved = output.read_bytes()
            self.assertEqual(main(args + [str(root / "result")]), 1)
            self.assertEqual(saved, output.read_bytes())
            unsafe = root / "unsafe"
            unsafe.symlink_to(root)
            self.assertEqual(main(args + [str(unsafe)]), 1)
            for data in (b'{}', b'{"orders":[],"orders":[]}', b' ' * (MAX_INPUT + 1)):
                source.write_bytes(data)
                self.assertEqual(main(args + [run]), 1)
            self.assertFalse((root / REPORT).exists())
