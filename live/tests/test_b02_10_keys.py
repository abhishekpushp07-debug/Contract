from unittest import TestCase

from _b02_2_support import ob, cap, at

ROOT = ob.publication_id("src-root", "https://root.example/p")
DOC = ob.publication_id("src-a", "https://a.example/t/1")
URL = "https://a.example/t/1"
N = "none"


def ids(n):
    return ["pub:%032x" % (i + 1) for i in range(n)]


class KeyTests(TestCase):
    def test_two_dates_distinct_keys_same_publication(self):
        led = ob.ObservationLedger()
        a = led.ingest(cap(), 200, permission=N)
        b = led.ingest(cap(**at("2026-12-11")), 200, permission=N)      # identical bytes, next day
        self.assertNotEqual(a["key"], b["key"])
        self.assertTrue(a["key"].startswith("obs:2026-12-10:") and b["key"].startswith("obs:2026-12-11:"))
        self.assertEqual(a["publication_id"], b["publication_id"])
        self.assertEqual((len(led.observations), len(led.documents)), (2, 1))

    def test_key_day_is_the_ist_day(self):
        led = ob.ObservationLedger()
        k = lambda day, hms: led.ingest(cap(**at(day, hms)), 200, permission=N)["key"]
        a = k("2026-12-10", "17:00:00")     # 22:30 IST Dec 10
        b = k("2026-12-10", "19:00:00")     # 00:30 IST Dec 11
        c = k("2026-12-11", "01:00:00")     # 06:30 IST Dec 11
        self.assertNotEqual(a, b)
        self.assertEqual((a.split(":")[1], b.split(":")[1], c.split(":")[1]),
                         ("2026-12-10", "2026-12-11", "2026-12-11"))
        self.assertEqual(b, c)              # same bytes, same IST day: one observation
        self.assertEqual(len(led.observations), 2)

    def test_url_sessions_do_not_split_identity(self):
        led = ob.ObservationLedger()
        a = led.ingest(cap(url="https://a.example/t/1;jsessionid=AAA?PHPSESSID=1"), 200, permission=N)
        b = led.ingest(cap(url="https://A.example./t/1?cftoken=2&cfid=3"), 200, permission=N)
        self.assertEqual((a["key"], a["url"]), (b["key"], "https://a.example/t/1"))
        self.assertEqual(len(led.observations), 1)

    def test_upstream_chain_links_to_original(self):
        led = ob.ObservationLedger()
        a = led.ingest(cap(), 200, permission=N, publication_chain=[ROOT])
        b = led.ingest(cap(source_key="mirror", url="https://m.example/p", **at("2026-12-12")), 200,
                       permission=N, publication_chain=[ROOT])
        self.assertEqual((a["publication_id"], b["publication_id"]), (ROOT, ROOT))
        self.assertEqual(led.chain_of(DOC), [ROOT])
        self.assertNotIn("publication_id", led.observations[a["key"]])      # resolved at read time

    def test_relink_does_not_split_identity(self):
        led = ob.ObservationLedger()
        a = led.ingest(cap(), 200, permission=N)                           # day 1, no chain
        led.ingest(cap(source_key="src-root", url="https://root.example/p", **at("2026-12-09")), 200, permission=N)
        self.assertEqual(led.relink("src-a", URL, [ROOT]), ROOT)
        b = led.ingest(cap(), 200, permission=N)                           # same bytes, same IST day
        self.assertTrue(b["replayed"])
        self.assertEqual((b["key"], len([o for o in led.observations.values() if o["document_id"] == DOC])),
                         (a["key"], 1))
        c = led.ingest(cap(**at("2026-12-11")), 200, permission=N)
        self.assertEqual((a["publication_id"], b["publication_id"], c["publication_id"]), (a["publication_id"], ROOT, ROOT))
        self.assertEqual(led.root_of(led.observations[a["key"]]["document_id"]), ROOT)
        clocks = led.publication_clocks(ROOT)
        self.assertEqual((clocks["first_observed_at"], clocks["documents"]),
                         ("2026-12-09T06:00:00Z", sorted([DOC, ROOT])))
        self.assertEqual(led.documents[DOC]["first_observed_at"], "2026-12-10T06:00:00Z")   # clocks untouched

    def test_publication_clocks_fold_documents(self):
        led = ob.ObservationLedger()
        led.ingest(cap(source_key="src-root", url="https://root.example/p", **at("2026-12-09")), 200,
                   permission=N, publisher_time="2026-12-01")
        led.ingest(cap(), 200, permission=N, publisher_time="2026-12-01T04:30:00+00:00", publication_chain=[ROOT])
        led.mark_searchable(DOC, "2026-12-10T09:00:00Z")
        led.mark_searchable(ROOT, "2026-12-09T09:00:00Z")
        clocks = led.publication_clocks(ROOT)
        self.assertEqual(clocks["publisher_time"]["value"], "2026-12-01T04:30:00Z")   # refined date -> instant
        self.assertEqual((clocks["first_observed_at"], clocks["first_searchable_at"]),
                         ("2026-12-09T06:00:00Z", "2026-12-09T09:00:00Z"))
        led.attach_publisher_time(DOC, "2026-12-01T04:30:00Z")        # idempotent
        led.documents[ROOT]["publisher_time"] = dict(value="2026-11-30", precision="date", reason=None)
        self.assertEqual(led.publication_clocks(ROOT)["publisher_time"]["reason"], "conflicting_publisher_time")

    def test_ingest_cannot_change_a_chain_only_relink_can(self):
        other = ob.publication_id("src-other", "https://o.example/p")
        led = ob.ObservationLedger()
        led.ingest(cap(), 200, permission=N)                              # stored chain is empty
        before = led.dump()
        for chain in ([ROOT], [other]):
            with self.subTest(chain=chain), self.assertRaises(ValueError):
                led.ingest(cap(b"<html>2</html>", **at("2026-12-11")), 200, permission=N, publication_chain=chain)
        self.assertEqual(led.dump(), before)
        led.relink("src-a", URL, [ROOT])
        before = led.dump()
        with self.assertRaises(ValueError):
            led.ingest(cap(b"<html>2</html>", **at("2026-12-11")), 200, permission=N, publication_chain=[other])
        self.assertEqual(led.dump(), before)
        c = led.ingest(cap(b"<html>2</html>", **at("2026-12-11")), 200, permission=N)          # no chain: reuse
        self.assertEqual(c["publication_id"], ROOT)
        led.ingest(cap(b"<html>3</html>", **at("2026-12-12")), 200, permission=N, publication_chain=[ROOT])
        self.assertEqual(led.relink("src-a", URL, [other]), other)

    def test_non_identity_statuses_never_bind_chain_or_clocks(self):
        led = ob.ObservationLedger()
        p = led.ingest(cap(b"<p>x", truncated=True), 200, permission=N, publication_chain=[ROOT],
                       publisher_time="2026-12-01")
        self.assertEqual((p["status"], led.parents, led.documents), ("partial", {}, {}))
        ok = led.ingest(cap(b"<p>x</p>", **at("2026-12-11")), 200, permission=N, publication_chain=[], publisher_time="2026-12-01")
        self.assertEqual(ok["status"], "complete")
        other = ob.publication_id("src-other", "https://o.example/p")
        led2 = ob.ObservationLedger()
        led2.ingest(cap(b"<p>x", truncated=True), 200, permission=N, publication_chain=[other])
        good = led2.ingest(cap(b"<p>x</p>", **at("2026-12-11")), 200, permission=N, publication_chain=[ROOT])
        self.assertEqual((good["status"], good["publication_id"]), ("complete", ROOT))

    def test_supplied_chain_asserts_only_its_own_edges(self):
        mid = ob.publication_id("src-m", "https://m.example/p")
        led = ob.ObservationLedger()
        a = led.ingest(cap(), 200, permission=N, publication_chain=[mid])
        led.ingest(cap(source_key="src-m", url="https://m.example/p", **at("2026-12-09")), 200, permission=N)
        self.assertEqual(led.relink("src-m", "https://m.example/p", [ROOT]), ROOT)
        again = led.ingest(cap(), 200, permission=N, publication_chain=[mid])        # same day: replay
        self.assertEqual((again["replayed"], again["key"], again["publication_id"]), (True, a["key"], ROOT))
        nxt = led.ingest(cap(**at("2026-12-11")), 200, permission=N, publication_chain=[mid])
        self.assertEqual((nxt["replayed"], nxt["publication_id"]), (False, ROOT))
        self.assertEqual(led.chain_of(DOC), [ROOT, mid])
        before = led.dump()
        other = ob.publication_id("src-other", "https://o.example/p")
        for chain in ([other], [other, mid], [ROOT, mid, other]):   # contradicts or asserts an unstored edge
            with self.subTest(chain=chain), self.assertRaises(ValueError):
                led.ingest(cap(**at("2026-12-12")), 200, permission=N, publication_chain=chain)
        self.assertEqual(led.dump(), before)
        led.ingest(cap(**at("2026-12-12")), 200, permission=N, publication_chain=[ROOT, mid])   # full chain ok

    def test_relink_rejects_cycles_and_long_chains(self):
        led = ob.ObservationLedger()
        led.ingest(cap(), 200, permission=N, publication_chain=[ROOT])
        before = led.dump()
        for chain in ([DOC], [ROOT, DOC], [ROOT] * 2, ids(ob.MAX_CHAIN + 1)):
            with self.subTest(n=len(chain)), self.assertRaises(ValueError):
                led.relink("src-a", URL, chain)
        led.ingest(cap(source_key="src-root", url="https://root.example/p", **at("2026-12-11")), 200, permission=N)
        mid = led.dump()
        for chain in ([DOC], [ROOT, DOC]):
            with self.assertRaises(ValueError):
                led.relink("src-root", "https://root.example/p", chain)
        with self.assertRaises(ValueError):
            led.relink("nobody", "https://x.example/", [ROOT])
        with self.assertRaises(ValueError):          # relink only adds or changes an edge
            led.relink("src-root", "https://root.example/p", [])
        self.assertEqual(led.dump(), mid)           # a refused relink changes nothing
        led.relink("src-a", URL, ids(ob.MAX_CHAIN))
        self.assertNotEqual(led.dump(), before)

    def test_depth_limit_holds_for_chains_built_from_one_link_relinks(self):
        led = ob.ObservationLedger()
        docs = []
        for i in range(ob.MAX_CHAIN + 2):
            led.ingest(cap(source_key=f"s{i}", url=f"https://d{i}.example/p"), 200, permission=N)
            docs.append((f"s{i}", f"https://d{i}.example/p"))
        for i in range(ob.MAX_CHAIN):                    # 32 edges: depth 32 is allowed
            led.relink(*docs[i], [ob.publication_id(*docs[i + 1])])
        before = led.dump()
        with self.assertRaises(ValueError):              # the 33rd edge makes depth 33
            led.relink(*docs[ob.MAX_CHAIN], [ob.publication_id(*docs[ob.MAX_CHAIN + 1])])
        self.assertEqual(led.dump(), before)
        self.assertEqual(len(led.chain_of(ob.publication_id(*docs[0]))), ob.MAX_CHAIN)

    def test_malformed_chain_rejected_no_state_change(self):
        led = ob.ObservationLedger()
        before = led.dump()
        for chain in ([ROOT, ROOT], ["pub:zz"], "pub:" + "0" * 32, [1], [["x"]], None, [ROOT] * 33):
            with self.subTest(chain=chain), self.assertRaises(ValueError):
                led.ingest(cap(), 200, permission=N, publication_chain=chain)
        with self.assertRaises(ValueError):
            ob.observation_key(ROOT, "2026-12-10", "sha256:" + "0" * 64)
        self.assertEqual(led.dump(), before)

    def test_replay_same_key_no_duplicate(self):
        led = ob.ObservationLedger()
        a = led.ingest(cap(), 200, permission=N)
        state = led.dump()
        b = led.ingest(cap(), 200, permission=N)
        self.assertEqual((a["key"], led.dump()), (b["key"], state))
        self.assertEqual(len(led.observations), 1)

    def test_root_publisher_time_after_folded_first_observation_is_null(self):
        led = ob.ObservationLedger()
        led.ingest(cap(), 200, permission=N, publisher_time="2026-12-10T05:00:00Z", publication_chain=[ROOT])
        led.ingest(cap(source_key="src-root", url="https://root.example/p", **at("2026-12-09")), 200, permission=N)
        clocks = led.publication_clocks(ROOT)
        self.assertEqual(clocks["first_observed_at"], "2026-12-09T06:00:00Z")
        self.assertEqual(clocks["publisher_time"],
                         dict(value=None, precision=None, reason="publisher_after_observation"))
        self.assertEqual(led.documents[DOC]["publisher_time"]["value"], "2026-12-10T05:00:00Z")  # doc keeps its own
