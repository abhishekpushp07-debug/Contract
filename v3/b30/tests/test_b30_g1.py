"""B30 group 1 (persistent records): A, B and A-prime runs on observations, notices, projection, scans and cursors."""
from v3.b30 import fixtures as F
from v3.b30 import records as R
from v3.b30.common import Rejected, canon, digest, review_record
from v3.b30.tests.base import B30Case

D01 = "9e584aee5e34c51b33b1a6db4e0dfcf50cfe3db1348b62817c147b9424917c6b"
D02 = "c0a2db890b616e34c8389ad50e31577252922bca2fd33d3a40f4849374a520df"
D03 = "e7a49b2b48beb94038498f65f94f4cb54122298edf1c91755dd0814f0be5ec68"
D04 = "41190829c6b36c121d86639323d19f0b6daf37924917001042d69640414e0e32"
D05 = "f8183c8f12c187f8de88045cdc0c77424ec7fd2676234ff1a412bb70d1368c70"
DG1 = "32841341bebcdec20436003f6d4c9eb4c440f6d1bee246295569aaba3d5eecef"
R1 = F.NHAI_REF + "@r1"
R2 = F.NHAI_REF + "@r2"


def run_01(store, concurrent=False):
    store.observe(F.sibling_observation())
    store.observe(F.earlier_observation())
    if concurrent:
        works = [lambda: store.observe(F.observation(pointer="evidence:SYN-CAP-0102")),
                 lambda: store.observe(F.observation(pointer="evidence:SYN-CAP-0103"))]
        outcomes = R.concurrently(works)
    else:
        outcomes = [store.observe(F.observation())]
    return {"outcomes": sorted(o["outcome"] for o in outcomes), "store": store.observations()}


def run_02(store, interrupt=None, lots=None):
    store.save_notice(F.sibling_notice(), F.sibling_lots())
    try:
        result = store.save_notice(F.notice(), F.lots() if lots is None else lots, interrupt)
    except Rejected as err:
        result = {"outcome": "rejected", "reason": err.reason}
    return {"result": result, "reader": store.read_notice("SYN-N-295749"),
            "sibling": store.read_notice("SYN-N-7987573")}


def run_03(link_only=()):
    return R.project_public(F.raw_record(), F.channels(), F.terms(link_only), F.RIGHTS_AT)


def run_04(store, drop_last=False):
    store.commit_scan(F.sibling_scan())
    store.commit_scan(F.scan())
    try:
        result = store.commit_scan(F.second_scan(drop_last))
    except Rejected as err:
        result = {"outcome": "rejected", "reason": err.reason, "missing": err.detail.get("missing")}
    cursor = store.cursor(F.NHAI_ROUTE)
    return {"result": result, "cursor": cursor, "sibling_cursor": store.cursor(F.GEM_ROUTE),
            "events": store.index_events(), "served": store.edition(cursor["edition_id"])["manifest_digest"]}


def run_05(store, replayed=None):
    store.commit_scan(F.scan())
    store.commit_scan(F.second_scan())
    return {"restored": store.restore_prior(F.NHAI_ROUTE, replayed), "cursor": store.cursor(F.NHAI_ROUTE)}


def frozen_rows():
    return sorted(({"ref": r["ref"], "revision": r["revision"]} for p in F.scan()["pages"] for r in p["rows"]),
                  key=lambda r: r["ref"])


class TestB30_01(B30Case):
    """B30.01 Concurrent observations of one source version keep one immutable record and every private pointer."""

    def store(self):
        return R.Store(self.tmpdir() / "store.sqlite")

    def test_a_original(self):
        out = run_01(self.store())
        self.assertEqual(out["outcomes"], ["written"])
        self.assertEqual([(r["source"], r["version"]) for r in out["store"]["records"]],
                         [(F.GEM_ROUTE, F.GEM_REF + "@r1"), (F.NHAI_ROUTE, R1), (F.NHAI_ROUTE, R2)])
        self.assertEqual(out["store"]["records"][2]["checksum"], R.checksum(F.observation()["body"]))
        self.assertEqual([p["pointer"] for p in out["store"]["private_pointers"]],
                         ["evidence:SYN-CAP-0201", "evidence:SYN-CAP-0101", "evidence:SYN-CAP-0102"])
        self.assertNotIn("pointer", out["store"]["records"][2])
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01(self.store())
        store = self.store()
        out = run_01(store, concurrent=True)
        self.assertEqual(out["outcomes"], ["duplicate", "written"])
        self.assertEqual(out["store"]["records"], original["store"]["records"])
        self.assertEqual([p["pointer"] for p in out["store"]["private_pointers"] if p["version"] == R2],
                         ["evidence:SYN-CAP-0102", "evidence:SYN-CAP-0103"])
        unaffected = [p for p in original["store"]["private_pointers"] if p["version"] != R2]
        self.assertEqual([p for p in out["store"]["private_pointers"] if p["version"] != R2], unaffected)
        clash = store.observe(F.observation(pointer="evidence:SYN-CAP-0104", body="SYN altered body"))
        self.assertEqual(clash["outcome"], "conflict")
        after = store.observations()
        self.assertEqual(after["records"], original["store"]["records"])
        self.assertEqual(after["conflicts"], [{"source": F.NHAI_ROUTE, "version": R2,
                                               "checksum": R.checksum("SYN altered body"),
                                               "pointer": "evidence:SYN-CAP-0104"}])
        err = self.rejected(store.tamper, F.NHAI_ROUTE, R1, "SYN overwrite")
        self.assertEqual((err.reason, err.detail), ("append-only", {"source": F.NHAI_ROUTE, "version": R1}))
        self.assertEqual(store.observations()["records"], original["store"]["records"])

    def test_a_replay(self):
        again = self.assert_replay("b30-01", lambda: run_01(self.store()), D01)
        self.assertEqual(len(again["store"]["records"]), 3)


class TestB30_02(B30Case):
    """B30.02 A failure after the notice insert leaves readers no notice and no partial lot set."""

    def store(self):
        return R.Store(self.tmpdir() / "store.sqlite")

    def test_a_original(self):
        out = run_02(self.store())
        self.assertEqual(out["result"], {"outcome": "written", "notice": "SYN-N-295749", "lots": 3})
        self.assertEqual(out["reader"]["notice"]["lot_count"], 3)
        self.assertEqual([lot["ref"] for lot in out["reader"]["lots"]],
                         [F.NHAI_REF + "/L01", F.NHAI_REF + "/L02", F.NHAI_REF + "/L03"])
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02(self.store())
        store = self.store()
        out = run_02(store, interrupt="after-notice")
        self.assertEqual(out["result"], {"outcome": "rejected", "reason": "interrupted-after-notice"})
        self.assertEqual(out["reader"], {"notice": None, "lots": []})
        self.assertEqual(out["sibling"], original["sibling"])
        short = run_02(store, lots=F.lots(2))
        self.assertEqual(short["result"], {"outcome": "rejected", "reason": "lot-count-mismatch"})
        self.assertEqual(short["reader"], {"notice": None, "lots": []})
        retry = store.save_notice(F.notice(), F.lots())
        self.assertEqual(retry, original["result"])
        self.assertEqual(store.read_notice("SYN-N-295749"), original["reader"])

    def test_a_replay(self):
        again = self.assert_replay("b30-02", lambda: run_02(self.store()), D02)
        self.assertEqual(len(again["reader"]["lots"]), 3)


class TestB30_03(B30Case):
    """B30.03 A link-only document exposes its citation and withholds raw text and file contents."""

    def test_a_original(self):
        out = run_03()
        self.assertEqual(sorted(out["fields"]), ["closing", "ref", "title"])
        self.assertEqual([(d["id"], d["rights"], d.get("text")) for d in out["documents"]],
                         [("doc-nit", "text-reuse", F.NIT_TEXT), ("doc-corr", "text-reuse", F.CORR_TEXT)])
        self.assertNotIn(F.FILE_B64.encode(), canon(out))
        self.assertNotIn(b"SYN-RESTRICTED", canon(out))
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original = run_03()
        out = run_03(link_only=("doc-nit",))
        self.assertEqual(out["documents"][0], {"id": "doc-nit", "rights": "link-only",
                                               "citation": {"url": F.DOC_NIT, "owner": F.NHAI_OWNER}})
        self.assertNotIn(F.NIT_TEXT.encode(), canon(out))
        self.assertNotIn(F.FILE_B64.encode(), canon(out))
        self.assertEqual(out["documents"][1], original["documents"][1])
        self.assertEqual(out["fields"], original["fields"])
        self.assertEqual(F.raw_record()["documents"][0]["text"], F.NIT_TEXT)

    def test_a_replay(self):
        again = self.assert_replay("b30-03", run_03, D03)
        self.assertEqual(len(again["documents"]), 2)


class TestB30_04(B30Case):
    """B30.04 A scan missing its final page never replaces the accepted edition, cursor or index queue."""

    def store(self):
        return R.Store(self.tmpdir() / "store.sqlite")

    def test_a_original(self):
        out = run_04(self.store())
        self.assertEqual(out["result"], {"outcome": "committed", "edition": "SYN-ED-NHAI-0002",
                                         "prior": "SYN-ED-NHAI-0001", "notices": 6})
        self.assertEqual(out["cursor"], {"edition_id": "SYN-ED-NHAI-0002", "prior_edition_id": "SYN-ED-NHAI-0001",
                                         "page_token": "S2:p3"})
        self.assertEqual([e["edition_id"] for e in out["events"]],
                         ["SYN-ED-GEM-0001", "SYN-ED-NHAI-0001", "SYN-ED-NHAI-0002"])
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04(self.store())
        out = run_04(self.store(), drop_last=True)
        self.assertEqual(out["result"], {"outcome": "rejected", "reason": "pages-missing", "missing": ["S2:p3"]})
        self.assertEqual(out["cursor"], {"edition_id": "SYN-ED-NHAI-0001", "prior_edition_id": None,
                                         "page_token": "S1:p3"})
        self.assertEqual([e["edition_id"] for e in out["events"]], ["SYN-ED-GEM-0001", "SYN-ED-NHAI-0001"])
        self.assertEqual(out["served"], digest(frozen_rows()))
        self.assertEqual(out["sibling_cursor"], original["sibling_cursor"])

    def test_a_replay(self):
        again = self.assert_replay("b30-04", lambda: run_04(self.store()), D04)
        self.assertEqual(len(again["events"]), 3)


class TestB30_05(B30Case):
    """B30.05 Restoring the prior cursor reproduces the previous notices with their exact revision IDs."""

    def store(self):
        return R.Store(self.tmpdir() / "store.sqlite")

    def test_a_original(self):
        out = run_05(self.store())
        self.assertEqual(out["restored"]["edition_id"], "SYN-ED-NHAI-0001")
        self.assertEqual(out["restored"]["notices"], frozen_rows())
        bumped = {n["ref"]: n["revision"] for n in out["restored"]["notices"]}[F.BUMPED]
        self.assertEqual(bumped, F.rev(F.BUMPED, 1))
        self.assertEqual(run_05(self.store(), frozen_rows())["restored"], out["restored"])
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05(self.store())
        store = self.store()
        replay = [dict(r, revision=F.rev(F.BUMPED, 2)) if r["ref"] == F.BUMPED else r for r in frozen_rows()]
        err = self.rejected(run_05, store, replay)
        self.assertEqual((err.reason, err.detail), ("revision-mismatch", {
            "edition": "SYN-ED-NHAI-0001", "ref": F.BUMPED, "frozen": F.rev(F.BUMPED, 1),
            "replayed": F.rev(F.BUMPED, 2)}))
        self.assertEqual(store.cursor(F.NHAI_ROUTE), original["cursor"])
        self.assertEqual(store.restore_prior(F.NHAI_ROUTE), original["restored"])
        siblings = [r for r in store.restore_prior(F.NHAI_ROUTE)["notices"] if r["ref"] != F.BUMPED]
        self.assertEqual(siblings, [r for r in frozen_rows() if r["ref"] != F.BUMPED])

    def test_a_replay(self):
        again = self.assert_replay("b30-05", lambda: run_05(self.store()), D05)
        self.assertEqual(len(again["restored"]["notices"]), 6)


class TestGroupB30_1(B30Case):
    """B30-1 Two writers racing on the same source version leave exactly one stored row."""

    def run_g1(self, writers=2):
        return R.group_check(self.tmpdir() / "store.sqlite", F.g1_bundle(), writers)

    def test_group_check(self):
        out = self.run_g1()
        self.assertEqual(out["outcomes"], {"observation": ["duplicate", "written"], "notice": ["duplicate", "written"],
                                           "scan": ["committed", "duplicate"]})
        self.assertEqual(len(out["observations"]["records"]), 1)
        self.assertEqual(len(out["notice"]["lots"]), 3)
        self.assertEqual(out["cursor"]["edition_id"], "SYN-ED-NHAI-0002")
        self.assertEqual(out["prior"], digest(frozen_rows()))
        self.assertEqual([e["edition_id"] for e in out["index_events"]], ["SYN-ED-NHAI-0001", "SYN-ED-NHAI-0002"])
        single = self.run_g1(writers=1)
        record = review_record("B30-1", single, out)
        self.assertEqual(record["changed"], ["outcomes"])
        self.assertEqual(record["decision"], "pending-v3-review")
        again = self.assert_replay("b30-g1", self.run_g1, DG1)
        self.assertEqual(again["observations"], out["observations"])
