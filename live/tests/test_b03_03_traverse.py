import _b03_1_support as S  # arms the tripwire before live code loads
import asyncio
import copy
from datetime import UTC, datetime
import unittest
import unittest.mock

from live.scan import (HostBudget, Row, ScanRefused, canonical, cursor_digest, persist, scan,
                       scan_sync, verify_record)

Tripwire = S.Tripwire
A = [f"2026_PWD_{n}_1" for n in range(123001, 123010)]
N, M = "2026_PWD_123999_1", "2026_PWD_123500_1"
rows = S.rows


def quiet(**change):
    script = {"c1": rows(1, A[0:3], "c2"), "c2": rows(2, A[3:6], "c3"), "c3": rows(3, A[6:8], None)}
    return S.Site(dict(script, **change))


def reasons(record):
    return [(g["page"], g["reason"]) for g in record["gaps"]]


class Traverse(unittest.TestCase):
    def test_static_listing_completes_after_exactly_2n_requests(self):
        site = quiet()
        record = S.run(site)
        self.assertEqual(site.log, [("c1", "walk", 1), ("c2", "walk", 1), ("c3", "walk", 1),
                                    ("c1", "head", 1), ("c2", "verify", 1), ("c3", "verify", 1)])
        self.assertEqual((record["refs"], record["requests"], record["terminal"],
                          record["complete"]), (A[:8], 6, True, True))
        self.assertEqual((record["gaps"], record["deferred"], record["flags"], record["overlap"],
                          record["inserted"]), ([], [], [], [], []))
        self.assertEqual([(p["page"], p["first"], p["last"], p["count"]) for p in record["pages"]],
                         [(1, A[0], A[2], 3), (2, A[3], A[5], 3), (3, A[6], A[7], 2)])
        self.assertEqual(record["started_at"], "2026-04-02T04:30:00Z")
        self.assertEqual(record["window_id"], "2026-03-31T18:30:00Z/2026-04-01T18:30:00Z")
        self.assertEqual(record["start_cursor_sha256"], cursor_digest("c1"))
        verify_record(record)

    def test_overlap_catches_boundary_insertion_once(self):
        site = quiet(c1=[rows(1, A[0:3], "c2"), rows(1, [N] + A[0:2], "c2")],
                     c2=rows(2, A[2:5], "c3"), c3=rows(3, A[5:8], None))
        record = S.run(site)
        self.assertEqual(record["refs"], A[:8] + [N])
        self.assertEqual((record["overlap"], record["inserted"]), ([A[2]], [N]))
        self.assertEqual(record["flags"], ["head_first_changed@1", "head_last_changed@1"])
        # The changed boundary is never silent success: restart at the base.
        self.assertEqual(reasons(record), [(1, "boundary_moved")])
        self.assertEqual((record["terminal"], record["complete"], record["requests"]),
                         (True, False, 6))
        self.assertEqual(len(record["refs"]), len(set(record["refs"])))

    def test_rows_moving_mid_listing_are_never_lost_or_complete(self):
        cases = {
            "insert into page 2": quiet(c2=[rows(2, A[3:6], "c3"), rows(2, [M] + A[3:5], "c3")],
                                        c3=rows(3, A[5:8], None)),
            "delete from page 2": quiet(c2=[rows(2, A[3:6], "c3"), rows(2, [A[3], A[5], A[6]], "c3")],
                                        c3=rows(3, A[7:9], None)),
            "delete from page 1": quiet(c1=[rows(1, A[0:3], "c2"), rows(1, A[1:4], "c2")],
                                        c2=[rows(2, A[3:6], "c3"), rows(2, A[4:7], "c3")],
                                        c3=rows(3, A[7:9], None)),
        }
        found = {name: S.run(site) for name, site in cases.items()}
        for name, record in found.items():
            self.assertFalse(record["complete"], name)
            self.assertIn("boundary_moved", [g["reason"] for g in record["gaps"]], name)
        self.assertEqual(found["insert into page 2"]["inserted"], [M])
        self.assertEqual(found["delete from page 2"]["inserted"], [A[6]])
        self.assertEqual(set(found["delete from page 2"]["refs"]), set(A))
        self.assertEqual(reasons(found["delete from page 1"]),
                         [(1, "boundary_moved"), (2, "boundary_moved")])
        self.assertEqual(found["delete from page 1"]["inserted"], [A[6]])
        self.assertEqual(reasons(found["insert into page 2"]), [(2, "boundary_moved")])

    def test_head_reread_of_another_page_is_a_gap_not_inserted_rows(self):
        site = quiet(c1=[rows(1, A[0:3], "c2"), rows(7, [N, A[0]], "c2")])
        record = S.run(site)
        self.assertEqual(reasons(record), [(1, "verify_failed:page_discontinuity")])
        self.assertEqual((record["inserted"], record["refs"], record["complete"]),
                         ([], A[:8], False))

    def test_unrecovered_shift_blocks_completion(self):
        # Page 2 repeated a row, so something was inserted ahead of it, yet no re-read shows it.
        record = S.run(quiet(c2=rows(2, A[2:5], "c3"), c3=rows(3, A[5:8], None)))
        self.assertEqual(reasons(record), [(3, "unrecovered_shift")])
        self.assertEqual((record["overlap"], record["inserted"], record["complete"]),
                         ([A[2]], [], False))

    def test_empty_confirmed_office_completes(self):
        site = S.Site({"c1": S.mk(1, [], None, "empty_confirmed")})
        record = S.run(site)
        self.assertEqual((record["refs"], record["requests"], record["complete"]), ([], 2, True))
        self.assertEqual(record["pages"][0]["count"], 0)

    def test_host_budget_defers_walk_and_verify_with_reason(self):
        site, budget = quiet(), HostBudget(S.HOST, 2)
        _, args = S.target()
        record = scan_sync(start_cursor="c1", fetch_page=site, budget=budget, clock=S.clock, **args)
        self.assertEqual(record["deferred"], [dict(page=3, cursor_sha256=cursor_digest("c3"),
                                                   reason="host_budget", stage="walk")])
        self.assertEqual(reasons(record), [(3, "deferred_host_budget")])
        self.assertEqual((record["refs"], record["complete"], record["terminal"], budget.spent),
                         (A[:6], False, False, 2))
        self.assertEqual(site.calls, ["c1", "c2"])
        record = S.run(quiet(), limit=4)  # walk done, head read, page 2 cannot be verified
        self.assertEqual(record["deferred"], [dict(page=2, cursor_sha256=cursor_digest("c2"),
                                                   reason="host_budget", stage="verify")])
        self.assertEqual((reasons(record), record["terminal"], record["complete"]),
                         ([(2, "deferred_verify")], True, False))
        record = S.run(quiet(), limit=3)
        self.assertEqual(reasons(record), [(1, "deferred_verify")])
        self.assertFalse(record["complete"])

    def test_page_bound_defers(self):
        record = S.run(quiet(), max_pages=2)
        self.assertEqual(record["deferred"][0]["reason"], "page_limit")
        self.assertEqual((record["refs"], record["complete"]), (A[:6], False))

    def test_pages_that_cannot_be_trusted_become_gaps(self):
        many = [f"2026_PWD_{n}_1" for n in range(200000, 201001)]
        for answer, reason in (
                (S.mk(2, [], "c3", "unknown"), "unknown"),
                (S.mk(2, [], "c3", "unknown", "empty_unproven"), "unknown:empty_unproven"),
                (S.mk(2, [], "c3", "empty_unproven"), "malformed_page"),
                (S.mk(2, [], "c3", "empty_confirmed"), "no_new_rows"),
                (S.mk(5, A[3:6], "c3"), "page_discontinuity"),
                (OSError("reset"), "fetch_failed:OSError"),
                (S.mk(2, A[3:6], "c3", binding=("src-other", "bihar", "listing")), "binding_mismatch"),
                (S.mk(2, A[3:6], "c3", binding=("src-nic-bihar", "assam", "listing")), "binding_mismatch"),
                (S.mk(2, many, None), "page_too_large"),
                (S.mk(2, [A[3], A[3]], "c3"), "malformed_page"),
                (S.mk(2, ["bad ref!"], "c3"), "malformed_page"),
                (S.mk(2, [Row(tender_id=["x"])], "c3"), "malformed_page"),
                (S.mk(2, [Row()], "c3"), "malformed_page"),
                (S.mk(2, [A[3]], 7), "malformed_page"),
                ("not a page", "malformed_page")):
            site = S.Site({"c1": rows(1, A[0:3], "c2"), "c2": answer})
            record = S.run(site)
            self.assertEqual(reasons(record), [(2, reason)], reason)
            self.assertEqual((record["refs"], record["requests"], record["complete"],
                              record["terminal"]), (A[:3], 2, False, False))
            self.assertEqual(len(record["pages"]), 1)

    def test_repeated_rows_must_be_the_previous_tail(self):
        for answer, reason in ((rows(2, [A[0], A[3], A[4]], "c3"), "boundary_moved"),  # not the tail
                               (rows(2, [A[3], A[0]], "c3"), "boundary_moved"),  # repeat mid-page
                               (rows(2, A[1:4], "c3"), "boundary_moved"),  # lead 2 beyond window 1
                               (rows(2, A[0:3], "c3"), "repeated_page"),  # page 2 equals page 1
                               (rows(2, [A[2]], "c3"), "no_new_rows")):
            site = S.Site({"c1": rows(1, A[0:3], "c2"), "c2": answer})
            record = S.run(site, overlap=1)
            self.assertEqual(reasons(record), [(2, reason)], reason)
            self.assertEqual((record["refs"], record["complete"]), (A[:3], False))
        # The last page may add nothing new.
        record = S.run(quiet(c3=rows(3, [A[5]], None)))
        self.assertEqual(reasons(record), [(3, "unrecovered_shift")])

    def test_two_tenders_sharing_a_reference_number_are_two_rows(self):
        shared = [("2026_PWD_300001_1", "NIT-04/2026-27"), ("2026_PWD_300002_1", "NIT-04/2026-27")]
        record = S.run(S.Site({"c1": rows(1, shared, None)}))
        self.assertEqual((record["refs"], record["complete"]),
                         (["2026_PWD_300001_1", "2026_PWD_300002_1"], True))
        fallback = S.run(S.Site({"c1": rows(1, [Row(None, "NIT-04/2026-27")], None)}))
        self.assertEqual(fallback["refs"], ["ref:NIT-04/2026-27"])

    def test_raw_cursors_stay_in_memory(self):
        one, two = ("https://etender.example/list?page=1&sid=SECRETTOKEN",
                    "https://etender.example/list?page=2&sid=SECRETTOKEN")
        site = S.Site({one: rows(1, A[0:2], two), two: rows(2, A[2:4], None)})
        book = {}
        record = S.run(site, start=one, book=book)
        text = canonical(record)
        self.assertTrue(record["complete"])
        self.assertNotIn("SECRETTOKEN", text)
        self.assertNotIn("etender.example", text)
        self.assertEqual(book, {cursor_digest(one): one, cursor_digest(two): two})
        self.assertEqual(record["pages"][0]["next_sha256"], cursor_digest(two))

    def test_changed_plan_scope_and_inputs_refused(self):
        plan, args = S.target()
        tampered = copy.deepcopy(plan)
        tampered["events"].append("opened")
        site, budget = quiet(), HostBudget(S.HOST, 5)
        for change in (dict(plan=tampered), dict(expected_plan="0" * 64), dict(expected_plan=None),
                       dict(office="OTHER-OFFICE"), dict(group="2026-04-09/works"),
                       dict(event="opened"), dict(overlap=99), dict(max_pages=0),
                       dict(overlap="3"), dict(budget=object()), dict(start_cursor=""),
                       dict(clock=lambda: datetime(2026, 4, 2)),
                       dict(clock=lambda: datetime(2027, 1, 1, tzinfo=UTC)),
                       dict(clock=lambda: datetime(2026, 2, 1, tzinfo=UTC)),
                       dict(clock=None), dict(plan=dict(plan, groups="x"))):
            call = dict(start_cursor="c1", fetch_page=site, budget=budget, clock=S.clock, **args)
            call.update(change)
            with self.assertRaises(ScanRefused, msg=change):
                scan_sync(**call)
        self.assertEqual((site.calls, budget.spent), ([], 0))

    def test_any_object_with_take_is_a_budget(self):
        class Tally:
            def __init__(self):
                self.hosts = []

            def take(self, host):
                self.hosts.append(host)
                return True

        tally, (_, args) = Tally(), S.target()
        record = scan_sync(start_cursor="c1", fetch_page=quiet(), budget=tally, clock=S.clock, **args)
        self.assertTrue(record["complete"])
        self.assertEqual(tally.hosts, [S.HOST] * 6)


class AsyncCore(unittest.IsolatedAsyncioTestCase):
    async def test_core_is_awaitable_and_matches_the_sync_wrapper(self):
        _, args = S.target()
        site = quiet()
        record = await scan(start_cursor="c1", fetch_page=site, budget=HostBudget(S.HOST, 10),
                            clock=S.clock, **args)
        self.assertEqual(canonical(record), canonical(await asyncio.to_thread(S.run, quiet())))
        self.assertEqual(site.purposes, ["walk"] * 3 + ["head", "verify", "verify"])


class Replay(unittest.TestCase):
    def test_replay_is_byte_identical_and_written_once(self):
        store = {}
        outputs = [S.run(quiet(c1=[rows(1, A[0:3], "c2"), rows(1, [N] + A[0:2], "c2")],
                               c2=rows(2, A[2:5], "c3"), c3=rows(3, A[5:8], None)))
                   for _ in range(2)]
        self.assertEqual(canonical(outputs[0]).encode(), canonical(outputs[1]).encode())
        self.assertEqual([persist(store, r) for r in outputs], [True, False])
        self.assertEqual(len(store), 1)
        key = outputs[0]["sha256"]
        self.assertEqual(store[key], canonical(outputs[0]))
        with self.assertRaises(ScanRefused):
            persist(store, dict(outputs[0], refs=[]))

    def test_persist_refuses_stored_bytes_that_differ(self):
        record = S.run(quiet())
        for damaged in (canonical(record)[:40], canonical(record) + " ", ""):
            store = {record["sha256"]: damaged}
            with self.assertRaisesRegex(ScanRefused, "stored record differs"):
                persist(store, record)
            self.assertEqual(store, {record["sha256"]: damaged})



class Round2(unittest.TestCase):
    def test_tail_growth_past_a_full_last_page_is_a_gap(self):
        # The last page was full and had no next link while walking; a link appeared before verify.
        site = S.Site({"c1": rows(1, A[0:3], "c2"),
                       "c2": [rows(2, A[3:6], None), rows(2, A[3:6], "c3")]})
        record = S.run(site)
        self.assertEqual(reasons(record), [(2, "next_link_changed")])
        self.assertEqual((record["terminal"], record["complete"]), (True, False))
        # The reverse: the link to a later page vanished.
        site = S.Site({"c1": rows(1, A[0:3], "c2"), "c2": [rows(2, A[3:6], "c3"), rows(2, A[3:6], None)],
                       "c3": rows(3, A[6:8], None)})
        self.assertEqual(reasons(S.run(site)), [(2, "next_link_changed")])
        # A short last page that grew is a changed page.
        site = S.Site({"c1": rows(1, A[0:3], "c2"), "c2": [rows(2, A[3:5], None), rows(2, A[3:6], None)]})
        self.assertEqual(reasons(S.run(site)), [(2, "boundary_moved")])

    def test_changed_middle_row_is_caught_by_the_fingerprint(self):
        # First, last and count all agree; only the middle row differs.
        site = quiet(c1=[rows(1, A[0:3], "c2"), rows(1, [A[0], N, A[2]], "c2")])
        record = S.run(site)
        self.assertEqual(reasons(record), [(1, "boundary_moved")])
        self.assertEqual((record["flags"], record["inserted"], record["complete"]), ([], [N], False))

    def test_expired_plan_is_compared_in_microseconds(self):
        late = lambda: datetime(2026, 6, 1, 0, 0, 0, 500000, tzinfo=UTC)
        with self.assertRaises(ScanRefused):
            S.run(quiet(), clock=late)

    def test_non_mapping_book_and_non_callable_fetch_are_refused_before_budget(self):
        _, args = S.target()
        for change in (dict(cursor_book=[]), dict(cursor_book="x"), dict(fetch_page=None),
                       dict(fetch_page="site")):
            budget = HostBudget(S.HOST, 5)
            call = dict(start_cursor="c1", fetch_page=quiet(), budget=budget, clock=S.clock, **args)
            call.update(change)
            with self.assertRaises(ScanRefused):
                scan_sync(**call)
            self.assertEqual(budget.spent, 0)

    def test_record_page_cap_defers_across_resumes(self):
        import live.scan as module
        with unittest.mock.patch.object(module, "MAX_RECORD_PAGES", 2):
            record = S.run(quiet(), book=(book := {}))
            self.assertEqual(record["deferred"][0]["reason"], "record_page_cap")
            self.assertEqual((reasons(record), len(record["pages"]), record["complete"]),
                             ([(3, "deferred_record_page_cap")], 2, False))
            site = quiet()
            again = S.again(record, site, book=book)
            self.assertEqual(len(again["pages"]), 2)
            self.assertEqual(again["deferred"][0]["reason"], "record_page_cap")
            self.assertEqual(site.calls, ["c2"])


if __name__ == "__main__":
    unittest.main()
