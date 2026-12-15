"""R27 group 5 (consumer tests): A, B and A-prime runs of the website consumer on synthetic notices."""
import json
import unittest

from v3.r27 import consumers as W
from v3.r27 import fixtures as F
from v3.r27.api import Response
from v3.r27.model import sha

PAGE3 = ["syn-r27-001", "syn-r27-002", "syn-r27-005"]


class TestR27_21(unittest.TestCase):
    """R27.21 Phone and desktop render the same notice IDs from one API page."""

    def run_original(self, layout="desktop"):
        site = W.Site(F.build())
        return site, site.view("q=construction&page_size=3", layout)

    def test_a_original(self):
        _, view = self.run_original()
        cards = W.read(view["html"])["cards"]
        self.assertEqual([c["id"] for c in cards], PAGE3)
        self.assertEqual(W.compare(view["pages"], cards), [])

    def test_b_changed(self):
        _, desktop = self.run_original()
        site, phone = self.run_original("phone")
        self.assertEqual(sha(json.dumps(phone["pages"]).encode()), sha(json.dumps(desktop["pages"]).encode()))
        self.assertIn('<article class="notice"', phone["html"])
        self.assertNotIn("<tr", phone["html"])
        cards = W.read(phone["html"])["cards"]
        self.assertEqual(cards, W.read(desktop["html"])["cards"])
        self.assertEqual([c["id"] for c in cards], PAGE3)
        self.assertEqual(W.compare(phone["pages"], cards), [])
        self.assertEqual(W.compare(phone["pages"], cards[:2]), [{"position": 2, "field": "count"}])
        self.assertEqual(site.requests, ["/api/v1/tenders?q=construction&page_size=3"])

    def test_a_replay(self):
        first = self.run_original()[1]
        self.run_original("phone")
        self.assertEqual(self.run_original()[1]["html"], first["html"])


class TestR27_22(unittest.TestCase):
    """R27.22 Every response names its edition, also when the result set is empty."""

    def run_original(self, query="edition=current&q=construction"):
        api = F.build()
        return api, api.get("/api/v1/tenders?" + query)

    def test_a_original(self):
        api, r = self.run_original()
        self.assertEqual(r.json()["edition"], {"name": "current", "snapshot": api.store.latest["current"],
                                               "as_of": "2026-12-14T08:00:00Z"})
        self.assertEqual(r.json()["total"], 4)

    def test_b_changed(self):
        api, current = self.run_original()
        _, r = self.run_original("edition=archive&q=anganwadi")
        body = r.json()
        self.assertEqual((r.status, body["items"], body["total"], body["next"]), (200, [], 0, None))
        self.assertEqual(body["edition"], {"name": "archive", "snapshot": api.store.latest["archive"],
                                           "as_of": "2026-01-31T00:00:00Z"})
        self.assertEqual(W.read(W.render([body], "phone"))["edition"], "archive")
        self.assertEqual(sha(self.run_original()[1].body), sha(current.body))
        bad = self.run_original("edition=draft&q=anganwadi")[1]
        self.assertEqual(bad.json()["error"]["fields"][0]["field"], "edition")

    def test_a_replay(self):
        first = self.run_original()[1]
        self.run_original("edition=archive&q=anganwadi")
        self.assertEqual(sha(self.run_original()[1].body), sha(first.body))


BOUNDARY = "/api/v1/tenders?q=boundary%20wall"


class TestR27_23(unittest.TestCase):
    """R27.23 Archive matches never count toward the current edition's total, cached or not."""

    def run_original(self):
        api = F.build(archive=[F.record("syn-r27-053")], counts=True)
        return api, api.get(BOUNDARY), api.get(BOUNDARY + "&edition=archive")

    def test_a_original(self):
        api, current, archive = self.run_original()
        self.assertEqual((F.ids(current), current.json()["total"]), (["syn-r27-001"], 1))
        self.assertEqual(archive.json()["total"], 0)
        self.assertEqual(sorted(api.counts.values()), [0, 1])

    def test_b_changed(self):
        api, before, _ = self.run_original()
        api.store.publish("archive", [F.record(i) for i in ("syn-r27-051", "syn-r27-052", "syn-r27-053")],
                          "2026-02-28T00:00:00Z")
        archive = api.get(BOUNDARY + "&edition=archive")
        self.assertEqual((F.ids(archive), archive.json()["total"]), (["syn-r27-052", "syn-r27-051"], 2))
        current = api.get(BOUNDARY)
        self.assertEqual((F.ids(current), current.json()["total"]), (["syn-r27-001"], 1))
        self.assertEqual(current.body, before.body)
        fresh = F.build(archive=[F.record(i) for i in ("syn-r27-051", "syn-r27-052")], counts=True)
        self.assertEqual(fresh.get(BOUNDARY).json()["total"], 1)

    def test_a_replay(self):
        _, first, _ = self.run_original()
        api, again, _ = self.run_original()
        self.assertEqual(sha(again.body), sha(first.body))
        self.assertEqual(len(api.counts), 2)


class TestR27_24(unittest.TestCase):
    """R27.24 Stale and unavailable feeds give distinct warnings and never substitute archived notices."""

    def run_original(self, last="2026-12-13T20:00:00Z"):
        api = F.build(feed=(last, 21600))
        site = W.Site(api)
        return api, site, site.view("q=boundary%20wall")

    def test_a_original(self):
        _, site, view = self.run_original()
        page = view["pages"][0]
        self.assertEqual([i["id"] for i in page["items"]], ["syn-r27-001"])
        self.assertEqual(page["warnings"], [{"code": "feed_stale", "edition": "current",
                                             "last_success": "2026-12-13T20:00:00Z"}])
        self.assertNotIn("alternatives", page)
        self.assertEqual(W.read(view["html"])["warnings"], [("feed_stale", "current")])

    def test_b_changed(self):
        api, _, stale = self.run_original()
        archive = api.get("/api/v1/tenders?q=boundary%20wall&edition=archive")
        api, site, view = self.run_original(last=None)
        page = view["pages"][0]
        self.assertEqual((page["items"], page["total"], page["edition"]["name"]), ([], 0, "current"))
        self.assertEqual(page["warnings"], [{"code": "feed_unavailable", "edition": "current",
                                             "last_success": None}])
        self.assertEqual(page["alternatives"], {"archive": "/api/v1/tenders?q=boundary+wall&sort=closing"
                                                           "&page_size=12&edition=archive"})
        shown = W.read(view["html"])
        self.assertEqual((shown["cards"], shown["warnings"]), ([], [("feed_unavailable", "current")]))
        self.assertEqual(shown["archive_link"], page["alternatives"]["archive"])
        self.assertNotIn("syn-r27-05", view["html"])
        self.assertEqual(site.requests, ["/api/v1/tenders?q=boundary%20wall"])
        self.assertEqual(api.get("/api/v1/tenders/syn-r27-001").json()["error"]["code"], "not_found")
        again = api.get("/api/v1/tenders?q=boundary%20wall&edition=archive")
        self.assertEqual((again.body, F.ids(again)), (archive.body, ["syn-r27-052", "syn-r27-051"]))
        self.assertNotEqual(W.read(stale["html"])["warnings"], shown["warnings"])

    def test_a_replay(self):
        first = self.run_original()[2]
        self.run_original(last=None)
        self.assertEqual(self.run_original()[2]["html"], first["html"])


class SwapSecondPage:
    """R27.25 stub API that answers page two with two adjacent records swapped."""

    def __init__(self, api, first, second):
        self.api, self.pair = api, (first, second)

    def get(self, url, headers=None):
        r = self.api.get(url, headers)
        if "cursor=" not in url:
            return r
        body = r.json()
        got = [i["id"] for i in body["items"]]
        a, b = got.index(self.pair[0]), got.index(self.pair[1])
        assert b == a + 1
        body["items"][a], body["items"][b] = body["items"][b], body["items"][a]
        return Response(r.status, r.headers, json.dumps(body).encode())


PAGES4 = [["syn-r27-001", "syn-r27-003", "syn-r27-004", "syn-r27-002"],
          ["syn-r27-005", "syn-r27-006", "syn-r27-008", "syn-r27-009"]]


class TestR27_25(unittest.TestCase):
    """R27.25 Cards over pages 1-2 match each API record by position, including a swapped tied pair."""

    def run_original(self, swap=False):
        api = F.build()
        site = W.Site(SwapSecondPage(api, "syn-r27-008", "syn-r27-009") if swap else api)
        view = site.view("page_size=4", "phone", pages=2)
        return view, W.read(view["html"])["cards"]

    def test_a_original(self):
        view, cards = self.run_original()
        self.assertEqual([[i["id"] for i in p["items"]] for p in view["pages"]], PAGES4)
        self.assertEqual(W.compare(view["pages"], cards), [])
        self.assertEqual(cards[6]["checked"], F.record("syn-r27-008")["checked"])
        self.assertEqual(cards[3]["closing"], "2026-12-19")

    def test_b_changed(self):
        plain, plain_cards = self.run_original()
        view, cards = self.run_original(swap=True)
        tied = view["pages"][1]["items"][2:]
        self.assertEqual([(i["id"], i["closing"]["value"]) for i in tied],
                         [("syn-r27-009", "2026-12-22T15:00"), ("syn-r27-008", "2026-12-22T15:00")])
        self.assertEqual([c["id"] for c in cards[6:]], ["syn-r27-009", "syn-r27-008"])
        self.assertEqual(W.compare(view["pages"], cards), [])
        self.assertEqual(cards[:4], plain_cards[:4])
        self.assertEqual({(m["position"], m["field"]) for m in W.compare(plain["pages"], cards)},
                         {(p, f) for p in (6, 7) for f in ("id", "title", "estimate", "checked")})

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(swap=True)
        self.assertEqual(self.run_original(), first)


class TestGroupR27_5(unittest.TestCase):
    """R27-5 With no current success, the page stays empty and labelled while the archive is only a link."""

    def scenario(self):
        api = F.build(feed=(None, 21600))
        site = W.Site(api)
        current = site.view("q=boundary%20wall", "desktop")
        archive = W.Site(api).view("q=boundary%20wall&edition=archive", "desktop")
        return api, site, current, archive

    def test_group(self):
        api, site, current, archive = self.scenario()
        shown = W.read(current["html"])
        self.assertEqual((shown["edition"], shown["cards"]), ("current", []))
        self.assertEqual(shown["warnings"], [("feed_unavailable", "current")])
        self.assertTrue(shown["archive_link"].endswith("&edition=archive"))
        self.assertEqual(site.requests, ["/api/v1/tenders?q=boundary%20wall"])
        listed = W.read(archive["html"])
        self.assertEqual((listed["edition"], [c["id"] for c in listed["cards"]], listed["warnings"]),
                         ("archive", ["syn-r27-052", "syn-r27-051"], []))
        self.assertEqual(api.get("/api/v1/tenders/syn-r27-052").json()["error"]["code"], "not_found")
        self.assertEqual(api.get("/api/v1/tenders/syn-r27-052?edition=archive").status, 200)
        replay = self.scenario()
        self.assertEqual((replay[2]["html"], replay[3]["html"]), (current["html"], archive["html"]))


if __name__ == "__main__":
    unittest.main()
