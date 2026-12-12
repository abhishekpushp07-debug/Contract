"""Exercise the real transfer, retention, access and failure boundaries."""
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from identity.cli import _write
from identity.model import encode
from objects import reconcile, validate
from objects.cli import CASES, NAME, main
from objects.fixtures import BODY, CHECK, END, LATER, START, fixture, request, source
from objects.proofs import prove


def run(panel):
    output = []
    report = reconcile(panel, deliver=lambda ref, data: output.append((ref, data)))
    return report, output


class EvidenceTests(TestCase):
    def test_unrelated_tenants_and_same_filename(self):
        body = BODY.replace(b"Standard", b"Revised")
        a = source("first", "harbour", "shore", body, mirror=False)
        b = source("second", "forest", "hills", body)
        a["name"] = b["name"] = "form.pdf"
        steps = [dict(op="acquire", refs=["second", "first"], at=CHECK),
                 request(a), request(b), dict(request(b), binding=a["policy"]["binding"])]
        panel = dict(sources=[b, a], steps=steps, ttl_seconds=60, grace_seconds=60)
        report, out = run(panel)
        self.assertEqual([r["reason"] for r in report["audit"]], ["no_grant", "granted", "scope_denied"])
        self.assertEqual(out, [("second", body)])
        self.assertEqual(len(report["inventory"]["objects"]), 1)
        self.assertEqual(report["ledger"][0]["digest"], sha256(body).hexdigest())
        self.assertNotIn(a["body_b64"], encode(report))
        self.assertTrue(validate(panel, report))

    def test_transfer_and_policy_must_be_linked(self):
        for field in ("policy", "url", "transfer"):
            p = fixture(7)
            p["sources"][0][field] = p["sources"][1][field]
            with self.assertRaises(ValueError):
                reconcile(p)
        p = fixture(7)
        p["sources"][0]["transfer"]["grant"]["collection"] = False
        with self.assertRaises(ValueError):
            reconcile(p)
        p = fixture(7)
        p["sources"][0]["policy"]["snapshots"][0]["rules"][-1]["owner"] = "power"
        self.assertEqual(run(p)[1], [])

    def test_wrong_or_missing_checksum(self):
        p = fixture(2)
        p["sources"][0]["digest"] = sha256(BODY + b"!").hexdigest()
        self.assertEqual(reconcile(p)["events"][0]["promotions"][0]["status"], "checksum_mismatch")
        p["sources"][0]["body_b64"] = b64encode(BODY + b"!").decode()
        with self.assertRaises(ValueError):
            reconcile(p)

    def test_policy_replacement_after_gap_cannot_revive_download(self):
        p = fixture(7)
        history = p["sources"][0]["policy"]["snapshots"]
        gap = dict(deepcopy(history[0]), id="gap", previous="east-v1", observed_at="2026-04-07T11:45:00Z")
        gap["rules"].pop()
        history.extend([gap, dict(deepcopy(history[0]), previous="gap", id="restored", observed_at=CHECK)])
        report, out = run(p)
        self.assertEqual(out, [])
        self.assertEqual(report["audit"][0]["reason"], "copy_expired")
        self.assertEqual(report["audit"][0]["grant_version"], "restored")

    def test_missing_retention_never_acquires(self):
        p = fixture(7)
        p["sources"][0]["policy"]["snapshots"][0]["rules"].pop(0)
        report, out = run(p)
        self.assertEqual(report["events"][0]["promotions"][0]["status"], "retention_blocked")
        self.assertEqual(out, [])
        self.assertEqual([r["id"] for r in report["ledger"]], ["B"])

    def test_issuer_restriction_even_for_private_audience(self):
        p = fixture(9)
        p["steps"][-1]["review"] = "some-other-review"
        report, out = run(p)
        self.assertEqual(out, [])
        self.assertEqual(report["audit"][-1]["reason"], "operator_review_required")
        p["steps"][-1].pop("review")
        self.assertEqual(run(p)[1], [])

    def test_non_enumeration(self):
        p = fixture(17)
        p["steps"].append(dict(p["steps"][-1], key="sha256:" + "0" * 64))
        report, out = run(p)
        self.assertEqual(out, [])
        self.assertEqual(report["audit"][0], report["audit"][1])
        self.assertNotIn("key", report["audit"][0])


class StoreTests(TestCase):
    def test_orphan_recovered_on_reacquire(self):
        p = fixture(13)
        p["steps"].extend([dict(op="acquire", refs=["A"], at=CHECK), request(p["sources"][0])])
        d, out = run(p)
        self.assertEqual(d["events"][0]["inventory"]["orphans"], [d["ledger"][0]["key"]])
        self.assertEqual(d["inventory"]["orphans"], [])
        self.assertEqual(out, [("A", BODY)])

    def test_changed_upload_new_key(self):
        p = fixture(11)
        p["steps"].extend([dict(op="acquire", refs=["B"], at=CHECK), request(p["sources"][1])])
        d, out = run(p)
        self.assertEqual(out, [("A", BODY), ("B", BODY.replace(b"bidding", b"offer"))])
        self.assertEqual(len(d["inventory"]["objects"]), 2)

    def test_retention_across_buyers(self):
        p = fixture(8)
        key = "sha256:" + p["sources"][1]["digest"]
        p["steps"].extend([dict(op="collect", key=key, at=END), dict(op="collect", key=key, at=LATER)])
        report = reconcile(p)
        early = report["events"][2]
        self.assertFalse(early["dispatched"])
        self.assertEqual([x["id"] for x in early["retention"]["justifications"]], ["B"])
        self.assertEqual(report["inventory"]["missing"], [])
        self.assertEqual(report["deletions"][0]["at"], LATER)

    def test_ticket_scope_and_revocation(self):
        p = fixture(14)
        a, b = p["sources"]
        p["steps"].extend([request(a, op="issue", ticket="one"),
                           request(b, op="redeem", ticket="one"),
                           request(b, op="redeem", ticket="unknown"),
                           dict(op="withdraw", at=CHECK, ref="A"),
                           request(a, op="redeem", ticket="one")])
        report, out = run(p)
        self.assertEqual(out, [])
        self.assertEqual([a["reason"] for a in report["audit"]],
                         ["granted", "ticket_scope", "invalid_ticket", "withdrawn"])

    def test_restoration_requires_database_checksum_and_active_grant(self):
        for mode in ("wrong_body", "forged_checksum", "withdrawn", "expired"):
            p = fixture(23)
            restore = p["steps"][3]
            if mode == "withdrawn":
                p["steps"].insert(3, dict(op="withdraw", at=CHECK, ref="A"))
            elif mode == "expired":
                restore.update(at=LATER)
                p["steps"][-1].update(at=LATER)
            else:
                restore.update(body_b64=b64encode(BODY[::-1]).decode())
                if mode == "forged_checksum":
                    restore.update(digest=sha256(BODY[::-1]).hexdigest())
            report, out = run(p)
            self.assertEqual(out, [])
            self.assertFalse(report["events"][-2]["verified"])
            self.assertEqual(report["inventory"]["objects"], [])

    def test_clock_and_limits_fail_before_sink(self):
        for patch in (dict(ttl_seconds=True), dict(ttl_seconds=3601), dict(grace_seconds=0),
                      dict(other=[]), dict(steps=[{}] * 65)):
            with self.assertRaises(ValueError):
                reconcile(dict(fixture(7), **patch))
        p = fixture(7)
        p["steps"].append(request(p["sources"][0], at=START))
        with self.assertRaises(ValueError):
            reconcile(p, deliver=lambda *_: self.fail("partial result released"))

    def test_public_handler_never_serves_mismatched_alias(self):
        p = fixture(5)
        p["steps"].append(request(p["sources"][0]))
        d, out = run(p)
        self.assertEqual(out, [])
        self.assertEqual(d["audit"][0]["reason"], "mime_unresolved")


class ReplayTests(TestCase):
    def test_saved_proofs(self):
        self.assertEqual(CASES["C045.01"], (1, 2))
        self.assertEqual(CASES["C045.25"], (26,))
        with TemporaryDirectory() as temp:
            for i in range(1, 27):
                path = Path(temp) / f"P045.{i:02}" / NAME
                _write(path, prove(i))
                item = json.loads(path.read_bytes(), object_pairs_hook=lambda pairs: dict(reversed(pairs)))
                self.assertEqual(item["input_sha256"], sha256(encode(item["fixture"]).encode()).hexdigest())
                self.assertEqual(encode(reconcile(item["fixture"])), encode(item["decision"]))

    def test_cli_duplicate_members_and_concurrent_no_replace(self):
        with TemporaryDirectory() as temp, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            path = Path(temp) / "input.json"
            args = ["objects", "reconcile", "--input", str(path), "--out", temp]
            path.write_text('{"a":1,"a":2}')
            self.assertEqual(main(args), 1)
            target = Path(temp) / NAME
            self.assertFalse(target.exists())
            p = fixture(14)
            path.write_text(encode(p))
            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertEqual(sorted(pool.map(main, [args, args])), [0, 1])
            self.assertFalse(target.stat().st_mode & 0o077)
            saved = json.loads(target.read_bytes())
            self.assertTrue(validate(p, saved))
            saved["ledger"][0]["bytes"] = True
            with self.assertRaisesRegex(ValueError, "ledger.0.bytes"):
                validate(p, saved)
