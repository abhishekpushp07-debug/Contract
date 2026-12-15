"""R27 group 2 (query parsing): A, B and A-prime runs on synthetic notices."""
import unittest
from urllib.parse import quote

from v3.r27 import contract as C
from v3.r27 import fixtures as F
from v3.r27 import parsing as P
from v3.r27.model import sha

HINDI = "मदरसा भवन"


def tenders(query):
    return "/api/v1/tenders?" + query


class TestR27_06(unittest.TestCase):
    """R27.06 Tabs and doubled spaces around a Hindi phrase leave the matching IDs unchanged."""

    def run_original(self, text=HINDI):
        return F.build().get(tenders("q=" + quote(text)))

    def test_a_original(self):
        r = self.run_original()
        self.assertEqual((r.status, F.ids(r)), (200, ["syn-r27-002", "syn-r27-008"]))
        self.assertEqual(r.json()["query"]["q"], HINDI)

    def test_b_changed(self):
        plain = self.run_original()
        r = self.run_original("\tमदरसा  भवन\t")
        self.assertEqual((r.status, F.ids(r)), (200, ["syn-r27-002", "syn-r27-008"]))
        self.assertEqual(r.json()["query"]["q"], HINDI)
        self.assertEqual(sha(r.body), sha(plain.body))
        self.assertEqual(P.normalize_text("\tमदरसा  भवन\t"), HINDI)
        sibling = F.build().get(tenders("q=construction"))
        self.assertEqual(F.ids(sibling), ["syn-r27-001", "syn-r27-002", "syn-r27-005", "syn-r27-010"])

    def test_a_replay(self):
        first = self.run_original()
        self.run_original("\tमदरसा  भवन\t")
        again = self.run_original()
        self.assertEqual(sha(again.body), sha(first.body))


class TestR27_07(unittest.TestCase):
    """R27.07 Too-long text or page size produces a field-specific validation response."""

    def run_original(self, query="q=construction&page_size=50"):
        return F.build().get(tenders(query))

    def test_a_original(self):
        r = self.run_original()
        self.assertEqual((r.status, len(F.ids(r)), r.json()["query"]["page_size"]), (200, 4, 50))

    def test_b_changed(self):
        r = self.run_original("q=construction&page_size=51")
        self.assertEqual(r.status, 400)
        self.assertEqual(r.json()["error"]["fields"], [
            {"field": "page_size", "code": "out_of_range", "message": "page_size must be between 1 and 50."}])
        self.assertNotIn(b"items", r.body)
        C.conform(r.json(), C.ERROR)
        both = self.run_original("q=" + "a" * 161 + "&page_size=51")
        self.assertEqual([(p["field"], p["code"]) for p in both.json()["error"]["fields"]],
                         [("q", "too_long"), ("page_size", "out_of_range")])
        exact = self.run_original("q=" + "a" * 160 + "&page_size=50")
        self.assertEqual((exact.status, exact.json()["total"]), (200, 0))
        self.assertEqual(sha(self.run_original().body), sha(self.run_original("q=construction&page_size=50").body))

    def test_a_replay(self):
        first = self.run_original()
        again = self.run_original()
        self.assertEqual(sha(again.body), sha(first.body))


RANGE = "published_from=2026-11-01&published_to=2026-11-05&estimate_min=500000&estimate_max=1000000"
REVERSED = "published_from=2026-11-05&published_to=2026-11-01&estimate_min=1000000&estimate_max=500000"


class TestR27_08(unittest.TestCase):
    """R27.08 Reversed dates and inverted rupee bounds name each offending field separately."""

    def run_original(self, query=RANGE):
        return F.build().get(tenders(query))

    def test_a_original(self):
        r = self.run_original()
        self.assertEqual((r.status, F.ids(r)), (200, ["syn-r27-003", "syn-r27-004"]))
        self.assertEqual(r.json()["query"]["estimate_min"], "500000.00")

    def test_b_changed(self):
        r = self.run_original(REVERSED)
        self.assertEqual(r.status, 400)
        fields = r.json()["error"]["fields"]
        self.assertEqual([(p["field"], p["code"]) for p in fields],
                         [("published_to", "reversed_range"), ("estimate_max", "reversed_range")])
        self.assertEqual(fields[0]["message"],
                         "published_to (2026-11-01) must be on or after published_from (2026-11-05).")
        self.assertEqual(fields[1]["message"], "estimate_max (500000) must be at least estimate_min (1000000).")
        only_dates = self.run_original(REVERSED.replace("estimate_min=1000000&estimate_max=500000",
                                                        "estimate_min=500000&estimate_max=1000000"))
        self.assertEqual([p["field"] for p in only_dates.json()["error"]["fields"]], ["published_to"])
        self.assertEqual(F.ids(self.run_original()), ["syn-r27-003", "syn-r27-004"])

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(REVERSED)
        self.assertEqual(sha(self.run_original().body), sha(first.body))


class TestR27_09(unittest.TestCase):
    """R27.09 buyer=<old label or slug> maps to dept-syn-works and yields the identical page."""

    def run_original(self, query="department=dept-syn-works"):
        return F.build().get(tenders(query))

    def test_a_original(self):
        r = self.run_original()
        self.assertEqual(F.ids(r), ["syn-r27-001", "syn-r27-006", "syn-r27-009", "syn-r27-010"])

    def test_b_changed(self):
        department = self.run_original()
        legacy = self.run_original("buyer=" + quote("Synthetic Works Department"))
        self.assertEqual(F.ids(legacy), F.ids(department))
        self.assertEqual(legacy.json()["query"]["department"], "dept-syn-works")
        self.assertEqual(sha(legacy.body), sha(department.body))
        self.assertEqual(sha(self.run_original("buyer=syn-works").body), sha(department.body))
        unknown = self.run_original("buyer=" + quote("Synthetic Unknown Office"))
        self.assertEqual([(p["field"], p["code"]) for p in unknown.json()["error"]["fields"]],
                         [("buyer", "unknown_department")])
        clash = self.run_original("department=dept-syn-health&buyer=syn-works")
        self.assertEqual(clash.json()["error"]["fields"][0]["code"], "conflicting_department")
        self.assertEqual(F.ids(self.run_original("department=dept-syn-health")), ["syn-r27-003", "syn-r27-004"])

    def test_a_replay(self):
        first = self.run_original()
        self.assertEqual(sha(self.run_original().body), sha(first.body))


LINK = "/?q=road&district=Patna&district=Gaya"


class TestR27_10(unittest.TestCase):
    """R27.10 A shared URL keeps supported filters (both districts) and drops unknown parameters."""

    def run_original(self, url=LINK):
        return P.share_link(url, F.DIRECTORY)

    def test_a_original(self):
        self.assertEqual(self.run_original(), "/?q=road&district=Patna&district=Gaya")

    def test_b_changed(self):
        link = self.run_original(LINK + "&utm_source=synthetic-campaign")
        self.assertEqual(link, "/?q=road&district=Patna&district=Gaya")
        self.assertNotIn("utm_source", link)
        r = F.build().get("/api/v1/tenders" + link[1:])
        self.assertEqual((r.status, F.ids(r), r.json()["query"]["districts"]),
                         (200, ["syn-r27-006"], ["Gaya", "Patna"]))
        sibling = self.run_original("/?district=Gaya&page_size=3&edition=archive&buyer=syn-edu&cursor=x.y")
        self.assertEqual(sibling, "/?department=dept-syn-education&district=Gaya&page_size=3&edition=archive")

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(LINK + "&utm_source=synthetic-campaign")
        self.assertEqual(self.run_original(), first)


class TestGroupR27_2(unittest.TestCase):
    """R27-2 published_from after published_to names published_to and both dates in a 400."""

    def scenario(self):
        api = F.build()
        bad = api.get(tenders("q=construction&published_from=2026-12-01&published_to=2026-11-01"))
        good = api.get(tenders("q=construction&published_from=2026-11-01&published_to=2026-12-01"))
        return bad, good

    def test_group(self):
        bad, good = self.scenario()
        self.assertEqual(bad.status, 400)
        C.conform(bad.json(), C.ERROR)
        self.assertEqual(bad.json()["error"]["code"], "invalid_query")
        self.assertEqual(bad.json()["error"]["fields"], [{
            "field": "published_to", "code": "reversed_range",
            "message": "published_to (2026-11-01) must be on or after published_from (2026-12-01)."}])
        self.assertEqual(F.leaks(bad), [])
        self.assertNotIn(b"syn-r27", bad.body)
        self.assertEqual((good.status, F.ids(good)),
                         (200, ["syn-r27-001", "syn-r27-002", "syn-r27-005", "syn-r27-010"]))
        replay = self.scenario()
        self.assertEqual([sha(r.body) for r in replay], [sha(bad.body), sha(good.body)])


if __name__ == "__main__":
    unittest.main()
