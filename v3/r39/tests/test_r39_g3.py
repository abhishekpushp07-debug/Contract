"""R39 group 3 (investigation): A, B and A-prime runs on a synthetic alias inventory, directory and stages."""
import tempfile
import unittest

from v3.r39 import fixtures as F
from v3.r39 import investigate as V
from v3.r39.core import PrivateRecord, Rejected, digest

ON = "2026-12-14"


def resolve(name, **kw):
    return V.resolve_authority(name, F.authorities(), on=ON, **kw)


class TestR39_11(unittest.TestCase):
    """R39.11 A former department name resolves to the existing authority before any new listing."""

    def test_a_original(self):
        self.assertEqual(resolve("Example Water Resources Department", state="Bihar"),
                         {"status": "existing", "authority": "auth-bihar-water", "matched": "current_name",
                          "valid_to": None})
        self.assertEqual(resolve("Example Ports Board", state="Bihar"), {"status": "propose_new", "authority": None})

    def test_b_changed(self):
        got = resolve("  example irrigation  DEPARTMENT ", state="Bihar")
        self.assertEqual(got, {"status": "existing", "authority": "auth-bihar-water", "matched": "former_name",
                               "valid_to": "2024-04-01"})
        self.assertEqual(resolve("Example Irrigation Department", state="Uttar Pradesh")["authority"],
                         "auth-up-irrigation")  # sibling authority keeps its current name
        self.assertEqual(resolve("Example Irrigation Department"),
                         {"status": "ambiguous", "candidates": ["auth-bihar-water", "auth-up-irrigation"]})
        self.assertEqual(resolve("Example Irrigation Department", office="Chief Engineer, Saharsa Circle")["authority"],
                         "auth-bihar-water")
        self.assertEqual(V.resolve_authority("Example Irrigation Department", F.authorities(), state="Bihar",
                                             on="2023-06-01")["matched"], "current_name")

    def test_a_replay(self):
        first = digest(resolve("Example Water Resources Department", state="Bihar"))
        resolve("Example Irrigation Department", state="Bihar")
        self.assertEqual(digest(resolve("Example Water Resources Department", state="Bihar")), first)
        self.assertEqual(F.authorities(), F.AUTHORITIES)  # inventory not mutated


class TestR39_12(unittest.TestCase):
    """R39.12 Identity comes from an independent directory entry; a submitted address never establishes it."""

    def test_a_original(self):
        got = V.verify_identity("auth-bihar-water", F.authorities(), F.directory(),
                                "https://water.bihar-example.invalid/tenders/")
        self.assertEqual((got["status"], got["official_url"]), ("verified", "https://water.bihar-example.invalid/tenders/"))
        self.assertEqual(got["citation"]["source"], "synthetic state directory edition 2026-11, entry 14")
        self.assertEqual(got["submitted"], {"text": "https://water.bihar-example.invalid/tenders/", "verified": False,
                                            "matches_directory": True})

    def test_b_changed(self):
        sibling = digest(V.verify_identity("auth-bihar-roads", F.authorities(), F.directory()))
        mirror = "https://water-tenders.mirror-example.invalid/"
        got = V.verify_identity("auth-bihar-water", F.authorities(), F.directory(), mirror)
        self.assertEqual(got["official_url"], "https://water.bihar-example.invalid/tenders/")
        self.assertEqual(got["submitted"], {"text": mirror, "verified": False, "matches_directory": False})
        alone = V.verify_identity("auth-bihar-buildings", F.authorities(), F.directory(),
                                  "https://buildings.bihar-example.invalid/tenders/")
        self.assertEqual((alone["status"], alone["reason"], alone["official_url"], alone["citation"]),
                         ("unverified", "no_independent_directory_entry", None, None))
        renamed = F.directory()
        renamed["auth-bihar-roads"]["name"] = "Example Ports Board"
        self.assertEqual(V.verify_identity("auth-bihar-roads", F.authorities(), renamed)["reason"],
                         "directory_name_mismatch")
        self.assertEqual(digest(V.verify_identity("auth-bihar-roads", F.authorities(), F.directory())), sibling)

    def test_a_replay(self):
        args = ("auth-bihar-water", F.authorities(), F.directory(), "https://water.bihar-example.invalid/tenders/")
        first = digest(V.verify_identity(*args))
        V.verify_identity("auth-bihar-water", F.authorities(), F.directory(), "https://other.mirror-example.invalid/")
        self.assertEqual(digest(V.verify_identity(*args)), first)
        self.assertEqual(F.directory(), F.DIRECTORY)


class TestR39_13(unittest.TestCase):
    """R39.13 The first missing stage separates missing source, collection, parse and indexing lag."""

    def test_a_original(self):
        st = F.stages()
        self.assertEqual({r: V.classify(r, st)["reason"] for r in
                          ("WRD/SAH/14/2026-27", "WRD/SAH/15/2026-27", "UPI/LKO/03/2026-27", "ZZZ/1/2026-27")},
                         {"WRD/SAH/14/2026-27": "present", "WRD/SAH/15/2026-27": "collection_failure",
                          "UPI/LKO/03/2026-27": "published_exclusion", "ZZZ/1/2026-27": "missing_source"})

    def test_b_changed(self):
        st = F.stages()
        del st["indexed"]["WRD/SAH/14/2026-27"]
        self.assertEqual(V.classify("WRD/SAH/14/2026-27", st),
                         {"reference": "WRD/SAH/14/2026-27", "reason": "indexing_lag", "stage": "indexed"})
        self.assertEqual(V.classify("BWC/DBG/07/2026-27", st)["reason"], "present")
        self.assertEqual(V.classify("WRD/SAH/15/2026-27", st)["reason"], "collection_failure")
        del st["parsed"]["BWC/DBG/07/2026-27"]
        self.assertEqual(V.classify("BWC/DBG/07/2026-27", st)["reason"], "parse_error")

    def test_a_replay(self):
        first = digest([V.classify(r, F.stages()) for r in sorted(F.stages()["expected"])])
        self.assertEqual(digest([V.classify(r, F.stages()) for r in sorted(F.stages()["expected"])]), first)


class TestR39_14(unittest.TestCase):
    """R39.14 An unresolved diagnosis needs a reason and its owning queue; no blank assignment."""

    def setUp(self):
        self.inv = V.Investigation()
        self.inv.open("CASE-a", "2026-12-14T10:00:00Z")
        self.inv.open("CASE-b", "2026-12-14T10:00:00Z")
        self.inv.assign("CASE-b", "collection_failure", "collection-operations", "2026-12-14T10:30:00Z")

    def test_a_original(self):
        case = self.inv.assign("CASE-a", "parse_error", "parser-maintenance", "2026-12-14T11:00:00Z")
        self.assertEqual((case["state"], case["reason"], case["queue"]), ("diagnosed", "parse_error", "parser-maintenance"))
        self.assertEqual(len(case["history"]), 1)

    def test_b_changed(self):
        self.inv.assign("CASE-a", "parse_error", "parser-maintenance", "2026-12-14T11:00:00Z")
        before, sibling = digest(self.inv.cases["CASE-a"]), digest(self.inv.cases["CASE-b"])
        for queue in (None, ""):
            with self.assertRaises(Rejected) as blank:
                self.inv.assign("CASE-a", "parse_error", queue, "2026-12-14T12:00:00Z")
            self.assertEqual(blank.exception.reason, "queue_required")
        with self.assertRaises(Rejected) as wrong:
            self.inv.assign("CASE-a", "parse_error", "search-index", "2026-12-14T12:00:00Z")
        self.assertEqual(wrong.exception.reason, "queue_mismatch")
        self.assertEqual((digest(self.inv.cases["CASE-a"]), digest(self.inv.cases["CASE-b"])), (before, sibling))

    def test_a_replay(self):
        case = self.inv.assign("CASE-a", "parse_error", "parser-maintenance", "2026-12-14T11:00:00Z")
        first = digest(case)
        again = self.inv.assign("CASE-a", "parse_error", "parser-maintenance", "2026-12-14T11:05:00Z")
        self.assertEqual((digest(again), len(again["history"])), (first, 1))


class TestR39_15(unittest.TestCase):
    """R39.15 A verified department is a candidate with no capability; access is decided at scheduling."""

    ROADS_TERMS = [F.snapshot(F.ROADS, "roads-terms-1", "2026-11-01T00:00:00Z", owner="auth-bihar-roads")]
    AT = "2026-12-14T12:00:00Z"

    def candidate(self):
        identity = V.verify_identity("auth-bihar-roads", F.authorities(), F.directory())
        return V.candidate_source(identity, identity["official_url"] + "list")

    def test_a_original(self):
        cand = self.candidate()
        self.assertEqual(cand["capabilities"], [])
        got = V.schedule(cand, self.ROADS_TERMS, self.AT)
        self.assertEqual((got["scheduled"], got["status"], got["snapshot"]), (True, "allow", "roads-terms-1"))
        self.assertEqual(cand["capabilities"], [])

    def test_b_changed(self):
        cand = self.candidate()
        before = digest(cand)
        got = V.schedule(cand, [], self.AT)  # identity verified, access undecided
        self.assertEqual((got["scheduled"], got["status"], got["reason"]), (False, "pending", "no_snapshot"))
        self.assertEqual(digest(cand), before)
        water = {"source": "src-bihar-water-works", "authority": "auth-bihar-water",
                 "route": F.WATER + "/tenders/list"}
        self.assertTrue(V.schedule(water, F.terms(), self.AT)["scheduled"])  # sibling source unaffected
        with self.assertRaises(Rejected) as unverified:
            V.candidate_source(V.verify_identity("auth-bihar-buildings", F.authorities(), F.directory()), "x")
        self.assertEqual(unverified.exception.reason, "identity_unverified")

    def test_a_replay(self):
        first = digest(V.schedule(self.candidate(), self.ROADS_TERMS, self.AT))
        V.schedule(self.candidate(), [], self.AT)
        self.assertEqual(digest(V.schedule(self.candidate(), self.ROADS_TERMS, self.AT)), first)


class TestGroupR39_3(unittest.TestCase):
    """R39-3 An excluded source closes as a documented exclusion and stays an open coverage gap."""

    def scenario(self, root):
        inv, st = V.Investigation(), F.stages()
        out = {}
        for ref, name, state, reference in (("CASE-up", "Example Irrigation Department", "Uttar Pradesh",
                                             "UPI/LKO/03/2026-27"),
                                            ("CASE-water", "Example Irrigation Department", "Bihar",
                                             "WRD/SAH/15/2026-27")):
            inv.open(ref, "2026-12-14T10:00:00Z")
            who = V.resolve_authority(name, F.authorities(), state=state, on=ON)
            identity = V.verify_identity(who["authority"], F.authorities(), F.directory())
            diag = V.classify(reference, st)
            inv.assign(ref, diag["reason"], V.QUEUES[diag["reason"]], "2026-12-14T11:00:00Z")
            route = {"source": st["expected"][reference], "authority": who["authority"],
                     "route": {"auth-up-irrigation": F.UP, "auth-bihar-water": F.WATER}[who["authority"]] + "/tenders/list"}
            out[ref] = {"authority": who, "identity": identity["status"], "diagnosis": diag["reason"],
                        "queue": inv.cases[ref]["queue"], "schedule": V.schedule(route, F.terms(), "2026-12-14T12:00:00Z")}
        try:
            inv.close("CASE-up", "recovered", "2026-12-14T13:00:00Z", {"status": "verified"})
            masquerade = "accepted"
        except Rejected as exc:
            masquerade = exc.reason
        exclusion = dict(st["exclusions"]["src-up-irrigation"])
        inv.close("CASE-up", "documented_exclusion", "2026-12-14T13:00:00Z", exclusion)
        result = {"cases": out, "masquerade": masquerade, "coverage": inv.coverage(),
                  "up": {k: inv.cases["CASE-up"][k] for k in ("state", "outcome", "evidence")}}
        rec = PrivateRecord(root)
        wrote = (rec.write("r39-3-diff", result),
                 rec.write("r39-3-review", {"check": "R39-3", "result": digest(result), "reviewer": "pending"}))
        return result, wrote

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            result, wrote = self.scenario(root)
            up, water = result["cases"]["CASE-up"], result["cases"]["CASE-water"]
            self.assertEqual((up["diagnosis"], up["queue"], up["schedule"]["scheduled"], up["schedule"]["reason"]),
                             ("published_exclusion", "rights-review", False, "prohibited"))
            self.assertEqual((water["authority"]["matched"], water["diagnosis"], water["queue"]),
                             ("former_name", "collection_failure", "collection-operations"))
            self.assertEqual(result["masquerade"], "exclusion_not_recovery")
            self.assertEqual(result["up"]["outcome"], "documented_exclusion")
            self.assertEqual(result["up"]["evidence"]["date"], "2026-11-30")
            self.assertEqual(result["coverage"], {"recovered": 0, "excluded": 1, "gaps_open": 2})
            self.assertEqual(wrote, (True, True))
            again, rewrote = self.scenario(root)
            self.assertEqual(digest(again), digest(result))
            self.assertEqual(rewrote, (False, False))


if __name__ == "__main__":
    unittest.main()
