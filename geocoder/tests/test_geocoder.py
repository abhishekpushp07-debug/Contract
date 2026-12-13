"""Caller checks on independent claims, linked history and private report handling."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from stat import S_IMODE
from tempfile import TemporaryDirectory
import unittest

from geocoder import assign_locations
from geocoder.cli import CASES, REPORT, main
from geocoder.examples import (BR, D_CITY, DB, G_CITY, GY, P_CITY,
                               PT, SH, area, atlas, page, panel, query, receipt, unit)
from identity.model import encode


def matches(data, *queries):
    result = assign_locations(dict(data, queries=list(queries)))
    return [r["lots"] for r in result["results"]]


class Geography(unittest.TestCase):
    def test_nit_04_lots_from_local_catalogue(self):
        sample = Path(__file__).resolve().parents[2] / "data/sample.json"
        tender, = [r for r in json.loads(sample.read_bytes()) if r["id"] == "bsbccl-nit04-2026"]
        units, pages = [], []
        for lot in tender["lots"]:
            label = lot["id"]
            row = unit(label, title=lot["title"], work_district=lot["district"])
            row.update(label="Work " + label, citation=lot["evidence"][0]["note"])
            units.append(row)
            pages.append(page("work_district", lot["district"], 1, label))
        data = panel(*units, reference=tender["reference"], tenant="bihar",
                     buyer="bsbccl", title=tender["title"])
        data.update(pages=pages, queries=[query(DB), query(D_CITY), query(SH)])
        result = assign_locations(data)
        self.assertEqual(result["scope"]["reference"], "NIT-04/2026-27")
        self.assertEqual([r["lots"] for r in result["results"]], [["01"], [], ["02"]])
        self.assertEqual([r["city"] for r in result["locations"]], [None, None])
        self.assertEqual([r["evidence"]["page"] for r in result["assertions"]], [1, 1])

    def test_preserve_lot_codes_and_evidence(self):
        data = panel(unit("007", buyer_office="City Patna", work_location="City Gaya"),
                     unit("7", consignee_address="District Gaya"))
        before = deepcopy(data)
        self.assertEqual(matches(data, query(GY), query(P_CITY), query(P_CITY, "issuer"),
                                 dict(query(GY), lot="7"), query(G_CITY)), [
                                     ["007", "7"], [], ["007"], ["7"], ["007"]])
        result = assign_locations(data)
        self.assertFalse(any(result[k] for k in ("publication_allowed", "download_allowed",
                                                  "alerts_sent", "fetch_allowed")))
        self.assertEqual(result["profile"]["tenant"], "east")
        self.assertEqual(result["atlas"]["release"], "edition-1")
        self.assertEqual(result["assertions"][0]["evidence"]["revision_id"],
                         result["lots"][0]["history"][0]["revision_id"])
        result["lots"][0]["history"].clear()
        self.assertEqual(data, before)

    def test_no_downward_or_keyword_inference(self):
        data = panel(unit("A", sites=["State Bihar"]), unit("B", sites=["District Gaya"]),
                     unit("C", sites=["Gaya Complex in Patna"]),
                     unit("D", sites=["Darbhanga"]), unit("E", bidder_scope="All India"))
        self.assertEqual(matches(data, query(BR), query(GY), query(G_CITY), query(PT), query(DB)),
                         [["A", "B"], ["B"], [], [], []])
        self.assertEqual([r["reason"] for r in assign_locations(data)["review"]], ["unmapped", "ambiguous"])

    def test_new_place_and_original_issue_date(self):
        data = panel(unit(sites=["Town Hillford"]))
        place = BR + "/town:H"
        data["atlas"]["releases"][0]["records"].extend([
            area(place, "Hillford", PT, end="2026-04-01"),
            dict(area(place, "Hillford", SH), start="2026-04-02")])
        self.assertEqual(matches(data, query(PT), query(SH)), [["01"], []])
        data["invitation"]["events"][0]["issued_on"] = "2026-04-02"
        self.assertEqual(matches(data, query(PT), query(SH)), [[], ["01"]])

    def test_edition_change_affects_claim_only_after_review(self):
        data = panel(unit(sites=["City Patna"]))
        first = data["atlas"]["releases"][0]
        latest = deepcopy(first)
        latest.update(id="edition-2", published="2026-03-08", downloaded="2026-03-08")
        city, = [r for r in latest["records"] if r["key"] == P_CITY]
        city.update(parent=SH)
        data["atlas"]["releases"].append(latest)
        result = assign_locations(data)
        self.assertEqual(result["locations"], [])
        self.assertEqual(result["readings"][0]["lookup"]["withheld"][0]["reason"], "boundary_review")
        data["atlas"]["pin"] = first["id"]
        self.assertEqual(matches(data, query(PT), query(SH)), [["01"], []])
        del data["atlas"]["pin"]
        city.update(boundary_review="review-22")
        self.assertEqual(matches(data, query(PT), query(SH)), [[], ["01"]])

    def test_scoped_villages(self):
        data = panel(unit("A", sites=["Village Rampur, District Gaya"]),
                     unit("B", sites=["Village Rampur, District Darbhanga"]),
                     unit("C", sites=["Village Rampur"]), unit("D", sites=["Block Baheri"]))
        self.assertEqual(matches(data, query(GY), query(DB), query(D_CITY)), [["A"], ["B"], []])
        decision = assign_locations(data)
        self.assertEqual([r["reason"] for r in decision["review"]], ["ambiguous", "district_required"])
        self.assertEqual(len(decision["readings"][2]["lookup"]["candidates"]), 2)

    def test_corridor_both_ends_and_no_partial_match(self):
        data = panel(unit("A", road_corridor="City Gaya -> City Patna"),
                     unit("B", road_corridor="City Patna -> Unknown"),
                     unit("C", road_corridor="City Patna -> City Patna"))
        self.assertEqual(matches(data, query(PT), query(GY)), [["A"], ["A"]])
        data["atlas"]["releases"][0]["records"].append(area(BR + "/village:GY", "Gaya", SH))
        self.assertEqual(matches(data, query(PT)), [["A"]])
        data["invitation"]["events"][0]["add"][0]["extra"]["road_corridor"] = "New Delhi -> City Patna"
        data["atlas"]["releases"][0]["records"].append(area(BR + "/village:ND", "New Delhi", SH))
        self.assertEqual(matches(data, query(PT)), [[]])

    def test_district_qualified_rural_route_in_both_directions(self):
        north, south = BR + "/village:N", BR + "/village:S"
        start = "Village Twin Falls, District Darbhanga"
        end = "Village Twin Falls, District Saharsa"
        forward, reverse = start + " -> " + end, end + " -> " + start
        data = panel(unit("A", road_corridor=forward), unit("B", road_corridor=reverse),
                     unit("C", road_corridor="City Patna -> " + start))
        data["atlas"]["releases"][0]["records"].extend([
            area(north, "Twin Falls", DB), area(south, "Twin Falls", SH)])
        data["pages"] = [page("road_corridor", forward, 8, "A")]
        decision = assign_locations(data)
        self.assertEqual([(r["lot"], r["endpoint"], r["key"]) for r in decision["locations"]], [
            ("A", "start", north), ("A", "end", south), ("B", "start", south), ("B", "end", north),
            ("C", "start", P_CITY), ("C", "end", north)])
        self.assertEqual(decision["review"], [])
        self.assertEqual(decision["assertions"][0]["evidence"]["page"], 8)
        self.assertEqual(matches(data, query(DB), query(SH), query(D_CITY), query(south)),
                         [["A", "B", "C"], ["A", "B"], [], ["A", "B"]])

    def test_invalid_rural_route_cannot_match_even_one_end(self):
        start = "Village Rampur, District Darbhanga"
        end = "Village Rampur, District Gaya"
        data = panel(unit("1", road_corridor=start + " -> Village Rampur"),
                     unit("2", road_corridor=start + " -> Village Rampur, District Saharsa"),
                     unit("3", road_corridor=start + " -> " + start),
                     unit("4", road_corridor=start + " to " + end),
                     unit("5", road_corridor=start + " -> " + end + " -> City Patna"),
                     unit("6", road_corridor="Block Baheri -> " + end),
                     unit("7", road_corridor=start + " -> City Patna, District Gaya"))
        result = assign_locations(data)
        self.assertEqual(result["locations"], [])
        self.assertEqual({(r["lot"], r["reason"]) for r in result["review"]},
                         {(str(i), "invalid_route" if i in (4, 5) else "uncertain_route") for i in range(1, 8)})

    def test_dated_or_ambiguous_endpoint_blocks_route(self):
        route = "Village Rampur, District Darbhanga -> Village Rampur, District Gaya"
        for change in ("expired", "unverified", "homonym", "unreviewed_parent"):
            with self.subTest(change=change):
                data = panel(unit(road_corridor=route))
                records = data["atlas"]["releases"][0]["records"]
                first, = [r for r in records if r["key"] == BR + "/village:01"]
                if change == "expired":
                    first.update(end="2026-03-31")
                elif change == "unverified":
                    first.update(verified=False)
                elif change == "homonym":
                    records.append(area(BR + "/village:03", "Rampur", DB))
                else:
                    next(r for r in records if r["key"] == DB).update(verified=False)
                decision = assign_locations(data)
                self.assertEqual([r["reason"] for r in decision["review"]], ["uncertain_route"] * 2)
                self.assertEqual(matches(data, query(GY), query(DB)), [[], []])

    def test_late_conflicting_hint_cannot_leave_half_a_route(self):
        route = "Village Rampur, District Darbhanga -> Village Rampur, District Gaya"
        for hint in (dict(title="Road at District Darbhanga"), dict(boq_site="District Saharsa"),
                     dict(work_district="Patna")):
            with self.subTest(hint=hint):
                data = panel(unit(road_corridor=route, **hint))
                result = assign_locations(data)
                self.assertEqual(result["locations"], [])
                self.assertEqual([r["endpoint"] for r in result["review"]
                                  if r["reason"] == "uncertain_route"], ["start", "end"])

    def test_hint_contradiction_and_withdrawal_do_not_cross_lots(self):
        data = panel(unit("A", sites=["City Patna"], boq_site="District Saharsa"),
                     unit("B", sites=["City Patna"]), dict(unit("C", sites=["City Patna"]), status="withdrawn"))
        self.assertEqual(matches(data, query(PT), query(SH)), [["B"], []])
        result = assign_locations(data)
        self.assertEqual([r["lot"] for r in result["review"]], ["A", "A"])
        self.assertTrue(any(r.get("code") == "withdrawn" for r in result["warnings"]))

    def test_confirming_and_contradicting_postal_links(self):
        data = panel(unit("A", work_location="City Patna", work_pin="800001"),
                     unit("B", work_pin="800001"), unit("C", work_location="City Gaya", work_pin="800001"))
        data["pins"] = [dict(pin="800001", target=P_CITY, start="2024-01-01",
                            verified=True, evidence="Postal review")]
        self.assertEqual(matches(data, query(P_CITY), query(G_CITY)), [["A"], []])
        self.assertEqual({r["reason"] for r in assign_locations(data)["review"]},
                         {"pin_contradiction", "unbound_support"})
        data["pins"][0].update(end="2025-12-31")
        self.assertEqual(matches(data, query(P_CITY)), [[]])

    def test_key_is_corroboration_only(self):
        data = panel(unit("1", work_location="City Patna", work_key=G_CITY), unit("2", work_key=P_CITY))
        self.assertEqual(assign_locations(data)["locations"], [])
        self.assertEqual([w["code"] for w in assign_locations(data)["warnings"] if "contradiction" in w["code"]],
                         ["code_contradiction"])

    def test_additive_and_replacement_versions(self):
        data = panel(unit(sites=["District Gaya"]))
        events = data["invitation"]["events"]
        for i, (old, new) in enumerate([(["District Gaya"], ["District Gaya", "District Saharsa"]),
                                        (["District Gaya", "District Saharsa"], ["District Saharsa"])], 1):
            change = dict(lot="01", predecessor=events[-1]["id"], citation=f"Order {i}",
                          before=dict(worksites=old), after=dict(worksites=new))
            events.append(dict(id=f"step-{i}", predecessor=events[-1]["id"], scope=events[0]["scope"],
                               targets=["01"], revise=[change], evidence=receipt(change, f"step-{i}"),
                               issued_on=f"2026-04-0{i+1}"))
            self.assertEqual(matches(data, query(GY), query(SH)), [["01"] if i == 1 else [], ["01"]])
        self.assertEqual(len(assign_locations(data)["lots"][0]["history"]), 3)
        change["before"]["worksites"] = ["District Gaya"]
        with self.assertRaises(ValueError):
            assign_locations(data)

    def test_sampler_includes_absent_evidence_and_distinguishes_districts(self):
        data = panel(unit("1", work_district="Saharsa"), unit("2", buyer_office="District Saharsa"),
                     unit("3", consignee_address="City Gaya"))
        self.assertIsNone(assign_locations(data)["audit"]["recall"])
        data["truth"] = [dict(lot=str(i), district=d, citation=f"Review row {i}")
                         for i, d in enumerate([SH, SH, GY], 1)]
        audit = assign_locations(data)["audit"]
        self.assertEqual(audit["recall"], 2 / 3)
        self.assertEqual([r["recall"] for r in audit["districts"]], [0.5, 1])
        for invalid in [data["truth"][0], dict(data["truth"][1], district=P_CITY)]:
            with self.assertRaises(ValueError):
                assign_locations(dict(data, truth=[*data["truth"], invalid]))

    def test_scope_and_page_citation_validation(self):
        data = panel(unit(sites=["District Saharsa"]))
        ref = page("worksites", "District Saharsa", 4)
        self.assertEqual(assign_locations(dict(data, pages=[ref]))["assertions"][0]["evidence"]["page"], 4)
        for pointer in [dict(ref, raw="District Gaya"), dict(ref, lot="1"), dict(ref, page=True),
                        dict(ref, event="revised"), dict(ref, field="buyer_office")]:
            with self.assertRaises(ValueError):
                assign_locations(dict(data, pages=[pointer]))
        for bad in [dict(data, atlas=atlas("other")), dict(data, pages=[ref, ref]),
                    dict(data, queries=[dict(query(SH), role="anything")]),
                    dict(data, queries=[query("state:BR/district:missing")]),
                    dict(data, queries=[dict(query(SH), lot="1")])]:
            with self.assertRaises(ValueError):
                assign_locations(bad)
        data["invitation"]["events"][0]["scope"]["source_key"] = "another"
        with self.assertRaises(ValueError):
            assign_locations(data)

    def test_refuse_unbounded_or_non_json_input(self):
        data = panel(unit(work_district="Gaya"))
        for invalid in [dict(data, feature="a" * 1048576), dict(data, queries=[query(DB)] * 65),
                        dict(data, queries=[query(DB)] * 1025), dict(data, pins=[float("nan")])]:
            with self.assertRaises(ValueError):
                assign_locations(invalid)
        data["features"] = data
        with self.assertRaises(ValueError):
            assign_locations(data)


class Reports(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for target in (redirect_stdout, redirect_stderr):
            self.enterContext(target(StringIO()))

    def run_cli(self, mode, value, folder="reports"):
        return main(["geocoder", "assign-locations", mode, str(value), "--out", str(self.root / folder)])

    def test_saved_examples_are_caller_replayable(self):
        self.assertEqual(self.run_cli("--case", "all"), 0)
        self.assertEqual(CASES["C072.01"], (1, 2))
        for i in range(1, 27):
            case = f"P072.{i:02}"
            path = self.root / "reports" / case / REPORT
            record = json.loads(path.read_bytes())
            self.assertEqual(record["pocket"], f"C072.{max(1, i-1):02}")
            self.assertEqual(record["result"], "pass")
            self.assertEqual(record["replay"], "pass")
            self.assertTrue(record["mutation_detected"])
            payload = encode(record["fixture"]).encode()
            self.assertEqual(record["input_sha256"], sha256(payload).hexdigest())
            reverse = json.loads(payload, object_pairs_hook=lambda items: dict(reversed(items)))
            for source in (record["fixture"], reverse):
                self.assertEqual(encode(assign_locations(source)), encode(record["decision"]))

    def test_caller_and_exclusive_private_output(self):
        data = panel(unit(work_district="Gaya"))
        source = self.root / "input"
        source.write_text(encode(data), encoding="utf-8")
        with ThreadPoolExecutor(2) as executor:
            results = list(executor.map(lambda _: self.run_cli("--input", source), range(2)))
        self.assertEqual(sorted(results), [0, 1])
        path = self.root / "reports" / REPORT
        self.assertEqual(json.loads(path.read_bytes()), assign_locations(data))
        self.assertEqual(S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(S_IMODE(path.parent.stat().st_mode), 0o700)
        self.assertEqual(list(path.parent.iterdir()), [path])

    def test_invalid_files_and_directory_links(self):
        source = self.root / "input"
        for raw in (b'{"atlas":{},"atlas":{}}', b'{}', b' ' * 1048577, b'\xff'):
            source.write_bytes(raw)
            self.assertEqual(self.run_cli("--input", source), 1)
        source.write_text(encode(panel(unit(work_district="Gaya"))), encoding="utf-8")
        link = self.root / "alias"
        link.symlink_to(source)
        self.assertEqual(self.run_cli("--input", link), 1)
        (self.root / "reports").symlink_to(self.root, target_is_directory=True)
        self.assertEqual(self.run_cli("--input", source), 1)
        self.assertFalse((self.root / REPORT).exists())
