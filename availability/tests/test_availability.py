"""Caller evidence, report integrity, dated access and replay boundaries."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from availability import diagnose, validate
from availability.cli import CASES, REPORT, main
from availability.fixtures import (END, FRIDAY, MONDAY, START, fail, file_line, fixture,
                                   issued, panel, success)
from identity.model import MAX_INPUT, encode
from locators.fixtures import example, materialize, renewal
from manifest import discover
from manifest.fixtures import BASE, invitation, listing, notice, review


class Evidence(unittest.TestCase):
    def rejected(self, p):
        with self.assertRaisesRegex(ValueError, "^Invalid availability evidence$"):
            diagnose(p)

    def test_office_instruction_stays_outstanding_with_a_verified_schedule(self):
        tender = issued("Drawings :: Mandatory :: Paper sale ₹1,750 at District Hall on working days "
                        "from 2026-04-15 to 2026-04-18", file_line(), reference="WORKS/042/B")
        _, bill = discover(tender["manifest"])["documents"]
        tender["manifest"]["reviews"] = [review(bill, retrieved=True)]
        result = diagnose(panel(tender))
        drawing, _ = result["documents"]
        self.assertEqual(result["tenders"][0]["scope"]["reference"], "WORKS/042/B")
        self.assertEqual(drawing["route"]["sale"], dict(fee_inr=1750, location="District Hall",
                         days="working days", start="2026-04-15", end="2026-04-18"))
        self.assertEqual(result["summary"]["unresolved"], [drawing["document_id"]])
        self.assertEqual(result["summary"]["mandatory"], 2)
        self.assertEqual(result["summary"]["verified_mandatory"], 1)
        self.assertEqual(drawing["last_check"], "2026-04-03T10:00:00Z")
        self.assertIsNone(drawing["route"]["url"])

    def test_reviewed_instruction_without_register_suffix(self):
        t = issued("Annexure B")
        doc, = discover(t["manifest"])["documents"]
        t["manifest"]["reviews"] = [review(doc, "restricted", "Inspect at the village office")]
        result = diagnose(panel(t))["documents"][0]
        self.assertEqual(result["route"]["instructions"], "Inspect at the village office")
        self.assertEqual(result["requirement"], "unknown")
        self.assertTrue(result["unresolved"])

    def test_ambiguous_or_unsubstantiated_directives(self):
        for name in ("Drawing :: Mandatory :: Optional", "BOQ :: Withdrawn by issuer",
                     "Form A :: Expected available 2026-02-29",
                     "Form A :: Paper sale ₹350 at Board on all days from 2026-04-16 to 2026-04-15",
                     "Drawing :: Public by default"):
            with self.subTest(name=name):
                self.rejected(panel(issued(name)))
        p = fixture(2)
        p["tenders"][0]["manifest"]["reviews"][0]["route"] = "Collect at the sorting office"
        self.rejected(p)

    def test_restriction_beats_conflicting_copy_and_wrong_tenant(self):
        t = issued("BOQ :: Mandatory :: Bidder sign-in required | url=" + BASE + "quote.csv")
        item, = discover(t["manifest"])["documents"]
        t["manifest"]["reviews"] = [review(item, retrieved=True)]
        self.rejected(panel(t))
        p = fixture(5)
        p["tenders"][0]["terms"]["source_key"] = "wrong"
        self.rejected(p)
        p = fixture(5)
        p["tenders"][0]["manifest"]["notices"][0]["request"]["tenant"] = "north"
        self.rejected(p)

    def test_alternate_needs_own_evidence_and_grant(self):
        for field in ("revision_id", "alternate_revision", "citation"):
            p = fixture(18)
            p["tenders"][0]["alternates"][0][field] = ""
            self.rejected(p)
        p = fixture(18)
        t = p["tenders"][0]
        t["alternates"][0]["terms"] = deepcopy(t["terms"])
        self.rejected(p)
        del t["alternates"][0]["terms"]
        first = diagnose(p)["documents"][0]
        alt = first["alternates"][0]
        self.assertTrue(alt["equivalent"])
        self.assertEqual(alt["rights"]["mirror"]["status"], "pending")
        self.assertIsNone(alt["route"]["url"])
        self.assertFalse(first["mirror_verified"])

    def test_alternate_replays_its_own_last_check(self):
        p = fixture(16)
        alternate = p["tenders"][0]["alternates"][0]
        alternate["manifest"]["reviews"][0]["observed_at"] = MONDAY
        main_doc = diagnose(p)["documents"][0]
        other = main_doc["alternates"][0]
        self.assertEqual(other["last_check"], MONDAY)
        self.assertNotEqual(main_doc["last_check"], MONDAY)
        self.assertIsNone(other["last_verified"])
        self.assertIsNone(other["equivalent"])

    @staticmethod
    def withdrawal(issued_on, observed_at):
        p = fixture(5)
        invitation_panel = p["tenders"][0]["manifest"]["invitation"]
        issue = invitation_panel["events"][0]
        evidence = dict(issue["evidence"], observed_at=observed_at, url=BASE + "recall.txt")
        change = dict(lot="1", predecessor="register", citation="Notice 2",
                      before=dict(status="active"), after=dict(status="withdrawn"))
        invitation_panel["events"].append(dict(id="withdraw", predecessor="register",
            issued_on=issued_on, scope=issue["scope"], targets=["1"], evidence=evidence, revise=[change]))
        return p

    def test_withdrawn_lot_cannot_renew_its_route(self):
        p = self.withdrawal("2026-04-12", MONDAY)
        report = diagnose(p)
        entry = report["documents"][0]
        order = report["tenders"][0]["withdrawal"]
        self.assertEqual(order["citation"], "Notice 2")
        self.assertEqual(order["receipt"]["url"], BASE + "recall.txt")
        self.assertEqual(entry["route"]["evidence"], order["revision_id"])
        self.assertEqual(entry["evidence"]["lot_withdrawn"]["value"], order["event"])
        self.assertEqual(entry["reason"], "lot_withdrawn")
        self.assertEqual(entry["last_check"], MONDAY)
        self.assertIsNone(entry["route"]["url"])

    def test_replacement_cites_the_actual_order_and_its_observation(self):
        initial = notice("Group 1 | Clause 3 | BOQ A | url=" + BASE + "a.csv")
        order = notice("Group 1 | Order 7 | BOQ B | replaces=BOQ A | url=" + BASE + "b.csv",
                       heading="Corrigendum", name="change.txt")
        order["capture"].update(observed_at=FRIDAY, fetched_at=FRIDAY, processed_at=FRIDAY)
        # This later reference concerns the new document alone.
        extra = notice("Group 1 | Reply 8 | BOQ B | url=" + BASE + "b.csv",
                       heading="Pre-bid responses", name="reply.txt")
        extra["capture"].update(observed_at=MONDAY, fetched_at=MONDAY, processed_at=MONDAY)
        m = dict(invitation=invitation(), select="1", notices=[initial, extra, order])
        p = panel(dict(manifest=m))
        report = diagnose(p)
        original, replacement = report["documents"]
        change = replacement["references"][1]
        self.assertEqual(original["reason"], "superseded")
        self.assertEqual(original["last_check"], FRIDAY)
        self.assertEqual(replacement["last_check"], MONDAY)
        self.assertEqual(original["route"]["evidence"], change["reference_id"])
        self.assertEqual(change["evidence"]["clause"], "Order 7")
        self.assertEqual(original["evidence"]["superseded"]["value"], replacement["document_id"])
        self.assertIsNone(original["route"]["url"])
        original["route"]["evidence"] = original["references"][0]["reference_id"]
        with self.assertRaisesRegex(ValueError, "route.evidence"):
            validate(p, report)

    def test_repeated_withdrawal_prefers_the_latest_dated_evidence(self):
        p = fixture(6)
        pages = p["tenders"][0]["manifest"]["notices"]
        earlier = notice("Group 1 | Order 8 | Price schedule :: Withdrawn by issuer | url=" +
                         BASE + "prices.csv", heading="Corrigendum", name="order8.txt")
        pages.append(earlier)
        d = diagnose(p)["documents"][0]
        self.assertEqual(d["route"]["evidence"], d["references"][1]["reference_id"])
        self.assertEqual(d["last_check"], "2026-04-10T12:00:00Z")

    def test_future_order_cannot_retroactively_withdraw_a_lot(self):
        # The order is impossible even when replayed after its printed date.
        p = self.withdrawal("2026-05-10", "2026-04-12T07:00:00Z")
        self.rejected(p)
        self.rejected(dict(p, end="2026-05-11T07:00:00Z"))

    def test_local_issue_day_and_utc_receipt_cutoff(self):
        midnight = "2026-04-12T18:30:00Z"
        earlier = "2026-04-12T18:29:59Z"
        self.rejected(self.withdrawal("2026-04-13", earlier))
        p = self.withdrawal("2026-04-13", midnight)
        self.rejected(dict(p, end=earlier))
        latest = diagnose(dict(p, end=midnight))
        self.assertEqual(latest["tenders"][0]["state"], "withdrawn")
        self.assertEqual(latest["documents"][0]["last_check"], midnight)

    def test_every_order_in_primary_and_alternate_history_needs_a_valid_receipt(self):
        p = self.withdrawal("2026-04-12", MONDAY)
        # Checking only the most recent event would miss this earlier contradiction.
        p["tenders"][0]["manifest"]["invitation"]["events"][0]["issued_on"] = "2026-04-04"
        self.rejected(p)
        p = fixture(16)
        alt = p["tenders"][0]["alternates"][0]["manifest"]
        alt["invitation"]["events"][0]["issued_on"] = "2026-04-04"
        self.rejected(p)

    def test_historical_policy_cannot_authorize_a_current_mirror(self):
        p = fixture(24)
        t = p["tenders"][0]
        t["terms"]["snapshots"][0]["rules"][1]["withdrawn_at"] = FRIDAY
        r = diagnose(p)
        self.assertEqual(r["summary"]["mirror_verified"], 2)
        self.assertEqual(r["documents"][0]["rights"]["mirror"]["reason"], "withdrawn")
        t["terms"]["copies"][0]["sha256"] = "f" * 64
        self.rejected(p)

    def test_same_source_does_not_let_a_different_owner_publish_the_file_link(self):
        p = fixture(5)
        p["tenders"][0]["terms"]["snapshots"][0]["rules"][0]["owner"] = "marine"
        r = diagnose(p)["documents"][0]
        self.assertIsNone(r["route"]["url"])
        self.assertEqual(r["rights"]["link"]["reason"], "no_grant")

    def test_future_receipt_is_validated_but_cannot_close_the_gap(self):
        p = fixture(26)
        before = deepcopy(p)
        r = diagnose(p)
        self.assertEqual(before, p)
        self.assertEqual(r["documents"][0]["missing_days"], 8)
        self.assertEqual(len(r["documents"][0]["attempts"]), 1)
        p["end"] = "2026-04-14T08:00:00Z"
        later = diagnose(p)
        self.assertEqual(len(later["recoveries"]), 2)
        self.assertEqual(later["summary"]["unresolved"], [later["documents"][2]["document_id"]])
        before["tenders"][0]["manifest"]["reviews"][0]["attempts"][1]["sha256"] = "0" * 64
        self.rejected(before)

    def test_gap_resets_after_each_recovery_and_carries_in(self):
        p = fixture(25)
        m = p["tenders"][0]["manifest"]
        doc, = discover(m)["documents"]
        m["reviews"][0]["attempts"].extend([fail(doc, MONDAY), success(doc, END)])
        p["start"] = "2026-04-10T08:00:01Z"
        r = diagnose(p)
        self.assertEqual(r["recoveries"], [dict(document_id=doc["document_id"], missing_since=MONDAY,
                         recovered_at=END, sha256=r["documents"][0]["last_sha256"])])
        self.assertIsNone(r["documents"][0]["missing_since"])
        p["end"] = MONDAY
        r = diagnose(p)
        self.assertEqual(r["documents"][0]["missing_since"], MONDAY)
        self.assertEqual(r["documents"][0]["last_verified"], FRIDAY)
        self.assertFalse(r["recoveries"])

    def test_future_and_duplicate_scopes_rejected(self):
        p = fixture(22)
        p["tenders"].append(deepcopy(p["tenders"][0]))
        self.rejected(p)
        p = fixture(5)
        p["tenders"][0]["terms"]["snapshots"][0]["observed_at"] = "2027-01-01T00:00:00Z"
        self.rejected(p)
        p = fixture(1)
        p["tenders"][0]["manifest"]["notices"][0]["capture"]["processed_at"] = "2027-01-01T00:00:00Z"
        self.rejected(p)

    def test_explicit_deadline_offset_and_missing_zone(self):
        for raw, state in (("2026-04-13T15:30:00+05:30", "closed"), ("2026-04-13T15:31:00+05:30", "open"),
                           ("2026-04-13T15:31", "unknown")):
            p = panel(issued("Annexure 01", deadline=raw))
            p["open_bonus"] = 17
            r = diagnose(p)
            self.assertEqual(r["tenders"][0]["state"], state)
            self.assertEqual(r["documents"][0]["priority"], 17 if state == "open" else 0)

    def test_unknown_failure_and_failed_count(self):
        p = fixture(14)
        p["attempt_cap"] = 4
        p["tenders"][0]["manifest"]["reviews"][0]["attempts"][-1]["reason"] = "possibly withdrawn"
        d = diagnose(p)["documents"][0]
        self.assertEqual(d["reason"], "verification_failed")
        self.assertEqual(d["retry"]["hold"], "independent_review")
        self.assertFalse(d["retry"]["queued"])

    def test_bad_locator_scope_and_unsupported_query(self):
        p = fixture(15)
        p["tenders"][0]["locators"][0]["lot"] = "2"
        self.rejected(p)
        t = dict(manifest=dict(invitation=invitation(), select="1", listings=[
            listing("Form A", "file.pdf?private=fictional-only")]))
        r = diagnose(panel(t))
        self.assertEqual(r["documents"][0]["reason"], "unsupported_link")
        self.assertNotIn("fictional-only", encode(r))

    def test_signed_urls_and_bytes_do_not_leave_replay(self):
        spec = renewal()
        history = materialize(spec)
        manifest = history.pop("manifest")
        manifest["select"] = "1"
        p = panel(dict(manifest=manifest, locators=[history]))
        p.update(start=START, end=history.pop("as_of"))
        decision = diagnose(p)
        self.assertTrue(decision["documents"][0]["verified"])
        for item in spec["history"]:
            digest = sha256(item["anchors"][0]["href"].encode()).hexdigest()
            self.assertNotIn(digest, encode(decision))
        self.assertNotIn("body_b64", encode(decision))
        self.assertNotIn("token=", encode(decision))

    def test_conflicting_current_mirrors_do_not_select_arbitrary_bytes(self):
        spec = example()
        spec["history"][0]["anchors"][0]["probe"] = dict(
            outcome="file", contents="%PDF-1.5\nOriginal bill\n%%EOF", format="pdf")
        spec["public_paths"].append("https://board.example/east/tenders/docs/b.pdf")
        spec["history"][0]["anchors"].append(dict(href="docs/b.pdf", label="BOQ", text="Mirror",
            probe=dict(outcome="file", contents="%PDF-1.5\nDifferent bill\n%%EOF", format="pdf")))
        record = materialize(spec)
        manifest = record.pop("manifest")
        manifest["select"] = "1"
        del record["as_of"]
        record["history"][0]["probes"][0]["at"] = "2026-04-06T08:00:01Z"
        doc = diagnose(panel(dict(manifest=manifest, locators=[record])))["documents"][0]
        self.assertEqual(doc["last_verified"], "2026-04-06T08:00:01Z")
        self.assertEqual(doc["reason"], "conflicting_files")
        self.assertFalse(doc["verified"])

    def test_api_limits_and_validator_type_confusion(self):
        for p in (None, {}, panel(), dict(fixture(1), start=END), dict(fixture(1), attempt_cap=True),
                  dict(fixture(1), tenders=[issued("Form C")] * 9), {"a": "b" * MAX_INPUT}):
            self.rejected(p)
        p = fixture(18)
        d = diagnose(p)
        self.assertTrue(validate(p, d))
        d["documents"][0]["alternates"][0]["equivalent"] = 1
        with self.assertRaisesRegex(ValueError, "equivalent"):
            validate(p, d)


class Command(unittest.TestCase):
    def call(self, *args):
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            return main(["availability", "diagnose", *map(str, args)])

    def test_saved_case_replay_and_aliases(self):
        self.assertEqual(CASES["C048.16"], (16, 17))
        self.assertEqual(tuple(i for c in range(1, 26) for i in CASES[f"C048.{c:02}"]), CASES["all"])
        with TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertEqual(self.call("--case", "all", "--out", root), 0)
            for n in range(1, 27):
                path = root / f"P048.{n:02}" / REPORT
                saved = json.loads(path.read_bytes(), object_pairs_hook=lambda rows: dict(reversed(rows)))
                self.assertEqual(saved["pocket"], f"C048.{n - int(n > 16):02}")
                self.assertEqual(encode(diagnose(saved["fixture"])), encode(saved["decision"]))
                self.assertEqual(saved["input_sha256"], sha256(encode(saved["fixture"]).encode()).hexdigest())
                self.assertTrue(saved["mutation_detected"])

    def test_regular_unique_private_input_and_exclusive_output(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            src, out = root / "panel.json", root / "result"
            src.write_text('{"start": 1, "start": 2}', encoding="utf-8")
            self.assertEqual(self.call("--input", src, "--out", out), 1)
            self.assertFalse(out.exists())
            src.write_text(encode(fixture(24)), encoding="utf-8")
            link = root / "link"
            link.symlink_to(src)
            self.assertEqual(self.call("--input", link, "--out", out), 1)
            self.assertEqual(self.call("--input", src, "--out", out), 0)
            saved = (out / REPORT).read_bytes()
            self.assertEqual((out / REPORT).stat().st_mode & 0o077, 0)
            src.write_text(encode(fixture(4)), encoding="utf-8")
            self.assertEqual(self.call("--input", src, "--out", out), 1)
            self.assertEqual((out / REPORT).read_bytes(), saved)
