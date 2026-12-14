"""R29 group 1 (first view): A, B and A-prime runs on synthetic current and archive editions."""
import copy
import unittest

from v3.r29 import firstview as V
from v3.r29 import fixtures as F
from v3.r29.core import Rejected, digest

CURRENT_IDS = ["CUR-BR-101", "CUR-BR-103", "CUR-UP-102"]
STALE_NOW = "2026-12-14T12:00:00Z"  # 6.5 h after the current edition was built; its limit is 6 h


def fresh(url="/", pointer=None, editions=None, now=F.NOW):
    return V.open_search(url, F.pointer() if pointer is None else pointer,
                         F.editions() if editions is None else editions, V.QueryCache(), now)


class TestR29_01(unittest.TestCase):
    """R29.01 A blank search URL opens the verified current edition when it is available."""

    def test_a_original(self):
        view = fresh()
        self.assertEqual((view["edition"], view["kind"]), ("E-CUR-7", "current"))
        self.assertEqual(view["ids"], CURRENT_IDS)
        self.assertIsNone(view["warning"])
        self.assertEqual(view["badge"], "Live · checked 14 Dec 2026, 11:00 IST")

    def test_b_changed(self):
        editions = F.editions()
        archive_before = digest(editions["E-ARC-3"])
        # Fresh context, both editions available: the archive is newer-looking by count of notices only.
        editions["E-ARC-3"]["notices"] += F.archive_notices()[:1]
        view = fresh(editions=editions)
        self.assertEqual(view["edition"], "E-CUR-7")
        self.assertFalse({"ARC-BR-001", "ARC-BR-002"} & set(view["ids"]))
        # The guard: an unverified current edition is never opened; the page warns instead.
        unverified = copy.deepcopy(F.editions())
        unverified["E-CUR-7"]["verified"] = False
        refused = fresh(editions=unverified)
        self.assertEqual((refused["edition"], refused["ids"]), (None, []))
        self.assertEqual(refused["warning"], "Current notices are unavailable. No current results are shown.")
        # Sibling: the archive edition itself is untouched apart from the appended fixture row.
        editions["E-ARC-3"]["notices"].pop()
        self.assertEqual(digest(editions["E-ARC-3"]), archive_before)

    def test_a_replay(self):
        first = fresh()
        fresh(editions=dict(F.editions(), **{"E-CUR-7": dict(F.editions()["E-CUR-7"], verified=False)}))
        again = fresh()
        self.assertEqual(V.view_digest(again), V.view_digest(first))
        self.assertEqual(len(again["ids"]), len(set(again["ids"])))


class TestR29_02(unittest.TestCase):
    """R29.02 Archive records appear only after an explicit archive choice; the cache is split by edition."""

    def run_original(self, cache):
        return V.open_search("/?edition=archive&q=patna+road", F.pointer(), F.editions(), cache, F.NOW)

    def test_a_original(self):
        view = self.run_original(V.QueryCache())
        self.assertEqual((view["edition"], view["kind"], view["ids"]), ("E-ARC-3", "archive", ["ARC-BR-001"]))
        self.assertEqual(view["badge"], "Archive edition E-ARC-3 · built 30 Jun 2025, 05:30 IST")

    def test_b_changed(self):
        cache = V.QueryCache()
        warmed = self.run_original(cache)
        archive_key = cache.key("E-ARC-3", {"q": "patna road"})
        archive_entry = digest(cache.entries[archive_key])
        current = V.open_search("/?q=patna+road", F.pointer(), F.editions(), cache, F.NOW)
        self.assertEqual((current["edition"], current["ids"]), ("E-CUR-7", ["CUR-BR-101"]))
        self.assertNotIn("ARC-BR-001", current["ids"])
        self.assertEqual((cache.runs, len(cache.entries)), (2, 2))
        self.assertEqual(sorted(k[0] for k in cache.entries), ["E-ARC-3", "E-CUR-7"])
        # Sibling: the warmed archive entry is unchanged by the current search.
        self.assertEqual(cache.entries[archive_key]["ids"], warmed["ids"])
        self.assertEqual(digest(cache.entries[archive_key]), archive_entry)
        with self.assertRaises(Rejected) as refused:
            V.open_search("/?edition=E-ARC-3&q=patna", F.pointer(), F.editions(), cache, F.NOW)
        self.assertEqual(refused.exception.reason, "unknown_edition_choice")

    def test_a_replay(self):
        first = self.run_original(V.QueryCache())
        cache = V.QueryCache()
        self.run_original(cache)
        again = self.run_original(cache)
        self.assertEqual(V.view_digest(again), V.view_digest(first))
        self.assertEqual((cache.runs, len(cache.entries)), (1, 1))


class TestR29_03(unittest.TestCase):
    """R29.03 The coverage link names the active edition and the sources that built it."""

    def run_original(self):
        return V.coverage_link(F.editions()["E-CUR-7"], F.channels())

    def test_a_original(self):
        link = self.run_original()
        self.assertEqual(link["href"], "/coverage?edition=E-CUR-7")
        self.assertEqual(link["sources"], ["Synthetic Bihar e-procurement channel",
                                           "Synthetic Uttar Pradesh e-tender channel",
                                           "Synthetic central procurement channel"])

    def test_b_changed(self):
        base = self.run_original()
        rebuilt = dict(F.editions()["E-CUR-7"], id="E-CUR-8", manifest=["ch-br-eproc", "ch-cppp"])
        link = V.coverage_link(rebuilt, F.channels())
        self.assertEqual(link["href"], "/coverage?edition=E-CUR-8")
        self.assertNotIn("Synthetic Uttar Pradesh e-tender channel", link["sources"])
        self.assertEqual(len(link["sources"]), 2)
        self.assertEqual(link["label"], "Sources in edition E-CUR-8 (2)")
        # Sibling: the previous edition's link and source list are unchanged.
        self.assertEqual(digest(self.run_original()), digest(base))
        with self.assertRaises(Rejected) as refused:
            V.coverage_link(dict(rebuilt, manifest=["ch-br-eproc", "ch-unknown"]), F.channels())
        self.assertEqual(refused.exception.reason, "unregistered_channel")

    def test_a_replay(self):
        first = self.run_original()
        V.coverage_link(dict(F.editions()["E-CUR-7"], id="E-CUR-8", manifest=["ch-cppp"]), F.channels())
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR29_04(unittest.TestCase):
    """R29.04 Back from a detail restores the department and district controls from the URL."""

    URL = "/?department=auth-br-rcd&district=br-patna"

    def run_original(self):
        c = V.controls(self.URL, F.department_options(), F.district_options())
        return c, fresh(self.URL)

    def test_a_original(self):
        c, view = self.run_original()
        self.assertEqual(V.selected(c["department"]), ["Road Construction Department, Bihar"])
        self.assertEqual(V.selected(c["district"]), ["Patna, Bihar"])
        self.assertEqual(view["ids"], ["CUR-BR-101"])
        self.assertEqual(view["lots"], {"CUR-BR-101": ["01"]})

    def test_b_changed(self):
        base_controls, base_view = self.run_original()
        history = V.History(self.URL)
        history.push(self.URL + "&notice=CUR-BR-101&lot=01")
        opened = V.controls(history.entries[-1], F.department_options(), F.district_options())
        self.assertTrue(opened["detail_open"])
        returned = history.back()
        c = V.controls(returned, F.department_options(), F.district_options())
        self.assertFalse(c["detail_open"])
        self.assertEqual(V.selected(c["department"]), ["Road Construction Department, Bihar"])
        self.assertEqual(V.selected(c["district"]), ["Patna, Bihar"])
        self.assertEqual(c, base_controls)
        self.assertEqual(fresh(returned)["ids"], base_view["ids"])
        # Sibling: every other option stays unmarked.
        self.assertEqual(sum(o["selected"] for o in c["department"] + c["district"]), 2)
        with self.assertRaises(Rejected) as refused:
            V.controls("/?district=br-nowhere", F.department_options(), F.district_options())
        self.assertEqual(refused.exception.reason, "unknown_district")

    def test_a_replay(self):
        first = self.run_original()
        h = V.History(self.URL)
        h.push(self.URL + "&notice=CUR-BR-101&lot=01")
        h.back()
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR29_05(unittest.TestCase):
    """R29.05 Without a current pointer the page warns, keeps the list empty and links to the archive."""

    def test_a_original(self):
        view = fresh()
        self.assertEqual(view["ids"], CURRENT_IDS)
        self.assertEqual(view["archive_link"], {"href": "/?edition=archive", "label": "Archive"})

    def test_b_changed(self):
        editions = F.editions()
        archive_before = digest(editions["E-ARC-3"])
        view = fresh(pointer={"archive": "E-ARC-3"}, editions=editions)
        self.assertEqual((view["edition"], view["ids"], view["lots"]), (None, [], {}))
        self.assertEqual(view["warning"], "Current notices are unavailable. No current results are shown.")
        self.assertEqual(view["archive_link"], {"href": "/?edition=archive", "label": "Open the archive separately"})
        self.assertEqual(view["badge"], "Current notices unavailable")
        # The archive is reachable only through its own link, and is complete and unchanged.
        archive = V.open_search(view["archive_link"]["href"], {"archive": "E-ARC-3"}, editions, V.QueryCache(), F.NOW)
        self.assertEqual(archive["ids"], ["ARC-BR-001", "ARC-BR-002"])
        self.assertTrue(editions["E-ARC-3"]["complete"])
        self.assertEqual(digest(editions["E-ARC-3"]), archive_before)

    def test_a_replay(self):
        first = fresh()
        fresh(pointer={"archive": "E-ARC-3"})
        self.assertEqual(V.view_digest(fresh()), V.view_digest(first))


class TestGroupR29_1(unittest.TestCase):
    """R29-1 A stale snapshot never displays an unqualified live badge."""

    def scenario(self, now):
        editions, cache = F.editions(), V.QueryCache()
        url = "/?department=auth-br-rcd&district=br-patna"
        history = V.History(url)
        history.push(url + "&notice=CUR-BR-101&lot=01")
        views = {
            "first": V.open_search("/", F.pointer(), editions, cache, now),
            "archive": V.open_search("/?edition=archive", F.pointer(), editions, cache, now),
            "back": V.open_search(history.back(), F.pointer(), editions, cache, now),
            "no_pointer": V.open_search("/", {"archive": "E-ARC-3"}, editions, cache, now),
            "no_limit": V.open_search("/", F.pointer(), dict(editions, **{"E-CUR-7": dict(
                editions["E-CUR-7"], max_age_minutes=None)}), V.QueryCache(), now),
        }
        coverage = V.coverage_link(editions["E-CUR-7"], F.channels())
        return {k: v["badge"] for k, v in views.items()}, coverage["href"]

    def test_group(self):
        badges, coverage = self.scenario(STALE_NOW)
        self.assertEqual(badges["first"], "Not live · stale · last checked 14 Dec 2026, 11:00 IST")
        self.assertEqual(badges["back"], badges["first"])
        self.assertEqual(badges["archive"], "Archive edition E-ARC-3 · built 30 Jun 2025, 05:30 IST")
        self.assertEqual(badges["no_pointer"], "Current notices unavailable")
        self.assertEqual(badges["no_limit"], "Not live · freshness unknown · last checked 14 Dec 2026, 11:00 IST")
        self.assertFalse([b for b in badges.values() if b.startswith("Live")])
        self.assertEqual(coverage, "/coverage?edition=E-CUR-7")
        # Fresh snapshot: the badge may read Live, but only with its check time.
        fresh_badges, _ = self.scenario(F.NOW)
        self.assertEqual(fresh_badges["first"], "Live · checked 14 Dec 2026, 11:00 IST")
        self.assertNotIn("Live", [b.strip() for b in fresh_badges.values()])
        # Replay unchanged: equal digest.
        self.assertEqual(digest(self.scenario(STALE_NOW)), digest((badges, coverage)))


if __name__ == "__main__":
    unittest.main()
