"""R28 group 5 (decision filters): A, B and A-prime runs on synthetic notices and filter states."""
import unittest

from v3.r28 import decision as X
from v3.r28 import engine as E
from v3.r28 import fixtures as F
from v3.r28.core import Rejected, digest
from v3.r28.decision import Filters

RCD = "Road Construction Department, Bihar"


def by_id(notices, nid):
    return next(n for n in notices if n["id"] == nid)


class TestR28_21(unittest.TestCase):
    """R28.21 Status is resolved at query time and survives a Department reset."""

    START = Filters({"q": "road", "department": RCD, "status": "active"})

    def run_original(self, f=None):
        return E.search(F.g5_status(), f or self.START, F.registry(), F.NOW)["ids"]

    def test_a_original(self):
        self.assertEqual(self.run_original(), ["ACT-1"])
        self.assertEqual({n["id"]: X.resolve_status(n, F.NOW) for n in F.g5_status()},
                         {"ACT-1": "active", "CAN-2": "cancelled", "EXP-3": "closed", "ACT-4": "active"})

    def test_b_changed(self):
        base = self.run_original()
        cleared = self.START.clear("department")
        self.assertEqual(cleared.as_dict(), {"q": "road", "status": "active"})
        self.assertEqual(self.run_original(cleared), ["ACT-1"])
        self.assertEqual(by_id(F.g5_status(), "CAN-2")["listed_status"], "open")
        self.assertEqual(self.run_original(cleared.set(status="cancelled")), ["CAN-2"])
        self.assertEqual(self.run_original(cleared.set(status="closed")), ["EXP-3"])
        # Sibling: without a status filter all three road notices match the text; ACT-4 never does.
        self.assertEqual(self.run_original(cleared.clear("status")), ["ACT-1", "CAN-2", "EXP-3"])
        self.assertEqual(base, ["ACT-1"])

    def test_a_replay(self):
        first = self.run_original()
        self.run_original(self.START.clear("department"))
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR28_22(unittest.TestCase):
    """R28.22 A recent verified corrigendum qualifies even when the invitation is older than the filter."""

    SINCE = Filters({"amended_since": "2026-12-07"})

    def run_original(self, notices=None):
        return E.search(notices or F.g5_amendments(), self.SINCE, F.registry(), F.NOW)["ids"]

    def test_a_original(self):
        self.assertEqual(self.run_original(), ["REC-5"])

    def test_b_changed(self):
        base = self.run_original()
        notices = F.g5_amendments()
        by_id(notices, "OLD-1")["amendments"].append(F.g5_corrigendum())
        self.assertEqual(self.run_original(notices), ["OLD-1", "REC-5"])
        published = Filters({"published_from": "2026-12-07", "published_to": "2026-12-14"})
        self.assertNotIn("OLD-1", E.search(notices, published, F.registry(), F.NOW)["ids"])
        # Siblings: REC-5 unchanged; recent publication, unverified and older amendments stay out.
        self.assertEqual([i for i in self.run_original(notices) if i != "OLD-1"], base)
        for nid in ("NEW-2", "UNV-3", "OLDAM-4"):
            self.assertFalse(X.amended_since(by_id(notices, nid), "2026-12-07"))

    def test_a_replay(self):
        first = self.run_original()
        notices = F.g5_amendments()
        by_id(notices, "OLD-1")["amendments"].append(F.g5_corrigendum())
        self.run_original(notices)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR28_23(unittest.TestCase):
    """R28.23 Only an available attachment with a download action satisfies the documents filter."""

    WANT = Filters({"documents": "downloadable"})

    def run_original(self, notices=None):
        return E.search(notices or F.g5_documents(), self.WANT, F.registry(), F.NOW)["lots"]

    def test_a_original(self):
        self.assertEqual(self.run_original(), {"DOC-1": ["01"], "DOC-2": ["01"]})

    def test_b_changed(self):
        base = self.run_original()
        notices = F.g5_documents()
        doc1 = by_id(notices, "DOC-1")
        doc1["attachments"][0] = F.attachment("nit", access="restricted", available=False)
        self.assertEqual(len(doc1["attachments"]), 2)
        self.assertEqual(X.downloadable_lots(doc1), [])
        changed = self.run_original(notices)
        self.assertEqual(changed, {"DOC-2": ["01"]})
        # Siblings: DOC-2's lot-level file still counts; DOC-3's unavailable file still does not.
        self.assertEqual(changed["DOC-2"], base["DOC-2"])
        self.assertNotIn("DOC-3", changed)

    def test_a_replay(self):
        first = self.run_original()
        notices = F.g5_documents()
        notices[0]["attachments"][0] = F.attachment("nit", access="restricted", available=False)
        self.run_original(notices)
        self.assertEqual(digest(self.run_original()), digest(first))


def paged_notices():
    return [F.notice(f"V-{i}", "auth-br-rcd", [F.lot("01", F.site("Bihar", "Patna"), estimate=120000000 + i,
                                                      closing=f"2026-12-2{i}T15:00")], title="Synthetic road works")
            for i in range(1, 4)] + [
        F.notice("V-9", "auth-br-rcd", [F.lot("01", F.site("Bihar", "Gaya"), estimate=130000000,
                                              closing="2026-12-29T15:00")], title="Synthetic road works")]


class TestR28_24(unittest.TestCase):
    """R28.24 Clearing District keeps the value limits and drops only it and the dependent cursor."""

    BASE = {"q": "road", "state": "Bihar", "districts": ["Patna"], "estimate_min": "1000000",
            "estimate_max": "2500000", "sort": "closing"}

    def run_original(self):
        f = Filters(self.BASE)
        first = E.page(E.search(paged_notices(), f, F.registry(), F.NOW), f)
        f2 = f.set(cursor=first["next"])
        second = E.page(E.search(paged_notices(), f2, F.registry(), F.NOW), f2)
        return f2, first, second

    def test_a_original(self):
        f2, first, second = self.run_original()
        self.assertEqual((first["items"], second["items"], first["total"]), (["V-1", "V-2"], ["V-3"], 3))
        self.assertEqual(f2.get("cursor"), first["next"])

    def test_b_changed(self):
        f2, _, _ = self.run_original()
        cleared = f2.clear("districts")
        self.assertEqual(cleared.as_dict(), {"estimate_max": "2500000", "estimate_min": "1000000", "q": "road",
                                             "sort": "closing", "state": "Bihar"})
        page = E.page(E.search(paged_notices(), cleared, F.registry(), F.NOW), cleared)
        self.assertEqual((page["items"], page["total"]), (["V-1", "V-2"], 4))
        # Keeping the old cursor after the change would be refused as stale.
        stale = Filters(dict(cleared.as_dict(), cursor=f2.get("cursor")))
        with self.assertRaises(Rejected) as refused:
            E.page(E.search(paged_notices(), stale, F.registry(), F.NOW), stale)
        self.assertEqual(refused.exception.reason, "stale_cursor")
        # Reset-all removes every filter but keeps the text and sort; clearing State also drops its districts.
        self.assertEqual(cleared.reset_all().as_dict(), {"q": "road", "sort": "closing"})
        self.assertEqual(sorted(f2.clear("state").as_dict()), ["estimate_max", "estimate_min", "q", "sort"])
        # Sibling: the original selection object is unchanged.
        self.assertEqual(f2.get("districts"), ["Patna"])

    def test_a_replay(self):
        first = self.run_original()
        first[0].clear("districts").reset_all()
        again = self.run_original()
        self.assertEqual(digest([again[0].as_dict(), again[1], again[2]]),
                         digest([first[0].as_dict(), first[1], first[2]]))


class TestR28_25(unittest.TestCase):
    """R28.25 A shared link restores the same districts, exact limits and sort in any parameter order."""

    LINK = "state=Bihar&district=Patna&district=Gaya&estimate_min=1000000.50&estimate_max=2500000&sort=closing"
    CANON = "state=Bihar&district=Gaya&district=Patna&estimate_min=1000000.50&estimate_max=2500000&sort=closing"

    def run_original(self, link=None):
        f = X.parse_query(link or self.LINK)
        return f, X.to_query(f), E.search(paged_notices(), f, F.registry(), F.NOW)["ids"]

    def test_a_original(self):
        f, canon, ids = self.run_original()
        self.assertEqual(canon, self.CANON)
        self.assertEqual(f.get("districts"), ["Gaya", "Patna"])
        self.assertEqual((f.get("estimate_min"), f.get("sort")), ("1000000.50", "closing"))
        self.assertEqual(ids, ["V-1", "V-2", "V-3", "V-9"])

    def test_b_changed(self):
        base = self.run_original()
        reverse = "&".join(reversed(self.LINK.split("&")))
        self.assertTrue(reverse.startswith("sort=closing&estimate_max=2500000&estimate_min=1000000.50&district=Gaya"))
        f, canon, ids = self.run_original(reverse)
        self.assertEqual(f, base[0])
        self.assertEqual((canon, ids), (base[1], base[2]))
        self.assertEqual(X.parse_query(canon), f)
        # Sibling: a single-district link is unaffected.
        one = X.parse_query("state=Bihar&district=Patna&sort=value")
        self.assertEqual(one.as_dict(), {"districts": ["Patna"], "sort": "value", "state": "Bihar"})
        for link, reason in (("sort=value&sort=closing", "repeated_parameter"), ("page=2", "unknown_parameter"),
                             ("sort=newest", "invalid_sort"), ("estimate_min=1e6", "invalid_amount")):
            with self.assertRaises(Rejected) as refused:
                X.parse_query(link)
            self.assertEqual(refused.exception.reason, reason)

    def test_a_replay(self):
        first = self.run_original()
        self.run_original("&".join(reversed(self.LINK.split("&"))))
        again = self.run_original()
        self.assertEqual(digest([again[1], again[2]]), digest([first[1], first[2]]))
        self.assertEqual(again[1].count("district="), 2)


class TestGroupR28_5(unittest.TestCase):
    """R28-5 An expired notice never returns as active after another filter is reset."""

    def scenario(self):
        notices = F.g5_status()
        f = Filters({"q": "road", "department": RCD, "status": "active", "closing_from": "2026-12-01",
                     "closing_to": "2027-01-31"})
        steps = [f, f.clear("department"), f.clear("department").clear("q"),
                 X.parse_query(X.to_query(f.clear("department").clear("closing_from").clear("closing_to")))]
        seen = [E.search(notices, s, F.registry(), F.NOW)["ids"] for s in steps]
        everything = E.search(notices, steps[-1].reset_all(), F.registry(), F.NOW)["ids"]
        return {"steps": seen, "status": [s.get("status") for s in steps],
                "all": {nid: X.resolve_status(by_id(notices, nid), F.NOW) for nid in everything}}

    def test_group(self):
        first = self.scenario()
        self.assertEqual(first["steps"], [["ACT-1"], ["ACT-1"], ["ACT-1", "ACT-4"], ["ACT-1"]])
        self.assertEqual(first["status"], ["active"] * 4)
        for ids in first["steps"]:
            self.assertNotIn("EXP-3", ids)
            self.assertNotIn("CAN-2", ids)
        self.assertEqual(first["all"]["EXP-3"], "closed")
        self.assertEqual(first["all"]["CAN-2"], "cancelled")
        again = self.scenario()
        self.assertEqual(digest(again), digest(first))


if __name__ == "__main__":
    unittest.main()
