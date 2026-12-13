"""Behavioral tests for independent caller inputs and saved decisions."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from registry import publish_scope
from registry.cli import main, REPORT
from registry.examples import attachment, bind, fixture, panel, record, source
from registry.inventory import repository_version
from registry.model import encode
from registry.proofs import replay, verify


def checked(data):
    return data["sources"][0]["audit"]["checks"][0]


def claim(**overrides):
    return dict(dict(source_id="A", buyer="WRD", scope="route", channel="direct", event="notice"),
                **overrides)


class ScopeTests(unittest.TestCase):
    def test_state_check_does_not_cover_unmeasured_city(self):
        city = source("Local", level="municipal", buyers=["Town Hall"])
        city["audit"]["checks"] = []
        version = panel(source(), city, edition="audit-42")
        version.update(kind="supplied", tenant="east")
        version["claims"] = [claim(), claim(source_id="Local", buyer="Town Hall"), claim(scope="statewide"),
                             claim(buyer="Town Hall"), claim(channel="licensed"), claim(event="award")]
        report = publish_scope(bind(version))
        self.assertEqual(report["direct_routes"], ["A"])
        self.assertEqual(report["selected_routes"], ["A", "Local"])
        self.assertEqual([c["supported"] for c in report["claims"]], [True] + [False]*5)
        self.assertEqual(report["matrix"][1]["measurement"]["source_days"]["missed"],
                         ["2026-06-01", "2026-06-30"])
        self.assertIsNone(report["population"]["municipal_rate"])
        self.assertIsNone(report["regions"][0]["municipal_rate"])
        self.assertFalse(report["publication_allowed"] or report["fetch_allowed"] or report["live"])
        self.assertNotIn("review-desk", str(report))

    def test_unowned_source_retains_every_day_without_credit(self):
        days = ["2026-06-01", "2026-06-03", "2026-06-06"]
        city = source("City", level="municipal", days=days)
        city["owner"] = None
        city["audit"]["checks"] = city["audit"]["checks"][:1]
        city["audit"]["downtime"] = [dict(start="2026-06-03T00:00:00Z", end="2026-06-04T00:00:00Z",
                                          reference="maintenance")]
        data = panel(city, source("State", days=days[:1]))
        report = publish_scope(data)
        self.assertEqual(report["selected_routes"], ["City", "State"])
        self.assertEqual(report["direct_routes"], ["State"])
        self.assertEqual(report["source_day_totals"], dict(selected=4, checked=1, uncertain=1, missed=2))
        local = report["matrix"][0]
        self.assertEqual(local["status"], "unowned")
        self.assertEqual(local["monitored_events"], [])
        self.assertEqual(local["measurement"]["source_days"],
                         dict(selected=days, checked=[], uncertain=days[:1], missed=days[1:]))
        self.assertEqual(local["measurement"]["downtime"]["seconds"], 86400)
        self.assertNotIn("eligible", local["measurement"])
        city["audit"]["checks"] = []
        self.assertEqual(publish_scope(bind(data))["source_day_totals"],
                         dict(selected=4, checked=1, uncertain=0, missed=3))

    def test_licensed_namesakes_and_unresolved_buyers(self):
        east, west = [source(name, level="municipal", channel="licensed", buyers=["Town Council"])
                      for name in ("East", "West")]
        west["state"] = "Odisha"
        version = panel(east, west)
        unresolved = publish_scope(version)
        self.assertIsNone(unresolved["licensed_authority_count"])
        groups = unresolved["licensed_authorities"]
        self.assertEqual([a["authority_id"] for a in groups], [None, None])
        self.assertEqual([a["publishers"][0]["state"] for a in groups], ["Bihar", "Odisha"])
        for row, key in [(east, "BR-25"), (west, "OD-31")]:
            row["authorities"] = [dict(id=key, buyer="Town Council", state=row["state"],
                                       district=None, reference="council-list")]
        result = publish_scope(bind(version))
        self.assertEqual(result["licensed_authority_count"], 2)
        self.assertEqual([(a["authority_id"], a["state"]) for a in result["licensed_authorities"]],
                         [("BR-25", "Bihar"), ("OD-31", "Odisha")])
        west["authorities"][0]["id"] = "BR-25"
        with self.assertRaises(ValueError):
            publish_scope(bind(version))
        west["authorities"][0]["state"] = "Bihar"
        linked = publish_scope(bind(version))
        self.assertEqual(linked["licensed_authority_count"], 1)
        self.assertEqual([p["source_id"] for p in linked["licensed_authorities"][0]["publishers"]],
                         ["East", "West"])
        west.pop("authorities")
        partial = publish_scope(bind(version))
        self.assertIsNone(partial["licensed_authority_count"])
        self.assertEqual(len(partial["licensed_authorities"]), 2)

    def test_crosswalk_is_distinct_from_authority_review(self):
        version = fixture(12)
        for row in version["sources"]:
            row.pop("authorities")
        report = publish_scope(bind(version))
        self.assertEqual(report["overlaps"][0]["notice_units"], 1)
        self.assertIsNone(report["matrix"][0]["authorities"][0]["authority_id"])
        version["sources"][0]["state"] = "Odisha"
        with self.assertRaises(ValueError):
            publish_scope(bind(version))
        version = fixture(12)
        version["sources"][0]["authorities"][0]["id"] = "other"
        with self.assertRaises(ValueError):
            publish_scope(bind(version))

    def test_scope_digest_covers_identity_review_and_observations(self):
        for field, wrong in (("tenant", "west"), ("edition", "earlier"), ("kind", "supplied")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                publish_scope(dict(fixture(1), **{field: wrong}))
        for field, wrong in (("route", "https://town.example/list"), ("buyers", ["Water"])):
            version = fixture(2)
            version["sources"][0][field] = wrong
            with self.subTest(field=field), self.assertRaises(ValueError):
                publish_scope(version)
        version = fixture(1)
        version["sources"][0]["audit"] = version["sources"][1]["audit"]
        with self.assertRaises(ValueError):
            publish_scope(version)
        version = fixture(2)
        checked(version)["reference"] = "different-check"
        with self.assertRaises(ValueError):
            publish_scope(version)

    def test_missed_days_and_event_limit(self):
        version = fixture(5)
        checked(version)["events"] = ["award"]
        version["sources"][0]["audit"]["checks"].pop()
        version["claims"] = [claim(event="award"), claim()]
        result = publish_scope(bind(version))
        self.assertEqual(result["claims"][0]["checked_days"], ["2026-06-01"])
        self.assertFalse(result["claims"][1]["supported"])
        self.assertEqual(result["matrix"][0]["measurement"]["source_days"]["missed"], ["2026-06-30"])

    def test_access_and_attachment_validation(self):
        for change in (dict(captured=True), dict(role="CAD"), dict(access="open"), dict(buyer="Other")):
            version = fixture(17)
            checked(version)["files"][1].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                publish_scope(bind(version))
        version = fixture(17)
        checked(version)["files"].append(attachment("NIT", 1, True))
        with self.assertRaises(ValueError):
            publish_scope(bind(version))

    def test_unapproved_works_and_cosmetic_changes(self):
        version = panel(source(events=["notice", "amendment"]))
        checked(version)["records"] = [dict(record("x"), approved=False), record("y", "memo"),
                                       record("z", "corrigendum", change="layout")]
        result = publish_scope(bind(version))["matrix"][0]["measurement"]
        self.assertEqual(result["eligible"], {"notice": 0, "amendment": 0})
        self.assertEqual(result["notice_units"], 0)

    def test_explicit_overlap_only(self):
        version = fixture(12)
        checked(version)["records"][0].pop("match")
        self.assertEqual(publish_scope(bind(version))["overlaps"], [])
        version = fixture(12)
        checked(version)["records"][0]["buyer"] = "Roads"
        version["sources"][0]["buyers"] = ["Roads"]
        with self.assertRaises(ValueError):
            publish_scope(bind(version))

    def test_package_history_and_immutability(self):
        version = fixture(20)
        snapshot = deepcopy(version)
        result = publish_scope(version)
        result["definition_history"][0]["unit"] = "invalid"
        self.assertEqual(version, snapshot)
        checked(version)["records"][0].pop("package")
        with self.assertRaises(ValueError):
            publish_scope(bind(version))
        for change in (dict(id="v1"), dict(since="2026-06-04")):
            version = fixture(20)
            version["definitions"][1].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                publish_scope(bind(version))

    def test_dates_and_unverified_inventory(self):
        version = fixture(14)
        checked(version)["day"] = "2026-06-01"
        with self.assertRaises(ValueError):
            publish_scope(bind(version))
        version = fixture(19)
        outages = version["sources"][0]["audit"]["downtime"]
        outages.append(outages[0].copy())
        with self.assertRaises(ValueError):
            publish_scope(bind(version))
        version = fixture(11)
        version["sources"][0]["events"].append("notice")
        with self.assertRaises(ValueError):
            publish_scope(version)
        version = fixture(10)
        version["sources"][2]["channel"] = "direct"
        with self.assertRaises(ValueError):
            publish_scope(bind(version))

    def test_duplicate_routes_and_unsafe_fields(self):
        with self.assertRaises(ValueError):
            publish_scope(panel(source(), source()))
        for route in ("https://town.example/?token=123", "https://a:b@town.example/", "http://town.example/"):
            with self.subTest(route=route), self.assertRaises(ValueError):
                publish_scope(panel(dict(source(), route=route)))
        for field in (None, [], 1, False, "X" * 513):
            with self.subTest(field=field), self.assertRaises(ValueError):
                publish_scope(dict(panel(), tenant=field))
        with self.assertRaises(ValueError):
            publish_scope(dict(panel(), unsupported=True))

    def test_directory_and_archive_never_become_monitored(self):
        data = repository_version()
        report = publish_scope(data)
        self.assertEqual(len(report["matrix"]), 127)
        self.assertEqual(len({entry["host"] for entry in report["matrix"]}), 125)
        self.assertTrue(all(entry["measurement"] is None for entry in report["matrix"]))
        self.assertEqual(report["monitored_routes"], 0)
        self.assertIsNone(report["observation_window"])
        self.assertIsNone(report["population"]["municipal_rate"])
        self.assertEqual([report["directory_review"][k] for k in ("grants", "scheduled", "mirrored")], [0]*3)
        old = report["archive"]
        self.assertEqual((old["sourceCount"], old["buyerCount"], old["recordCount"]), (8, 10, 18))
        self.assertIsNone(old["authorityCount"])
        dumka, = [r for r in old["rows"] if r["sourceId"] == "dumka"]
        self.assertEqual((dumka["retainedCount"], len(dumka["records"]), dumka["httpStatus"]), (7, 1, 503))
        with self.assertRaises(ValueError):
            publish_scope(dict(data, tenant="other"))


class CommandTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def run_cli(self, *args):
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            return main(["registry", "publish-scope", *map(str, args)])

    def test_all_saved_reports_replay(self):
        self.assertEqual(self.run_cli("--case", "all", "--out", self.folder), 0)
        self.assertEqual(len(list(self.folder.rglob("*.json"))), 26)
        for n in range(1, 27):
            name = f"P091.{n:02}"
            path = self.folder / name / REPORT
            report = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(report["case"], name)
            self.assertEqual(report["pocket"], f"C091.{n-(n>9):02}")
            self.assertEqual(report["input_sha256"], sha256(encode(report["fixture"])).hexdigest())
            self.assertEqual(encode(report["decision"]), encode(replay(report["fixture"])))
            verify(n, report["decision"])

    def test_input_and_no_replace(self):
        path = self.folder / "input.json"
        data = fixture(16)
        path.write_bytes(encode(data))
        args = ("--input", path, "--out", self.folder / "output")
        self.assertEqual(self.run_cli(*args), 0)
        output = self.folder / "output" / REPORT
        original = output.read_bytes()
        self.assertEqual(json.loads(original), publish_scope(data))
        path.write_bytes(encode(fixture(15)))
        self.assertEqual(self.run_cli(*args), 1)
        self.assertEqual(output.read_bytes(), original)
        link = self.folder / "link"
        link.symlink_to(self.folder)
        self.assertEqual(self.run_cli("--input", path, "--out", link / "outside"), 1)
        for bad in (b'{"kind":"inventory","kind":"supplied"}', b" " * 1_048_577):
            path.write_bytes(bad)
            self.assertEqual(self.run_cli("--input", path, "--out", self.folder), 1)
        self.assertFalse((self.folder / REPORT).exists())


if __name__ == "__main__":
    unittest.main()
