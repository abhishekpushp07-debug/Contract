"""R30 group 2 (district controls): A, B and A-prime runs on archive lots and synthetic changes."""
import unittest

from v3.r30 import district as G
from v3.r30 import fixtures as F
from v3.r30.core import digest, words

DBR, SHR = "IN-BR-DARBHANGA", "IN-BR-SAHARSA"
NIT_PAGE = "https://bsbccl.bihar.gov.in/New_V/UploadedImage/PDF/04052026130035.pdf#page=1"


def local(lots, district_id):
    return G.local_matches(lots, district_id, F.registry(), F.BUILDINGS)


class TestR30_06(unittest.TestCase):
    """R30.06 A building named Darbhanga in Delhi never qualifies as a local Darbhanga result."""

    def test_a_original(self):
        found = local(F.archive_lots(), DBR)
        self.assertEqual(found["local"], ["bsbccl-nit04-2026/01"])
        self.assertEqual(found["decisions"][0]["evidence"], [NIT_PAGE])
        self.assertEqual(found["decisions"][1]["reason"], "outside_district")

    def test_b_changed(self):
        saharsa_before = local(F.archive_lots(), SHR)
        lots = F.archive_lots()
        lots[0] = F.delhi_house(lots[0])
        self.assertIn("darbhanga", words(lots[0]["title"]))  # the name still matches as text
        found = local(lots, DBR)
        self.assertEqual(found["local"], [])
        self.assertEqual(found["decisions"][0], {"lot_key": "bsbccl-nit04-2026/01", "decision": "excluded",
                                                 "reason": "outside_district", "evidence": [],
                                                 "resolved": "IN-DL-NEW-DELHI"})
        self.assertEqual(G.resolve("Darbhanga House, New Delhi", "IN-BR", F.registry(), F.BUILDINGS),
                         ("IN-DL-NEW-DELHI", "building"))
        # Sibling: lot 02 (Saharsa) is decided exactly as before.
        self.assertEqual(local(lots, SHR)["decisions"][1], saharsa_before["decisions"][1])

    def test_a_replay(self):
        first = local(F.archive_lots(), DBR)
        lots = F.archive_lots()
        local([F.delhi_house(lots[0]), lots[1]], DBR)
        again = local(F.archive_lots(), DBR)
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(again["local"], ["bsbccl-nit04-2026/01"])


class TestR30_07(unittest.TestCase):
    """R30.07 An airport project counts locally only when a permitted document confirms its site."""

    def run_airport(self, documents, district_id=DBR):
        lots, _ = F.airport()
        return G.airport_local(lots, documents, district_id, F.registry(), F.BUILDINGS)

    def test_a_original(self):
        result = self.run_airport(F.airport()[1])
        self.assertEqual(result["local"], ["SYN-AAI-DBR/01"])
        self.assertEqual(result["rows"][0]["reason"], "site_clause_district_name")
        self.assertEqual(result["rows"][0]["evidence"], [f"{F.HOST}/aai/dbr.pdf#page=3"])

    def test_b_changed(self):
        lots, documents = F.airport()
        patna_before = self.run_airport(F.airport()[1], "IN-BR-PATNA")
        del documents["D-DBR"]["clauses"]["work_location"]
        result = self.run_airport(documents)
        self.assertEqual(lots[0]["authority"], "Airports Authority of India")  # name kept
        self.assertEqual(result["local"], [])
        self.assertEqual(result["rows"][0], {"lot_key": "SYN-AAI-DBR/01", "confirmed": False,
                                             "reason": "site_clause_missing"})
        patna = self.run_airport(documents, "IN-BR-PATNA")  # sibling airport lot unchanged
        self.assertEqual((patna["local"], patna["rows"][1]), (["SYN-AAI-PAT/01"], patna_before["rows"][1]))
        documents["D-PAT"]["access"] = "restricted"
        self.assertEqual(self.run_airport(documents, "IN-BR-PATNA")["rows"][1]["reason"], "document_not_permitted")

    def test_a_replay(self):
        first = self.run_airport(F.airport()[1])
        documents = F.airport()[1]
        del documents["D-DBR"]["clauses"]["work_location"]
        self.assertEqual(self.run_airport(documents)["local"], [])  # B between the two runs
        again = self.run_airport(F.airport()[1])
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again["local"]), 1)


class TestR30_08(unittest.TestCase):
    """R30.08 A Saharsa query excludes a neighbouring district's lot in the same tender."""

    def test_a_original(self):
        found = local(F.archive_lots(), SHR)
        self.assertEqual(found["local"], ["bsbccl-nit04-2026/02"])
        self.assertEqual(found["decisions"][1]["evidence"], [NIT_PAGE])

    def test_b_changed(self):
        before = local(F.archive_lots(), SHR)
        found = local(F.archive_lots() + [F.madhepura_lot()], SHR)
        self.assertEqual(found["local"], ["bsbccl-nit04-2026/02"])
        self.assertEqual(found["decisions"][2], {"lot_key": "bsbccl-nit04-2026/03", "decision": "excluded",
                                                 "reason": "outside_district", "evidence": [],
                                                 "resolved": "IN-BR-MADHEPURA"})
        self.assertEqual(found["decisions"][:2], before["decisions"])  # lot 01/02 evidence kept apart, unchanged

    def test_a_replay(self):
        first = local(F.archive_lots(), SHR)
        local(F.archive_lots() + [F.madhepura_lot()], SHR)
        again = local(F.archive_lots(), SHR)
        self.assertEqual(digest(again), digest(first))


class TestR30_09(unittest.TestCase):
    """R30.09 An issuer address alone leaves the project district unconfirmed and outside local matches."""

    def test_a_original(self):
        found = local([F.issuer_lot()], SHR)
        self.assertEqual((found["local"], found["uncertain"]), (["SYN-EE-SHR/07"], []))

    def test_b_changed(self):
        found = local(F.archive_lots() + [F.issuer_lot(blank_site=True)], SHR)
        self.assertEqual(found["local"], ["bsbccl-nit04-2026/02"])  # sibling still local
        self.assertEqual(found["uncertain"], ["SYN-EE-SHR/07"])
        self.assertEqual(found["decisions"][2]["reason"], "issuer_only_worksite_unresolved")

    def test_a_replay(self):
        first = local([F.issuer_lot()], SHR)
        local([F.issuer_lot(blank_site=True)], SHR)
        self.assertEqual(digest(local([F.issuer_lot()], SHR)), digest(first))


class TestR30_10(unittest.TestCase):
    """R30.10 Missing field examples stay pending and add nothing to successful field checks."""

    def test_a_original(self):
        tally = G.field_tally(F.field_rows())
        self.assertEqual((tally["passed"], tally["pending"]),
                         (["F1", "F2", "F3"], [{"example_id": "F4", "missing": "evidence_locator"}]))
        self.assertEqual((tally["counts"], tally["checked"]), ({"passed": 3, "failed": 0, "pending": 1}, 3))

    def test_b_changed(self):
        rows = F.field_rows()
        rows[1]["evidence_locator"] = None
        tally = G.field_tally(rows)
        self.assertEqual(tally["passed"], ["F1", "F3"])
        self.assertEqual([p["example_id"] for p in tally["pending"]], ["F2", "F4"])
        self.assertEqual((tally["counts"], tally["checked"]), ({"passed": 2, "failed": 0, "pending": 2}, 2))
        self.assertEqual(rows[0], F.field_rows()[0])

    def test_a_replay(self):
        first = G.field_tally(F.field_rows())
        rows = F.field_rows()
        rows[1]["evidence_locator"] = None
        self.assertEqual(G.field_tally(rows)["checked"], 2)  # B between the two runs
        again = G.field_tally(F.field_rows())
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(again["checked"], 3)


class TestGroupR30_2(unittest.TestCase):
    """R30-2 A same-name building outside Bihar remains excluded across every district control."""

    def scenario(self):
        lots = F.archive_lots() + [F.madhepura_lot(), F.issuer_lot(blank_site=True)]
        delhi = dict(F.delhi_house(F.archive_lots()[0]), lot_key="SYN-DELHI-HOUSE/01", invitation_id="SYN-DH")
        found = local(lots + [delhi], DBR)
        airport_lots, documents = F.airport()
        air = G.airport_local(airport_lots, documents, DBR, F.registry(), F.BUILDINGS)
        rows = [{"example_id": d["lot_key"], "field": "district", "expected": DBR,
                 "observed": DBR if d["decision"] == "local" else d.get("resolved"),
                 "evidence_locator": (d["evidence"] or [None])[0]} for d in found["decisions"]]
        return {"local": found["local"] + air["local"],
                "delhi": next(d for d in found["decisions"] if d["lot_key"] == "SYN-DELHI-HOUSE/01"),
                "tally": G.field_tally(rows)}

    def test_group(self):
        first = self.scenario()
        self.assertEqual(first["local"], ["bsbccl-nit04-2026/01", "SYN-AAI-DBR/01"])
        self.assertEqual((first["delhi"]["decision"], first["delhi"]["resolved"]), ("excluded", "IN-DL-NEW-DELHI"))
        self.assertEqual(first["tally"]["passed"], ["bsbccl-nit04-2026/01"])
        self.assertNotIn("SYN-DELHI-HOUSE/01", first["tally"]["passed"])
        self.assertEqual(digest(self.scenario()), digest(first))


if __name__ == "__main__":
    unittest.main()
