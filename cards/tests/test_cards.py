from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cards import render_card, render_budget
from cards.cli import CASES, REPORT, main
from cards.model import landing
from cards.proofs import fixture, prove, replay


def project(n=1):
    return fixture(n)["projections"][0]


class Cards(unittest.TestCase):
    def test_public_archive(self):
        data = Path(__file__).parents[2] / "data/sample.json"
        archive = json.loads(data.read_bytes())
        for tender in archive:
            for unit in tender["lots"]:
                card = render_card(dict(tender=tender, lot=unit["id"]))
                self.assertEqual(card["scope"]["lot"], unit["id"])
                self.assertEqual(card["scope"]["tenant"], "archive")
                self.assertEqual(card["checked_at"], tender["checked"])
                self.assertNotIn("mirrored", card["documents"])
                if unit.get("estimate") is None:
                    self.assertEqual(card["estimate"], "Undisclosed")
        card = render_card(dict(tender=archive[0], lot="02"))
        self.assertEqual(card["change"], "13 June 2026 corrigendum")
        self.assertEqual(card["estimate"], "₹13,61,62,606")
        self.assertTrue(card["source"].endswith("#page=1"))

    def test_rendering_is_detached_and_escaped(self):
        req = project()
        req["tender"]["title"] = '<a href="https://other.example">नाली</a>'
        req["tender"]["division"] = "<script>alert(1)</script>"
        req["filters"] = dict(q='"><img onerror="bad">')
        saved = json.loads(json.dumps(req))
        view = render_card(req)
        self.assertIn("&lt;a href=", view["html"])
        self.assertNotIn("<script", view["html"])
        self.assertNotIn("<img", view["controls"])
        self.assertEqual(saved, req)

    def test_emd_zero_and_time_precision(self):
        req = project()
        unit = req["tender"]["lots"][0]
        unit.update(emdPercent=0, deadline="2026-11-30", submissionStart="2026-11-12T00:01",
                    submissionStartEvidence=dict(url="https://board.example/44.pdf", label="Schedule"))
        self.assertEqual(render_card(req)["emd"], "0% of tender value")
        unit.update(emd=0, estimate=0)
        view = render_card(req)
        self.assertEqual(view["emd"], "₹0")
        self.assertEqual(view["close"], "2026-11-30")
        self.assertEqual(view["start"], "2026-11-12 00:01 IST")
        self.assertEqual(view["issued"], "Unconfirmed")
        del unit["submissionStartEvidence"]
        with self.assertRaises(ValueError):
            render_card(req)

    def test_refresh_scope_and_midnight(self):
        req = project()
        t = req["tender"]
        t["checked"] = "2026-11-12T18:30:00Z"
        req.update(as_of="2026-11-12T19:00:00Z", max_age_minutes=30)
        self.assertEqual(render_card(req)["status"], "Archived")
        req["failed_refresh"] = dict(buyer=t["buyer"], source=t["source"], checked=t["checked"],
                                     attempt="2026-11-12T18:55:00Z")
        card = render_card(req)
        self.assertEqual(card["status"], "Refresh failed · Last known record")
        for limit in (None, 31, 30, 29):
            modified = dict(req)
            if limit is None:
                del modified["max_age_minutes"]
            else:
                modified["max_age_minutes"] = limit
            expected = "Stale listing" if limit == 29 else "Last known record"
            self.assertEqual(render_card(modified)["status"], "Refresh failed · " + expected)
        self.assertIn("2026-11-13 00:00 IST", card["html"])
        req["failed_refresh"]["buyer"] = "Different"
        with self.assertRaises(ValueError):
            render_card(req)
        del req["failed_refresh"]
        t["checked"] = "2026-11-12T18:29:59Z"
        self.assertIn("2026-11-12 23:59 IST", render_card(req)["html"])

    def test_a_lot_with_no_file_says_none_is_attached(self):  # L10.17
        req = project()
        unit = req["tender"]["lots"][0]
        unit.update(evidence=[], changes=[])
        unit.pop("submissionStartEvidence", None)
        unit.pop("status", None)
        self.assertEqual(render_card(req)["documents"], "No file attached")

    def test_a_state_only_lot_names_just_the_state(self):  # L10.20
        req = project()
        unit = req["tender"]["lots"][0]
        for key in ("city", "district", "workDistricts"):
            unit.pop(key, None)
        unit["state"] = "Bihar"
        view = render_card(req)
        self.assertEqual(view["worksite"], "Bihar")
        unit.pop("state")
        self.assertEqual(render_card(req)["worksite"], "Location not published")

    def test_locations_and_lot_isolation(self):
        req = project()
        unit = req["tender"]["lots"][0]
        self.assertFalse(any("city" in p for p in render_card(req)["worksite_routes"]))
        unit.update(city="Exact City")
        view = render_card(req)
        self.assertEqual(landing([view], "/worksites/in-br/city/Exact%20City")["items"], [view["canonical"]])
        self.assertEqual(landing([view], "/worksites/in-mh/city/Exact%20City")["status"], 404)
        for lot in ("b/04", "B", "Missing"):
            with self.assertRaises(ValueError):
                render_card(dict(req, lot=lot))

    def test_conflicting_or_unbound_fields(self):
        for patch in (dict(deadline="2026-11-24T11:00"), dict(estimate=True), dict(status="cancelled"),
                      dict(emdPercent=101), dict(emd=-1), dict(timeZone="UTC")):
            req = project(26)
            req["tender"]["lots"][0].update(patch)
            with self.assertRaises(ValueError):
                render_card(req)
        for url in ("javascript:alert(1)", "https://a:b@board.example/x", "https://board.example/login",
                    "https://board.example/a?token=secret"):
            req = project()
            req["tender"]["source"] = url
            with self.assertRaises(ValueError):
                render_card(req)
        with self.assertRaises(ValueError):
            render_card(dict(project(), cursor="a" * 9000))

    def test_budget_needs_paint_timing_and_profile(self):
        sample = project(25)["measurement"]
        for patch in (dict(latency_ms=25), dict(paint_ms=0), dict(paint_ms=None), dict(http=200)):
            with self.assertRaises(ValueError):
                render_budget(dict(sample, **patch))
        self.assertEqual(render_budget(dict(sample, budget_ms=1630))["result"], "within_budget")
        self.assertEqual(render_budget(dict(sample, budget_ms=1629))["result"], "over_budget")

    def test_cases_serialize_and_repeat(self):
        self.assertEqual(CASES["C076.07"], (7, 8))
        self.assertEqual(CASES["C076.25"], (26,))
        with TemporaryDirectory() as folder:
            for n in range(1, 27):
                record = prove(n)
                path = Path(folder) / record["case"]
                path.write_text(json.dumps(record, sort_keys=True, ensure_ascii=False), encoding="utf-8")
                saved = json.loads(path.read_bytes())
                self.assertEqual(replay(saved["fixture"]), saved["decision"])
                self.assertEqual(record["pocket"], f"C076.{n - (n > 7):02}")

    def test_private_cli_never_overwrites(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            path = Path(folder) / "test.json"
            out = Path(folder) / "out"
            argv = ["cards", "render-card", "--input", str(path), "--out", str(out)]
            path.write_text('{"tender":1,"tender":2}')
            self.assertEqual(main(argv), 1)
            path.write_text(json.dumps(project()))
            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertEqual(sorted(pool.map(main, (argv, argv))), [0, 1])
            self.assertEqual(json.loads((out / REPORT).read_bytes()), render_card(project()))
            self.assertEqual((out / REPORT).stat().st_mode & 0o777, 0o600)
            self.assertEqual(main(argv), 1)
