"""R26 group 2 (geographic matching): A, B and A-prime runs on the bundled directory plus synthetic places."""
import json
import tempfile
import unittest
from pathlib import Path

from v3.r26 import fixtures as F
from v3.r26 import geomatch as G
from v3.r26.core import Rejected, digest


def placed(notices, extra_aliases=(), buildings=F.BUILDINGS):
    registry = G.load_registry(F.EXTRA_DISTRICTS)
    table = G.alias_table(registry, extra_aliases)
    return registry, table, [G.place_notice(table, buildings, n) for n in notices]


class TestR26_06(unittest.TestCase):
    """R26.06 Same-named districts stay apart by state and district ID."""

    def run_original(self):
        registry, _, notices = placed(F.g2_aurangabad())
        return registry, notices, G.district_facets(registry, notices)

    def test_a_original(self):
        _, notices, facets = self.run_original()
        self.assertEqual(facets, [
            {"state_id": "IN-BR", "district_id": "IN-BR-AURANGABAD", "label": "Aurangabad", "notices": 1},
            {"state_id": "IN-BR", "district_id": "IN-BR-DARBHANGA", "label": "Darbhanga", "notices": 1}])
        self.assertEqual(G.match_worksite(notices, ["IN-BR-AURANGABAD"]), ["A1"])

    def test_b_changed(self):
        registry, base, _ = self.run_original()
        maharashtra = {"notice_id": "A3", "addresses": [F.address("worksite", "IN-MH", "Aurangabad")]}
        _, _, notices = placed(F.g2_aurangabad() + [maharashtra])
        facets = G.district_facets(registry, notices)
        same_name = [f for f in facets if f["label"] == "Aurangabad"]
        self.assertEqual([(f["state_id"], f["district_id"], f["notices"]) for f in same_name],
                         [("IN-BR", "IN-BR-AURANGABAD", 1), ("IN-MH", "IN-MH-AURANGABAD", 1)])
        self.assertEqual(G.match_worksite(notices, ["IN-BR-AURANGABAD"]), ["A1"])
        self.assertEqual(G.match_worksite(notices, ["IN-MH-AURANGABAD"]), ["A3"])
        self.assertEqual(G.match_worksite(notices, ["IN-BR-DARBHANGA"]), G.match_worksite(base, ["IN-BR-DARBHANGA"]))
        with self.assertRaises(Rejected) as refused:
            G.district(registry, "IN-MH", "IN-BR-AURANGABAD")
        self.assertEqual(refused.exception.reason, "unknown_district")

    def test_a_replay(self):
        first = self.run_original()[2]
        placed(F.g2_aurangabad() + [{"notice_id": "A3", "addresses": [F.address("worksite", "IN-MH", "Aurangabad")]}])
        self.assertEqual(digest(self.run_original()[2]), digest(first))


class TestR26_07(unittest.TestCase):
    """R26.07 Spelling variants resolve within a state; an alias shared by two districts is refused."""

    def run_original(self, extra=()):
        registry = G.load_registry(F.EXTRA_DISTRICTS)
        return G.alias_table(registry, extra)

    def test_a_original(self):
        table = self.run_original()
        for spelling in ("Purnia", "Purnea", "PURNEA", "पूर्णिया", "पूर्णियाँ"):
            self.assertEqual(G.resolve_alias(table, "IN-BR", spelling), "IN-BR-PURNIA")
        self.assertEqual(G.resolve_alias(table, "IN-BR", "Monghyr"), "IN-BR-MUNGER")
        with self.assertRaises(Rejected):
            G.resolve_alias(table, "IN-MH", "Purnea")

    def test_b_changed(self):
        neighbour = [{"state_id": "IN-BR", "alias": "Purnea", "district_id": "IN-BR-KATIHAR", "synthetic": True}]
        table = self.run_original(neighbour)
        with self.assertRaises(Rejected) as refused:
            G.resolve_alias(table, "IN-BR", "Purnea")
        self.assertEqual(refused.exception.reason, "ambiguous_alias")
        self.assertEqual(refused.exception.detail["candidates"], ["IN-BR-KATIHAR", "IN-BR-PURNIA"])
        self.assertEqual(G.resolve_alias(table, "IN-BR", "Purnia"), "IN-BR-PURNIA")
        self.assertEqual(G.resolve_alias(table, "IN-BR", "Katihar"), "IN-BR-KATIHAR")
        self.assertEqual(G.resolve_alias(table, "IN-BR", "Monghyr"), "IN-BR-MUNGER")
        notice = {"notice_id": "V1", "addresses": [F.address("worksite", "IN-BR", "Purnea")]}
        _, _, [held] = placed([notice], neighbour)
        self.assertEqual(G.match_worksite([held], ["IN-BR-PURNIA", "IN-BR-KATIHAR"]), [])

    def test_a_replay(self):
        first = self.run_original()
        self.run_original([{"state_id": "IN-BR", "alias": "Purnea", "district_id": "IN-BR-KATIHAR"}])
        again = self.run_original()
        self.assertEqual(digest({"|".join(k): sorted(v) for k, v in again.items()}),
                         digest({"|".join(k): sorted(v) for k, v in first.items()}))


class TestR26_08(unittest.TestCase):
    """R26.08 Only worksite-role places count; a Delhi building named after Darbhanga stays in Delhi."""

    def run_original(self, notices=None):
        _, table, rows = placed(notices or F.g2_notices())
        return table, rows

    def test_a_original(self):
        _, rows = self.run_original()
        self.assertEqual(G.match_worksite(rows, ["IN-BR-DARBHANGA"]), ["G1"])
        roles = {a["role"]: a["district_id"] for a in rows[1]["addresses"]}
        self.assertEqual(roles, {"issuer": "IN-BR-DARBHANGA", "delivery": "IN-BR-DARBHANGA",
                                 "worksite": "IN-BR-PATNA"})

    def test_b_changed(self):
        _, base = self.run_original()
        notices = F.g2_notices()
        notices[2]["addresses"][0] = F.address("issuer", "IN-DL", "Darbhanga House, Kasturba Gandhi Marg, New Delhi")
        table, rows = self.run_original(notices)
        self.assertEqual(rows[2]["addresses"][0]["district_id"], "IN-DL-NEW-DELHI")
        self.assertEqual(G.match_worksite(rows, ["IN-BR-DARBHANGA"]), ["G1"])
        self.assertEqual(G.match_worksite(rows, ["IN-BR-SAHARSA"]), ["G3"])
        self.assertEqual(rows[0], base[0])
        self.assertIsNone(G.resolve_address(table, [], "IN-DL", "Darbhanga House, New Delhi"))
        self.assertIsNone(G.resolve_address(table, [], "IN-BR", "Darbhanga House, New Delhi"))

    def test_a_replay(self):
        first = self.run_original()[1]
        notices = F.g2_notices()
        notices[2]["addresses"][0] = F.address("issuer", "IN-DL", "Darbhanga House, New Delhi")
        self.run_original(notices)
        self.assertEqual(digest(self.run_original()[1]), digest(first))


class TestR26_09(unittest.TestCase):
    """R26.09 A notice spanning two districts is counted once when both are selected."""

    def run_original(self):
        return placed(F.g2_multi())[2]

    def test_a_original(self):
        rows = self.run_original()
        self.assertEqual(G.match_worksite(rows, ["IN-BR-DARBHANGA"]), ["M1"])
        self.assertEqual(G.match_worksite(rows, ["IN-BR-MADHUBANI"]), ["M1"])

    def test_b_changed(self):
        rows = self.run_original()
        both = G.match_worksite(rows, ["IN-BR-DARBHANGA", "IN-BR-MADHUBANI"])
        self.assertEqual(both, ["M1"])
        self.assertEqual(len(both), 1)
        self.assertEqual(G.match_worksite(rows, ["IN-BR-SAHARSA"]), ["M2"])
        self.assertEqual(G.match_worksite(rows, ["IN-BR-DARBHANGA", "IN-BR-SAHARSA"]), ["M1", "M2"])

    def test_a_replay(self):
        first = self.run_original()
        G.match_worksite(first, ["IN-BR-DARBHANGA", "IN-BR-MADHUBANI"])
        again = self.run_original()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(G.match_worksite(again, ["IN-BR-DARBHANGA"]), ["M1"])


class TestR26_10(unittest.TestCase):
    """R26.10 No site evidence means a null worksite, never the issuer's district."""

    def run_original(self, with_site=True):
        return placed(F.g2_unknown(with_site))[2]

    def test_a_original(self):
        rows = self.run_original()
        self.assertEqual(G.named_facets(rows), {"named": {"IN-BR-PURNIA": 1, "IN-BR-SAHARSA": 1}, "unassigned": 0})

    def test_b_changed(self):
        rows = self.run_original(with_site=False)
        worksite = [a for a in rows[0]["addresses"] if a["role"] == "worksite"]
        self.assertEqual(worksite, [{"role": "worksite", "state_id": None, "raw": None, "district_id": None}])
        self.assertEqual(rows[0]["addresses"][0]["district_id"], "IN-BR-PATNA")
        self.assertEqual(G.named_facets(rows), {"named": {"IN-BR-PURNIA": 1}, "unassigned": 1})
        self.assertEqual(G.match_worksite(rows, ["IN-BR-PATNA"]), [])
        self.assertEqual(G.match_worksite(rows, ["IN-BR-PURNIA"]), ["U2"])

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(with_site=False)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestGroupR26_2(unittest.TestCase):
    """R26-2 A Delhi building named Darbhanga House never answers a Darbhanga worksite query."""

    def scenario(self, notices):
        registry, _, rows = placed(notices)
        return {"darbhanga": G.match_worksite(rows, ["IN-BR-DARBHANGA"]),
                "facets": G.district_facets(registry, rows), "named": G.named_facets(rows)}

    def notices(self, house_as_site):
        base = F.g2_notices() + F.g2_multi()
        house = [F.address("issuer", "IN-DL", "Darbhanga House, New Delhi")]
        if house_as_site:
            house.append(F.address("worksite", "IN-DL", "Darbhanga House, New Delhi"))
        hindi = {"notice_id": "H1", "addresses": [F.address("worksite", "IN-BR", "दरभंगा")]}
        return base + [{"notice_id": "D1", "addresses": house}, hindi]

    def test_scenario(self):
        original = self.scenario(self.notices(False))
        self.assertEqual(original["darbhanga"], ["G1", "H1", "M1"])
        self.assertEqual(original["named"]["unassigned"], 1)
        changed = self.scenario(self.notices(True))
        self.assertEqual(changed["darbhanga"], ["G1", "H1", "M1"])
        self.assertEqual(changed["named"]["named"]["IN-DL-NEW-DELHI"], 1)
        self.assertEqual(changed["named"]["unassigned"], 0)
        darbhanga = [f for f in changed["facets"] if f["district_id"] == "IN-BR-DARBHANGA"]
        self.assertEqual(darbhanga[0]["notices"], 3)
        replay = self.scenario(self.notices(False))
        self.assertEqual(digest(replay), digest(original))
        with tempfile.TemporaryDirectory() as private:
            record = Path(private) / "r26-2-review.json"
            diff = {"named_before": original["named"], "named_after": changed["named"]}
            record.write_text(json.dumps({"check": "R26-2", "diff": diff, "review": "awaiting independent V3 reviewer",
                                          "synthetic": True}))
            self.assertTrue(record.exists())


if __name__ == "__main__":
    unittest.main()
