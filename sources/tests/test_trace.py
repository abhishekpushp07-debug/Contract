import json
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from sources import evaluate, trace


BIHAR = "bsbccl-nit04-2026"
ACADEMIC = "nlsiu-academic-2025"
WALKWAY = "nlsiu-walkway-2023"


class TestArchivedTraces(unittest.TestCase):
    def test_replay_and_loss(self):
        report = trace.run()
        self.assertEqual(json.loads(json.dumps(report)), trace.run())
        self.assertEqual(report["result"], "pass")
        self.assertTrue(report["mutation_detected"])
        before = {row["id"]: row for row in report["traces"]}
        self.assertEqual(set(before), {BIHAR, ACADEMIC, WALKWAY})
        control = report["without_amendment"]
        self.assertFalse(control["complete"])
        after = {row["id"]: row for row in control["traces"]}
        self.assertEqual(after[BIHAR]["missing"], ["amendment"])
        self.assertEqual(after[BIHAR]["steps"], before[BIHAR]["steps"][:2])
        self.assertEqual(control["lost_citations"], [change["url"]
                         for change in before[BIHAR]["citations"]["changes"]])
        for key in (ACADEMIC, WALKWAY):
            self.assertTrue(after[key]["complete"])
            self.assertEqual(before[key]["steps"], after[key]["steps"])

    def test_group_scope_and_page_evidence(self):
        row = next(t for t in trace.run()["traces"] if t["id"] == BIHAR)
        data = row["citations"]
        self.assertEqual(data["issuedOn"], "2026-04-30")
        self.assertEqual(data["destination"], "Bihar eProc2")
        self.assertIn("eProc2", row["steps"][1]["evidence"]["source"])
        self.assertTrue(data["instructionsUrl"].endswith("/04052026130035.pdf#page=2"))
        self.assertEqual([(change["issuedOn"], change["lot"], change["to"],
                           change["url"].split("/")[-1]) for change in data["changes"]], [
            ("2026-05-26", "02", "2026-06-15T15:00", "27052026120705.pdf#page=1"),
            ("2026-06-13", "02", "2026-06-22T15:00", "13062026115809.pdf#page=1"),
        ])
        self.assertEqual({lot["lot"]: lot["archived_submission_ist"] for lot in row["lots"]},
                         {"01": "2026-06-10T15:00", "02": "2026-06-22T15:00"})

    def test_same_page_roles_are_preserved(self):
        examples = {t["id"]: t for t in trace.run()["traces"]}
        for key, page, deadline in [(ACADEMIC, 2, "2025-03-28T17:00"), (WALKWAY, 1, "2023-02-09T17:00")]:
            start, instructions, amendment = examples[key]["steps"]
            self.assertEqual(start["url"], amendment["url"])
            self.assertNotEqual(start["channel"], amendment["channel"])
            self.assertEqual(instructions["evidence"]["page"], page)
            self.assertEqual(examples[key]["lots"][0]["archived_submission_ist"], deadline)

    def test_only_cited_official_urls(self):
        _, routes = trace._load()
        for key, route in routes.items():
            urls = [route["noticeUrl"], route["instructionsUrl"], route["amendmentUrl"]]
            urls += [change["url"] for change in route["changes"]]
            for url in urls:
                parts = urlsplit(url)
                self.assertEqual(parts.scheme, "https")
                self.assertEqual(parts.netloc, "bsbccl.bihar.gov.in" if key == BIHAR else "www.nls.ac.in")
                self.assertIn(parts.query, ("", "TenderD=NewTenderDetails.aspx", "Cor=NewCorrigendumInfo.aspx"))
                self.assertIn(parts.fragment, ("", "page=1", "page=2"))

    def test_either_correction_must_be_present(self):
        for position in (0, 1):
            sample, routes = trace._load()
            routes[BIHAR]["changes"].pop(position)
            with self.assertRaisesRegex(ValueError, "Missing or extra correction"):
                trace._panel(sample, routes)

    def test_wrong_lot_link_or_time_rejected(self):
        for field, value in [("lot", "01"), ("url", "https://wrong.example/"),
                             ("from", "2026-06-10T15:00"), ("issuedOn", "2026-05-20")]:
            sample, routes = trace._load()
            routes[BIHAR]["changes"][1][field] = value
            with self.assertRaises(ValueError):
                trace._panel(sample, routes)

    def test_other_notice_from_same_buyer_cannot_supply_instructions(self):
        panel = trace._panel(*trace._load())
        notices = {row["id"]: row for row in panel["notices"]}
        notices[WALKWAY]["submission"] = notices[ACADEMIC]["submission"]
        result = evaluate(panel)
        affected = next(row for row in result["traces"] if row["id"] == WALKWAY)
        self.assertEqual(affected["missing"], ["submission"])

    def test_ignoring_removal_fails_phase_check(self):
        intact = evaluate(trace._panel(*trace._load()))
        with patch.object(trace, "evaluate", return_value=intact):
            with self.assertRaisesRegex(ValueError, "Loss of the separate amendment channel"):
                trace.run()
