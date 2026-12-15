"""R34 group 4 (rule structure): A, B and A-prime runs on a bidding document, notice and corrigendum."""
import tempfile
import unittest
from pathlib import Path

from v3.r34 import experience as E
from v3.r34 import fixtures as F
from v3.r34 import structure as S
from v3.r34 import turnover as T
from v3.r34.core import Ledger, Rejected, diff, digest, without

CIVIL, ELECTRICAL, GST = "Class I civil licence", "Class I electrical licence", "GST registration"


def view(rules):
    return {lot: (r["revision"], r["branches"][0]["per_work"]["token"], r["source"]["document"], r["source"]["clause"])
            for lot, r in rules.items()}


def entries(nit, sbd, supersedes=None):
    out = []
    for packet, turnover_clause, work_clause in ((nit, "1.4", "1.5"), (sbd, "5.7", "5.4")):
        rule = T.threshold(packet, turnover_clause)
        link = supersedes if packet is nit else None
        out.append(S.entry("turnover", "all", "rev0", rule["amount"], rule["source"], link))
        work = E.experience_rule(packet, work_clause)
        out.append(S.entry("experience", "all", "rev0", work["branches"][0]["per_work"], work["source"]))
    return out


class TestR34_16(unittest.TestCase):
    """R34.16 "Should visit the site" reads as optional while the "shall submit" certificate stays mandatory."""

    def test_a_original(self):
        got = S.obligations(F.structure_doc())
        self.assertEqual([(got[n]["strength"], got[n]["phrase"], got[n]["optional"]) for n in ("5.1", "5.2")],
                         [("mandatory", "shall", False), ("mandatory", "shall", False)])

    def test_b_changed(self):
        base = S.obligations(F.structure_doc())
        got = S.obligations(F.structure_doc(site="should"))
        self.assertEqual((got["5.1"]["strength"], got["5.1"]["phrase"], got["5.1"]["optional"]),
                         ("recommended", "should", True))
        self.assertEqual(got["5.1"]["source"]["quote"], "Bidders should visit the site before bidding.")
        self.assertEqual(without(got["5.2"]), without(base["5.2"]))  # compulsory certificate unchanged

    def test_a_replay(self):
        first = S.obligations(F.structure_doc())
        S.obligations(F.structure_doc(site="should"))
        self.assertEqual(digest(S.obligations(F.structure_doc())), digest(first))


class TestR34_17(unittest.TestCase):
    """R34.17 Either alternative licence still needs the compulsory registration."""

    def test_a_original(self):
        rule = S.tree(F.structure_doc(), "5.3")
        self.assertEqual((rule["op"], rule["items"]),
                         ("AND", [{"op": "OR", "items": [{"leaf": CIVIL}, {"leaf": ELECTRICAL}]}, {"leaf": GST}]))
        table = S.truth_table(rule)
        self.assertEqual(len(table), 8)
        for row in table:  # independent oracle for every branch combination
            held = set(row["held"])
            self.assertEqual(row["value"], (CIVIL in held or ELECTRICAL in held) and GST in held, row)
        self.assertTrue(S.evaluate(rule, {ELECTRICAL, GST}))

    def test_b_changed(self):
        rule = S.tree(F.structure_doc(), "5.3")
        self.assertEqual((S.evaluate(rule, {ELECTRICAL}), S.missing(rule, {ELECTRICAL})), (False, [GST]))
        self.assertEqual(S.missing(rule, {CIVIL}), [GST])
        self.assertTrue(S.evaluate(rule, {CIVIL, GST}))  # sibling path unchanged

    def test_a_replay(self):
        first = S.tree(F.structure_doc(), "5.3")
        S.evaluate(first, {ELECTRICAL})
        again = S.tree(F.structure_doc(), "5.3")
        self.assertEqual((digest(again), digest(S.truth_table(again))), (digest(first), digest(S.truth_table(first))))


class TestR34_18(unittest.TestCase):
    """R34.18 An experience amendment limited to lot A leaves lot B on the earlier text."""

    def resolve(self, scope):
        return S.effective(["A", "B"], F.structure_doc(), "5.4", [(1, F.corrigendum_doc(scope))])

    def test_a_original(self):
        self.assertEqual(view(self.resolve("all lots")), {"A": (1, "₹60 lakh", "Corrigendum-1", "1.1"),
                                                      "B": (1, "₹60 lakh", "Corrigendum-1", "1.1")})

    def test_b_changed(self):
        common = self.resolve("all lots")
        got = self.resolve("Lot A only")
        self.assertEqual(view(got), {"A": (1, "₹60 lakh", "Corrigendum-1", "1.1"), "B": (0, "₹40 lakh", "SBD", "5.4")})
        untouched = S.effective(["A", "B"], F.structure_doc(), "5.4", [])
        self.assertEqual(digest(got["B"]), digest(untouched["B"]))  # lot B inherits revision 0 exactly
        self.assertEqual(digest(got["A"]["branches"]), digest(common["A"]["branches"]))  # sibling lot A unchanged
        with self.assertRaises(Rejected) as refused:
            S.effective(["A", "B"], F.structure_doc(), "5.4", [(1, F.corrigendum_doc("Lot C only"))])
        self.assertEqual(refused.exception.reason, "lot_not_in_tender")

    def test_a_replay(self):
        first = self.resolve("all lots")
        self.resolve("Lot A only")
        self.assertEqual(digest(self.resolve("all lots")), digest(first))


class TestR34_19(unittest.TestCase):
    """R34.19 Without Annexure B, clause 5.5 and every clause that leans on it report the broken reference path."""

    def test_a_original(self):
        packet = F.structure_doc()
        got = S.references(packet)
        edge, = got["edges"]["5.5"]
        self.assertEqual((edge["label"], edge["page"], edge["file"], edge["target"] is not None),
                         ("Annexure B", 2, packet.sha, True))
        self.assertEqual((got["status"]["5.5"]["state"], got["status"]["5.6"]["state"]), ("resolved", "resolved"))

    def test_b_changed(self):
        base = S.references(F.structure_doc())
        packet = F.structure_doc(annexure=False)
        got = S.references(packet)
        self.assertEqual(got["status"]["5.5"], {"state": "unresolved", "path": ["5.5", "Annexure B"],
                                                "reason": "missing_target"})
        self.assertEqual(got["status"]["5.6"]["path"], ["5.6", "5.5", "Annexure B"])  # propagated dependant
        self.assertIn("unresolved_reference", packet.clause("5.5")["warnings"])
        self.assertEqual(got["status"]["5.7"], base["status"]["5.7"])  # sibling without references

    def test_a_replay(self):
        first = S.references(F.structure_doc())
        S.references(F.structure_doc(annexure=False))
        self.assertEqual(digest(S.references(F.structure_doc())), digest(first))


class TestR34_20(unittest.TestCase):
    """R34.20 Inconsistent thresholds in governing documents block a single definitive value."""

    def test_a_original(self):
        got = S.publish(entries(F.nit_doc(), F.structure_doc()))
        self.assertEqual([(g["criterion"], g["state"], g["value"], [c["document"] for c in g["citations"]]) for g in got],
                         [("experience", "published", "₹40 lakh", ["NIT", "SBD"]),
                          ("turnover", "published", "₹2 crore", ["NIT", "SBD"])])

    def test_b_changed(self):
        base = S.publish(entries(F.nit_doc(), F.structure_doc()))
        sbd, nit = F.structure_doc(), F.nit_doc("₹3 crore")
        experience, turnover = S.publish(entries(nit, sbd))
        self.assertEqual((turnover["state"], turnover["value"], turnover["reason"]),
                         ("conflict", None, "inconsistent_thresholds_without_supersession"))
        self.assertEqual([c["token"] for c in turnover["citations"]], ["₹3 crore", "₹2 crore"])
        self.assertEqual(experience, base[0])  # sibling criterion still published
        linked = S.publish(entries(nit, sbd, supersedes="SBD"))[1]
        self.assertEqual((linked["state"], linked["value"]), ("published", "₹3 crore"))

    def test_a_replay(self):
        first = S.publish(entries(F.nit_doc(), F.structure_doc()))
        S.publish(entries(F.nit_doc("₹3 crore"), F.structure_doc()))
        self.assertEqual(digest(S.publish(entries(F.nit_doc(), F.structure_doc()))), digest(first))


class TestGroupR34_4(unittest.TestCase):
    """R34-4 A corrigendum scoped to lot A moves only lot A's figure; lot B keeps the revision 0 text."""

    def scenario(self, ledger):
        base = F.structure_doc()
        common = S.effective(["A", "B"], base, "5.4", [(1, F.corrigendum_doc())])
        scoped = S.effective(["A", "B"], base, "5.4", [(1, F.corrigendum_doc("Lot A only"))])
        published = S.publish([S.entry("experience", lot, "current", r["branches"][0]["per_work"], r["source"])
                               for lot, r in scoped.items()])
        changes = diff(view(common), view(scoped))
        ledger.record("diff", "R34-4", changes)
        ledger.record("review", "R34-4", {"published": published, "reviewer": "pending"})
        return scoped, published, changes

    def test_group(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(Path(tmp) / "review.jsonl")
            scoped, published, changes = self.scenario(ledger)
            self.assertEqual(list(changes), ["B"])  # only the lot outside the amendment reverts
            self.assertEqual(digest(scoped["B"]), digest(S.effective(["A", "B"], F.structure_doc(), "5.4", [])["B"]))
            self.assertEqual([(p["lot"], p["state"], p["value"]) for p in published],
                             [("A", "published", "₹60 lakh"), ("B", "published", "₹40 lakh")])
            again = self.scenario(ledger)
            self.assertEqual(digest(again), digest((scoped, published, changes)))
            self.assertEqual(len(ledger.rows()), 2)


if __name__ == "__main__":
    unittest.main()
