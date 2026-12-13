"""Projection, evidence and original-case regressions on local examples."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from conflicts import claim_digest
from identity.model import encode, MAX_INPUT
from linking.fixtures import invitation
from milestones import apply_schedule_change, validate
from milestones.cli import CASES, main, REPORT
from milestones.fixtures import amend, fixture, revision, schedule
from milestones.proofs import prove


def lot(event, code="A"):
    return apply_schedule_change(event)["lots"][code]


class ScopeTests(unittest.TestCase):
    def test_archived_museum(self):
        items = json.loads((Path(__file__).resolve().parents[2] / "data/sample.json").read_text("utf-8"))
        sample, = [row for row in items if row["id"] == "bsbccl-nit04-2026"]
        one, two = sample["lots"]
        self.assertEqual((one["district"], two["district"]), ("Darbhanga", "Saharsa"))
        notice = invitation(sample["reference"], (one["id"], two["id"]), buyer="bsbccl", tenant="bihar",
                            issued_on="2026-05-04", title=sample["title"], deadline=one["deadline"])
        event = dict(invitation=notice, orders=[], known_at="2026-06-14T11:00:00Z", as_of="2026-06-14T16:30")
        untouched = lot(event, "01")
        self.assertEqual(untouched["submission_close"]["effective"]["raw"], "2026-06-10T15:00")
        for n, (item, issued) in enumerate(zip(two["changes"], ["2026-05-26", "2026-06-13"], strict=True)):
            changes = [revision(item["to"], item["from"], "C1" if n else "original")]
            note = item["evidence"]["note"]
            if n:
                self.assertIn("technical opening for 23 June at 15:00", note)
                changes.append(dict(label="Technical opening", value="2026-06-23T15:00", citation="Item 2"))
            amend(event, changes, native=f"C{n+1}", targets=["02"], issued=issued, citation=note)
            result = apply_schedule_change(event)["lots"]
            self.assertEqual(result["01"], untouched)
            museum = result["02"]
            self.assertEqual(museum["submission_close"]["effective"]["raw"], item["to"])
            if not n:
                self.assertIsNone(museum["technical_opening"]["effective"])
        self.assertEqual([r["reading"]["raw"] for r in museum["submission_close"]["history"]],
                         [f"2026-06-{d}T15:00" for d in (10, 15, 22)])
        opening = museum["technical_opening"]["effective"]
        self.assertEqual((opening["raw"], opening["order"], opening["utc"]), ("2026-06-23T15:00", "C2", None))
        self.assertEqual(museum["status"], "unknown")

    def test_unchanged_input_and_permutation(self):
        panel = fixture(19)
        frozen = deepcopy(panel)
        output = apply_schedule_change(panel)
        self.assertEqual(panel, frozen)
        panel["orders"].reverse()
        self.assertTrue(validate(panel, output))
        self.assertFalse(any(output[field] for field in (
            "fetch_allowed", "publication_allowed", "download_allowed", "coverage_certified",
            "notifications_sent")))
        output["lots"]["A"]["submission_close"]["history"].pop()
        with self.assertRaisesRegex(ValueError, "Changed lots"):
            validate(panel, output)

    def test_scope_failures(self):
        for args in (dict(tenant="south"), dict(buyer="water"), dict(source="other"), dict(lots=["a"])):
            panel = fixture(21)
            args.setdefault("lots", ["A"])
            panel["invitation"] = invitation("CW-2026/7", deadline="2026-06-05T15:00", **args)
            with self.assertRaises(ValueError):
                apply_schedule_change(panel)
        panel = fixture(16)
        panel["sources"][0]["tenant"] = "south"
        with self.assertRaisesRegex(ValueError, "comparison scope"):
            apply_schedule_change(panel)

    def test_no_forged_evidence(self):
        panel = fixture(16)
        panel["claims"][0]["value"] = "2026-06-30T15:00"
        with self.assertRaisesRegex(ValueError, "Changed source or claim"):
            apply_schedule_change(panel)
        for mutate in ("register", "order", "review", "commit", "time"):
            panel = fixture(21)
            order = panel["orders"][0]
            if mutate == "register":
                scan, = order["amendment"]["discovery"]["scans"]
                scan["current"][0]["capture"]["sha256"] = "0" * 64
            elif mutate == "time":
                order["commit"]["at"] = "2026-04-03T00:00:00Z"
            else:
                part = dict(order="amendment", review="review", commit="commit")[mutate]
                order[part]["sha256" if part == "commit" else "body_sha256"] = "0" * 64
            with self.assertRaises(ValueError):
                apply_schedule_change(panel)

    def test_unbound_previous_or_label(self):
        for row in (revision(before="2026-06-05T18:00"), dict(label="Opening", value="15:30"),
                    dict(label="Submission close and technical opening", value="10 June"),
                    revision(condition="discretionary"), revision(revoke=True)):
            event = schedule()
            amend(event, [row])
            with self.assertRaises(ValueError):
                apply_schedule_change(event)

    def test_new_tender_mixed_lots_and_fields(self):
        event = schedule(lots=("3", "03", "31"))
        amend(event, [revision("2026-07-01T14:10:40"), dict(label="Pre-bid meeting", value="25 May 2026"),
                      dict(label="Technical opening", value="2026-07-02T12:00")],
              native="D22", targets=["3", "03"])
        amend(event, [dict(label="Technical opening", value="2026-07-03T12:00", replaces="D22")],
              native="D30", targets=["03"], issued="2026-04-12")
        lots = apply_schedule_change(event)["lots"]
        self.assertEqual(lots["3"]["technical_opening"]["effective"]["date"], "2026-07-02")
        self.assertEqual(lots["03"]["technical_opening"]["effective"]["date"], "2026-07-03")
        self.assertEqual(lots["03"]["submission_close"]["effective"]["utc"], "2026-07-01T08:40:40Z")
        self.assertEqual(lots["31"]["submission_close"]["effective"]["date"], "2026-06-05")
        self.assertEqual(lots["31"]["pre_bid"]["state"], "absent")

    def test_ambiguous_and_unordered(self):
        for n in (15, 17):
            panel = fixture(n)
            panel["orders"].reverse()
            result = lot(panel)
            self.assertIsNone(result["submission_close"]["effective"])
            self.assertEqual(result["status"], "unknown")
            self.assertFalse(result["intents"])
        panel = schedule()
        amend(panel, [revision(prior="missing")])
        self.assertEqual(lot(panel)["submission_close"]["state"], "unresolved_order")
        panel = fixture(10)
        panel["orders"].pop(0)
        self.assertIsNone(lot(panel)["submission_close"]["effective"])

    def test_earlier_opening_requires_review(self):
        panel = schedule()
        amend(panel, [dict(label="Financial opening", value="2026-06-02T12:00")])
        financial = lot(panel)["financial_opening"]
        self.assertEqual(financial["state"], "chronology_conflict")
        self.assertEqual(financial["history"][0]["reading"]["date"], "2026-06-02")
        self.assertIsNone(financial["effective"])

    def test_exact_activation(self):
        panel = fixture(11)
        amend(panel, [revision(activates="C1")], native="C2", issued="2026-04-17")
        slot = lot(panel)["submission_close"]
        self.assertEqual(slot["effective"]["order"], "C2")
        self.assertFalse(slot["pending"])
        panel = fixture(11)
        amend(panel, [revision("2026-06-19T15:00", activates="C1")], native="C2", issued="2026-04-17")
        with self.assertRaisesRegex(ValueError, "Activation differs"):
            apply_schedule_change(panel)

    def test_wall_clock_and_conflicting_zones(self):
        panel = fixture(13)
        del panel["timezone"]
        result = lot(panel)
        self.assertEqual(result["submission_close"]["history"][1]["delta_minutes"], 120)
        self.assertFalse(result["intents"])
        panel = schedule()
        amend(panel, [revision("2026-06-10T15:00 UTC")], committed=True)
        result = lot(panel)
        self.assertEqual(result["submission_close"]["effective"]["reason"], "zone_conflict")
        self.assertIsNone(result["submission_close"]["effective"]["utc"])
        self.assertEqual(result["status"], "unknown")
        self.assertFalse(result["intents"])

    def test_equivalent_zone_spellings_keep_precision_and_provenance(self):
        for zone, token, expected in (("UTC", "Z", "15:00"), ("UTC", "+00:00", "15:00"),
                                      ("UTC", "UTC+00:00", "15:00"),
                                      ("Asia/Kolkata", "+05:30", "09:30"),
                                      ("Asia/Kolkata", "UTC+05:30", "09:30")):
            for precision, extra in (("minute", ""), ("second", ":22")):
                panel = schedule()
                panel["timezone"]["name"] = zone
                raw = "2026-06-09T15:00" + extra + token
                order = amend(panel, [revision(raw)], committed=True)
                result = lot(panel)
                end = result["submission_close"]["effective"]
                self.assertEqual((end["raw"], end["zone_text"], end["precision"]), (raw, token, precision))
                self.assertEqual(end["zone_evidence"]["sha256"], order["amendment"]["body_sha256"])
                self.assertEqual(end["portal_zone"], panel["timezone"])
                self.assertEqual(end["utc"], "2026-06-09T" + expected + (extra or ":00") + "Z")
                self.assertEqual(len(result["intents"]), 1)
                self.assertIsNone(end["reason"])
        for zone, token in (("UTC", "+05:30"), ("Asia/Kolkata", "Z"), ("Asia/Kolkata", "+05:00")):
            panel = schedule()
            panel["timezone"]["name"] = zone
            amend(panel, [revision("2026-06-09T15:00" + token)], committed=True)
            result = lot(panel)
            end = result["submission_close"]["effective"]
            self.assertEqual(end["reason"], "zone_conflict")
            self.assertEqual(end["conflicting_evidence"], panel["timezone"]["evidence"])
            self.assertIsNone(end["utc"])
            self.assertFalse(result["intents"])

    def test_cross_source_capture_consistency(self):
        for kind in ("amendment", "identity"):
            panel = fixture(16)
            capture = panel["orders"][0]["amendment"]["discovery"]["scans"][0]["current"][0]["capture"]
            if kind == "identity":
                capture = panel["invitation"]["delivery"]["observation"]
            source, claim = panel["sources"][0], panel["claims"][0]
            source["url"] = capture["url"]
            receipt = claim["receipt"]
            receipt.update(url=capture["url"], observed_at=capture["observed_at"])
            claim["extract_sha256"] = claim_digest(claim, source)
            with self.assertRaisesRegex(ValueError, "Conflicting register captures"):
                apply_schedule_change(panel)
            if kind == "amendment":
                receipt["sha256"] = capture["sha256"]
                claim["extract_sha256"] = claim_digest(claim, source)
                self.assertEqual(lot(panel)["submission_close"]["effective"]["order"], "C1")
            receipt.update(observed_at="2026-04-13T12:00:00Z", sha256="1" * 64)
            claim["extract_sha256"] = claim_digest(claim, source)
            self.assertEqual(lot(panel)["submission_close"]["effective"]["order"], "C1")

    def test_no_implicit_year_or_midnight(self):
        panel = schedule()
        amend(panel, [revision("1 February 2028")], committed=True)
        result = lot(panel)
        self.assertIsNone(result["submission_close"]["effective"]["time"])
        self.assertFalse(result["intents"])
        panel = schedule(None)
        amend(panel, [dict(label="Submission close", value="01:15 IST")])
        end = lot(panel)["submission_close"]["effective"]
        self.assertEqual((end["utc_time"], end["utc_day_shift"], end["utc"]), ("19:45", -1, None))

    def test_both_cutoffs_and_commit_boundary(self):
        panel = fixture(21)
        panel["as_of"] = "2026-04-05T12:00"
        self.assertEqual(lot(panel)["submission_close"]["effective"]["order"], "original")
        panel["as_of"] = "2026-04-06T19:30"
        for second, count in (("12:00:00", 0), ("12:01:59", 0), ("12:02:00", 1)):
            panel["known_at"] = "2026-04-06T" + second + "Z"
            self.assertEqual(len(lot(panel)["intents"]), count)
        del panel["orders"][0]["commit"]
        self.assertEqual(lot(panel)["intents"], [])
        panel = fixture(20)
        panel["as_of"] = "2026-06-09T15:00"
        self.assertEqual(lot(panel)["status"], "closed")

    def test_duplicate_event_with_different_claim(self):
        panel = fixture(22)
        amend(panel, [revision("2026-09-09T17:00")], at="2026-04-09T11:00:00Z")
        with self.assertRaisesRegex(ValueError, "Conflicting amendment copies"):
            apply_schedule_change(panel)


class CommandTests(unittest.TestCase):
    def test_examples_reloaded(self):
        self.assertEqual(CASES["C063.05"], [5, 6])
        self.assertEqual(CASES["C063.25"], [26])
        with TemporaryDirectory() as root:
            path = Path(root) / REPORT
            for i in range(1, 27):
                path.write_text(encode(prove(i)), encoding="utf-8")
                proof = json.loads(path.read_bytes(), object_pairs_hook=lambda pairs: dict(reversed(pairs)))
                self.assertEqual(encode(apply_schedule_change(proof["fixture"])), encode(proof["decision"]))

    def test_private_command(self):
        with TemporaryDirectory() as root, redirect_stderr(StringIO()), redirect_stdout(StringIO()):
            folder = Path(root)
            source = folder / "schedule.json"
            args = ["milestones", "apply-schedule-change", "--input", str(source), "--out", str(folder)]
            for data in ('{"a":1,"a":2}', ' ' * (MAX_INPUT + 1), '[]', '{"orders":null}'):
                source.write_text(data)
                self.assertEqual(main(args), 1)
            valid = encode(fixture(20))
            target = folder / "actual.json"
            target.write_text(valid)
            source.unlink()
            source.symlink_to(target)
            self.assertEqual(main(args), 1)
            source.unlink()
            source.write_text(valid)
            self.assertEqual(main(args), 0)
            path = folder / REPORT
            content = path.read_bytes()
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(content), apply_schedule_change(json.loads(valid)))
            source.write_text(encode(fixture(1)))
            self.assertEqual(main(args), 1)
            self.assertEqual(content, path.read_bytes())
