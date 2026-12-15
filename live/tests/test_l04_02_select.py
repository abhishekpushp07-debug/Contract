"""L04.02 Select: only rows open at the injected `now` are exported; every other row is counted
under one reason. Precision beats recall."""
from datetime import timedelta

import _l04_support as f
from live import gepnic_export as ex
from live import gepnic_store as st

OPEN = ["gepnic-demo-2026_DEMO_100002_1", "gepnic-demo-2026_DEMO_100001_1", "gepnic-alt-2026_ALT_200001_1"]


def ids(records):
    return [r["id"] for r in records]


class Select(f.Offline):
    def loaded(self):
        return st.load(self.state / "store.json", "store"), st.load(self.state / "portals.json", "portals")["origins"]

    def test_only_rows_open_at_now_are_selected_in_deadline_order(self):
        records, excluded = ex.select(*self.loaded(), f.NOW)
        self.assertEqual(ids(records), OPEN)
        self.assertEqual([r["lots"][0]["deadline"] for r in records],
                         ["2026-12-21T17:30", "2026-12-22T09:00", "2026-12-24T11:00"])
        self.assertEqual(excluded, f.EXCLUDED)

    def test_closing_must_be_after_now(self):
        _, excluded = ex.select(*self.loaded(), f.NOW - timedelta(seconds=1))
        self.assertEqual(excluded["closed"], 2)  # the row closing exactly at NOW is open a second earlier
        f.write_state(self.state, f.store("2026-12-22T03:30:00Z"))  # a later fetch keeps the portals fresh
        records, _ = ex.select(*self.loaded(), f.NOW.replace(day=22, hour=3, minute=30))
        self.assertEqual(ids(records), OPEN[2:])

    def test_a_status_or_stage_other_than_published_and_bad_stamps_are_left_out(self):
        store, origins = self.loaded()
        rows = {"2026_DEMO_1_1": f.entry(f.fields(1), f.detail(1, status="Closed")),
                "2026_DEMO_2_1": f.entry(f.fields(2), f.detail(2, stage="Cancelled")),
                "2026_DEMO_3_1": f.entry(f.fields(3, closing="22-Dec-2026 09:00 AM")),
                "2026_DEMO_4_1": f.entry(f.fields(4, published="soon")),
                "2026_DEMO_5_1": f.entry(f.fields(5, title="   ")),
                "2026_DEMO_6_1": f.entry(f.fields(6, org_chain=["Demo Water Board "]))}
        records, excluded = ex.select({"demo": rows}, origins, f.NOW)
        self.assertEqual(records, [])
        self.assertEqual(excluded, {"buyer-invalid": 1, "closing-invalid": 1, "missing-title": 1,
                                    "not-published": 1, "published-invalid": 1, "withdrawn": 1})

    def test_marking_the_only_open_row_absent_selects_nothing_and_changes_nothing(self):
        store, origins = self.loaded()
        data = f.without(store, "demo", f.A, f.B)
        data["alt"][f.C]["not_listed_since"] = f.SEEN
        f.write_state(self.dir / "absent", data)
        before = f.files(self.dir / "absent")
        records, excluded = ex.select(st.load(self.dir / "absent" / "store.json", "store"), origins, f.NOW)
        self.assertEqual((records, excluded["absent"]), ([], 2))
        self.assertEqual(f.files(self.dir / "absent"), before)

    def test_a_later_now_with_the_same_open_set_selects_the_same_bytes(self):
        before = f.files(self.state)
        first = st.canon(ex.select(*self.loaded(), f.NOW)[0])
        later = st.canon(ex.select(*self.loaded(), f.NOW + timedelta(hours=12))[0])
        self.assertEqual(later, first)
        self.assertEqual(f.files(self.state), before)
