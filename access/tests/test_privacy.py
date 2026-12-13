"""Verify exact identity, scoped holds, aggregate and dispatch boundaries."""
import json
import unittest

from access import authorize, dispatch_stores
from access.fixtures import fixture
from dispatch.fixtures import fixture as dispatch_example


def run(row):
    return authorize(row["actor"], row["action"], row["target"])


class PrivacyBoundary(unittest.TestCase):
    def test_conflicting_store_owner_and_inventory_scope(self):
        row = fixture(16)["requests"][0]
        data = row["target"]["details"]
        data["inventory"]["digest_email_index"][0]["subscriber"] = "U8"
        with self.assertRaises(ValueError):
            run(row)
        data["inventory"]["digest_email_index"] = []
        data["verified"] = False
        self.assertEqual(run(row)["reason"], "unverified")
        data["inventory"]["tenant"] = "Other"
        with self.assertRaises(ValueError):
            run(row)

    def test_propagation_after_erasure(self):
        row = fixture(16)["requests"][0]
        inventory = row["target"]["details"]["inventory"]
        inventory["primary"].extend(["U70", "u7", "U7"])
        after = run(row)["effect"]["after"]
        self.assertEqual(after["primary"], ["U8", "U70", "u7"])
        self.assertEqual(inventory["primary"].count("U7"), 2)
        inventory.update(after)
        row["action"] = "deletion.verify"
        self.assertTrue(run(row)["effect"]["propagated"])
        inventory["queue"].append("U7")
        self.assertEqual(run(row)["effect"]["residual"], ["queue"])
        del inventory["history"]
        with self.assertRaises(ValueError):
            run(row)

    def test_hold_requires_review_and_exact_subject(self):
        for changes in (dict(subject="U8"), dict(approved=1), dict(end=None),
                        dict(review="2026-06-15T12:30:00Z"), dict(store="profile")):
            row = fixture(25)["requests"][0]
            row["target"]["details"]["hold"].update(changes)
            with self.assertRaises(ValueError):
                run(row)
        row = fixture(15)["requests"][0]
        row["target"]["details"]["retain_until"] = "2027-06-15T12:30:00Z"
        self.assertEqual(run(row)["reason"], "retained")

    def test_distinct_members_only(self):
        row = fixture(17)["requests"][0]
        data = row["target"]["details"]
        data["threshold"] = 4
        data["groups"][1]["members"] *= 8
        self.assertEqual(run(row)["effect"]["suppressed"], 1)
        self.assertNotIn("U7", json.dumps(run(row)))
        data["threshold"] = 1
        with self.assertRaises(ValueError):
            run(row)

    def test_dispatch_integration_with_fresh_scope(self):
        intent = dispatch_example(20)
        inventory = dispatch_stores(intent, source="district-board", tenant="east", at=intent["as_of"])
        self.assertEqual(inventory["digest"], ["R1", "R1"])
        self.assertNotIn("/orders", json.dumps(inventory))
        with self.assertRaises(ValueError):
            dispatch_stores(intent, source="elsewhere", tenant="east", at=intent["as_of"])
        row = fixture(16)["requests"][0]
        row["actor"].update(tenant="east", source="district-board", start="2026-01-01T00:00:00Z")
        row["target"].update(tenant="east", source="district-board", id="R1", at=intent["as_of"])
        row["target"]["details"].update(email_ref="MailR1", inventory=dict(
            inventory, preferences=["R1"], evidence=[], digest_email_index=[]))
        self.assertEqual(run(row)["effect"]["removed"]["digest"], 2)

    def test_dormant_review_boundary(self):
        row = fixture(21)["requests"][0]
        data = row["target"]["details"]
        data.update(last_active="2026-06-14T12:30:01Z", interval_days=1)
        self.assertFalse(run(row)["effect"]["dormant"])
        data["last_active"] = "2026-06-14T12:30:00Z"
        self.assertTrue(run(row)["effect"]["dormant"])

    def test_mixed_standing_active_and_expired_monthly_review(self):
        row = fixture(26)["requests"][0]
        details = row["target"]["details"]
        details["owner"] = "DutyManager"
        details["sample"].insert(0, dict(account="Stand", role="billing", expires=None))
        details["sample"].append(dict(account="StaffB", role="document-reviewer", expires=row["target"]["at"]))
        expected = [dict(account="StaffA", role="source-maintainer", issue="expired", owner="DutyManager"),
                    dict(account="StaffB", role="document-reviewer", issue="expired", owner="DutyManager")]
        result = run(row)
        self.assertEqual(result["effect"], dict(month="2026-06", sampled=4, findings=expected, signed_off=False))
        self.assertEqual(result["audit"]["actor"], row["actor"]["id"])
        self.assertNotEqual(result["audit"]["actor"], details["owner"])
        details["sample"].reverse()
        self.assertEqual(run(row)["effect"]["findings"], list(reversed(expected)))
        details["sample"] = [dict(account="Current", role="billing", expires=None)]
        self.assertEqual(run(row)["effect"]["findings"], [])
        details["owner"] = None
        with self.assertRaises(ValueError):
            run(row)

    def test_individual_and_monthly_review_use_same_expiry_boundary(self):
        account, monthly = (fixture(n)["requests"][0] for n in (21, 26))
        now = account["target"]["at"]
        individual = account["target"]["details"]
        individual["last_active"] = now
        summary = monthly["target"]["details"]
        assignment = dict(account=account["target"]["id"], role=individual["role"])
        summary["sample"] = [assignment]
        for end, expired in [(None, False), ("2026-06-15T12:30:01Z", False),
                             (now, True), ("2026-06-15T12:29:59Z", True)]:
            with self.subTest(expiry=end):
                individual["expires"] = assignment["expires"] = end
                self.assertEqual(run(account)["effect"]["recommendation"], "suspend" if expired else "keep")
                findings = run(monthly)["effect"]["findings"]
                self.assertEqual(len(findings), int(expired))
                if expired:
                    self.assertEqual(findings[0]["owner"], summary["owner"])
        for invalid in ("", False, "unknown", "2026-02-30T00:00:00Z", "2026-06-15T12:30:00"):
            individual["expires"] = assignment["expires"] = invalid
            for row in (account, monthly):
                with self.subTest(expiry=invalid, action=row["action"]), self.assertRaises(ValueError):
                    run(row)
        del individual["expires"], assignment["expires"]
        for row in (account, monthly):
            with self.assertRaises(ValueError):
                run(row)
