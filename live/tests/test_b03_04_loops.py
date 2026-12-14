import _b03_1_support as S  # arms the tripwire before live code loads
import unittest

from live.scan import (PageView, canonical, cursor_digest, normalise_cursor, persist)

Tripwire = S.Tripwire
A = [f"NIT-{n:02d}/2026-27" for n in range(1, 10)]
rows = S.rows


def run(site, start="a", **extra):
    return S.run(site, limit=50, start=start, **extra)


def cycle():
    return S.Site({"a": rows(1, A[0:2], "b"), "b": rows(2, A[2:4], "a")})


class Loops(unittest.TestCase):
    def test_repeated_next_link_stops_with_explicit_gap(self):
        site = cycle()
        record = run(site)
        self.assertEqual(site.calls, ["a", "b"])
        self.assertEqual(record["gaps"], [dict(page=3, cursor_sha256=cursor_digest("a"),
                                               reason="loop_detected")])
        self.assertEqual((record["refs"], record["terminal"], record["complete"],
                          record["requests"]), (A[:4], False, False, 2))
        self.assertEqual([p["page"] for p in record["pages"]], [1, 2])

    def test_self_loop_and_longer_cycle(self):
        site = S.Site({"a": rows(1, A[0:2], "a")})
        record = run(site)
        self.assertEqual(site.calls, ["a"])
        self.assertEqual([g["reason"] for g in record["gaps"]], ["loop_detected"])
        site = S.Site({"a": rows(1, A[0:2], "b"), "b": rows(2, A[2:4], "c"),
                       "c": rows(3, A[4:6], "b")})
        record = run(site)
        self.assertEqual(site.calls, ["a", "b", "c"])
        self.assertEqual(record["gaps"][0]["cursor_sha256"], cursor_digest("b"))

    def test_cosmetic_cursor_variant_is_still_a_loop(self):
        site = S.Site({"a?x=1&y=2": rows(1, A[0:2], "b"), "b": rows(2, A[2:4], "a;jsessionid=Z9?y=2&x=1&JSESSIONID=Q")})
        record = run(site, start="a?x=1&y=2")
        self.assertEqual(site.calls, ["a?x=1&y=2", "b"])
        self.assertEqual([g["reason"] for g in record["gaps"]], ["loop_detected"])
        site = S.Site({"a": rows(1, A[0:2], "b"), "b": rows(2, A[2:4], "a?PHPSESSID=abc123")})
        record = run(site)
        self.assertLessEqual(record["requests"], 3)
        self.assertEqual([g["reason"] for g in record["gaps"]], ["loop_detected"])
        self.assertFalse(record["complete"])

    def test_cursor_normalisation(self):
        same = "https://etender.example/list?a=1&b=2"
        for raw in ("https://etender.example/list?b=2&a=1",
                    "https://etender.example/list;jsessionid=XYZ?a=1&b=2",
                    "https://etender.example/list?a=1&JSessionID=9&b=2",
                    "https://etender.example/list?a=1&ASP.NET_SessionId=9&b=2",
                    "https://etender.example/list?ASPSESSIONIDQQCDDRAB=9&a=1&b=2",
                    "https://etender.example/list?a=1&cftoken=1&CFID=2&b=2&sess_id=3"):
            self.assertEqual(normalise_cursor(raw), same, raw)
        self.assertNotEqual(cursor_digest(same), cursor_digest(same.replace("a=1", "a=2")))
        # A stable sort keeps repeated names in their original order.
        self.assertEqual(normalise_cursor("p?b=2&a=2&a=1"), "p?a=2&a=1&b=2")
        self.assertEqual(normalise_cursor("c1"), "c1")

    def test_repeated_page_with_fresh_cursors_is_a_loop(self):
        # Every link is new and the rows never advance: the page fingerprint repeats.
        site = S.Site({"a": rows(1, A[0:4], "b"), "b": rows(2, A[0:4], "c")})
        record = run(site)
        self.assertEqual([(g["page"], g["reason"]) for g in record["gaps"]], [(2, "repeated_page")])
        self.assertFalse(record["complete"])
        self.assertEqual(site.calls, ["a", "b"])

    def test_endless_fresh_chain_is_bounded(self):
        class Endless:
            calls = 0

            async def __call__(self, cursor, purpose="walk", attempt=1):
                self.calls += 1
                n = int(cursor)
                return S.mk(n, [f"2026_PWD_{n:06d}_1"], str(n + 1))

        site = Endless()
        record = run(site, start="1", max_pages=7)
        self.assertEqual(site.calls, 7)
        self.assertEqual([(d["page"], d["reason"]) for d in record["deferred"]], [(8, "page_limit")])
        self.assertFalse(record["complete"])

    def test_mutation_never_becomes_success_and_replay_is_identical(self):
        # Breaking the cycle (b ends the list) completes; keeping it never does.
        broken = S.Site({"a": rows(1, A[0:2], "b"), "b": rows(2, A[2:4], None)})
        self.assertTrue(run(broken)["complete"])
        store = {}
        one, two = run(cycle()), run(cycle())
        self.assertEqual(canonical(one).encode(), canonical(two).encode())
        self.assertEqual([persist(store, r) for r in (one, two)], [True, False])
        self.assertEqual(len(store), 1)
        self.assertFalse(one["complete"])


if __name__ == "__main__":
    unittest.main()
