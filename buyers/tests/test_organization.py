"""Independent checks for organization paths, participants, review and reports."""

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from buyers import evaluate


def panel(*notices):
    return dict(
        legal_buyers=[
            dict(id="trust", name="Example Trust", category="public", evidence="act/1"),
            dict(id="water", name="Example Water", parent_id="trust", registration_id="01",
                 evidence="charter/1"),
            dict(id="power", name="Example Power", parent_id="trust", registration_id="02",
                 evidence="charter/2"),
            dict(id="city", name="Example Town", category="local_body",
                 subtype="municipality", evidence="act/2"),
        ],
        offices=[
            dict(id="dept", name="Engineering", buyer_id="water", evidence="directory/1"),
            dict(id="east", name="Works", buyer_id="water", parent_id="dept",
                 category="division", evidence="directory/2"),
            dict(id="west", name="Works", buyer_id="power", evidence="directory/3"),
            dict(id="poll", name="Elections", buyer_id="city", evidence="directory/4"),
        ],
        observations=[dict(id=str(i), printed_name="Office", source=f"file/{i}", **item)
                      for i, item in enumerate(notices)],
    )


class Organizations(unittest.TestCase):
    def test_nested_paths_carry_evidence_without_inflating_coverage(self):
        data = panel(*(dict(office_id=key) for key in ("east", "west", "poll", "east")))
        data["reports"] = ["coverage"]
        original = deepcopy(data)
        report = evaluate(data)
        self.assertEqual(data, original)
        self.assertEqual([row["path"] for row in report["results"]], [
            ["trust", "water", "dept", "east"], ["trust", "power", "west"],
            ["city", "poll"], ["trust", "water", "dept", "east"],
        ])
        self.assertEqual(report["coverage"], dict(legal_buyer_ids=["water", "power", "city"],
                                                  office_ids=["east", "west", "poll"]))
        self.assertEqual(report["ancestors"], [data["legal_buyers"][0], data["offices"][0]])
        self.assertEqual(report["legal_buyers"], data["legal_buyers"][1:])
        self.assertEqual(report["offices"], data["offices"][1:])
        data["offices"][0]["name"] = "Edited"
        self.assertEqual(report, evaluate(original))

    def test_unobserved_bad_parent_rejects_the_edition(self):
        for table, i, field, value in [
            ("legal_buyers", 0, "parent_id", "water"), ("legal_buyers", 0, "parent_id", "trust"),
            ("legal_buyers", 0, "parent_id", "dept"), ("offices", 0, "parent_id", "east"),
            ("offices", 1, "parent_id", "missing"), ("offices", 1, "parent_id", "west"),
            ("offices", 1, "buyer_id", None), ("offices", 1, "parent_id", None),
            ("legal_buyers", 0, "category", " "), ("legal_buyers", 1, "registration_id", 1),
            ("legal_buyers", 3, "subtype", ""), ("offices", 1, "category", ["division"]),
        ]:
            data = panel(dict(office_id="poll"))
            data[table][i][field] = value
            with self.subTest(table=table, field=field, value=value), self.assertRaises(ValueError):
                evaluate(data)

    def test_cycle_leaves_existing_report_untouched(self):
        entry = Path(__file__).resolve().parents[2] / "tenderctl"
        with TemporaryDirectory() as folder:
            source = Path(folder) / "panel.json"
            target = Path(folder) / "buyer-hierarchy.json"
            data = panel(dict(office_id="poll"))

            def invoke():
                source.write_text(json.dumps(data), encoding="utf-8")
                return subprocess.run([sys.executable, "-B", str(entry), "buyers", "lookup",
                                       "--input", str(source), "--out", folder],
                                      cwd=folder, capture_output=True, text=True)

            self.assertEqual(invoke().returncode, 0)
            original = target.read_bytes()
            data["legal_buyers"][0]["parent_id"] = "power"
            blocked = invoke()
            self.assertEqual(blocked.returncode, 1)
            self.assertIn("Hierarchy cycle", blocked.stderr)
            self.assertEqual(target.read_bytes(), original)

    def test_roles_do_not_establish_an_issuer(self):
        unit = "  विभाग  /\n  शाखा  "
        roles = dict(agent_id="power", beneficiary_id="city", owner_id="city", executor_id="water")
        data = panel(dict(office_id="east", page=3, raw_unit=unit, **roles),
                     dict(office_id="east", agent_id="missing"), roles)
        report = evaluate(data)
        first, bad, missing = report["results"]
        self.assertEqual(first["roles"], roles)
        self.assertEqual(first["observation"]["raw_unit"], unit)
        self.assertEqual(first["evidence"], dict(source="file/0", page=3))
        self.assertEqual(report["legal_buyers"], [data["legal_buyers"][1]])
        self.assertEqual([r["id"] for r in report["role_buyers"]], ["power", "city", "water"])
        self.assertEqual([bad["reason"], missing["reason"]], ["unknown_role", "missing_office"])
        for row in (bad, missing):
            self.assertIsNone(row["buyer_id"])
            self.assertIsNone(row["office_id"])
            self.assertNotIn("roles", row)

    def test_notice_dates_cover_legal_ancestors_and_all_roles(self):
        for role in ("agent_id", "owner_id", "beneficiary_id", "executor_id", None):
            for closed in ("trust", "power") if role else ("trust",):
                claim = {"office_id": "poll", role: "power"} if role else dict(office_id="east")
                data = panel(claim, dict(claim, notice_date="2024-06-30"),
                             dict(claim, notice_date="2024-07-01"))
                data["legal_buyers"][0 if closed == "trust" else 2]["deactivated_on"] = "2024-07-01"
                with self.subTest(role=role, closed=closed):
                    undated, archived, later = evaluate(data)["results"]
                    self.assertEqual(undated["reason"], "missing_notice_date")
                    self.assertEqual(archived["office_id"], claim["office_id"])
                    self.assertEqual(later["reason"], "inactive_buyer")
                    self.assertIsNone(later["buyer_id"])
                    self.assertNotIn("roles", later)

    def test_invalid_notice_details(self):
        for field, value in [("raw_unit", " "), ("agent_id", None), ("owner_id", ["power"]),
                             ("page", True), ("page", -1), ("page", 0), ("page", "2"), ("page", 1.5)]:
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                evaluate(panel({"office_id": "east", field: value}))

    def test_merge_review_never_changes_identity(self):
        data = panel(dict(office_id="east"), dict(office_id="west"))
        proposal = dict(id="p", left_id="water", right_id="power", evidence="letter")
        for registration, expected in (("02", "rejected"), ("01", "held"), (None, "held")):
            if registration:
                data["legal_buyers"][2]["registration_id"] = registration
            else:
                del data["legal_buyers"][2]["registration_id"]
            decision = evaluate(dict(data, merge_proposals=[proposal]))
            review, = decision.pop("merge_review")
            self.assertEqual(decision, evaluate(data))
            self.assertEqual(review["status"], expected)
            self.assertEqual([row["registration_id"] for row in review["registrations"]],
                             ["01", registration])
        for proposals in ([dict(proposal, evidence=" ")], [dict(proposal, approved=True)],
                          [dict(proposal, right_id="east")], [dict(proposal, left_id="power")],
                          [proposal, proposal]):
            with self.subTest(proposals=proposals), self.assertRaises(ValueError):
                evaluate(dict(data, merge_proposals=proposals))

    def test_reconciliation_keeps_source_scope_and_skips_resolved_notices(self):
        data = panel(dict(portal_code="9", portal_tenant="a"), dict(office_id="poll"),
                     dict(portal_code="9", portal_tenant="b"), dict(portal_code="9", portal_tenant="a"),
                     dict(office_id="none", buyer_id="city"), dict(office_id="none", buyer_id="power"))
        data["reports"] = ["reconciliation", "coverage"]
        report = evaluate(data)
        self.assertEqual([g["notice_ids"] for g in report["reconciliation"]],
                         [["0", "3"], ["2"], ["4"], ["5"]])
        self.assertEqual(report["coverage"], dict(legal_buyer_ids=["city"], office_ids=["poll"]))
        for invalid in ("coverage", [None], ["extra"], [[]]):
            with self.subTest(reports=invalid), self.assertRaises(ValueError):
                evaluate(dict(data, reports=invalid))
