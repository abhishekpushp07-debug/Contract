"""L03.04 Tender store: one canonical entry per (portal code, tenderId) with provenance;
changes keep the previous digest, absence is marked only by a complete listing, never deleted."""
from dataclasses import replace
import json
import socket

import _l02_support as l2
import _l03_support as s
from live import gepnic as g
from live import gepnic_store as st

T1, T25 = "2026_DEMO_100001_1", "2026_DEMO_100025_1"
D1 = "2e539ee4200ee7265a61637973d453ffcd72dacf51c2fc50d02f4199bcb54149"
LATER, LATEST = "2027-02-01T10:00:00Z", "2027-03-01T10:00:00Z"


class Store(s.Offline):
    def test_a_page_row_becomes_one_entry_with_provenance(self):
        store = st.put({}, s.page_outcome([1, 2]), s.STAMP)
        self.assertEqual(sorted(store["demo"]), [T1, "2026_DEMO_100002_1"])
        self.assertEqual(store["demo"][T1], {
            "first_seen": s.STAMP, "last_seen": s.STAMP, "last_changed": s.STAMP, "previous": [],
            "digest": {"page": D1}, "not_listed_since": None,
            "fields": {"page": {
                "work_item_id": "DemoWorkItem0000000001", "tender_id": T1, "reference": "DWB/SWD/001/2026-27",
                "title": "Desilting of Storm Water Drain Reach 1", "published": "2026-12-14T13:25:00Z",
                "closing": "2026-12-22T03:30:00Z", "opening": "2026-12-23T03:30:00Z",
                "org_chain": ["Demo Water Board", "North Circle", "Works Division"]}}})
        self.assertEqual(st.work_items(store, "demo"), {l2.work_id(1), l2.work_id(2)})
        both = st.put(store, s.detail_outcome(1), LATER)  # a detail keeps its own scope
        self.assertEqual(sorted(both["demo"][T1]["fields"]), ["detail", "page"])
        self.assertEqual(st.org_of(both["demo"][T1]), s.ORG)

    def test_an_identical_replay_writes_nothing_and_a_change_keeps_the_old_digest(self):
        first = st.put({}, s.page_outcome([1]), s.STAMP)
        path = self.dir / "store.json"
        st.save(path, "store", first)
        before = self.snapshot()
        again = st.put(first, s.page_outcome([1]), s.STAMP)
        self.assertEqual(again, first)
        self.assertFalse(st.save(path, "store", again))
        self.assertEqual(self.snapshot(), before)
        # an identical row on a later day moves last_seen only
        seen = st.put(first, s.page_outcome([1]), LATER)["demo"][T1]
        self.assertEqual((seen["last_seen"], seen["last_changed"], seen["previous"]), (LATER, s.STAMP, []))
        changed = s.page_outcome([1])
        row = {**l2.org_row(1), "tenderTitle": "Desilting of Storm Water Drain Reach 1 (revised)"}
        req = s.request("orgwise", limit=10, offset=0, isCountRequest=True, org=s.ORG)
        revised = g.read_page(req, 200, l2.org_page([row], 1), **s.keys())
        entry = st.put(first, revised, LATER)["demo"][T1]
        self.assertEqual((entry["last_changed"], entry["first_seen"], entry["previous"]), (LATER, s.STAMP, [changed.body_sha256]))
        self.assertEqual(entry["digest"], {"page": revised.body_sha256})
        self.assertEqual(entry["fields"]["page"]["title"], "Desilting of Storm Water Drain Reach 1 (revised)")
        self.assertNotEqual(changed.body_sha256, revised.body_sha256)
        self.assertEqual(st.canon(entry), json.dumps(entry, sort_keys=True, separators=(",", ":")).encode())

    def test_rows_that_do_not_match_their_outcome_are_refused_with_no_change(self):
        store = st.put({}, s.page_outcome([1, 2]), s.STAMP)
        before = st.canon(store)
        page = s.page_outcome([3, 4])
        for change in ({"body_sha256": "0" * 64}, {"route": s.ORIGIN + "/x"}, {"tenant": "other"}, {"source_key": "x:y"}):
            mixed = (replace(page.rows[0], **change),) + page.rows[1:]
            with self.subTest(change), self.assertRaises(st.Refused):
                st.put(store, replace(page, rows=mixed), LATER)
        with self.assertRaises(st.Refused):
            st.put(store, {"rows": []}, LATER)
        for quiet in (s.feed_outcome(), replace(page, coverage="unknown", reasons=("x",)),
                      s.page_outcome([], count=0)):  # slice, unknown and empty write nothing
            self.assertEqual(st.put(store, quiet, LATER), store)
        self.assertEqual(st.canon(store), before)

    def test_only_a_complete_listing_marks_absence_and_nothing_is_deleted(self):
        store = st.put({}, s.page_outcome(list(range(1, 26))[:10]), s.STAMP)
        for offset in (10, 20):
            store = st.put(store, s.page_outcome(list(range(1, 26))[offset:offset + 10], offset=offset, count=25), s.STAMP)
        self.assertEqual(len(store["demo"]), 25)
        torn, _ = s.listing_of(list(range(1, 25)), lie_at=10)  # tendersCount changed: incomplete
        self.assertFalse(torn.complete)
        self.assertEqual(st.reconcile(store, torn, LATER), store)
        self.assertEqual(st.reconcile(store, "listing", LATER), store)
        complete, pages = s.listing_of(list(range(1, 25)))
        self.assertTrue(complete.complete)
        marked = st.reconcile(store, complete, LATER)
        self.assertEqual({t: e["not_listed_since"] for t, e in marked["demo"].items() if e["not_listed_since"]},
                         {T25: LATER})
        self.assertEqual((len(marked["demo"]), marked["demo"][T25]["last_seen"]), (25, s.STAMP))
        self.assertEqual(st.reconcile(marked, complete, LATEST), marked)  # the first date stays
        other, _ = s.listing_of([101, 102], org=s.ROADS)  # another organisation's list says nothing
        self.assertEqual(st.reconcile(store, other, LATER), store)
        back = st.put(marked, s.page_outcome([25], offset=20, count=25), LATEST)
        self.assertIsNone(back["demo"][T25]["not_listed_since"])

    def test_network_tripwire_is_active(self):
        with self.assertRaises(AssertionError):
            socket.getaddrinfo("demo-tenders.example", 443)
