"""R27 group 1 (API contract): A, B and A-prime runs on synthetic notices."""
import unittest

from v3.r27 import contract as C
from v3.r27 import fixtures as F
from v3.r27.model import sha

LIST = "/api/v1/tenders?q=construction&page_size=3"
FIRST_PAGE = ["syn-r27-001", "syn-r27-002", "syn-r27-005"]


class TestR27_01(unittest.TestCase):
    """R27.01 An unregistered API version gets a documented error before any query parsing."""

    def run_original(self):
        api = F.build(log=True)
        return api, api.get(LIST)

    def test_a_original(self):
        _, r = self.run_original()
        self.assertEqual(r.status, 200)
        self.assertEqual(F.ids(r), FIRST_PAGE)
        self.assertEqual(r.json()["total"], 4)
        C.conform(r.json(), C.PAGE)
        self.assertEqual(sha(r.body), A_LIST_SHA)

    def test_b_changed(self):
        api, before = self.run_original()
        r = api.get(LIST.replace("/v1/", "/v2/"))
        self.assertEqual(r.status, 404)
        self.assertEqual(r.json(), {"error": {"code": "unsupported_version", "supported": ["v1"],
                                              "message": C.ERRORS["unsupported_version"][1]}})
        C.conform(r.json(), C.ERROR)
        self.assertEqual(F.leaks(r), [])
        self.assertNotIn(b"items", r.body)
        # The allowlist runs first: an invalid query under v2 is still a version error.
        bad = api.get("/api/v2/tenders?page_size=999&tracking=1")
        self.assertEqual(bad.json()["error"]["code"], "unsupported_version")
        sibling = api.get(LIST)
        self.assertEqual((sibling.status, sha(sibling.body)), (200, sha(before.body)))
        self.assertEqual([e["route"] for e in api.log.requests], ["/api/{version}/tenders"] * 4)
        self.assertEqual([e["code"] for e in api.log.errors], ["unsupported_version"] * 2)

    def test_a_replay(self):
        first = self.run_original()[1]
        api, again = self.run_original()
        self.assertEqual((again.status, sha(again.body)), (first.status, sha(first.body)))
        self.assertEqual(sha(api.get(LIST).body), sha(first.body))
        self.assertEqual(len(api.store.snapshots), 2)
        self.assertEqual(len(api.log.requests), 2)


class TestR27_02(unittest.TestCase):
    """R27.02 Same-title notices 003/004 each come back under their own path ID."""

    def run_original(self, records=None):
        api = F.build(records)
        return api, api.get("/api/v1/tenders/syn-r27-004"), api.get("/api/v1/tenders/syn-r27-003")

    def test_a_original(self):
        _, r4, r3 = self.run_original()
        self.assertEqual((r4.status, r4.json()["notice"]["id"], r4.json()["notice"]["district"]),
                         (200, "syn-r27-004", "Gaya"))
        self.assertEqual(r4.json()["notice"]["title"], "Repair of community health centre roof")
        C.conform(r4.json(), C.DETAIL)
        self.assertEqual(r3.json()["notice"]["closing"]["value"], "2026-12-19T17:00")

    def test_b_changed(self):
        _, _, original3 = self.run_original()
        same = F.current(F.record("syn-r27-004", title="Repair of primary health centre roof"))
        api, r4, r3 = self.run_original(same)
        notice = r4.json()["notice"]
        self.assertEqual((notice["id"], notice["district"], notice["closing"]["value"], notice["estimate_inr"]),
                         ("syn-r27-004", "Gaya", "2026-12-19T17:30", "910000.00"))
        self.assertEqual(notice["title"], r3.json()["notice"]["title"])
        self.assertEqual(r3.json()["notice"], original3.json()["notice"])
        # A lookup by title would return the first notice: the path check refuses to serve it.
        def by_title(rows, nid):
            title = next(r["title"] for r in rows if r["id"] == nid)
            return min((r for r in rows if r["title"] == title), key=lambda r: r["id"])

        records = api.store.snapshots[api.store.latest["current"]]["records"]
        self.assertEqual(C.detail(records, "syn-r27-004", F.APPROVED, by_title)[1]["error"]["code"], "not_found")

    def test_a_replay(self):
        _, first, _ = self.run_original()
        _, again, _ = self.run_original()
        self.assertEqual(again.json()["notice"]["id"], "syn-r27-004")
        self.assertEqual(sha(again.body), sha(first.body))


class TestR27_03(unittest.TestCase):
    """R27.03 Unknown amounts stay null and a date-only deadline gains no invented time."""

    def run_original(self, records=None):
        return F.build(records).get("/api/v1/tenders/syn-r27-001")

    def test_a_original(self):
        notice = self.run_original().json()["notice"]
        self.assertEqual(notice["estimate_inr"], "1250000.00")
        self.assertEqual(notice["closing"], {"value": "2026-12-18T15:00", "precision": "minute", "zone": "IST"})

    def test_b_changed(self):
        changed = F.current(F.record("syn-r27-001", estimate=None, closing="2026-12-18"))
        api = F.build(changed)
        r = api.get("/api/v1/tenders/syn-r27-001")
        notice = r.json()["notice"]
        self.assertIsNone(notice["estimate_inr"])
        self.assertIn(b'"estimate_inr":null', r.body)
        self.assertEqual(notice["closing"], {"value": "2026-12-18", "precision": "day"})
        self.assertNotIn(b"2026-12-18T", r.body)
        C.conform(r.json(), C.DETAIL)
        sibling = api.get("/api/v1/tenders/syn-r27-003").json()["notice"]
        self.assertEqual((sibling["estimate_inr"], sibling["closing"]["value"]), ("845000.50", "2026-12-19T17:00"))
        with self.assertRaises(ValueError):
            C.amount(845000.5)

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(F.current(F.record("syn-r27-001", estimate=None)))
        again = self.run_original()
        self.assertEqual(sha(again.body), sha(first.body))


OFFICIAL = {"label": "Notice PDF", "url": "https://publisher.invalid/notices/syn-r27-003.pdf#page=1"}


class TestR27_04(unittest.TestCase):
    """R27.04 The evidence locator is a public publisher link; private storage never reaches the body."""

    def run_original(self, evidence=(OFFICIAL,), **extra):
        row = F.record("syn-r27-003", evidence=list(evidence), **extra)
        for key in ("storage_key", "review_note"):
            if key not in extra:
                row.pop(key)
        api = F.build(F.current(row))
        return api, api.get("/api/v1/tenders/syn-r27-003")

    def test_a_original(self):
        _, r = self.run_original()
        self.assertEqual(r.json()["notice"]["evidence"], [OFFICIAL])
        self.assertEqual(sha(r.body), A_DETAIL3_SHA)

    def test_b_changed(self):
        _, plain = self.run_original()
        api, r = self.run_original(
            (OFFICIAL, {"label": "Stored copy", "path": "private-store/objects/syn-r27-003.pdf"},
             {"label": "Mirror", "url": "https://mirror.invalid/syn-r27-003.pdf"},
             {"label": "Signed", "url": "https://publisher.invalid/get?token=synthetic"}),
            storage_key="objects/synthetic-003")
        self.assertEqual(r.json()["notice"]["evidence"], [OFFICIAL])
        self.assertEqual(r.json()["notice"], plain.json()["notice"])
        self.assertEqual(F.leaks(r), [])
        self.assertNotIn(b"mirror.invalid", r.body)
        sibling = api.get("/api/v1/tenders/syn-r27-001").json()["notice"]["evidence"]
        self.assertEqual(sibling, [{"label": "Notice PDF",
                                    "url": "https://publisher.invalid/notices/syn-r27-001.pdf#page=1"}])

    def test_a_replay(self):
        first = self.run_original()[1]
        again = self.run_original()[1]
        self.assertEqual(sha(again.body), sha(first.body))


DIAGNOSTIC = "SYNTHETIC-DIAGNOSTIC shard=7 table=notices_private"


class TestR27_05(unittest.TestCase):
    """R27.05 A malformed detail ID gets the documented error with no internal diagnostic."""

    def run_original(self, **options):
        api = F.build(**options)
        return api.get("/api/v1/tenders/syn-r27-999")

    def test_a_original(self):
        r = self.run_original()
        self.assertEqual((r.status, r.json()), (404, {"error": {"code": "not_found",
                                                               "message": C.ERRORS["not_found"][1]}}))
        C.conform(r.json(), C.ERROR)

    def test_b_changed(self):
        calls = []

        def stub(rows, nid):
            calls.append(nid)
            raise LookupError(DIAGNOSTIC)

        api = F.build(lookup=stub)
        r = api.get("/api/v1/tenders/syn%20r27%3C001%3E")
        self.assertEqual((r.status, r.json()["error"]["code"]), (400, "invalid_id"))
        self.assertEqual(r.json()["error"]["message"], C.ERRORS["invalid_id"][1])
        self.assertNotIn(b"SYNTHETIC-DIAGNOSTIC", r.body)
        self.assertEqual(calls, [])
        failed = api.get("/api/v1/tenders/syn-r27-001")
        self.assertEqual((failed.status, failed.json()["error"]["code"]), (503, "unavailable"))
        self.assertNotIn(b"shard", failed.body)
        self.assertEqual(calls, ["syn-r27-001"])
        C.conform(failed.json(), C.ERROR)
        sibling = F.build().get("/api/v1/tenders/syn-r27-001")
        self.assertEqual((sibling.status, sibling.json()["notice"]["id"]), (200, "syn-r27-001"))

    def test_a_replay(self):
        first = self.run_original()
        again = self.run_original()
        self.assertEqual((again.status, again.body), (first.status, first.body))


class TestGroupR27_1(unittest.TestCase):
    """R27-1 Every list, detail and error body passes the closed schema; injected internal keys are refused."""

    def scenario(self):
        api = F.build()
        page = api.get(LIST)
        responses = [(page, C.PAGE), (api.get(LIST + "&cursor=" + page.json()["next"]), C.PAGE),
                     (api.get("/api/v1/tenders/syn-r27-002"), C.DETAIL),
                     (api.get("/api/v3/tenders"), C.ERROR), (api.get("/api/v1/tenders/bad%20id"), C.ERROR),
                     (api.get("/api/v1/tenders?published_from=2026-12-01&published_to=2026-11-01"), C.ERROR),
                     (api.get(LIST + "&cursor=forged.cursor"), C.ERROR)]
        return responses

    def test_group(self):
        responses = self.scenario()
        self.assertEqual([r.status for r, _ in responses], [200, 200, 200, 404, 400, 400, 400])
        for response, schema in responses:
            C.conform(response.json(), schema)
            self.assertEqual(F.leaks(response), [])
        page = responses[0][0].json()
        page["items"][0]["storage_key"] = "objects/synthetic"
        with self.assertRaisesRegex(C.SchemaError, r"\$\.items\[0\]: undeclared field storage_key"):
            C.conform(page, C.PAGE)
        detail = responses[2][0].json()
        detail["notice"]["evidence"][0]["path"] = "private-store/objects/x.pdf"
        with self.assertRaisesRegex(C.SchemaError, "undeclared field path"):
            C.conform(detail, C.DETAIL)
        failure = responses[3][0].json()
        failure["error"]["diagnostic"] = "synthetic"
        with self.assertRaisesRegex(C.SchemaError, "undeclared field diagnostic"):
            C.conform(failure, C.ERROR)
        replay = self.scenario()
        self.assertEqual([sha(r.body) for r, _ in replay], [sha(r.body) for r, _ in responses])


A_LIST_SHA = "e82f4c430f57777b8d14a8222d9edaf28241156d7e15e6fe8a27a400492db5ae"
A_DETAIL3_SHA = "1b935ed30c9d55a4ca74796b35d1a3b21c4d37ee0c00bfd6bb1e55eeb4adb381"

if __name__ == "__main__":
    unittest.main()
