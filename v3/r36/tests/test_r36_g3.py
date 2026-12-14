"""R36 group 3 (association rules): A, B and A-prime runs on a synthetic register with a shared short reference."""
import copy
import tempfile
import unittest

from v3.r36 import association as S
from v3.r36 import fixtures as F
from v3.r36.core import PrivateRecord, Queue, Rejected, digest


def correction(**over):
    base = {"id": "COR-RD-1", "authority": "AUTH-RD", "authority_verified": True, "tender_no": "RD/NIT-46/2026-27",
            "short": "NIT-46", "year": "2026-27"}
    return dict(base, **over)


class TestR36_11(unittest.TestCase):
    """R36.11 Matching tender numbers from different authorities cannot establish a correction link."""

    def test_a_original(self):
        reg = S.Registry(F.tenders())
        self.assertEqual(S.link_by_key(correction(), reg), "TND-1")
        self.assertEqual(reg.tenders["TND-1"]["corrections"], ["COR-RD-1"])
        with self.assertRaises(Rejected) as refused:
            S.link_by_key(correction(authority_verified=False), S.Registry(F.tenders()))
        self.assertEqual(refused.exception.reason, "authority_unverified")

    def test_b_changed(self):
        reg = S.Registry(F.tenders())
        with self.assertRaises(Rejected) as refused:
            S.link_by_key(correction(id="COR-WR-9", authority="AUTH-WR"), reg)
        self.assertEqual(refused.exception.reason, "no_composite_match")
        self.assertEqual(reg.tenders["TND-1"]["corrections"], [])
        sibling = S.link_by_key(correction(id="COR-WR-2", authority="AUTH-WR", tender_no="WR/NIT-11/2026-27"), reg)
        self.assertEqual((sibling, reg.tenders["TND-2"]["corrections"]), ("TND-2", ["COR-WR-2"]))

    def test_a_replay(self):
        first_reg = S.Registry(F.tenders())
        first = S.link_by_key(correction(), first_reg)
        reg = S.Registry(F.tenders())
        self.assertEqual(S.link_by_key(correction(), reg), first)
        self.assertEqual(S.link_by_key(correction(), reg), first)
        self.assertEqual(digest(reg.tenders), digest(first_reg.tenders))
        self.assertEqual(reg.tenders["TND-1"]["corrections"], ["COR-RD-1"])


class TestR36_12(unittest.TestCase):
    """R36.12 A short reference repeated annually needs the correct issuer and procurement year."""

    def test_a_original(self):
        index = S.ScopedIndex(F.tenders())
        self.assertEqual(index.resolve(correction()), "TND-1")
        with self.assertRaises(Rejected) as refused:
            index.resolve(correction(year=None))
        self.assertEqual(refused.exception.reason, "scope_unknown")

    def test_b_changed(self):
        index = S.ScopedIndex(F.tenders())
        self.assertEqual(index.resolve(correction(year="2025-26")), "TND-4")
        self.assertNotEqual(index.resolve(correction(year="2025-26")), "TND-1")
        with self.assertRaises(Rejected) as refused:
            index.resolve(correction(year="2024-25"))
        self.assertEqual(refused.exception.reason, "no_scoped_match")
        self.assertEqual(index.resolve(correction(authority="AUTH-BD")), "TND-3")
        self.assertEqual(index.resolve(correction()), "TND-1")

    def test_a_replay(self):
        first = S.ScopedIndex(F.tenders())
        got = first.resolve(correction())
        first.resolve(correction(year="2025-26"))
        again = S.ScopedIndex(F.tenders())
        self.assertEqual((again.resolve(correction()), digest(sorted(map(list, again.index.items())))),
                         (got, digest(sorted(map(list, first.index.items())))))


class TestR36_13(unittest.TestCase):
    """R36.13 A correction naming package three attaches only to that package's record."""

    def run_change(self, scope):
        tender = copy.deepcopy(F.tenders()[0])
        targets = S.apply_lot_change(tender, {"scope": scope, "field": "security", "value": 300000})
        return targets, tender

    def test_a_original(self):
        targets, tender = self.run_change("All lots")
        self.assertEqual(targets, ["P1", "P2", "P3", "P4"])
        self.assertEqual({lot: v["security"] for lot, v in tender["lots"].items()},
                         {"P1": 300000, "P2": 300000, "P3": 300000, "P4": 300000})

    def test_b_changed(self):
        original = F.tenders()[0]
        targets, tender = self.run_change("Package 3")
        self.assertEqual(targets, ["P3"])
        self.assertEqual(tender["lots"]["P3"]["security"], 300000)
        for lot in ("P1", "P2", "P4"):
            self.assertEqual(tender["lots"][lot], original["lots"][lot])
        self.assertEqual(self.run_change("Pkg-III")[0], ["P3"])
        with self.assertRaises(Rejected) as refused:
            self.run_change("Package 7")
        self.assertEqual(refused.exception.reason, "lot_not_in_tender")

    def test_a_replay(self):
        first = self.run_change("All lots")
        self.run_change("Package 3")
        again = self.run_change("All lots")
        self.assertEqual(digest(again), digest(first))


class TestR36_14(unittest.TestCase):
    """R36.14 One corrigendum naming four packages keeps one identity and four affected links."""

    def run_links(self, packages):
        links = S.CorrectionLinks()
        links.record("COR-8", "TND-1", ["P1"])
        return links.record("COR-7", "TND-1", packages), links

    def test_a_original(self):
        got, _ = self.run_links(["P1", "P2", "P3", "P4"])
        self.assertEqual(got, {"correction": "COR-7", "rows": 1, "packages": ["P1", "P2", "P3", "P4"]})

    def test_b_changed(self):
        got, links = self.run_links(["P1", "P2", "P3", "P2", "P4"])
        self.assertEqual(got, {"correction": "COR-7", "rows": 1, "packages": ["P1", "P2", "P3", "P4"]})
        self.assertEqual(links.view("COR-8"), {"correction": "COR-8", "rows": 1, "packages": ["P1"]})
        self.assertEqual(links.db.execute("SELECT COUNT(*) FROM links").fetchone()[0], 5)
        with self.assertRaises(Rejected) as refused:
            links.record("COR-7", "TND-3", ["P1"])
        self.assertEqual(refused.exception.reason, "correction_tender_conflict")

    def test_a_replay(self):
        first, _ = self.run_links(["P1", "P2", "P3", "P4"])
        self.run_links(["P1", "P2", "P3", "P2", "P4"])
        again, links = self.run_links(["P1", "P2", "P3", "P4"])
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(links.record("COR-7", "TND-1", ["P1", "P2", "P3", "P4"]), first)
        self.assertEqual(links.db.execute("SELECT COUNT(*) FROM corrections").fetchone()[0], 2)


def second_division():
    return {"id": "TND-5", "authority": "AUTH-RD", "tender_no": "RD/S/NIT-46/2026-27", "short": "NIT-46",
            "year": "2026-27", "division": "South", "lots": {"P1": {"closing": "2026-12-15T11:30:00Z"}},
            "corrections": []}


class TestR36_15(unittest.TestCase):
    """R36.15 Two plausible matches leave both candidate tenders unchanged pending independent review."""

    COR = {"id": "COR-RD-5", "authority": "AUTH-RD", "authority_verified": True, "short": "NIT-46", "year": "2026-27"}

    def test_a_original(self):
        reg = S.Registry(F.tenders())
        got = S.associate(self.COR, reg)
        self.assertEqual(got, {"linked": "TND-1", "review": None})
        self.assertEqual(reg.tenders["TND-1"]["corrections"], ["COR-RD-5"])

    def test_b_changed(self):
        reg, queue = S.Registry(F.tenders() + [second_division()]), Queue()
        before = digest(reg.tenders)
        got = S.associate(self.COR, reg, queue)
        self.assertIsNone(got["linked"])
        item, = queue.items
        self.assertEqual((item["id"], item["status"]), (got["review"], "paused"))
        self.assertEqual([(c["tender"], c["division"], c["matched"]) for c in item["candidates"]],
                         [("TND-1", "North", ["short", "year", "authority"]),
                          ("TND-5", "South", ["short", "year", "authority"])])
        self.assertEqual(digest(reg.tenders), before)
        self.assertEqual(reg.tenders["TND-3"]["corrections"], [])
        S.associate(self.COR, reg, queue)
        self.assertEqual(len(queue.items), 1)

    def test_a_replay(self):
        first_reg = S.Registry(F.tenders())
        first = S.associate(self.COR, first_reg)
        S.associate(self.COR, S.Registry(F.tenders() + [second_division()]))
        reg = S.Registry(F.tenders())
        again = S.associate(self.COR, reg)
        self.assertEqual(digest([again, reg.tenders]), digest([first, first_reg.tenders]))


class TestGroupR36_3(unittest.TestCase):
    """R36-3 A shared short reference (NIT-46 in two departments) never updates the other department."""

    def scenario(self, root, reg, queue):
        index = S.ScopedIndex(reg.tenders.values())
        verified = {"id": "COR-RD-46-1", "authority": "AUTH-RD", "authority_verified": True, "short": "NIT-46",
                    "year": "2026-27", "scope": "Package 3", "field": "security", "value": 300000}
        target = index.resolve(verified)
        reg.attach(target, verified["id"])
        lots = S.apply_lot_change(reg.tenders[target], verified)
        unknown = {"id": "COR-UNK-46", "short": "NIT-46", "year": "2026-27"}
        with self.assertRaises(Rejected) as refused:
            index.resolve(unknown)
        paused = S.associate(unknown, reg, queue)
        record = PrivateRecord(root)
        wrote = [record.write("diff-r36-3", {"target": target, "lots": lots,
                                             "values": {k: v["security"] for k, v in reg.tenders[target]["lots"].items()}}),
                 record.write("review-r36-3", {"queue": queue.items, "synthetic": True})]
        return target, lots, refused.exception.reason, paused, wrote

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            reg, queue = S.Registry(F.tenders()), Queue()
            other_before = digest(reg.tenders["TND-3"])
            target, lots, reason, paused, wrote = self.scenario(root, reg, queue)
            self.assertEqual((target, lots, reason), ("TND-1", ["P3"], "scope_unknown"))
            self.assertIsNone(paused["linked"])
            self.assertEqual([c["tender"] for c in queue.items[0]["candidates"]], ["TND-1", "TND-3"])
            self.assertEqual(digest(reg.tenders["TND-3"]), other_before)
            self.assertEqual(reg.tenders["TND-1"]["corrections"], ["COR-RD-46-1"])
            self.assertEqual(wrote, [True, True])
            # Replay the original unchanged: same decision, no duplicate link, review item or record.
            again = self.scenario(root, reg, queue)
            self.assertEqual(digest(again[:4]), digest([target, lots, reason, paused]))
            self.assertEqual((again[4], len(queue.items)), ([False, False], 1))
            self.assertEqual(reg.tenders["TND-1"]["corrections"], ["COR-RD-46-1"])
            self.assertEqual(digest(reg.tenders["TND-3"]), other_before)


if __name__ == "__main__":
    unittest.main()
