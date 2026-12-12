from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from register.demo import demo, example
from register.engine import operator_contacts, publish, reconcile
from register.fixtures import directory, fixture, panel, audit
from register.history import approve, read
from register.proofs import prove, verify, corrupt


class Projection(TestCase):
    def test_public_archive_is_reproducible_and_offline(self):
        with patch("socket.socket", side_effect=AssertionError("No network")):
            export = demo()
        path = Path(__file__).resolve().parents[1] / "data/public.json"
        self.assertEqual(json.dumps(export, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
                         path.read_text(encoding="utf-8"))
        self.assertEqual([export[k] for k in ("recordCount", "sourceCount", "buyerCount", "authorityCount")],
                         [18, 8, 10, None])
        self.assertEqual(len(export["regions"]), 36)
        self.assertEqual({r["status"] for r in export["regions"]}, {"empty", "unverified"})
        for row in export["rows"]:
            self.assertEqual((row["freshness"], row["stage"], row["permission"], row["audit"]),
                             ("unmeasured", "archive", "unreviewed", None))
        dumka, = [r for r in export["rows"] if r["checkScope"] == "listing"]
        self.assertEqual((dumka["retainedCount"], len(dumka["records"])), (7, 1))
        self.assertEqual((dumka["result"], dumka["httpStatus"]), ("failed", 503))
        self.assertEqual(dumka["lastSuccess"], dumka["records"][0]["checked"])
        self.assertLess(dumka["lastSuccess"], dumka["lastAttempt"])
        self.assertIn("Latest refresh failed", dumka["gaps"])

    def test_state_and_office_queries_keep_scope(self):
        catalogue, data = example()
        result = publish(catalogue, data, state="Meghalaya")
        self.assertEqual((result["buyerCount"], result["sourceCount"]), (3, 1))
        self.assertEqual(result, publish(catalogue, data, state="  meghalaya  "))
        office = publish(catalogue, data, buyer="dumka-education")
        self.assertEqual(office, publish(catalogue, data, buyer=office["rows"][0]["buyer"]))
        self.assertEqual(office["regions"], [])
        self.assertEqual(office["rows"][0]["checkScope"], "listing")
        other = publish(catalogue, data, state="Bihar", buyer="dumka-education")
        self.assertEqual((other["rows"], other["regions"]), ([], []))
        self.assertIsNone(other["authorityCount"])
        ut = publish(catalogue, data, state="Ladakh")
        self.assertEqual(ut["regions"], [dict(state="Ladakh", kind="ut", status="empty", sourceCount=0)])
        self.assertIsNone(ut["authorityCount"])
        self.assertEqual(publish(catalogue, data, state="Unlisted")["rows"], [])

    def test_no_operator_fields_in_projection_or_unapproved_urls(self):
        catalogue, data = example()
        before = publish(catalogue, data)
        trap = "https://issuer.example/redirect?contact=private@example.invalid"
        for d in data["dossiers"]:
            d.update(source=trap, buyer=trap, official=trap, gaps=[trap],
                     internal=dict(owner=trap, escalation=trap), authorize=True)
            for record in d["records"]:
                record.update(reference=trap, url=trap)
            d["attempts"][0].update(error=trap, owner=trap)
        data["claims"][0]["sector"] = trap
        data["operator"] = True
        self.assertEqual(publish(catalogue, data), before)
        key = data["dossiers"][0]["id"]
        for auth in (None, True, lambda _: "yes", lambda _: False):
            with self.assertRaises(PermissionError):
                operator_contacts(data, key, authorize=auth)
        self.assertEqual(operator_contacts(data, key, authorize=lambda k: k == key)["owner"], trap)
        data["dossiers"][0]["issuerProof"] = trap
        self.assertIsNone(publish(catalogue, data, buyer=key)["rows"][0]["official"])

    def test_no_free_text_or_coerced_clocks_in_output(self):
        catalogue, data = example()
        for field in ("roles", "stage", "id", "verified", "permission"):
            changed = deepcopy(data)
            changed["dossiers"][0][field] = "x@example.invalid"
            with self.assertRaises((ValueError, KeyError)):
                publish(catalogue, changed)
        for field in ("revision", "asOf"):
            changed = deepcopy(data)
            changed[field] = "https://issuer.example/path"
            with self.assertRaises(ValueError):
                publish(catalogue, changed)
        for instant in ("2026-01-01", "2026-01-01T00:00:00", "2026-01-01T00:00:00-00:00",
                        "2026-01-01T00:00:00+00:60", "2026-01-01T00:00:00Z\n"):
            with self.assertRaises(ValueError):
                publish(catalogue, dict(data, asOf=instant))
        for field in ("id", "checked"):
            changed = deepcopy(data)
            changed["dossiers"][0]["records"][0][field] = "private@example.invalid"
            with self.assertRaises((KeyError, ValueError)):
                publish(catalogue, changed)

    def test_same_count_wrong_channels_rejected(self):
        data = fixture(5)["panel"]
        data["claims"][1]["role"] = "archive"
        self.assertEqual(reconcile(data), dict(approved=2, claimed=2, missing=1, excess=1))
        with self.assertRaises(ValueError):
            publish(directory(), data)

    def test_expiry_lag_and_gap_edges(self):
        data = fixture(10)["panel"]
        sample = data["dossiers"][0]["audit"]
        data["asOf"] = sample["expires"]
        sample["observed"].append("foreign")
        row = publish(directory(), data)["rows"][0]
        self.assertEqual(row["freshness"], "stale")
        self.assertEqual(row["audit"]["matched"], 18)
        self.assertIn("Unmatched reference invitations (2)", row["gaps"])
        sample["notice"]["observed"] = "2026-03-15T08:00:00Z"
        with self.assertRaises(ValueError):
            publish(directory(), data)
        sample.pop("notice")
        self.assertIsNone(publish(directory(), data)["rows"][0]["audit"]["sourceLagMinutes"])
        sample["reference"] = []
        self.assertIsNone(publish(directory(), data)["rows"][0]["audit"])

    def test_healthy_listing_does_not_cover_unmeasured_office(self):
        data = panel(["works", "town"])
        data["dossiers"][0]["audit"] = audit()
        result = publish(directory(), data, state="Bihar")
        self.assertEqual(result["regions"][0]["status"], "mixed")
        self.assertEqual({row["result"] for row in result["rows"]}, {"success"})
        data["dossiers"][1]["audit"] = audit()
        self.assertEqual(publish(directory(), data)["regions"][0]["status"], "available")

    def test_no_implicit_award_measurement_or_approval(self):
        data = fixture(5)["panel"]
        data["dossiers"][0]["audit"] = audit()
        self.assertEqual(publish(directory(), data)["rows"][0]["audit"]["auditRole"], "notices")
        data["dossiers"][0]["roles"] = ["awards"]
        data["claims"] = data["claims"][1:]
        with self.assertRaises(ValueError):
            publish(directory(), data)

    def test_conflicting_or_future_attempts_rejected(self):
        data = panel(["works"])
        events = data["dossiers"][0]["attempts"]
        for update in (dict(result="failed", status=503), dict(at="2026-06-01T10:00:00Z"),
                       dict(status=True), dict(status=404), dict(retainedCount=0)):
            changed = dict(events[0], **update)
            if "result" in update:
                events.append(changed)
            else:
                events[:] = [changed]
            with self.assertRaises(ValueError):
                publish(directory(), data)
            events[:] = panel(["works"])["dossiers"][0]["attempts"]

    def test_all_negative_controls_and_replays(self):
        for n in range(1, 27):
            with self.subTest(n=n):
                report = prove(n)
                self.assertEqual(report["pocket"], f"C010.{max(n - 1, 1):02}")
                self.assertEqual(report, prove(n))
                with self.assertRaises(AssertionError):
                    verify(n, corrupt(n, report["fixture"], report["decision"]))


class PublishedHistory(TestCase):
    def test_archive_is_immutable_and_never_falls_back(self):
        sample = fixture(26)
        old = approve((), directory(), sample["panel"])
        history = approve(old, directory(), sample["next"])
        sample["panel"]["dossiers"].clear()
        read(old)["rows"].clear()
        self.assertEqual(read(history, revision="r1")["sourceCount"], 1)
        self.assertEqual(read(history, as_of="2026-04-22T15:30:00+05:30")["revision"], "r2")
        self.assertEqual(read(history, as_of="2026-04-22T15:29:59+05:30")["revision"], "r1")
        with self.assertRaises(LookupError):
            read(history, as_of="2026-01-01T00:00:00Z")
        with self.assertRaises(LookupError):
            read(history, revision="r3")
        with self.assertRaises(ValueError):
            approve(history, directory(), sample["next"])
        with self.assertRaises(ValueError):
            read(history[1:])
        with self.assertRaises(ValueError):
            read((*old, replace(history[-1], payload=b"{}")), revision="r1")
