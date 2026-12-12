"""Exercise unseen source evidence, dated context and lot boundaries."""
from base64 import b64decode, b64encode
from copy import deepcopy
from pathlib import Path
import json
from unittest import TestCase

from site_roles import resolve, select
from site_roles.fixtures import feature, fixture, panel, region, unit, web_detail


def selected(report, **query):
    ids = select(report, query)
    return [r["lot"] for r in report["assertions"] if r["id"] in ids]


def replace_text(page, old, new):
    capture = page["capture"]
    body = b64decode(capture["body_b64"]).decode()
    assert old in body
    capture["body_b64"] = b64encode(body.replace(old, new).encode()).decode()


class SourceTests(TestCase):
    def test_scope_and_function(self):
        data = panel(unit("7", sites=["Motihari"], meeting_venue="City Patna"),
                     unit("07", sites=["City Patna"], consignee_address="Motihari"),
                     unit("3", buyer_office="Motihari", contact_address="City Patna",
                          submission_address="Motihari", section="Motihari"))
        saved = deepcopy(data)
        report = resolve(data)
        self.assertEqual(data, saved)
        self.assertEqual(selected(report, role="worksite", place="MOT"), ["7"])
        self.assertEqual(selected(report, role="delivery", place="MOT"), ["07"])
        self.assertEqual(selected(report, role="worksite", lot="07", place="MOT"), [])
        self.assertEqual(selected(report, role="worksite", place="BR"), ["7", "07"])
        self.assertEqual(selected(report, role="meeting"), ["7"])
        self.assertEqual(selected(report, role="contact"), ["3"])
        self.assertEqual(selected(report, role="submission"), ["3"])
        self.assertEqual(selected(report, role="buyer_office"), ["3"])
        self.assertEqual(report["warnings"][0]["raw"], "Motihari")
        self.assertFalse(any(report[k] for k in ("fetch_allowed", "download_allowed", "publication_allowed")))
        for query in [dict(role="anything"), dict(role="delivery", lot="007"), dict(role="contact", site="MOT")]:
            with self.assertRaises(ValueError):
                select(report, query)

    def test_detail_addresses(self):
        data = panel(unit())
        page = web_detail(data, "District Gaya")
        replace_text(page, "</table>", """<tr><th>Pre-bid venue</th><td>Motihari</td></tr>
            <tr><th>Delivery Address</th><td>City Patna</td></tr></table>""")
        data["details"] = [page]
        report = resolve(data)
        self.assertEqual(selected(report, role="worksite", place="PAT"), [])
        self.assertEqual(selected(report, role="delivery", place="PAT"), ["01"])
        self.assertEqual(selected(report, role="meeting", place="MOT"), ["01"])
        for row in report["assertions"]:
            self.assertEqual(row["evidence"]["sha256"], report["details"]["01"]["source"]["sha256"])
            self.assertEqual(row["evidence"]["cell"]["column"], 2)

    def test_unbound_detail_rejected(self):
        for old, new in [("CIV/043", "CIV/43"), ("VX-58", "VX-85"), (">01<", ">1<"),
                         ("1 April", "3 April"), ("Darbhanga", "Login")]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                data = fixture(1)
                replace_text(data["details"][0], old, new)
                resolve(data)
        data = fixture(1)
        data["details"][0]["request"]["tenant"] = "west"
        with self.assertRaises(ValueError):
            resolve(data)

    def test_issuer_scope_and_access(self):
        for key, value in (("selector", "other"), ("source_key", "wrong"), ("reference", "CIV/43")):
            data = fixture(3)
            data["invitation"]["events"][0]["scope"][key] = value
            with self.assertRaises(ValueError):
                resolve(data)
        data = fixture(6)
        data["invitation"]["events"][0]["evidence"]["access"] = "login"
        with self.assertRaises(ValueError):
            resolve(data)

    def test_current_source_per_field_and_withdrawal(self):
        data = panel(unit(sites=["Delhi"], meeting_venue="Motihari"), unit("02", sites=["District Gaya"]))
        events = data["invitation"]["events"]
        old = events[0]
        events.append(dict(id="move", predecessor="issue", issued_on="2026-04-02", scope=old["scope"],
                           targets=["01", "02"], evidence=dict(old["evidence"], sha256="a" * 64),
                           revise=[dict(lot="01", predecessor="issue", citation="Correction 4",
                                        before={"worksites": ["Delhi"]}, after={"worksites": ["Bihar"]}),
                                   dict(lot="02", predecessor="issue", citation="Correction 5",
                                        before={"status": "active"}, after={"status": "withdrawn"})]))
        report = resolve(data)
        self.assertEqual([r["evidence"]["event"] for r in report["assertions"]], ["move", "issue", "issue"])
        self.assertEqual(selected(report, role="worksite"), ["01"])
        self.assertEqual(selected(report, role="worksite", place="DL"), [])
        self.assertEqual(report["warnings"][0]["code"], "withdrawn")

    def test_same_site_conflict_only(self):
        data = panel(unit(sites=["District Gaya"], work_district="Darbhanga", consignee_address="Delhi"),
                     unit("02", sites=["City Patna"], work_district="Patna"))
        report = resolve(data)
        self.assertEqual(selected(report, role="worksite", place="PAT"), ["02"])
        self.assertEqual(selected(report, role="worksite", lot="01"), [])
        self.assertEqual(selected(report, role="delivery"), ["01"])
        self.assertEqual([r["place"]["district"] for r in report["assertions"] if r["status"] == "conflict"],
                         ["GY", "DB"])

    def test_inference_and_ambiguous_list(self):
        data = panel(unit(title="Repairs at Motihari"), unit("2", sites=["Gaya", "Delhi"]),
                     unit("3", sites=["Gaya", "Delhi"], work_district="Gaya"))
        report = resolve(data)
        self.assertEqual(selected(report, role="worksite"), ["2", "2"])
        self.assertEqual(report["assertions"][0]["confidence"], "inferred")
        self.assertEqual(report["assertions"][-1]["status"], "unaligned_sites")


class PlaceTests(TestCase):
    def test_building_and_airport_in_one_notice(self):
        data = panel(unit(sites=["Hill House in New Delhi"]),
                     unit("02", sites=["Hill Airport"], buyer_office="Delhi"),
                     unit("03", sites=["Hill House, District Gaya"]),
                     unit("04", sites=["Hill House Annex"]))
        data["directory"]["regions"].append(region("H", "city", "Hill", "GY"))
        data["features"] = [feature("airport", "Hill Airport", "H"), feature("building", "Hill House", "NEW")]
        report = resolve(data)
        self.assertEqual(selected(report, role="worksite", place="DL"), ["01"])
        self.assertEqual(selected(report, role="worksite", place="BR"), ["02"])
        self.assertEqual(selected(report, role="worksite", place="H"), ["02"])
        self.assertEqual([r["status"] for r in report["assertions"][-2:]], ["context_conflict", "unmapped"])

    def test_ambiguous_unknown_and_unverified(self):
        data = panel(unit(sites=["Patna", "Nowhere", "Motihari", "Gaya"]))
        data["directory"]["regions"][0]["verified"] = False
        report = resolve(data)
        self.assertEqual(report["matches"], [])
        ambiguous, missing, city, district = report["assertions"]
        self.assertEqual({c["kind"] for c in ambiguous["candidates"]}, {"district", "city"})
        self.assertEqual([r["status"] for r in (missing, city, district)], ["unmapped", "unverified", "unverified"])

    def test_station_requires_active_verified_register(self):
        for setting in [dict(verified=False), dict(end="2026-03-31"), dict(start="2026-04-02")]:
            data = fixture(8)
            data["features"][0].update(setting)
            self.assertEqual(resolve(data)["matches"], [])
        data = fixture(8)
        data["features"].append(feature("station", "P7", "MOT"))
        result = resolve(data)["assertions"][1]
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(len(result["candidates"]), 2)

    def test_level_word_in_building_name_and_explicit_role(self):
        data = panel(unit(sites=["City Hall"]))
        data["features"] = [feature("building", "City Hall", "NEW")]
        self.assertEqual(selected(resolve(data), role="worksite", place="NEW"), ["01"])
        data["directory"]["regions"].append(region("X", "city", "Hall", "GY"))
        self.assertEqual(resolve(data)["assertions"][0]["status"], "ambiguous")
        data = panel(unit())
        data["features"] = [feature("building", "Park", "NEW")]
        page = web_detail(data, " Park ")
        replace_text(page, "Work Location", "Railway Station Code")
        data["details"] = [page]
        self.assertEqual(resolve(data)["matches"], [])

    def test_ward_and_block_scope(self):
        data = panel(unit(sites=["Ward 52", "Ward 52, Municipality Shanti", "Block Green",
                                 "Block Green, State Bihar", "Block Green, District Gaya"]))
        data["directory"]["regions"].extend([region("MU", "municipality", "Shanti", "GY"),
                                              region("W", "ward", "Ward 52", "MU")])
        data["features"] = [feature("block", "Green", "GY")]
        self.assertEqual([r["status"] for r in resolve(data)["assertions"]],
                         ["local_body_required", "verified", "district_required", "district_required", "verified"])

    def test_no_unsupported_code(self):
        for setting in [dict(approved=False), dict(end="2026-03-31"), dict(start="2026-04-02")]:
            data = fixture(15)
            data["lgd"][0].update(setting)
            self.assertNotIn("lgd", resolve(data)["assertions"][0]["place"])
        data = fixture(15)
        data["lgd"].append(dict(data["lgd"][0], target="DB"))
        result = resolve(data)
        self.assertNotIn("lgd", result["assertions"][0]["place"])
        self.assertEqual(result["warnings"][0]["code"], "lgd_review")

    def test_boundary_inclusive(self):
        data = fixture(16)
        for stamp, expected in (("2026-04-30", "DB"), ("2026-05-01", "GY")):
            data["invitation"]["events"][0]["issued_on"] = stamp
            self.assertEqual(resolve(data)["assertions"][0]["place"]["district"], expected)

    def test_corridor_not_two_independent_matches(self):
        report = resolve(fixture(18))
        for target in ("GY", "DB", "BR"):
            self.assertEqual(selected(report, role="worksite", place=target), ["01"])
        for route in ("Delhi -> Nowhere", "Motihari -> Motihari", "Gaya -> Gaya -> Motihari"):
            self.assertFalse(resolve(panel(unit(road_corridor=route)))["matches"])

    def test_real_directory_day_and_no_city_guess(self):
        data = panel(unit(sites=["District दरभंगा"]))
        source = Path(__file__).resolve().parents[2] / "geo" / "data" / "directory.json"
        data["directory"] = json.loads(source.read_text(encoding="utf-8"))
        data["invitation"]["events"][0]["issued_on"] = data["directory"]["snapshot"]
        report = resolve(data)
        self.assertEqual(selected(report, role="worksite", place="IN-BR-DARBHANGA"), ["01"])
        self.assertIsNone(report["assertions"][0]["place"]["city"])

    def test_audit_population(self):
        data = panel(unit(sites=["City Patna"]), unit("02", sites=["Motihari"]))
        data["query"] = dict(role="delivery")
        self.assertIsNone(resolve(data)["audit"]["precision"])
        data["adjudications"] = [dict(lot="01", city="MOT", citation="Review 1"),
                                 dict(lot="02", city="MOT", citation="Review 2")]
        self.assertEqual(resolve(data)["audit"]["precision"], 0.5)
        for bad in (dict(lot="01"), dict(lot="03"), dict(city="BR")):
            changed = deepcopy(data)
            changed["adjudications"][1].update(bad)
            with self.assertRaises(ValueError):
                resolve(changed)
