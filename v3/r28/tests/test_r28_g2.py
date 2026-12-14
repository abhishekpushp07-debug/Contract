"""R28 group 2 (place and category): A, B and A-prime runs on synthetic notices."""
import unittest

from v3.r28 import engine as E
from v3.r28 import fixtures as F
from v3.r28 import place as P
from v3.r28.core import Rejected, digest
from v3.r28.decision import Filters


def with_office(notice, state, district):
    return dict(notice, office={"state": state, "district": district})


class TestR28_06(unittest.TestCase):
    """R28.06 The state filter joins confirmed lot work sites; a Delhi issuer's Bihar bridge stays in Bihar."""

    def run_original(self):
        notices = F.g2_notices()
        return P.place_search(notices, {"state": "Bihar"}), P.place_search(notices, {"state": "Delhi"})

    def test_a_original(self):
        bihar, delhi = self.run_original()
        self.assertEqual(bihar, {"BRG-01": ["01"], "GAYA-05": ["01"], "MULTI-04": ["01"], "PAT-06": ["01", "02"]})
        self.assertEqual(delhi, {"DLR-02": ["01"]})

    def test_b_changed(self):
        base_bihar, base_delhi = self.run_original()
        notices = F.g2_notices()
        notices[0] = with_office(notices[0], "Delhi", "New Delhi")
        self.assertEqual(notices[0]["office"]["state"], "Delhi")
        bihar = P.place_search(notices, {"state": "Bihar"})
        delhi = P.place_search(notices, {"state": "Delhi"})
        self.assertEqual(bihar["BRG-01"], ["01"])
        self.assertEqual(bihar, base_bihar)
        self.assertNotIn("BRG-01", delhi)
        # Siblings: the Delhi road keeps its place; the unconfirmed Bihar guess never joins.
        self.assertEqual(delhi, base_delhi)
        self.assertEqual(P.work_state_lots(notices[2], "Bihar"), [])

    def test_a_replay(self):
        first = self.run_original()
        notices = F.g2_notices()
        P.place_search([with_office(notices[0], "Delhi", "New Delhi")] + notices[1:], {"state": "Bihar"})
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR28_07(unittest.TestCase):
    """R28.07 A lot spanning Patna and Gaya appears once when both districts are selected."""

    def run_original(self):
        return P.district_pairs(F.g2_notices(), ["Patna"])

    def test_a_original(self):
        self.assertEqual(self.run_original(),
                         [("BRG-01", "01"), ("MULTI-04", "01"), ("PAT-06", "01"), ("PAT-06", "02")])

    def test_b_changed(self):
        base = self.run_original()
        both = P.district_pairs(F.g2_notices(), ["Patna", "Gaya"])
        self.assertEqual(both.count(("MULTI-04", "01")), 1)
        self.assertEqual(len(both), len(set(both)))
        self.assertEqual(both, [("BRG-01", "01"), ("GAYA-05", "01"), ("MULTI-04", "01"),
                                ("PAT-06", "01"), ("PAT-06", "02")])
        hits = E.search(F.g2_notices(), Filters({"districts": ["Gaya", "Patna"]}), F.registry(), F.NOW)
        self.assertEqual(hits["ids"].count("MULTI-04"), 1)
        self.assertEqual(hits["count"], 4)
        # Sibling: the Patna-only pairs are unchanged and a Gaya-only lot is not counted twice.
        self.assertEqual([p for p in both if p[0] != "GAYA-05"], base)
        self.assertEqual(P.district_pairs(F.g2_notices(), ["Gaya"]), [("GAYA-05", "01"), ("MULTI-04", "01")])
        with self.assertRaises(Rejected) as refused:
            P.district_pairs(F.g2_notices(), [])
        self.assertEqual(refused.exception.reason, "no_district_selected")

    def test_a_replay(self):
        first = self.run_original()
        P.district_pairs(F.g2_notices(), ["Patna", "Gaya"])
        again = self.run_original()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again), 4)


class TestR28_08(unittest.TestCase):
    """R28.08 Goods uses the matched lot's class; a maintenance service from the same buyer is excluded."""

    def run_original(self):
        return P.place_search([F.g2_goods()] + F.g2_notices(), {"class": "goods"})

    def test_a_original(self):
        self.assertEqual(self.run_original(), {"GDS-07": ["01"]})

    def test_b_changed(self):
        base = self.run_original()
        notices = [F.g2_goods(), F.g2_service()] + F.g2_notices()
        self.assertEqual(notices[0]["authority"], notices[1]["authority"])
        self.assertEqual(F.registry()["auth-br-med"]["default_class"], "goods")
        self.assertEqual(P.place_search(notices, {"class": "goods"}), {"GDS-07": ["01"]})
        self.assertEqual(P.place_search(notices, {"class": "services"}), {"SRV-08": ["01"]})
        # Sibling: the goods order is identical, and works lots stay under works only.
        self.assertEqual(P.place_search(notices, {"class": "goods"}), base)
        self.assertNotIn("GDS-07", P.place_search(notices, {"class": "works"}))
        with self.assertRaises(Rejected) as refused:
            P.class_lots(notices[0], "consultancy")
        self.assertEqual(refused.exception.reason, "unknown_procurement_class")

    def test_a_replay(self):
        first = self.run_original()
        P.place_search([F.g2_goods(), F.g2_service()], {"class": "goods"})
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR28_09(unittest.TestCase):
    """R28.09 The coded invitation method decides; identical open-tender wording does not."""

    def run_original(self):
        return P.place_search(F.g2_roads(), {"method": "open"})

    def test_a_original(self):
        self.assertEqual(self.run_original(), {"RD-09": ["01"], "RD-10": ["01"]})

    def test_b_changed(self):
        base = self.run_original()
        roads = F.g2_roads()
        roads[1] = dict(roads[1], method="limited")
        self.assertEqual((roads[0]["title"], roads[0]["category"]), (roads[1]["title"], roads[1]["category"]))
        self.assertIn("Open tender", roads[1]["title"])
        self.assertEqual(P.place_search(roads, {"method": "open"}), {"RD-09": ["01"]})
        self.assertEqual(P.place_search(roads, {"method": "limited"}), {"RD-10": ["01"]})
        # The combined query with matching text still honours the code.
        hits = E.search(roads, Filters({"q": "open tender road", "method": "open"}), F.registry(), F.NOW)
        self.assertEqual(hits["ids"], ["RD-09"])
        # Sibling: RD-09 is unchanged.
        self.assertEqual(P.place_search(roads[:1], {"method": "open"}), {"RD-09": base["RD-09"]})
        with self.assertRaises(Rejected) as refused:
            P.method_ok(roads[0], "Open")
        self.assertEqual(refused.exception.reason, "unknown_method")

    def test_a_replay(self):
        first = self.run_original()
        roads = F.g2_roads()
        P.place_search([roads[0], dict(roads[1], method="limited")], {"method": "open"})
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR28_10(unittest.TestCase):
    """R28.10 Each facet applies the other filters and counts distinct notice IDs."""

    def run_original(self):
        return P.facets(F.g2_facets(), {})

    def test_a_original(self):
        self.assertEqual(self.run_original(), {
            "category": {"Bridge works": 1, "Building works": 3, "Road works": 1},
            "district": {"Gaya": 3, "Patna": 3}})

    def test_b_changed(self):
        base = self.run_original()
        bridge = P.facets(F.g2_facets(), {"category": "Bridge works"})
        self.assertEqual(bridge["district"], {"Gaya": 1})
        self.assertEqual(bridge["category"], base["category"])
        patna = P.facets(F.g2_facets(), {"category": "Bridge works", "districts": ["Patna"]})
        self.assertEqual(patna["category"], {"Building works": 2, "Road works": 1})
        self.assertEqual(patna["district"], {"Gaya": 1})
        self.assertEqual(P.place_search(F.g2_facets(), {"category": "Bridge works", "districts": ["Patna"]}), {})
        # Sibling: F5's two Patna lots and F4's two districts still count once per value.
        self.assertEqual(P.facets(F.g2_facets(), {"districts": ["Patna"]}),
                         {"category": {"Building works": 2, "Road works": 1}, "district": {"Gaya": 3, "Patna": 3}})
        self.assertEqual(digest(self.run_original()), digest(base))

    def test_a_replay(self):
        first = self.run_original()
        P.facets(F.g2_facets(), {"category": "Bridge works", "districts": ["Patna"]})
        self.assertEqual(digest(self.run_original()), digest(first))


class TestGroupR28_2(unittest.TestCase):
    """R28-2 An issuer address alone never satisfies a district filter."""

    def scenario(self):
        office_only = F.notice("OFF-11", "auth-br-bcd", [F.lot("01", F.site("Bihar", "Gaya"))],
                               office=("Bihar", "Patna"), title="Synthetic Gaya works from a Patna office")
        notices = F.g2_notices() + [office_only]
        f = Filters({"state": "Bihar", "districts": ["Patna"], "class": "works", "method": "open"})
        return {"search": E.search(notices, f, F.registry(), F.NOW)["ids"],
                "pairs": P.district_pairs(notices, ["Patna"]),
                "facets": P.facets(notices, {"state": "Bihar", "districts": ["Patna"], "class": "works"}),
                "gaya": E.search(notices, f.set(districts=["Gaya"]), F.registry(), F.NOW)["ids"]}

    def test_group(self):
        first = self.scenario()
        self.assertEqual(first["search"], ["BRG-01", "MULTI-04", "PAT-06"])
        self.assertNotIn("OFF-11", first["search"])
        self.assertNotIn("GSS-03", first["search"])
        self.assertNotIn("OFF-11", {n for n, _ in first["pairs"]})
        self.assertEqual(first["facets"]["district"], {"Gaya": 3, "Patna": 3})
        self.assertIn("OFF-11", first["gaya"])
        again = self.scenario()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again["search"]), len(set(again["search"])))


if __name__ == "__main__":
    unittest.main()
