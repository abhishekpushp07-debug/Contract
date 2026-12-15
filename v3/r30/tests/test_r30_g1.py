"""R30 group 1 (relevance sample): A, B and A-prime runs on the archive read model and synthetic changes."""
import copy
import unittest

from v3.r30 import fixtures as F
from v3.r30 import relevance as R
from v3.r30.core import Rejected, digest

MANIFEST_DIGEST = "9776981a41dc13e733aebc1f2ec47ed6a8aa9c0b06e3dd6e210100bce7c85bc1"
IITK = ["iitk-dec-48", "iitk-boundary-38", "iitk-dec-49", "iitk-dec-47"]


def manifest():
    return R.freeze_sample(F.queries(), F.SELECTED_ON, "v1")


class TestR30_01(unittest.TestCase):
    """R30.01 The dated query sample replays identical Hindi and English inputs."""

    def test_a_original(self):
        m = manifest()
        self.assertEqual((m["digest"], m["selected_on"], m["version"]), (MANIFEST_DIGEST, "2026-12-01", "v1"))
        rows = R.replay_sample(m)
        self.assertEqual([r[0] for r in rows], [f"Q0{i}" for i in range(1, 10)])
        self.assertEqual(rows[0], ("Q01", "hi", "सहरसा"))
        self.assertEqual(rows[4], ("Q05", "en", "Saharsa museum"))
        # Original bytes survive: the precomposed nukta letter is not normalised away.
        self.assertEqual(rows[3][2].encode("utf-8"), b"\xe0\xa4\xb8\xe0\xa5\x9c\xe0\xa4\x95")
        self.assertEqual(sorted({r[1] for r in rows}), ["en", "hi", "zxx"])

    def test_b_changed(self):
        original = manifest()
        kept = copy.deepcopy(original)
        changed = copy.deepcopy(original)
        changed["queries"][0]["text"] = "सहरसी"  # vowel sign ा -> ी, digest not updated
        with self.assertRaises(Rejected) as refused:
            R.replay_sample(changed)
        self.assertEqual(refused.exception.reason, "sample_digest_mismatch")
        # Even with a recomputed digest the stored UTF-8 bytes catch the edit.
        changed["digest"] = digest({k: changed[k] for k in ("version", "selected_on", "queries")})
        with self.assertRaises(Rejected) as bytes_refused:
            R.replay_sample(changed)
        self.assertEqual((bytes_refused.exception.reason, bytes_refused.exception.detail), ("query_bytes_changed",
                                                                                              {"qid": "Q01"}))
        # Siblings: English rows and the untouched manifest are unchanged.
        self.assertEqual(changed["queries"][4:6], original["queries"][4:6])
        self.assertEqual(original, kept)
        self.assertEqual(R.replay_sample(original)[5], ("Q06", "en", "IIT Kanpur"))

    def test_a_replay(self):
        first = R.replay_sample(manifest())
        broken = manifest()
        broken["queries"][1]["text"] = "संग्रहालय निर्मीण"
        self.assertRaises(Rejected, R.replay_sample, broken)
        again = R.replay_sample(manifest())
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len({r[0] for r in again}), 9)


class TestR30_02(unittest.TestCase):
    """R30.02 Short authority names and numeric IDs retrieve their expected department."""

    def test_a_original(self):
        result = R.department_check(F.docs(), F.department_pairs(), F.short())
        self.assertTrue(result["passed"])
        self.assertEqual([(r["query"], r["top_tier"]) for r in result["rows"]],
                         [("BSBCCL", "short_name"), ("IITK", "short_name"), ("NLSIU", "short_name"),
                          ("4489", "identifier"), ("52433", "identifier"), ("5098", "identifier")])
        self.assertEqual(result["rows"][3]["top_doc"], "ttdc-vehicle-4489")
        self.assertNotIn("PWD", F.short())  # a shared acronym names no single department

    def test_b_changed(self):
        before = R.department_check(F.docs(), F.department_pairs(), F.short())
        docs = F.docs() + [F.number_in_other_title()]
        after = R.department_check(docs, F.department_pairs(), F.short())
        row = after["rows"][3]
        self.assertEqual((row["top_doc"], row["top_department"], row["ok"]),
                         ("ttdc-vehicle-4489", "DEPT-tripura-tea-development-corporation-ltd", True))
        ranked = R.rank(docs, "4489", F.short())
        self.assertEqual([(h["doc_id"], h["tier"], h["score"]) for h in ranked],
                         [("ttdc-vehicle-4489", "identifier", 2), ("syn-drain-4489", "text", 7)])
        # Sibling rows are unaffected by the extra title.
        self.assertEqual([r for i, r in enumerate(after["rows"]) if i != 3],
                         [r for i, r in enumerate(before["rows"]) if i != 3])

    def test_a_replay(self):
        first = R.department_check(F.docs(), F.department_pairs(), F.short())
        R.department_check(F.docs() + [F.number_in_other_title()], F.department_pairs(), F.short())
        again = R.department_check(F.docs(), F.department_pairs(), F.short())
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again["rows"]), 6)


class TestR30_03(unittest.TestCase):
    """R30.03 A unique exact reference ranks above a popular title containing similar digits."""

    def test_a_original(self):
        ranked = R.rank(F.docs(), "NIT-04/2026-27", F.short())
        self.assertEqual([(h["doc_id"], h["tier"], h["rank"]) for h in ranked],
                         [("bsbccl-nit04-2026", "exact_reference", 1)])

    def test_b_changed(self):
        sibling = R.rank(F.docs(), "Saharsa museum", F.short())
        docs = F.docs() + [F.popular_digits_title()]
        ranked = R.rank(docs, "NIT-04/2026-27", F.short())
        self.assertEqual([(h["doc_id"], h["tier"], h["score"], h["rank"]) for h in ranked],
                         [("bsbccl-nit04-2026", "exact_reference", 10, 1), ("syn-popular-nit40", "text", 528, 2)])
        self.assertGreater(ranked[1]["score"], ranked[0]["score"])  # only the tier keeps the reference first
        self.assertEqual(R.rank(docs, "Saharsa museum", F.short()), sibling)

    def test_a_replay(self):
        first = R.rank(F.docs(), "NIT-04/2026-27", F.short())
        R.rank(F.docs() + [F.popular_digits_title()], "NIT-04/2026-27", F.short())
        again = R.rank(F.docs(), "NIT-04/2026-27", F.short())
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again), 1)


class TestR30_04(unittest.TestCase):
    """R30.04 Portal copies of one invitation yield one ranked result that keeps every source locator."""

    def run_query(self, copies):
        docs = F.docs() + F.portal_copies(copies) + [F.library_sibling()]
        return R.rank_unique(docs, "district library", F.short())

    def test_a_original(self):
        results = self.run_query(2)["results"]
        self.assertEqual([(g["invitation_id"], g["rank"], len(g["locators"])) for g in results],
                         [("syn-hostel-nit92", 1, 1), ("syn-library-nit91", 2, 2)])

    def test_b_changed(self):
        before = self.run_query(2)["results"]
        after = self.run_query(3)
        library = after["results"][1]
        self.assertEqual(len(after["results"]), 2)
        self.assertEqual(library["copies"], ["syn-lib-copy-1", "syn-lib-copy-2", "syn-lib-copy-3"])
        self.assertEqual(library["locators"], [f"{F.HOST}/portal-{p}/syn-lib-copy-{i}"
                                               for p, i in (("a", 1), ("b", 2), ("c", 3))])
        self.assertEqual(after["results"][0], before[0])  # sibling invitation untouched
        self.assertEqual(after["unverified"], [])

    def test_a_replay(self):
        first = self.run_query(2)
        self.run_query(3)
        again = self.run_query(2)
        self.assertEqual(digest(again), digest(first))
        ids = [g["invitation_id"] for g in again["results"]]
        self.assertEqual(len(ids), len(set(ids)))


class TestR30_05(unittest.TestCase):
    """R30.05 The review lists missing expected notices and irrelevant matches with their ranks."""

    def ranked(self):
        return [h["doc_id"] for h in R.rank(F.docs(), "IIT Kanpur", F.short())] + ["nlsiu-walkway-2023"]

    def test_a_original(self):
        self.assertEqual(self.ranked()[:4], IITK)
        result = R.review(F.expected()["Q06"], self.ranked(), 4)
        self.assertEqual((result["missing"], result["irrelevant"], result["passed"]), ([], [], True))
        self.assertEqual([f["rank"] for f in result["found"]], [1, 2, 3, 4])

    def test_b_changed(self):
        ranked = self.ranked()
        ranked[3], ranked[4] = ranked[4], ranked[3]  # iitk-dec-47 now just below the cutoff
        result = R.review(F.expected()["Q06"], ranked, 4)
        self.assertEqual(result["missing"], [{"id": "iitk-dec-47", "rank": 5}])
        self.assertEqual(result["irrelevant"], [{"id": "nlsiu-walkway-2023", "rank": 4}])
        self.assertFalse(result["passed"])
        self.assertEqual(result["found"], [{"id": i, "rank": n} for n, i in enumerate(IITK[:3], 1)])  # siblings

    def test_a_replay(self):
        first = R.review(F.expected()["Q06"], self.ranked(), 4)
        swapped = self.ranked()
        swapped[3], swapped[4] = swapped[4], swapped[3]
        self.assertFalse(R.review(F.expected()["Q06"], swapped, 4)["passed"])  # B between the two runs
        again = R.review(F.expected()["Q06"], self.ranked(), 4)
        self.assertEqual(digest(again), digest(first))
        self.assertRaises(Rejected, R.review, ["x"], ["a", "a"], 1)


class TestGroupR30_1(unittest.TestCase):
    """R30-1 A popular department cannot outrank a unique exact reference."""

    def scenario(self):
        queries = dict((q, t) for q, _, t in R.replay_sample(manifest()))
        docs = F.docs()
        for d in docs:  # make the whole department popular
            if d["department_id"] == "DEPT-bihar-state-building-construction-corporation-ltd":
                d["popularity"] = 300
        mirror = F.doc("nit04-mirror", "Construction of two public buildings, Bihar", docs[0]["department"],
                       "NIT-04/2026-27", invitation_id="bsbccl-nit04-2026", portal="portal-b")
        docs += [F.popular_digits_title(), mirror]
        unique = R.rank_unique(docs, queries["Q07"], F.short())
        ids = [g["invitation_id"] for g in unique["results"]]
        return {"top": unique["results"][0], "ids": ids,
                "review": R.review(F.expected()["Q07"], ids, 1),
                "short": R.department_check(docs, F.department_pairs()[:1], F.short())}

    def test_group(self):
        first = self.scenario()
        self.assertEqual((first["top"]["invitation_id"], first["top"]["tier"]), ("bsbccl-nit04-2026", "exact_reference"))
        self.assertEqual(len(first["top"]["locators"]), 2)
        self.assertEqual(first["ids"], ["bsbccl-nit04-2026", "syn-popular-nit40"])
        self.assertTrue(first["review"]["passed"])
        self.assertTrue(first["short"]["passed"])
        again = self.scenario()
        self.assertEqual(digest(again), digest(first))


if __name__ == "__main__":
    unittest.main()
