import contextlib
from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from identity.model import encode
from conflicts import audit, claim_digest, read, resolve
from conflicts.cli import CASES, main, REPORT
from conflicts.fixtures import clock, fixture, invitation, observe, revise
from conflicts.proofs import prove


def selection(panel, name="deadline", local="2"):
    report = resolve(panel)
    return read(report, report["scope"]["tender_id"], local, name)


class Projection(unittest.TestCase):
    def test_stale_listing_appended_later(self):
        panel = invitation()
        revise(panel, local="1", eid="longer",
               clause="p1 | A9 | deadline | 2026-06-22T14:00 | 2026-07-20T10:15")
        early = selection(panel, local="1")
        observe(panel, "post", "portal_listing", "deadline", "2026-06-22T14:00",
                processed=clock(16), local="1")
        late = selection(panel, local="1")
        self.assertEqual(late["primary"], early["primary"])
        self.assertEqual(late["value"], "2026-07-20T10:15")
        self.assertEqual(late["clock"]["utc"], "2026-07-20T04:45:00Z")
        self.assertTrue(late["definitive_alert_eligible"])
        self.assertEqual({item["id"] for item in late["comparison"]}, {"post", "longer", "notice"})
        self.assertEqual(selection(panel)["value"], "2026-06-22T14:00")
        self.assertEqual(selection(dict(panel, known_at=clock(15)), local="1"), early)

    def test_issue_clock_and_knowledge_are_independent(self):
        panel = fixture(1)
        for times in (dict(as_of="2026-06-10T23:59"), dict(known_at="2026-06-12T10:59:59Z")):
            with self.subTest(times=times):
                prior = selection(dict(panel, **times))
                self.assertEqual(prior["value"], "2026-06-22T14:00")
                self.assertNotIn("extension", {r["id"] for r in prior["comparison"]})
        visible = selection(dict(panel, as_of="2026-06-11T00:00", known_at="2026-06-12T11:00:00Z"))
        self.assertEqual(visible["primary"]["id"], "extension")

    def test_conflicting_peers_do_not_depend_on_delivery_order(self):
        panel = fixture(18)
        observe(panel, "dispatch", "issuer_notice", "deadline", "2026-07-04T18:00")
        expected = resolve(panel)
        panel["claims"].reverse()
        panel["sources"].reverse()
        self.assertEqual(resolve(panel), expected)
        winner = selection(panel)
        self.assertEqual(winner["state"], "unresolved")
        self.assertIsNone(winner["primary"])
        self.assertFalse(winner["definitive_alert_eligible"])
        self.assertEqual(len(winner["comparison"]), 3)

    def test_field_policy(self):
        panel = invitation()
        observe(panel, "supplement", "issuer_detail", "opening", "2026-07-04T18:00")
        observe(panel, "finance", "issuer_detail", "estimate", "INR 10.50")
        self.assertIsNone(selection(panel, "opening")["value"])
        panel["policy"] = "v1"
        self.assertEqual(selection(panel, "opening")["value"], "2026-07-04T18:00")
        self.assertIsNone(selection(panel, "estimate")["value"])
        panel["policy"] = "v3"
        with self.assertRaisesRegex(ValueError, "Unknown decision policy"):
            resolve(panel)

    def test_currency_precision_and_no_conversion(self):
        panel = invitation()
        observe(panel, "finance", "issuer_notice", "emd", "INR 8200.00")
        result = selection(panel, "emd")
        self.assertEqual(result["state"], "resolved")
        self.assertEqual(result["comparison"][0]["value"], "INR 8200.00")
        observe(panel, "outlet", "issuer_notice", "emd", "USD 8200.00")
        self.assertIn("currency_conflict", selection(panel, "emd")["warnings"])

    def test_boqs_reusing_one_url(self):
        panel = fixture(13)
        for i, claim in enumerate(panel["claims"]):
            claim.update(value="https://transit.example/north/rates.xlsx", file_sha256=str(i) * 64)
            claim["extract_sha256"] = claim_digest(claim, panel["sources"][i])
        self.assertEqual(selection(panel, "boq")["state"], "unresolved")

    def test_unreviewed_currency(self):
        panel = invitation()
        observe(panel, "finance", "issuer_notice", "estimate", "XXX 9300")
        result = selection(panel, "estimate")
        self.assertIsNone(result["value"])
        self.assertIn("unreviewed_currency", result["warnings"])

    def test_preference_has_no_effect_on_authority_or_alerts(self):
        before = selection(dict(fixture(22), known_at=clock(15)))
        self.assertTrue(before["preference"])
        self.assertIsNone(before["primary"])
        self.assertFalse(before["definitive_alert_eligible"])
        self.assertIsNone(selection(fixture(22))["preference"])
        panel = fixture(22)
        panel["notes"][0]["expires_at"] = clock(12)
        with self.assertRaisesRegex(ValueError, "Empty preference"):
            resolve(panel)

    def test_unverified_dispute_history_fails(self):
        for key, value in (("contested", ["notice"]), ("winner", "notice"),
                           ("resolved_at", clock(12)), ("opened_at", clock(14))):
            panel = fixture(25)
            panel["disputes"][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                resolve(panel)

    def test_immutable_query_and_recheck(self):
        panel = fixture(26)
        before = deepcopy(panel)
        report = resolve(panel)
        self.assertEqual(panel, before)
        result = audit(panel, report, "2", "emd")
        result["primary"]["receipt"].clear()
        self.assertTrue(audit(panel, report, "2", "emd")["primary"]["receipt"])
        report["lots"]["2"]["fields"]["emd"]["value"] = "INR 9925"
        with self.assertRaisesRegex(ValueError, "Selection differs"):
            audit(panel, report, "2", "emd")
        with self.assertRaisesRegex(ValueError, "Wrong invitation"):
            read(report, "another", "2", "emd")


class Boundaries(unittest.TestCase):
    def test_detached_or_falsely_assigned_claim(self):
        for key, value in (("lot", "1"), ("scope", {}), ("field", "missing"),
                           ("processed_at", clock(9)), ("source", "unknown")):
            panel = fixture(1)
            item = panel["claims"][0]
            item[key] = value
            item["extract_sha256"] = claim_digest(item, panel["sources"][0])
            with self.subTest(key=key), self.assertRaises(ValueError):
                resolve(panel)

    def test_one_url_can_serve_different_routes_at_the_same_instant(self):
        for context in ("tenant", "selector"):
            with self.subTest(context=context):
                panel = fixture(1)
                observe(panel, "alternate", "issuer_notice", "deadline", "2026-06-24T11:20", local="1")
                first, second = panel["sources"]
                second.update(url=first["url"], **{context: "tramwest"})
                row = panel["claims"][1]
                row["receipt"]["url"] = first["url"]
                row["extract_sha256"] = claim_digest(row, second)
                report = resolve(panel)
                contested = report["lots"]["1"]["fields"]["deadline"]
                revised = report["lots"]["2"]["fields"]["deadline"]
                self.assertEqual(contested["state"], "unresolved")
                self.assertEqual({r["id"] for r in contested["comparison"]}, {"notice", "alternate"})
                self.assertEqual(revised["primary"]["id"], "extension")
                self.assertEqual({r["id"] for r in revised["comparison"]},
                                 {"notice", "archive", "extension"})

    def test_lot_changes_cannot_mask_a_conflicting_receipt(self):
        panel = fixture(1)
        source = panel["sources"][0]
        source["lots"].append("1")
        original = panel["claims"][0]
        original["extract_sha256"] = claim_digest(original, source)
        sibling = dict(original, id="sibling", lot="1", citation="Row 30",
                       receipt=dict(original["receipt"], sha256=sha256(b"Another response").hexdigest()))
        sibling["extract_sha256"] = claim_digest(sibling, source)
        panel["claims"].append(sibling)
        with self.assertRaisesRegex(ValueError, "Conflicting receipts"):
            resolve(panel)
        sibling["receipt"]["observed_at"] = "2026-06-15T10:00:01Z"
        sibling["extract_sha256"] = claim_digest(sibling, source)
        self.assertEqual(selection(panel)["primary"]["id"], "extension")

    def test_issuer_and_additional_sources_share_the_receipt_rule(self):
        panel = fixture(1)
        source = panel["sources"][0]
        item = panel["claims"][0]
        receipt = panel["orders"][0]["document"]["receipt"]
        source["url"] = receipt["url"]
        item["receipt"].update(url=receipt["url"], observed_at=receipt["observed_at"])
        item["extract_sha256"] = claim_digest(item, source)
        self.assertEqual(selection(panel)["primary"]["id"], "extension")
        source["selector"] = "north"
        item["extract_sha256"] = claim_digest(item, source)
        with self.assertRaisesRegex(ValueError, "Conflicting receipts"):
            resolve(panel)

    def test_one_receipt_cannot_support_two_extractions_at_one_locator(self):
        panel = fixture(15)
        different = dict(panel["claims"][0], id="again", value="2026-06-26T14:00")
        different["extract_sha256"] = claim_digest(different, panel["sources"][0])
        panel["claims"].append(different)
        with self.assertRaisesRegex(ValueError, "Conflicting extract"):
            resolve(panel)

    def test_source_and_signature_boundaries(self):
        for key in ("tenant", "selector", "role", "buyer"):
            panel = fixture(1)
            panel["sources"][0][key] = "alternate"
            with self.subTest(key=key), self.assertRaises(ValueError):
                resolve(panel)
        for key, value in (("sha256", "f" * 64), ("verified_at", clock(12))):
            panel = fixture(1)
            panel["orders"][0]["signature"][key] = value
            with self.assertRaisesRegex(ValueError, "Detached approval"):
                resolve(panel)
        panel = fixture(2)
        panel["sources"][0]["mandate"] = ["specification"]
        with self.assertRaisesRegex(ValueError, "Unsupported grant"):
            resolve(panel)

    def test_bounds_and_access(self):
        panel = fixture(1)
        panel["claims"] *= 129
        with self.assertRaisesRegex(ValueError, "Too many claims"):
            resolve(panel)
        for key, value in (("access", "download"), ("url", "https://archive.example/north/tram?q=1")):
            panel = fixture(1)
            item = panel["claims"][0]
            item["receipt"][key] = value
            item["extract_sha256"] = claim_digest(item, panel["sources"][0])
            with self.assertRaises(ValueError):
                resolve(panel)

    def test_missing_prior_or_reused_evidence(self):
        with self.assertRaisesRegex(ValueError, "predecessor"):
            resolve(dict(fixture(23), known_at=clock(10)))
        panel = fixture(1)
        panel["invitation"]["events"][0]["evidence"]["sha256"] = panel["orders"][0]["signature"]["sha256"]
        with self.assertRaisesRegex(ValueError, "Reused founding document"):
            resolve(panel)

    def test_all_proofs_and_pockets(self):
        self.assertEqual(CASES["C037.14"], (14, 15))
        self.assertEqual(CASES["C037.25"], (26,))
        for n in range(1, 27):
            with self.subTest(n=n):
                proof = prove(n)
                self.assertEqual(proof["case"], f"P037.{n:02}")
                self.assertEqual(proof["pocket"], f"C037.{n - int(n > 14):02}")
                self.assertEqual(proof["input_sha256"], sha256(encode(proof["fixture"]).encode()).hexdigest())
                self.assertEqual(proof["replay"], "pass")
                self.assertTrue(proof["mutation_detected"])

    def test_private_cli(self):
        with TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            root = Path(tmp)
            source = root / "sample.json"
            args = ["conflicts", "resolve", "--input", str(source), "--out", str(root)]
            source.write_text('{"x": 3, "x": 5}')
            self.assertEqual(main(args), 1)
            source.write_text(json.dumps(fixture(26)))
            self.assertEqual(main(args), 0)
            path = root / REPORT
            result = path.read_bytes()
            self.assertFalse(json.loads(result)["publication_allowed"])
            self.assertFalse(path.stat().st_mode & 0o077)
            source.write_text(json.dumps(fixture(18)))
            self.assertEqual(main(args), 1)
            self.assertEqual(result, path.read_bytes())
