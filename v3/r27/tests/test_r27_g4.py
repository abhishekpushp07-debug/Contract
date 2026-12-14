"""R27 group 4 (response handling): A, B and A-prime runs on synthetic notices."""
import json
import unittest

from v3.r27 import contract as C
from v3.r27 import fixtures as F
from v3.r27 import handling as H
from v3.r27.model import sha

WORKS = "/api/v1/tenders?q=construction&department=dept-syn-works"
EDUCATION = "/api/v1/tenders?q=construction&department=dept-syn-education"
PAGE = "/api/v1/tenders?q=construction&page_size=3"


class TestR27_16(unittest.TestCase):
    """R27.16 Two departments with the same search text get separately cached pages."""

    def run_original(self):
        api = F.build(cache=True)
        return api, api.get(WORKS), api.get(WORKS)

    def test_a_original(self):
        api, first, second = self.run_original()
        self.assertEqual(F.ids(first), ["syn-r27-001", "syn-r27-010"])
        self.assertEqual(second.body, first.body)
        self.assertEqual((api.cache.hits, api.cache.misses, len(api.cache.entries)), (1, 1, 1))

    def test_b_changed(self):
        api, works, _ = self.run_original()
        r = api.get(EDUCATION)
        self.assertEqual(F.ids(r), ["syn-r27-002", "syn-r27-005"])
        self.assertEqual(r.body, F.build().get(EDUCATION).body)
        self.assertEqual((api.cache.hits, api.cache.misses, len(api.cache.entries)), (1, 2, 2))
        self.assertEqual(api.get(WORKS).body, works.body)
        keys = {H.cache_key("v1", {"department": d, "q": "construction", "edition": "current", "sort": "closing",
                                   "page_size": 12}, "snap-x") for d in ("dept-syn-works", "dept-syn-education")}
        self.assertEqual(len(keys), 2)

    def test_a_replay(self):
        first = self.run_original()[1]
        api, again, _ = self.run_original()
        self.assertEqual(sha(again.body), sha(first.body))
        self.assertEqual(len(api.cache.entries), 1)


class TestR27_17(unittest.TestCase):
    """R27.17 An unchanged page revalidates with 304; a corrected deadline refreshes it."""

    def run_original(self):
        api = F.build(cache=True)
        first = api.get(PAGE)
        return api, first, api.get(PAGE, {"If-None-Match": first.headers["ETag"]})

    def test_a_original(self):
        _, first, again = self.run_original()
        self.assertEqual((first.status, first.headers["ETag"]), (200, '"' + sha(first.body)[:40] + '"'))
        self.assertEqual((again.status, again.body, again.headers["ETag"]), (304, b"", first.headers["ETag"]))
        self.assertEqual(first.headers["Cache-Control"], "private, max-age=0, must-revalidate")

    def test_b_changed(self):
        api, first, _ = self.run_original()
        archive = api.get("/api/v1/tenders?edition=archive")
        corrected = F.current(F.record("syn-r27-001", closing="2026-12-18T16:00"))
        api.store.publish("current", corrected, "2026-12-14T08:30:00Z")
        r = api.get(PAGE, {"If-None-Match": first.headers["ETag"]})
        self.assertEqual((r.status, F.ids(r)), (200, F.ids(first)))
        self.assertEqual(r.json()["items"][0]["closing"]["value"], "2026-12-18T16:00")
        self.assertNotEqual(r.headers["ETag"], first.headers["ETag"])
        self.assertEqual(api.get(PAGE, {"If-None-Match": r.headers["ETag"]}).status, 304)
        still = api.get("/api/v1/tenders?edition=archive", {"If-None-Match": archive.headers["ETag"]})
        self.assertEqual((still.status, still.body), (304, b""))

    def test_a_replay(self):
        _, first, _ = self.run_original()
        _, again, revalidated = self.run_original()
        self.assertEqual((again.headers["ETag"], revalidated.status), (first.headers["ETag"], 304))


class TestR27_18(unittest.TestCase):
    """R27.18 An oversized page returns the documented limit error rather than a trimmed page."""

    def run_original(self, records=None, url=PAGE):
        return F.build(records, max_bytes=4096).get(url)

    def test_a_original(self):
        r = self.run_original()
        self.assertEqual((r.status, F.ids(r), len(r.body)), (200, ["syn-r27-001", "syn-r27-002", "syn-r27-005"],
                                                            int(r.headers["Content-Length"])))
        self.assertLess(len(r.body), 4096)

    def test_b_changed(self):
        long = F.current(F.record("syn-r27-005", title="Construction of school toilet block " + "x" * 4000))
        r = self.run_original(long)
        self.assertEqual((r.status, r.json()), (413, {"error": {
            "code": "response_too_large", "message": C.ERRORS["response_too_large"][1]}}))
        self.assertNotIn(b"syn-r27", r.body)
        smaller = self.run_original(long, PAGE.replace("page_size=3", "page_size=2"))
        self.assertEqual((smaller.status, F.ids(smaller)), (200, ["syn-r27-001", "syn-r27-002"]))
        self.assertEqual(smaller.json()["total"], 4)
        sibling = self.run_original(long, "/api/v1/tenders?q=drainage")
        self.assertEqual((sibling.status, F.ids(sibling)), (200, ["syn-r27-009"]))

    def test_a_replay(self):
        first = self.run_original()
        self.assertEqual(sha(self.run_original().body), sha(first.body))


PHRASE = "r27-zq-synthetic-7731"


class TestR27_19(unittest.TestCase):
    """R27.19 A distinctive search phrase appears nowhere in retained request or error logs."""

    def run_original(self):
        api = F.build(log=True)
        return api, api.get("/api/v1/tenders?q=construction")

    def test_a_original(self):
        api, r = self.run_original()
        self.assertEqual(r.status, 200)
        self.assertEqual(api.log.requests, [{"route": "/api/{version}/tenders", "status": 200, "code": None,
                                             "elapsed_ms": 0}])
        self.assertEqual(api.log.errors, [])

    def test_b_changed(self):
        api, _ = self.run_original()
        before = list(api.log.requests)
        api.slow = lambda query: api.clock.advance(3)
        r = api.get("/api/v1/tenders?q=" + PHRASE)
        self.assertEqual((r.status, r.json()["error"]["code"]), (503, "query_timeout"))
        retained = json.dumps([api.log.requests, api.log.errors])
        for needle in (PHRASE, "7731", "zq", "q=", "?"):
            self.assertNotIn(needle, retained)
        self.assertNotIn(PHRASE.encode(), r.body)
        self.assertEqual(api.log.requests[:1], before)
        self.assertEqual(api.log.requests[1], {"route": "/api/{version}/tenders", "status": 503,
                                               "code": "query_timeout", "elapsed_ms": 3000})
        self.assertEqual(api.log.errors, [{"route": "/api/{version}/tenders", "code": "query_timeout"}])

    def test_a_replay(self):
        first_api, first = self.run_original()
        api, again = self.run_original()
        self.assertEqual((sha(again.body), api.log.requests), (sha(first.body), first_api.log.requests))


class TestR27_20(unittest.TestCase):
    """R27.20 An exhausted request budget answers 503 with Retry-After for the next window only."""

    def run_original(self, extra=0):
        api = F.build(limiter=H.Limiter(3, 60))
        api.clock.advance(45)
        served = [api.get(PAGE) for _ in range(3 + extra)]
        return api, served

    def test_a_original(self):
        _, served = self.run_original()
        self.assertEqual([r.status for r in served], [200, 200, 200])
        self.assertEqual(len({sha(r.body) for r in served}), 1)

    def test_b_changed(self):
        api, served = self.run_original(extra=1)
        queued = served[-1]
        self.assertEqual((queued.status, queued.headers["Retry-After"]), (503, "15"))
        self.assertEqual(queued.json(), {"error": {"code": "overloaded", "message": C.ERRORS["overloaded"][1],
                                                   "retry_after": 15}})
        C.conform(queued.json(), C.ERROR)
        for needle in (b"capacity", b"queue", b"window", b"syn-r27"):
            self.assertNotIn(needle, queued.body)
        self.assertEqual([r.status for r in served[:3]], [200, 200, 200])
        api.clock.advance(15)
        retried = api.get(PAGE)
        self.assertEqual((retried.status, sha(retried.body)), (200, sha(served[0].body)))

    def test_a_replay(self):
        _, first = self.run_original()
        _, again = self.run_original()
        self.assertEqual([sha(r.body) for r in again], [sha(r.body) for r in first])


SETS = ["q=construction&department=dept-syn-works", "q=construction&department=dept-syn-education",
        "district=Patna&page_size=2", "district=Gaya&page_size=2", "district=Patna&page_size=3",
        "q=construction&edition=archive", "q=construction", "q=%20construction%20%20"]


class TestGroupR27_4(unittest.TestCase):
    """R27-4 Two different filter sets never share an incorrect cached page."""

    def scenario(self):
        api = F.build(cache=True)
        warm = [api.get("/api/v1/tenders?" + s) for s in SETS]
        served = [api.get("/api/v1/tenders?" + s) for s in reversed(SETS)][::-1]
        return api, warm, served

    def test_group(self):
        api, warm, served = self.scenario()
        uncached = [F.build().get("/api/v1/tenders?" + s) for s in SETS]
        self.assertEqual([r.body for r in served], [r.body for r in uncached])
        self.assertEqual([r.body for r in warm], [r.body for r in uncached])
        self.assertEqual(len(api.cache.entries), len(SETS) - 1)
        self.assertEqual(warm[-1].body, warm[-2].body)
        self.assertEqual(len({r.body for r in served}), len(SETS) - 1)
        self.assertEqual([F.ids(r) for r in served[:2]], [["syn-r27-001", "syn-r27-010"],
                                                          ["syn-r27-002", "syn-r27-005"]])
        _, _, replay = self.scenario()
        self.assertEqual([sha(r.body) for r in replay], [sha(r.body) for r in served])


if __name__ == "__main__":
    unittest.main()
