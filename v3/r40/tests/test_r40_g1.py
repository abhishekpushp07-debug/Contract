"""R40 group 1 (in-product updates): A, B and A-prime runs on a synthetic two-package notice and saved queries."""
import ast
import sqlite3
import tempfile
import unittest
from pathlib import Path

from v3.r40 import fixtures as F
from v3.r40 import updates as U
from v3.r40.core import PrivateRecord, Rejected, digest, no_send
from v3.r40.reuse import auditflow_replay

PRIOR = F.tender("rev-1", 1)


def extended(*codes, **extra):
    """R40 Revision 2: listed lots move to the first extension; extra fields may be set per lot."""
    changes = {c: {"deadline": F.FIRST_EXTENSION} for c in codes}
    for code, fields in extra.items():
        changes[code.lstrip("_")] = dict(changes.get(code.lstrip("_"), {}), **fields)
    return F.tender("rev-2", 2, **changes)


class TestR40_01(unittest.TestCase):
    """R40.01 A changed work location is reassessed against every saved query covering either district."""

    def test_a_original(self):
        got = U.reassess(F.queries(), PRIOR, extended("01"))
        self.assertEqual((got["changed_lots"], got["candidates"]), (["01"], ["Q-BIH", "Q-DBG"]))
        self.assertEqual([(r["query"], r["lot"], r["action"]) for r in got["reassessed"]],
                         [("Q-BIH", "01", "still"), ("Q-DBG", "01", "still")])

    def test_b_changed(self):
        before = digest(PRIOR)
        got = U.reassess(F.queries(), PRIOR, extended("01", _01={"district": "Madhubani"}))
        self.assertEqual(got["candidates"], ["Q-BIH", "Q-DBG", "Q-MDB"])  # former and revised district both searched
        self.assertEqual([(r["query"], r["action"]) for r in got["reassessed"]],
                         [("Q-BIH", "still"), ("Q-DBG", "left"), ("Q-MDB", "entered")])
        # unaffected sibling: package 02 is not reassessed and its Saharsa queries are untouched
        self.assertEqual(got["changed_lots"], ["01"])
        self.assertNotIn("Q-SAH", got["candidates"])
        self.assertTrue(U.lot_matches(F.query("Q-SAH"), PRIOR, PRIOR["lots"]["02"]))
        self.assertEqual(digest(PRIOR), before)
        with self.assertRaises(Rejected) as bad:
            U.reassess(F.queries(), PRIOR, dict(extended("01"), tender_id="other"))
        self.assertEqual(bad.exception.reason, "different_tender")

    def test_a_replay(self):
        first = U.reassess(F.queries(), PRIOR, extended("01"))
        self.test_b_changed()  # B in between: A' must not see it
        again = U.reassess(F.queries(), F.tender("rev-1", 1), extended("01"))
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again["reassessed"]), 2)


class TestR40_02(unittest.TestCase):
    """R40.02 A revision replayed for two matching saved queries leaves one update per query."""

    def test_a_original(self):
        store = U.UpdateStore()
        got = U.record_matches(store, extended("01"), ["Q-BIH", "Q-DBG"])
        self.assertEqual(got, {"created": ["Q-BIH", "Q-DBG"], "repeated": []})
        self.assertEqual(store.pairs(), [["Q-BIH", "rev-2"], ["Q-DBG", "rev-2"]])

    def test_b_changed(self):
        store = U.UpdateStore()
        U.record_matches(store, PRIOR, ["Q-SAH"])
        sibling = store.rows()[0]
        U.record_matches(store, extended("01"), ["Q-BIH", "Q-DBG"])
        replay = U.record_matches(store, extended("01"), ["Q-DBG", "Q-BIH", "Q-BIH"])
        self.assertEqual(replay, {"created": [], "repeated": ["Q-BIH", "Q-DBG"]})
        self.assertEqual(store.pairs(), [["Q-SAH", "rev-1"], ["Q-BIH", "rev-2"], ["Q-DBG", "rev-2"]])
        self.assertEqual(store.rows()[0], sibling)
        with self.assertRaises(sqlite3.IntegrityError):  # the uniqueness is enforced by the table, not only by the caller
            store.db.execute("INSERT INTO updates (query_id, revision_id, tender_id, body) VALUES (?, ?, ?, ?)",
                             ("Q-BIH", "rev-2", F.TENDER, "{}"))
        later = U.record_matches(store, F.tender("rev-3", 3), ["Q-BIH"])  # a new revision is a new update
        self.assertEqual(later["created"], ["Q-BIH"])

    def test_a_replay(self):
        def run():
            store = U.UpdateStore()
            U.record_matches(store, extended("01"), ["Q-BIH", "Q-DBG"])
            return store
        first = run()
        self.test_b_changed()  # B in between: A' must not see it
        again = run()
        self.assertEqual(digest(again.rows()), digest(first.rows()))
        self.assertEqual(U.record_matches(again, extended("01"), ["Q-BIH", "Q-DBG"])["created"], [])
        self.assertEqual(len(again.rows()), 2)


class TestR40_03(unittest.TestCase):
    """R40.03 A lot-specific extension names the affected package with both submission deadlines."""

    WATCH = {"tender_id": F.TENDER, "lots": ["01", "02"]}

    def test_a_original(self):
        got = U.deadline_pairs(self.WATCH, PRIOR, extended("01", "02"))
        self.assertEqual([(p["lot"], p["prior_submission"], p["effective_submission"]) for p in got["affected"]],
                         [("01", F.DUE, F.FIRST_EXTENSION), ("02", F.DUE, F.FIRST_EXTENSION)])
        self.assertEqual(got["unaffected"], [])

    def test_b_changed(self):
        got = U.deadline_pairs(self.WATCH, PRIOR, extended("02"))
        self.assertEqual(got["affected"], [{"lot": "02", "package": "Museum building, Mahishi (synthetic)",
                                            "prior_submission": F.DUE, "effective_submission": F.FIRST_EXTENSION,
                                            "extended": True}])
        self.assertEqual(got["unaffected"], [{"lot": "01", "submission": F.DUE}])  # sibling package unchanged
        with self.assertRaises(Rejected) as bad:
            U.deadline_pairs({"tender_id": F.TENDER, "lots": ["03"]}, PRIOR, extended("02"))
        self.assertEqual(bad.exception.reason, "unknown_lot")

    def test_a_replay(self):
        first = U.deadline_pairs(self.WATCH, PRIOR, extended("01", "02"))
        self.test_b_changed()  # B in between: A' must not see it
        again = U.deadline_pairs(self.WATCH, F.tender("rev-1", 1), extended("01", "02"))
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again["affected"]), 2)


class TestR40_04(unittest.TestCase):
    """R40.04 A withdrawn alert keeps its original revision but is no longer presented as current."""

    CHANGE = {"lot": "02", "field": "submission", "before": F.DUE, "after": F.FIRST_EXTENSION}

    def board(self):
        board = U.AlertBoard()
        board.raise_alert("Q-SAH", "rev-2", self.CHANGE)
        board.raise_alert("Q-DBG", "rev-3", {"lot": "01", "field": "district", "before": "Darbhanga", "after": None})
        return board

    def test_a_original(self):
        board = self.board()
        self.assertEqual(board.view("Q-SAH"), {"current": [{"revision": "rev-2", "change": self.CHANGE}], "earlier": []})

    def test_b_changed(self):
        board = self.board()
        sibling = digest(board.view("Q-DBG"))
        self.assertEqual(board.withdraw("W-1", "rev-2"), 1)
        view = board.view("Q-SAH")
        self.assertEqual(view["current"], [])
        self.assertEqual(view["earlier"], [{"revision": "rev-2", "change": self.CHANGE, "state": "withdrawn",
                                            "removed_by": "W-1", "replaced_by": None, "current": False}])
        self.assertEqual(digest(board.view("Q-DBG")), sibling)
        self.assertEqual(board.withdraw("W-1", "rev-2"), 0)  # replayed withdrawal adds nothing
        with self.assertRaises(Rejected) as bad:
            board.withdraw("W-2", "rev-9")
        self.assertEqual(bad.exception.reason, "unknown_revision")

    def test_a_replay(self):
        first = self.board()
        self.test_b_changed()  # B in between: A' must not see it
        again = self.board()
        self.assertEqual(digest(again.view("Q-SAH")), digest(first.view("Q-SAH")))
        self.assertFalse(again.raise_alert("Q-SAH", "rev-2", self.CHANGE))
        self.assertEqual(len(again.alerts), 2)


class TestR40_05(unittest.TestCase):
    """R40.05 A matching saved search with email enabled still creates only an in-product update."""

    def test_a_original(self):
        with no_send() as calls:
            writer = U.InProductWriter(U.UpdateStore())
            got = writer.write(F.query("Q-SAH"), extended("02"), "Package 02 extended")
        self.assertEqual((got["created"], got["channel"], got["external"], got["suppressed"]),
                         (True, "in_product", [], []))
        self.assertEqual(calls, {})

    def test_b_changed(self):
        with no_send() as calls:
            writer = U.InProductWriter(U.UpdateStore())
            writer.write(F.query("Q-BIH"), extended("02"), "Package 02 extended")
            sibling = writer.store.rows()[0]
            got = writer.write(F.query("Q-SAH", email=True, sms=True), extended("02"), "Package 02 extended")
        self.assertEqual((got["created"], got["external"], got["suppressed"]), (True, [], ["email", "sms"]))
        self.assertEqual(writer.suppressed, [{"query": "Q-SAH", "revision": "rev-2", "channels": ["email", "sms"],
                                              "reason": "external_messaging_disabled"}])
        self.assertEqual(calls, {})  # no socket, HTTP, SMTP or dispatch-recorder call
        self.assertEqual(writer.store.rows()[0], sibling)
        self.assertIn('"channel":"in_product"', writer.store.rows()[1][4].replace(" ", ""))
        tree = ast.parse(Path(U.__file__).read_text())
        imported = {n.module if isinstance(n, ast.ImportFrom) else a.name
                    for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))
                    for a in (n.names if isinstance(n, ast.Import) else [None])}
        self.assertEqual(imported, {"sqlite3", "identity.model", "core"})  # no dispatch, smtplib or HTTP dependency

    def test_a_replay(self):
        def run():
            with no_send() as calls:
                writer = U.InProductWriter(U.UpdateStore())
                writer.write(F.query("Q-SAH"), extended("02"), "Package 02 extended")
                return writer, calls
        first, c1 = run()
        self.test_b_changed()  # B in between: A' must not see it
        again, c2 = run()
        self.assertEqual(digest(again.store.rows()), digest(first.store.rows()))
        self.assertFalse(again.write(F.query("Q-SAH"), extended("02"), "Package 02 extended")["created"])
        self.assertEqual((len(again.store.rows()), c1, c2), (1, {}, {}))


class TestGroupR40_1(unittest.TestCase):
    """R40-1 A replayed change creates only one in-product update per matching saved query."""

    def scenario(self, root):
        revised = extended("02", _01={"district": "Madhubani"})
        with no_send() as calls:
            plan = U.reassess(F.queries(), PRIOR, revised)
            writer, board = U.InProductWriter(U.UpdateStore()), U.AlertBoard()
            queries = {q["id"]: q for q in F.queries()}
            queries["Q-SAH"]["preferences"]["email"] = True
            runs = []
            for _ in range(3):  # the original delivery and two replays of the same revision
                created = []
                for query_id in sorted({r["query"] for r in plan["reassessed"]}):
                    lots = sorted({r["lot"] for r in plan["reassessed"] if r["query"] == query_id})
                    pairs = U.deadline_pairs({"tender_id": F.TENDER, "lots": lots}, PRIOR, revised)
                    if writer.write(queries[query_id], revised, pairs)["created"]:
                        created.append(query_id)
                    board.raise_alert(query_id, revised["revision_id"], pairs["affected"])
                runs.append(created)
            per_query = {}
            for _, query_id, _, _, _ in writer.store.rows():
                per_query[query_id] = per_query.get(query_id, 0) + 1
            cross = auditflow_replay(duplicate=True)
            result = {"plan": plan, "runs": runs, "per_query": per_query, "rows": writer.store.rows(),
                      "current": {q: board.view(q)["current"] for q in per_query}, "suppressed": writer.suppressed,
                      "auditflow": cross, "outbound": calls}
        rec = PrivateRecord(root)
        wrote = (rec.write("r40-1-diff", result),
                 rec.write("r40-1-review", {"check": "R40-1", "result": digest(result), "reviewer": "pending"}))
        return result, wrote

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            result, wrote = self.scenario(root)
            self.assertEqual(result["runs"], [["Q-BIH", "Q-DBG", "Q-MDB", "Q-SAH"], [], []])
            self.assertEqual(result["per_query"], {"Q-BIH": 1, "Q-DBG": 1, "Q-MDB": 1, "Q-SAH": 1})
            self.assertEqual({q: len(v) for q, v in result["current"].items()}, {q: 1 for q in result["per_query"]})
            self.assertEqual(result["suppressed"][0]["channels"], ["email"])
            self.assertEqual(result["auditflow"], {"duplicates": 1, "intents": 4, "distinct_intents": 4,
                                                   "per_watch": {"Q-A": 2, "Q-B": 2}, "external_sends": 0})
            self.assertEqual(result["outbound"], {})
            self.assertEqual(wrote, (True, True))
            again, rewrote = self.scenario(root)  # untouched replay: same digest, no duplicate record
            self.assertEqual(digest(again), digest(result))
            self.assertEqual(rewrote, (False, False))


if __name__ == "__main__":
    unittest.main()
