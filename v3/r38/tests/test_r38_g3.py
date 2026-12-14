"""R38 group 3 (retender links): replacement edges need the issuer's cited re-invitation, never a similar title."""
import tempfile
import unittest

from v3.r38 import fixtures as F
from v3.r38 import retender as R
from v3.r38.core import PrivateRecord, Rejected, digest
from v3.r38.reuse import retender_case

PRIOR = F.tender()
NEW = F.retender()
NO_PHRASE = F.retender(text="Grid substation strengthening, scope as in NIT No. 35/2026-27 (synthetic)")
OTHER_PRIOR = F.sibling()
OTHER_NEW = F.retender("bsptcl-60", "60/2026-27", "Re-tender of NIT 34/2026-27 cable works (synthetic)",
                       title="Cable laying (synthetic)")


class TestR38_11(unittest.TestCase):
    """R38.11 A similar title without explicit re-invitation evidence leaves the replacement unconfirmed."""

    def test_a_original(self):
        edge = R.confirm_edge(NEW, PRIOR)
        self.assertEqual((edge["status"], edge["to"], edge["reasons"], edge["title_similarity"]),
                         ("confirmed", "bsptcl-35", [], 1.0))
        self.assertEqual(edge["evidence"], {"prior_notice": "35/2026-27", "locator": "NIT 52 p1 header",
                                            "text": "Re-invitation of NIT No. 35/2026-27 (synthetic)"})

    def test_b_changed(self):
        sibling = R.confirm_edge(OTHER_NEW, OTHER_PRIOR)
        edge = R.confirm_edge(NO_PHRASE, PRIOR)
        self.assertEqual((edge["status"], edge["to"], edge["reasons"], edge["evidence"], edge["title_similarity"]),
                         ("unconfirmed", None, ["no_reinvitation_wording"], None, 1.0))
        bare = R.confirm_edge(dict(NEW, wording=None), PRIOR)
        self.assertEqual(bare["reasons"], ["no_prior_reference", "no_reinvitation_wording"])
        self.assertEqual(R.confirm_edge(OTHER_NEW, OTHER_PRIOR), sibling)
        self.assertEqual((sibling["status"], sibling["to"]), ("confirmed", "bsptcl-34"))

    def test_a_replay(self):
        first = digest(R.confirm_edge(NEW, PRIOR))
        R.confirm_edge(NO_PHRASE, PRIOR)
        self.assertEqual(digest(R.confirm_edge(NEW, PRIOR)), first)


class TestR38_12(unittest.TestCase):
    """R38.12 A separately numbered retender gets its own identity linked to the original invitation."""

    def test_a_original(self):
        ids = R.Identities()
        first = ids.assign(PRIOR)
        again = ids.assign(dict(PRIOR, round=2))  # re-invited under the same official number: same identity
        self.assertEqual((first["tender_key"], first["new_identity"]), ("bsptcl:35/2026-27", True))
        self.assertEqual((again["tender_key"], again["round_key"], again["new_identity"], again["retender_of"]),
                         ("bsptcl:35/2026-27", "bsptcl:35/2026-27#r2", False, None))
        self.assertEqual(list(ids.snapshot()["tenders"]), ["bsptcl:35/2026-27"])

    def test_b_changed(self):
        ids = R.Identities()
        ids.assign(PRIOR)
        prior_record = ids.snapshot()["tenders"]["bsptcl:35/2026-27"]
        got = ids.assign(NEW, edge=R.confirm_edge(NEW, PRIOR), prior=PRIOR)
        self.assertEqual(NEW["title"], PRIOR["title"])
        self.assertEqual((got["tender_key"], got["new_identity"], got["retender_of"]),
                         ("bsptcl:52/2026-27", True, "bsptcl:35/2026-27"))
        self.assertEqual(ids.snapshot()["tenders"]["bsptcl:35/2026-27"], prior_record)
        with self.assertRaises(Rejected) as refused:
            ids.assign(NO_PHRASE, edge=R.confirm_edge(NO_PHRASE, PRIOR), prior=PRIOR)
        self.assertEqual(refused.exception.reason, "unconfirmed_retender")
        self.assertEqual(ids.snapshot()["relations"], {"bsptcl:52/2026-27": "bsptcl:35/2026-27"})

    def test_a_replay(self):
        def run():
            ids = R.Identities()
            ids.assign(PRIOR)
            ids.assign(dict(PRIOR, round=2))
            return ids
        ids = run()
        first = digest(ids.snapshot())
        repeat = ids.assign(PRIOR)
        self.assertEqual((repeat["new_identity"], repeat["new_round"]), (False, False))
        self.assertEqual((digest(ids.snapshot()), digest(run().snapshot())), (first, first))


R1, R2, R3 = "bsptcl:35/2026-27#r1", "bsptcl:52/2026-27#r2", "bsptcl:60/2026-27#r3"
LINKS = {R3: R2, R2: R1, R1: None}


class TestR38_13(unittest.TestCase):
    """R38.13 A second re-invitation stays traceable through both earlier rounds; cycles are flagged."""

    def test_a_original(self):
        self.assertEqual(R.chain(R3, LINKS), {"chain": [R3, R2, R1], "status": "complete", "at": None})

    def test_b_changed(self):
        links = dict(LINKS, **{R3: R3})
        self.assertEqual(R.chain(R3, links), {"chain": [R3], "status": "cycle", "at": R3})
        self.assertEqual(R.chain(R2, links), {"chain": [R2, R1], "status": "complete", "at": None})
        broken = dict(LINKS, **{R3: "bsptcl:59/2026-27#r2"})
        self.assertEqual(R.chain(R3, broken)["status"], "broken")

    def test_a_replay(self):
        first = digest(R.chain(R3, LINKS))
        R.chain(R3, dict(LINKS, **{R3: R3}))
        self.assertEqual((digest(R.chain(R3, LINKS)), LINKS[R3]), (first, R2))


CITED = [{"prior": "A", "new": "1", "locator": "NIT 52 p1 table row 1"},
         {"prior": "B", "new": "2", "locator": "NIT 52 p1 table row 2"},
         {"prior": "C", "new": "3", "locator": "NIT 52 p1 table row 3"}]


class TestR38_14(unittest.TestCase):
    """R38.14 A retender covering two of three lots links only the cited lots; the omitted lot has no successor."""

    def test_a_original(self):
        out = R.lot_edges(PRIOR, NEW, CITED)
        self.assertEqual([(e["prior"], e["new"]) for e in out["edges"]],
                         [("bsptcl-35/A", "bsptcl-52/1"), ("bsptcl-35/B", "bsptcl-52/2"), ("bsptcl-35/C", "bsptcl-52/3")])
        self.assertEqual((out["no_successor"], out["no_predecessor"]), ([], []))

    def test_b_changed(self):
        out = R.lot_edges(PRIOR, NEW, CITED[:2])
        self.assertEqual(NEW["lots"]["3"]["title"], PRIOR["lots"]["C"]["title"])  # same title, still not linked
        self.assertEqual([(e["prior"], e["new"]) for e in out["edges"]],
                         [("bsptcl-35/A", "bsptcl-52/1"), ("bsptcl-35/B", "bsptcl-52/2")])
        self.assertEqual((out["no_successor"], out["no_predecessor"]), (["bsptcl-35/C"], ["bsptcl-52/3"]))
        with self.assertRaises(Rejected) as refused:
            R.lot_edges(PRIOR, NEW, CITED[:2] + [{"prior": "D", "new": "3", "locator": "row 3"}])
        self.assertEqual(refused.exception.reason, "uncited_or_unknown_lot")
        self.assertEqual(R.lot_edges(PRIOR, NEW, CITED[:2])["edges"][0]["locator"], "NIT 52 p1 table row 1")

    def test_a_replay(self):
        first = digest(R.lot_edges(PRIOR, NEW, CITED))
        R.lot_edges(PRIOR, NEW, CITED[:2])
        self.assertEqual(digest(R.lot_edges(PRIOR, NEW, CITED)), first)


class TestR38_15(unittest.TestCase):
    """R38.15 The replacement link is bound to the verified replacement's own address and round."""

    def test_a_original(self):
        link = R.replacement_link(R.confirm_edge(NEW, PRIOR), {"url": F.HOST + "/tenders/52-2026-27", "round": 2},
                                  F.registry())
        self.assertEqual(link, {"replacement": "bsptcl-52", "replaces": "bsptcl-35",
                                "url": "https://bsptcl.invalid/tenders/52-2026-27", "round": 2})

    def test_b_changed(self):
        reg = F.registry()
        edge = R.confirm_edge(NEW, PRIOR)
        with self.assertRaises(Rejected) as refused:
            R.replacement_link(edge, {"url": F.HOST + "/tenders/35-2026-27", "round": 2}, reg)
        self.assertEqual(refused.exception.reason, "link_target_mismatch")
        with self.assertRaises(Rejected) as rnd:
            R.replacement_link(edge, {"url": F.HOST + "/tenders/52-2026-27", "round": 1}, reg)
        self.assertEqual(rnd.exception.reason, "round_mismatch")
        with self.assertRaises(Rejected) as weak:
            R.replacement_link(R.confirm_edge(NO_PHRASE, PRIOR), {"url": F.HOST + "/tenders/52-2026-27", "round": 2}, reg)
        self.assertEqual(weak.exception.reason, "unverified_replacement")
        self.assertEqual(reg, F.registry())

    def test_a_replay(self):
        args = (R.confirm_edge(NEW, PRIOR), {"url": F.HOST + "/tenders/52-2026-27", "round": 2}, F.registry())
        first = digest(R.replacement_link(*args))
        self.assertEqual(digest(R.replacement_link(*args)), first)


class TestGroupR38_3(unittest.TestCase):
    """R38-3 A similar title alone never creates a replacement link, identity relation or lot edge."""

    def scenario(self, root):
        lookalike = F.retender("bsptcl-53", "53/2026-27", "Grid substation strengthening (synthetic)", round_no=1)
        candidates = {n["key"]: R.confirm_edge(n, PRIOR) for n in (NEW, lookalike)}
        ids = R.Identities()
        ids.assign(PRIOR)
        assigned = {k: ids.assign(n, edge=candidates[k] if candidates[k]["status"] == "confirmed" else None,
                                  prior=PRIOR) for k, n in (("bsptcl-52", NEW), ("bsptcl-53", lookalike))}
        rounds = {R2: R1, R1: None, "bsptcl:53/2026-27#r1": None}
        reg = dict(F.registry(), **{"bsptcl-53": {"url": F.HOST + "/tenders/53-2026-27", "host": "bsptcl.invalid",
                                                  "round": 1}})
        links = {}
        for k, edge in candidates.items():
            try:
                links[k] = R.replacement_link(edge, {"url": reg[k]["url"], "round": reg[k]["round"]}, reg)
            except Rejected as exc:
                links[k] = exc.reason
        result = {"edges": {k: [e["status"], e["reasons"], e["title_similarity"]] for k, e in candidates.items()},
                  "identities": assigned, "chains": {k: R.chain(k, rounds)["chain"] for k in (R2, "bsptcl:53/2026-27#r1")},
                  "lots": R.lot_edges(PRIOR, NEW, [CITED[2]]), "links": links,
                  "resolver": [retender_case(None), retender_case(
                      "Replaces BR71 | Works-07 | 2026-27 | First call | Package 02 -> Package E")]}
        diff = {k: v["retender_of"] for k, v in assigned.items()}
        record = PrivateRecord(root)
        wrote = [record.write("r38-3-diff", diff),
                 record.write("r38-3-review", {"check": "R38-3", "reviewer": "builder-only", "diff": digest(diff),
                                               "verdict": "title_alone_insufficient"})]
        return result, diff, wrote, record

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            result, diff, wrote, record = self.scenario(root)
            self.assertEqual(result["edges"], {"bsptcl-52": ["confirmed", [], 1.0],
                                               "bsptcl-53": ["unconfirmed", ["no_prior_reference", "no_reinvitation_wording"], 1.0]})
            self.assertEqual(diff, {"bsptcl-52": "bsptcl:35/2026-27", "bsptcl-53": None})
            self.assertEqual(result["chains"], {R2: [R2, R1], "bsptcl:53/2026-27#r1": ["bsptcl:53/2026-27#r1"]})
            self.assertEqual((result["lots"]["no_successor"], result["lots"]["no_predecessor"]),
                             (["bsptcl-35/A", "bsptcl-35/B"], ["bsptcl-52/1", "bsptcl-52/2"]))
            self.assertEqual((result["links"]["bsptcl-52"]["replaces"], result["links"]["bsptcl-53"]),
                             ("bsptcl-35", "unverified_replacement"))
            # Existing retenders resolver agrees: same title without the lineage clause has no confirmed predecessor.
            self.assertEqual(result["resolver"][0], {"successors": [], "predecessors": [], "warnings": ["no_confirmed_predecessor"]})
            self.assertEqual(result["resolver"][1]["predecessors"], [["BR71", "02", "E", "verified"]])
            self.assertEqual(wrote, [True, True])
            again = self.scenario(root)
            self.assertEqual(digest(again[:2]), digest((result, diff)))
            self.assertEqual((again[2], record.names()), ([False, False], ["r38-3-diff", "r38-3-review"]))


if __name__ == "__main__":
    unittest.main()
