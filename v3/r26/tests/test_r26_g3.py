"""R26 group 3 (text matching): A, B and A-prime runs on synthetic references, titles and aliases."""
import json
import os
import tempfile
import unittest
from pathlib import Path

from v3.r26 import fixtures as F
from v3.r26 import textmatch as T
from v3.r26.core import Rejected, digest


class TestR26_11(unittest.TestCase):
    """R26.11 Cards print the stored verbatim reference, not the lookup key."""

    def run_original(self, docs=None):
        docs = docs or F.g3_docs()
        return docs, [T.card_text(d) for d in docs]

    def test_a_original(self):
        docs, cards = self.run_original()
        self.assertEqual(cards, ["NIT-04/2026-27 | Museum building", "38/Civil/D3/2026-27 | Boundary wall"])
        self.assertEqual(docs[0]["reference"]["key"], "nit/04/2026/27")

    def test_b_changed(self):
        docs = F.g3_docs()
        docs[0] = dict(docs[0], reference=T.reference_record("NIT-04 / 2026-27-"))
        _, cards = self.run_original(docs)
        self.assertEqual(cards[0], "NIT-04 / 2026-27- | Museum building")
        self.assertEqual(docs[0]["reference"], {"verbatim": "NIT-04 / 2026-27-", "key": "nit/04/2026/27"})
        self.assertEqual(cards[1], "38/Civil/D3/2026-27 | Boundary wall")
        with self.assertRaises(Rejected) as refused:
            T.reference_record(" / - ")
        self.assertEqual(refused.exception.reason, "empty_reference")

    def test_a_replay(self):
        first = self.run_original()
        self.run_original([dict(F.g3_docs()[0], reference=T.reference_record("NIT-04 / 2026-27-"))])
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR26_12(unittest.TestCase):
    """R26.12 Separator variants find the reference by whole-key equality only."""

    def run_original(self, docs=None):
        return T.reference_index(docs or F.g3_docs())

    def test_a_original(self):
        index = self.run_original()
        for query in ("NIT-04/2026-27", "NIT 04 / 2026-27", "nit04/2026/27", "NIT.04-2026-27"):
            self.assertEqual(T.find_reference(index, query), ["R1"])
        self.assertEqual(T.find_reference(index, "NIT-4/2026-27"), [])
        self.assertEqual(T.find_reference(index, "38 Civil D3 2026 27"), ["R2"])

    def test_b_changed(self):
        longer = {"notice_id": "R3", "reference": T.reference_record("NIT-04/2026-27/A"), "title": "Annex"}
        index = self.run_original(F.g3_docs() + [longer])
        self.assertEqual(T.find_reference(index, "NIT 04 / 2026-27"), ["R1"])
        self.assertEqual(T.find_reference(index, "nit-04/2026-27/a"), ["R3"])
        self.assertEqual(T.find_reference(index, "NIT-04/2026"), [])
        self.assertEqual(T.find_reference(index, "38/Civil/D3/2026-27"), ["R2"])

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(F.g3_docs() + [{"notice_id": "R3", "reference": T.reference_record("NIT-04/2026-27/A")}])
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR26_13(unittest.TestCase):
    """R26.13 NFC title postings let Hindi and English terms reach one notice."""

    def run_original(self):
        return T.title_postings(F.g3_bilingual())

    def test_a_original(self):
        postings = self.run_original()
        self.assertEqual(sorted(postings), ["en", "hi"])
        self.assertEqual(T.search_titles(postings, "road"), ["B1"])
        self.assertEqual(T.search_titles(postings, "निर्माण"), ["B1", "B2"])

    def test_b_changed(self):
        postings = self.run_original()
        self.assertNotEqual(F.ROAD_HI_PRECOMPOSED, F.ROAD_HI_DECOMPOSED)
        hindi = T.search_titles(postings, F.ROAD_HI_PRECOMPOSED)
        english = T.search_titles(postings, "Road")
        self.assertEqual(hindi, ["B1"])
        self.assertEqual(english, hindi)
        self.assertEqual(T.search_titles(postings, F.ROAD_HI_DECOMPOSED + " निर्माण"), ["B1"])
        self.assertEqual(T.search_titles(postings, "school benches"), ["B3"])
        self.assertEqual(T.search_titles(postings, "भवन"), ["B2"])

    def test_a_replay(self):
        first = self.run_original()
        T.search_titles(first, F.ROAD_HI_PRECOMPOSED)
        again = self.run_original()
        flat = lambda p: digest({lang: {t: sorted(ids) for t, ids in table.items()} for lang, table in p.items()})
        self.assertEqual(flat(again), flat(first))


class TestR26_14(unittest.TestCase):
    """R26.14 Only a unique verified abbreviation in scope is expanded."""

    def run_original(self, records=None):
        return T.search_department(F.g3_departments(), records or F.g3_abbreviations(), "PWD", "IN-PY")

    def test_a_original(self):
        result = self.run_original()
        self.assertEqual(result["hits"], ["P1"])
        self.assertEqual(result["expansion"]["reason"], "unique_verified_alias")
        self.assertEqual(T.search_department(F.g3_departments(), F.g3_abbreviations(), "WRD", "IN-PY")["hits"], [])

    def test_b_changed(self):
        clash = {"abbreviation": "PWD", "department_id": "D-PWD-PANCHAYAT", "full_name": "Panchayat Water Department",
                 "scope": "IN-PY", "verified": True}
        records = F.g3_abbreviations() + [clash]
        result = self.run_original(records)
        self.assertEqual(result["hits"], [])
        self.assertEqual(result["expansion"], {"expanded": None, "reason": "ambiguous_abbreviation",
                                               "candidates": ["D-PWD", "D-PWD-PANCHAYAT"]})
        self.assertEqual(T.search_department(F.g3_departments(), records, "RWD", "IN-PY")["hits"], ["P2"])
        self.assertEqual(T.search_department(F.g3_departments(), records, "PWD", "IN-ML")["hits"], ["P3"])
        self.assertEqual(T.search_department(F.g3_departments(), records, "public works department",
                                             "IN-PY")["hits"], ["P1"])

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(F.g3_abbreviations() + [{"abbreviation": "PWD", "department_id": "X", "full_name": "X",
                                                   "scope": "IN-PY", "verified": True}])
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR26_15(unittest.TestCase):
    """R26.15 Approved synonyms resolve through the alias table pinned to the index edition."""

    def run_original(self, saved=None):
        return T.search_category(F.g3_category_docs(), saved or {"category": "road"}, F.g3_category_table(), "E7")

    def test_a_original(self):
        self.assertEqual(self.run_original(), {"category": "road", "hits": ["C1", "C3"]})
        self.assertEqual(self.run_original({"category": "civil construction"})["hits"], ["C1", "C2", "C3"])

    def test_b_changed(self):
        canonical = self.run_original()
        synonym = self.run_original({"category": "Highway  Works"})
        self.assertEqual(synonym, canonical)
        self.assertEqual(self.run_original({"category": "building"})["hits"], ["C2"])
        for saved, table, edition, reason in (
                ({"category": "paving"}, F.g3_category_table(), "E7", "unapproved_alias"),
                ({"category": "highway works"}, F.g3_category_table("E6"), "E7", "alias_edition_mismatch"),
                ({"category": "tarmac"}, F.g3_category_table(), "E7", "unknown_category_term")):
            with self.assertRaises(Rejected) as refused:
                T.search_category(F.g3_category_docs(), saved, table, edition)
            self.assertEqual(refused.exception.reason, reason)

    def test_a_replay(self):
        first = self.run_original()
        self.run_original({"category": "highway works"})
        self.assertEqual(digest(self.run_original()), digest(first))


class TestGroupR26_3(unittest.TestCase):
    """R26-3 Reference lookups survive punctuation changes; cards keep the printed form."""

    def scenario(self, printed):
        docs = F.g3_docs()
        docs[0] = dict(docs[0], reference=T.reference_record(printed))
        docs.append({"notice_id": "R3", "reference": T.reference_record("NIT-04/2026-27/A"), "title": "Annex"})
        index = T.reference_index(docs)
        queries = ("NIT-04/2026-27", "NIT 04 / 2026 27", "nit04-2026-27")
        return {"hits": [T.find_reference(index, q) for q in queries], "cards": [T.card_text(d) for d in docs],
                "postings": T.search_titles(T.title_postings(F.g3_bilingual()), "road"),
                "dept": T.search_department(F.g3_departments(), F.g3_abbreviations(), "PWD", "IN-PY")["hits"],
                "category": T.search_category(F.g3_category_docs(), {"category": "highway works"},
                                              F.g3_category_table(), "E7")["hits"]}

    def test_scenario(self):
        original = self.scenario("NIT-04/2026-27")
        self.assertEqual(original["hits"], [["R1"], ["R1"], ["R1"]])
        changed = self.scenario("NIT-04 / 2026-27-")
        self.assertEqual(changed["hits"], [["R1"], ["R1"], ["R1"]])
        self.assertEqual(changed["cards"][0], "NIT-04 / 2026-27- | Museum building")
        self.assertEqual(changed["cards"][1:], original["cards"][1:])
        self.assertEqual((changed["postings"], changed["dept"], changed["category"]), (["B1"], ["P1"], ["C1", "C3"]))
        replay = self.scenario("NIT-04/2026-27")
        self.assertEqual(digest(replay), digest(original))
        with tempfile.TemporaryDirectory() as private:
            record = Path(private) / "r26-3-review.json"
            record.write_text(json.dumps({"check": "R26-3", "before": original["cards"], "after": changed["cards"],
                                          "review": "awaiting independent V3 reviewer", "synthetic": True}))
            self.assertTrue(record.exists())


@unittest.skipUnless(os.environ.get("RUN_BROWSER") == "1", "browser observation is opt-in (RUN_BROWSER=1)")
class TestSiteR26_3(unittest.TestCase):
    """R26-3 observed: the archive API and page for reference punctuation variants (no app edits)."""

    def test_site(self):
        from v3.r26.site import observe
        seen = observe()
        self.assertEqual(seen["api"]["NIT-04/2026-27"], ["bsbccl-nit04-2026"])
        self.assertEqual(seen["api"]["NIT 04 / 2026-27"], ["bsbccl-nit04-2026"])
        self.assertEqual(seen["api"]["nit04-2026-27"], ["bsbccl-nit04-2026"])
        self.assertIn("NIT-04/2026-27", seen["page"]["text"])


if __name__ == "__main__":
    unittest.main()
