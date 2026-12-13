"""Independent calls, unrelated searches and boundary behavior."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from indexing.examples import find
from search import query
from search.examples import fixture, notice
from search.metrics import benchmark


def request(*rows, **options):
    return find(rows[0], revisions=list(rows), **options)


def ids(page):
    return [hit["tender_id"] for hit in page["items"]]


class TestSearch(unittest.TestCase):
    def test_aliases_are_tokens_and_reversible(self):
        f = request(notice("A", "सुरक्षा भवन"), notice("B", "Security fencing"),
                    notice("C", "Cybersecurity"), q="सुरक्षा")
        before = deepcopy(f)
        self.assertEqual(ids(query(f)), ["A", "B"])
        self.assertEqual(ids(query(dict(f, q="security building"))), ["A"])
        self.assertEqual(ids(query(dict(f, q="सुरक"))), [])
        self.assertEqual(f, before)

    def test_reference_collisions_and_typo(self):
        f = request(notice("A", reference="NIT/19-5"), notice("B", reference="NIT/195"),
                    notice("C", reference="NIT/18-5"), notice("D", reference="NIT/19/5"),
                    q="N.I.T./१९-५")
        self.assertEqual(ids(query(f)), ["A"])
        self.assertEqual(ids(query(dict(f, q="NIT/19/5"))), ["D"])
        self.assertEqual(ids(query(dict(f, q="NIT/19-7"))), [])
        hits = query(dict(f, q="NIT/19-5", approximate=True))["items"]
        self.assertEqual([(x["tender_id"], x["match"]) for x in hits],
                         [("A", "exact"), ("C", "approximate")])
        self.assertEqual(ids(query(dict(f, q="NIT/9195", approximate=True))), [])

    def test_phrase_cannot_cross_a_page_or_title(self):
        text = [dict(document="Bill", role="BOQ", access="index_text",
                     pages=[dict(page=2, text="Paint exterior"), dict(page=3, text="walls blue")])]
        f = request(notice("A", "Exterior", documents=text),
                    notice("B", "Paint exterior walls blue"), q='blue "exterior walls"')
        self.assertEqual(ids(query(f)), ["B"])
        self.assertEqual(ids(query(dict(f, q="‘paint exterior’"))), ["B", "A"])
        self.assertEqual(ids(query(dict(f, q="‘exterior walls’"))), ["B"])

    def test_file_role_evidence_and_rights_stay_together(self):
        text = dict(document="doc", role="SBD", access="index_text",
                    pages=[dict(page=22, text="Annual testing in October")])
        link = dict(document="link", role="BOQ", access="link_only")
        f = request(notice("R", documents=[text, link]), q="October")
        hit, = query(f)["items"]
        self.assertEqual(hit["evidence"][0]["page"], 22)
        self.assertEqual(query(dict(f, role="BOQ"))["total"], 0)
        self.assertEqual(query(dict(f, role="SBD", access="link_only"))["total"], 0)
        for text["access"] in ("downloadable", "link_only", "restricted", "unknown"):
            with self.assertRaises(ValueError):
                query(f)

    def test_no_cross_source_or_stale_revision(self):
        old = notice("A", "Limestone")
        f = request(old, notice("A", "Sand", revision=2),
                    notice("A", "Limestone", tenant="west"),
                    notice("A", "Limestone", selector="archived"),
                    notice("A", "Limestone", source_id="other"), q="limestone")
        self.assertEqual(ids(query(f)), [])
        f["q"] = "sand"
        self.assertEqual(ids(query(f)), ["A"])
        f["revisions"].append(notice("A", "Sand", revision=3, lifecycle="withdrawn", deadline=None))
        self.assertEqual(ids(query(f)), [])
        old["evidence"]["scope"]["selector"] = "other"
        with self.assertRaises(ValueError):
            query(f)

    def test_lot_and_location_intersection(self):
        d, e = "state:BR/district:Q", "state:UP/district:Q"
        f = request(notice("P", labels=["steel"], sites=[d], estimate_inr=99),
                    notice("P", lot="B", labels=["pump"], sites=[e], estimate_inr=75),
                    notice("Q", sites=[d, e], labels=["steel"], estimate_inr=55),
                    category="goods", state="BR", district=e)
        self.assertEqual(query(f)["total"], 0)
        self.assertEqual(ids(query(dict(f, district=d, max_inr=80))), ["Q"])
        self.assertEqual(ids(query(dict(f, district=d, category="pump"))), [])

    def test_bound_location_revision(self):
        f = fixture(8)["filters"]
        self.assertEqual(query(f)["total"], 1)
        for key, value in [("reference", "Other"), ("observed_at", "2026-04-01T00:00:00Z"),
                           ("locations", [dict(key="state:BR/district:X", lot="A",
                                               role="worksite", citation="Map X")])]:
            changed = deepcopy(f)
            changed["revisions"][1][key] = value
            with self.assertRaises(ValueError):
                query(changed)

    def test_unknown_zero_and_explicit_boundary(self):
        f = request(notice("A", estimate_inr=0), notice("B", estimate_inr=1), notice("C"),
                    min_inr=0, max_inr=0)
        self.assertEqual(ids(query(f)), ["A"])
        self.assertEqual(ids(query(dict(f, include_unknown=True))), ["A", "C"])
        self.assertEqual(query(dict(f, include_unknown=True))["facets"]["value"],
                         dict(known=1, unknown=1))

    def test_closing_precision_and_lifecycle(self):
        f = request(notice("A", deadline="2026-05-12"), notice("B", deadline=None),
                    notice("C", deadline="2026-05-12T00:00"),
                    notice("D", lifecycle="open", deadline="2026-06-02T00:00"))
        self.assertEqual(ids(query(f)), ["A", "B", "C"])
        self.assertEqual(ids(query(dict(f, close_from="2026-05-12T00:00"))), ["C"])
        self.assertEqual(ids(query(dict(f, view="observed_open"))), ["D"])

    def test_recent_amendment_expiry_and_observation(self):
        f = fixture(15)["filters"]
        self.assertEqual(ids(query(dict(f, as_of="2026-06-02T04:00:00Z"))), ["A", "C3"])
        with self.assertRaises(ValueError):
            query(dict(f, as_of="2026-06-01T07:00:00Z"))
        f["revisions"][1]["extra"].pop("amendment_citation")
        with self.assertRaises(ValueError):
            query(f)

    def test_paging_insert_and_snapshot_consistency(self):
        f = request(*(notice(k) for k in "EBDCFA"), limit=2)
        first = query(f)
        f["revisions"].insert(0, notice("00"))
        f["revisions"].reverse()
        second = query(f, first["next"])
        third = query(f, second["next"])
        self.assertEqual(ids(first) + ids(second) + ids(third), list("ABCDEF"))
        self.assertIsNone(third["next"])
        for page in (second, third):
            self.assertEqual(page["facets"], first["facets"])
            self.assertEqual(page["snapshot"], first["snapshot"])
        self.assertEqual(query(f)["total"], 7)
        for option in [dict(q="road"), dict(limit=1), dict(include_unknown=False), dict(tenant="west")]:
            with self.assertRaises(ValueError):
                query(dict(f, **option), first["next"])
        with self.assertRaises(ValueError):
            query(f, dict(first["next"], offset=4))
        f["revisions"][0]["title"] = "Updated"
        with self.assertRaises(ValueError):
            query(f, first["next"])
        f["revisions"].pop(0)
        with self.assertRaises(ValueError):
            query(f, first["next"])

    def test_benchmark_uses_results(self):
        f = request(notice("Q", "Painting", "NIT/6"), notice("R", "Painting", "NIT/9"))
        self.assertEqual(benchmark(f, dict(queries=["gates", "painting"]))["value"], 0.5)
        self.assertEqual(benchmark(dict(f, q="painting"), dict(relevant=["Q"]))["value"], 0.2)
        known = [dict(tender_id="Q", reference="NIT/6"), dict(tender_id="X", reference="NIT/9")]
        self.assertEqual(benchmark(f, dict(identifiers=known))["value"], 0.5)
        with self.assertRaises(ValueError):
            benchmark(f, dict(identifiers=known * 2))

    def test_public_sample_links_and_deadline(self):
        source = Path(__file__).resolve().parents[2] / "data/sample.json"
        archive = json.loads(source.read_bytes())
        f = dict(archive=archive, q="सहरसा", state="BR")
        hit = query(f)["items"][0]
        self.assertEqual((hit["reference"], hit["lot"], hit["deadline"]),
                         ("NIT-04/2026-27", "02", "2026-06-22T15:00"))
        self.assertTrue(all(not doc["downloadable"] for doc in hit["files"]))
        self.assertEqual(query(dict(archive=archive))["total"], len(archive))
        for bad in [dict(archive=archive * 2), dict(archive=archive, tenant="unverified"),
                    dict(archive=archive, view="observed_open")]:
            with self.assertRaises(ValueError):
                query(bad)
        archive[0]["lots"][1]["deadline"] = "2026-06-16"
        with self.assertRaises(ValueError):
            query(f)

    def test_invalid_inputs(self):
        f = request(notice("A"))
        for args in (dict(q='unclosed "'), dict(q="..."), dict(q="p" * 161), dict(limit=True),
                     dict(max_inr=0.5), dict(include_unknown=1), dict(min_inr=2, max_inr=1),
                     dict(city="Gaya"), dict(close_before="2026-06-01"), dict(unknown=True),
                     dict(profile="latest"), dict(revisions=f["revisions"] * 257)):
            with self.assertRaises(ValueError):
                query(dict(f, **args))
        f["circular"] = f
        with self.assertRaises(ValueError):
            query(f)
