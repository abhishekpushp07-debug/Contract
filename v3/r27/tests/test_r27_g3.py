"""R27 group 3 (consistent pagination): A, B and A-prime runs on synthetic notices."""
import base64
import json
import unittest
from urllib.parse import quote

from v3.r27 import contract as C
from v3.r27 import fixtures as F
from v3.r27 import paging as G
from v3.r27.model import sha

ORDER = ["syn-r27-001", "syn-r27-003", "syn-r27-004", "syn-r27-002", "syn-r27-005", "syn-r27-006",
         "syn-r27-008", "syn-r27-009", "syn-r27-010", "syn-r27-007"]
PATNA = "/api/v1/tenders?district=Patna&page_size=2"


def follow(api, base, token):
    return api.get(base + "&cursor=" + quote(token, safe=""))


def walk(api, base, between=None):
    pages, snapshots, r = [], [], api.get(base)
    while True:
        body = r.json()
        pages.append([i["id"] for i in body["items"]])
        snapshots.append(body["edition"]["snapshot"])
        if between:
            between(len(pages))
        if not body["next"]:
            return pages, snapshots
        r = follow(api, base, body["next"])


class TestR27_11(unittest.TestCase):
    """R27.11 Equal closing instants order repeatably by stable notice ID, also across a page edge."""

    def run_original(self, records=None, size=3):
        api = F.build(records)
        return walk(api, f"/api/v1/tenders?page_size={size}")[0]

    def test_a_original(self):
        pages = self.run_original()
        self.assertEqual(pages[:2], [ORDER[0:3], ORDER[3:6]])
        self.assertEqual(sum(pages, []), ORDER)

    def test_b_changed(self):
        tied = F.current(F.record("syn-r27-004", closing="2026-12-19T17:00"))
        runs = [self.run_original(tied) for _ in range(3)]
        self.assertEqual(runs[0][0], ["syn-r27-001", "syn-r27-003", "syn-r27-004"])
        self.assertEqual(runs[1], runs[0])
        self.assertEqual(self.run_original(list(reversed(tied))), runs[0])
        straddle = self.run_original(tied, size=2)
        self.assertEqual(straddle[:2], [["syn-r27-001", "syn-r27-003"], ["syn-r27-004", "syn-r27-002"]])
        self.assertEqual(sum(straddle, []), ORDER)
        self.assertEqual(runs[0][2:], self.run_original()[2:])

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(F.current(F.record("syn-r27-004", closing="2026-12-19T17:00")))
        self.assertEqual(self.run_original(), first)


class TestR27_12(unittest.TestCase):
    """R27.12 A Patna cursor cannot continue a Gaya search."""

    def run_original(self):
        api = F.build()
        first = api.get(PATNA)
        return api, first, follow(api, PATNA, first.json()["next"])

    def test_a_original(self):
        _, first, second = self.run_original()
        self.assertEqual((F.ids(first), F.ids(second)),
                         (["syn-r27-001", "syn-r27-003"], ["syn-r27-005", "syn-r27-008"]))

    def test_b_changed(self):
        api, first, second = self.run_original()
        token = first.json()["next"]
        r = follow(api, PATNA.replace("Patna", "Gaya"), token)
        self.assertEqual(r.status, 400)
        self.assertEqual(r.json(), {"error": {
            "code": "cursor_mismatch", "message": C.ERRORS["cursor_mismatch"][1],
            "restart": "/api/v1/tenders?district=Gaya&sort=closing&page_size=2&edition=current"}})
        self.assertNotIn(b"syn-r27", r.body)
        again = follow(api, PATNA, token)
        self.assertEqual(sha(again.body), sha(second.body))

    def test_a_replay(self):
        _, _, first = self.run_original()
        _, _, again = self.run_original()
        self.assertEqual(sha(again.body), sha(first.body))


def tamper(token):
    """R27.13 change one payload character and keep the old signature."""
    body, mac = token.split(".")
    raw = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)).decode()
    changed = raw.replace("syn-r27-003", "syn-r27-002")
    assert sum(a != b for a, b in zip(raw, changed)) == 1
    return base64.urlsafe_b64encode(changed.encode()).rstrip(b"=").decode() + "." + mac


class TestR27_13(unittest.TestCase):
    """R27.13 A cursor altered without a new signature gets a generic validation error and no records."""

    def run_original(self):
        api = F.build()
        first = api.get(PATNA)
        return api, first.json()["next"], follow(api, PATNA, first.json()["next"])

    def test_a_original(self):
        _, token, second = self.run_original()
        self.assertEqual(F.ids(second), ["syn-r27-005", "syn-r27-008"])
        self.assertEqual(json.loads(base64.urlsafe_b64decode(token.split(".")[0] + "==="))["k"],
                         [0, "2026-12-19", "17:00", "syn-r27-003"])

    def test_b_changed(self):
        api, token, second = self.run_original()
        for forged in (tamper(token), token[:-1] + ("A" if token[-1] != "A" else "B")):
            r = follow(api, PATNA, forged)
            self.assertEqual((r.status, r.json()), (400, {"error": {
                "code": "invalid_cursor", "message": C.ERRORS["invalid_cursor"][1]}}))
            self.assertNotIn(b"syn-r27", r.body)
        self.assertEqual(sha(follow(api, PATNA, token).body), sha(second.body))

    def test_a_replay(self):
        _, _, first = self.run_original()
        _, _, again = self.run_original()
        self.assertEqual(sha(again.body), sha(first.body))


class TestR27_14(unittest.TestCase):
    """R27.14 A Patna cursor one second past expiry yields 410 and a cursor-free restart URL with the same filters."""

    def run_original(self, late=0):
        api = F.build()
        token = api.get(PATNA).json()["next"]
        expires = json.loads(base64.urlsafe_b64decode(token.split(".")[0] + "==="))["x"]
        self.assertEqual(expires, F.START + 2 * G.CURSOR_TTL)
        api.clock.t = expires + late
        return api, follow(api, PATNA, token)

    def test_a_original(self):
        _, r = self.run_original()
        self.assertEqual((r.status, F.ids(r)), (200, ["syn-r27-005", "syn-r27-008"]))

    def test_b_changed(self):
        api, r = self.run_original(late=1)
        self.assertEqual(r.status, 410)
        restart = r.json()["error"]["restart"]
        self.assertEqual(restart, "/api/v1/tenders?district=Patna&sort=closing&page_size=2&edition=current")
        self.assertNotIn("cursor", restart)
        self.assertNotIn(b"syn-r27", r.body)
        fresh = api.get(restart)
        self.assertEqual((fresh.status, F.ids(fresh)), (200, ["syn-r27-001", "syn-r27-003"]))
        self.assertEqual(F.ids(follow(api, PATNA, fresh.json()["next"])), ["syn-r27-005", "syn-r27-008"])

    def test_a_replay(self):
        _, first = self.run_original()
        _, again = self.run_original()
        self.assertEqual(sha(again.body), sha(first.body))


NEW_TOP = dict(F.record("syn-r27-001"), id="syn-r27-011", title="Urgent culvert repair",
               closing="2026-12-15T10:00", evidence=[])


class TestR27_15(unittest.TestCase):
    """R27.15 A full walk returns each starting snapshot ID once despite a later insertion."""

    def run_original(self, insert=False):
        api = F.build()
        start = api.store.latest["current"]
        frozen = [r["id"] for r in G.ordered(api.store.snapshots[start]["records"])]

        def between(n):
            if insert and n == 1:
                api.store.publish("current", F.current(NEW_TOP), "2026-12-14T08:30:00Z")

        pages, snapshots = walk(api, "/api/v1/tenders?page_size=3", between)
        return api, start, frozen, pages, snapshots

    def test_a_original(self):
        _, start, frozen, pages, snapshots = self.run_original()
        self.assertEqual(frozen, ORDER)
        self.assertEqual(G.compare_walk(frozen, pages), {"ok": True, "duplicates": [], "missing": [],
                                                         "unexpected": [], "pages": 4, "count": 10})
        self.assertEqual(set(snapshots), {start})

    def test_b_changed(self):
        api, start, frozen, pages, snapshots = self.run_original(insert=True)
        self.assertEqual(G.compare_walk(frozen, pages)["ok"], True)
        self.assertEqual(set(snapshots), {start})
        self.assertNotIn("syn-r27-011", sum(pages, []))
        fresh, _ = walk(api, "/api/v1/tenders?page_size=3")
        self.assertEqual(sum(fresh, []), ["syn-r27-011"] + ORDER)
        # The comparison itself counts multiplicity: an offset pager would repeat the page edge.
        offset_pages = [ORDER[0:3], ["syn-r27-004"] + ORDER[3:5], ORDER[5:8], ORDER[8:]]
        report = G.compare_walk(frozen, offset_pages)
        self.assertEqual((report["ok"], report["duplicates"], report["missing"], report["count"]),
                         (False, ["syn-r27-004"], [], 11))

    def test_a_replay(self):
        first = self.run_original()[3]
        self.run_original(insert=True)
        self.assertEqual(self.run_original()[3], first)


MIDDLE = dict(F.record("syn-r27-005"), id="syn-r27-012", title="Construction of ramp", closing="2026-12-20T09:00")


class TestGroupR27_3(unittest.TestCase):
    """R27-3 Insertions between pages neither duplicate nor skip older results."""

    def scenario(self):
        api = F.build()
        start = api.store.latest["current"]
        frozen = [r["id"] for r in G.ordered(api.store.snapshots[start]["records"])]

        def between(n):
            if n == 1:
                api.store.publish("current", F.current(MIDDLE), "2026-12-14T08:20:00Z")
            if n == 2:
                api.store.publish("current", F.current(MIDDLE, NEW_TOP), "2026-12-14T08:40:00Z")

        pages, snapshots = walk(api, "/api/v1/tenders?page_size=3", between)
        return api, frozen, pages, snapshots, start

    def test_group(self):
        api, frozen, pages, snapshots, start = self.scenario()
        self.assertEqual(G.compare_walk(frozen, pages), {"ok": True, "duplicates": [], "missing": [],
                                                         "unexpected": [], "pages": 4, "count": 10})
        self.assertEqual(set(snapshots), {start})
        latest = api.store.snapshots[api.store.latest["current"]]["records"]
        self.assertEqual(len(latest), 12)
        replay = self.scenario()
        self.assertEqual((replay[2], replay[4]), (pages, start))


if __name__ == "__main__":
    unittest.main()
