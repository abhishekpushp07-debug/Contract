"""L10.30 Expired tenders leave the GePNIC store: an entry goes once it was last seen more than 30 days ago and no
closing it carries (listing or detail) falls within those 30 days or later; its miss goes with it. A portal's most
recently seen entries always stay, so the freshness the exporter reports never changes. Synthetic fixtures only;
every test is offline (the tripwire in the support modules proves it)."""
from datetime import datetime, timezone

import _l03_support as s
import _l04_support as f
from live import gepnic_export as ex
from live import gepnic_store as st

NOW = s.STAMP  # 2027-01-15T08:00:00Z
CUTOFF = "2026-12-16T08:00:00Z"  # 30 days earlier
BEFORE = "2026-12-16T07:59:59Z"  # one second before the cut-off
OLD, FRESH, AHEAD = "2026-12-01T05:30:00Z", "2027-01-15T07:00:00Z", "2027-02-01T05:30:00Z"


def tender(n, seen, page_closing=OLD, detail_closing=None, absent=None, code="DEMO"):
    page = f.fields(n, code, closing=page_closing)
    detail = f.detail(n, code=code, closing=detail_closing) if detail_closing is not None else None
    return f.entry(page, detail, seen=seen, absent=absent)


def tid(n, code="DEMO"):
    return f"2026_{code}_{n}_1"


def anchored(entries, code="DEMO"):
    """The entries plus a tender listed an hour ago (number 99): the portal's newest, which always stays."""
    return entries | {tid(99, code): tender(99, FRESH, page_closing=AHEAD, code=code)}


class Prune(s.Offline):
    def test_the_cutoff_is_thirty_days_before_now(self):
        self.assertEqual(st.PRUNE_AFTER, 30 * 86400)
        self.assertEqual(st.utc(s.NOW - st.PRUNE_AFTER), CUTOFF)

    def test_closed_and_unseen_for_thirty_days_goes_and_the_input_is_unchanged(self):
        store = {"demo": {tid(1): tender(1, OLD), tid(2): tender(2, FRESH, page_closing=AHEAD)}}
        before = st.canon(store)
        out, dropped = st.prune(store, NOW)
        self.assertEqual(sorted(out["demo"]), [tid(2)])
        self.assertEqual(dropped, {"demo": [tid(1)]})
        self.assertEqual(st.canon(store), before)
        self.assertIs(out["demo"][tid(2)], store["demo"][tid(2)])

    def test_the_cutoff_itself_is_kept_and_one_second_earlier_goes(self):
        store = {"demo": anchored({
            tid(1): tender(1, CUTOFF, page_closing=BEFORE),  # last seen exactly at the cut-off
            tid(2): tender(2, BEFORE, page_closing=CUTOFF),  # closing exactly at the cut-off
            tid(3): tender(3, BEFORE, page_closing=BEFORE)})}
        out, dropped = st.prune(store, NOW)
        self.assertEqual(sorted(out["demo"]), [tid(1), tid(2), tid(99)])
        self.assertEqual(dropped, {"demo": [tid(3)]})

    def test_a_closing_ahead_keeps_a_tender_whose_portal_went_unvisited(self):
        out, dropped = st.prune({"demo": anchored({tid(1): tender(1, OLD, page_closing=AHEAD)})}, NOW)
        self.assertEqual((sorted(out["demo"]), dropped), ([tid(1), tid(99)], {}))

    def test_a_tender_still_listed_stays_even_with_an_old_closing(self):
        out, dropped = st.prune({"demo": anchored({tid(1): tender(1, "2027-01-14T07:00:00Z", page_closing=OLD)})}, NOW)
        self.assertEqual((sorted(out["demo"]), dropped), ([tid(1), tid(99)], {}))

    def test_either_scope_extending_the_closing_keeps_it(self):
        detail_later = tender(1, OLD, page_closing=OLD, detail_closing=AHEAD)  # a corrigendum read in the detail
        page_later = tender(2, OLD, page_closing=AHEAD, detail_closing=OLD)
        both_old = tender(3, OLD, page_closing=OLD, detail_closing=OLD)
        out, dropped = st.prune({"demo": anchored({tid(1): detail_later, tid(2): page_later, tid(3): both_old})}, NOW)
        self.assertEqual(sorted(out["demo"]), [tid(1), tid(2), tid(99)])
        self.assertEqual(dropped, {"demo": [tid(3)]})

    def test_no_closing_goes_by_last_seen_alone(self):
        store = {"demo": {tid(1): f.entry(f.fields(1, closing=None), seen=OLD),
                          tid(2): f.entry(f.fields(2, closing=None), seen=FRESH)}}
        out, dropped = st.prune(store, NOW)
        self.assertEqual((sorted(out["demo"]), dropped), ([tid(2)], {"demo": [tid(1)]}))

    def test_a_closing_that_is_no_store_stamp_counts_as_none(self):
        store = {"demo": anchored({tid(1): tender(1, OLD, page_closing="TBD")})}
        self.assertEqual(st.prune(store, NOW)[1], {"demo": [tid(1)]})

    def test_a_listing_absence_alone_does_not_prune(self):
        out, dropped = st.prune({"demo": anchored({tid(1): tender(1, FRESH, page_closing=AHEAD, absent=FRESH)})}, NOW)
        self.assertEqual((sorted(out["demo"]), dropped), ([tid(1), tid(99)], {}))

    def test_nothing_expired_returns_the_same_store(self):
        store = {"demo": anchored({}), "alt": {}}
        out, dropped = st.prune(store, NOW)
        self.assertIs(out, store)
        self.assertEqual(dropped, {})
        self.assertEqual(st.prune({}, NOW), ({}, {}))

    def test_a_portal_all_expired_keeps_its_newest_entries_and_others_are_untouched(self):
        store = {"demo": {tid(1): tender(1, OLD), tid(2): tender(2, BEFORE), tid(3): tender(3, BEFORE)},
                 "alt": anchored({tid(7, "ALT"): tender(7, OLD, code="ALT")}, "ALT"),
                 "new": anchored({}, "NEW")}
        out, dropped = st.prune(store, NOW)
        self.assertEqual(sorted(out["demo"]), [tid(2), tid(3)])  # a tie for newest keeps both
        self.assertEqual(sorted(out["alt"]), [tid(99, "ALT")])
        self.assertIs(out["new"], store["new"])
        self.assertEqual(dropped, {"demo": [tid(1)], "alt": [tid(7, "ALT")]})

    def test_the_exported_freshness_is_exactly_what_it_was(self):
        at = datetime(2027, 1, 15, 8, 0, tzinfo=timezone.utc)
        store = {"demo": {tid(1): tender(1, OLD), tid(2): tender(2, BEFORE)},  # a fetcher dead for 30 days
                 "alt": anchored({tid(7, "ALT"): tender(7, OLD, code="ALT")}, "ALT")}
        out, dropped = st.prune(store, NOW)
        self.assertEqual(dropped, {"demo": [tid(1)], "alt": [tid(7, "ALT")]})
        self.assertEqual(ex.freshness(out, at), ex.freshness(store, at))
        self.assertEqual(ex.freshness(out, at)["demo"], datetime(2026, 12, 16, 7, 59, 59, tzinfo=timezone.utc))

    def test_the_window_can_be_given(self):
        store = {"demo": anchored({tid(1): tender(1, "2027-01-10T08:00:00Z", page_closing="2027-01-10T08:00:00Z")})}
        self.assertEqual(st.prune(store, NOW)[1], {})
        self.assertEqual(st.prune(store, NOW, after=3 * 86400)[1], {"demo": [tid(1)]})

    def test_dropped_ids_are_sorted(self):
        store = {"demo": anchored({tid(n): tender(n, OLD) for n in (9, 3, 5)})}
        self.assertEqual(st.prune(store, NOW)[1], {"demo": [tid(3), tid(5), tid(9)]})


class Save(s.Offline):
    def run_with(self, store, misses, on_disk=False):
        r = s.make_run(self.dir, s.Fabric({s.ORIGIN: s.portal(feed=[1])}, s.Clock()), s.Clock(), details=0)
        if on_disk:  # misses.json from an earlier run
            st.save(self.dir / "misses.json", "misses", misses)
        r.store, r.misses = store, misses
        r.save()
        return r

    def test_a_save_drops_expired_entries_and_their_misses(self):
        store = {"demo": anchored({tid(1): tender(1, OLD), tid(2): tender(2, OLD, page_closing=AHEAD)})}
        misses = {"demo": {tid(1): OLD, tid(2): FRESH}}
        r = self.run_with(store, misses)
        self.assertEqual(sorted(st.load(self.dir / "store.json", "store")["demo"]), [tid(2), tid(99)])
        self.assertEqual(st.load(self.dir / "misses.json", "misses"), {"demo": {tid(2): FRESH}})
        self.assertEqual((sorted(r.store["demo"]), r.misses), ([tid(2), tid(99)], {"demo": {tid(2): FRESH}}))

    def test_the_last_miss_of_a_portal_takes_its_key_and_other_portals_keep_theirs(self):
        store = {"demo": anchored({tid(1): tender(1, OLD)}),
                 "alt": anchored({tid(7, "ALT"): tender(7, OLD, page_closing=AHEAD, code="ALT")}, "ALT")}
        r = self.run_with(store, {"demo": {tid(1): OLD}, "alt": {tid(7, "ALT"): FRESH}})
        self.assertEqual(r.misses, {"alt": {tid(7, "ALT"): FRESH}})
        self.assertEqual(st.load(self.dir / "misses.json", "misses"), {"alt": {tid(7, "ALT"): FRESH}})
        self.assertEqual(sorted(st.load(self.dir / "store.json", "store")["demo"]), [tid(99)])

    def test_a_misses_file_whose_every_miss_went_is_written_empty(self):
        r = self.run_with({"demo": anchored({tid(1): tender(1, OLD)})}, {"demo": {tid(1): OLD}}, on_disk=True)
        self.assertEqual(r.misses, {})
        self.assertEqual(st.load(self.dir / "misses.json", "misses"), {})

    def test_a_dir_that_never_missed_still_writes_no_misses_file(self):
        self.run_with({"demo": anchored({tid(1): tender(1, OLD)})}, {})
        self.assertFalse((self.dir / "misses.json").exists())
        self.assertEqual(sorted(st.load(self.dir / "store.json", "store")["demo"]), [tid(99)])

    def test_a_second_save_changes_nothing(self):
        r = self.run_with({"demo": anchored({tid(1): tender(1, OLD)})}, {"demo": {tid(1): OLD}})
        before = self.snapshot()
        r.save()
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(st.save(self.dir / "store.json", "store", r.store))
