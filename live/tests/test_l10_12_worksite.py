"""L10.12 The work item's PIN code and location that a GePNIC tender detail publishes, stored with the detail,
and a second read of the details stored before L10.12. Synthetic values only; every test is offline (the
tripwire in the support modules proves it)."""
import copy
import json

import _l02_support as l2
import _l03_support as s
import _l04_support as f
from live import gepnic as g
from live import gepnic_export as ex
from live import gepnic_run as run
from live import gepnic_store as st

SERVICE = g.Service(l2.ORIGIN, l2.SERVICE)
KEYS = dict(source_key=l2.SOURCE_KEY, tenant=l2.TENANT)
WORKSITE = ("pincode", "location", "worksite_read")


def body(n=1, drop=False, **work):
    """home/tender-details for tender n with `work` merged over its tenderWorkItemDetails (a value of
    l2.DROP removes the key); drop=True removes the whole section, any other drop value replaces it."""
    doc = json.loads(l2.detail(n))
    info = doc["tenderOtherInfo"]
    if drop is True:
        info.pop("tenderWorkItemDetails")
    elif drop is not False:
        info["tenderWorkItemDetails"] = drop
    else:
        part = info["tenderWorkItemDetails"] | work
        info["tenderWorkItemDetails"] = {k: v for k, v in part.items() if v is not l2.DROP}
    return l2.encode(doc)


def read(raw, n=1):
    request = g.plan(g.Pace(), SERVICE, "detail", now=0.0, workItemId=l2.work_id(n))
    return g.read_detail(request, 200, raw, **KEYS)


def row(raw=None, n=1):
    out = read(body(n) if raw is None else raw, n)
    assert out.coverage == "rows", out.reasons
    return out.rows[0]


def got(row_):
    return {k: getattr(row_, k) for k in WORKSITE}


class Read(s.Offline):
    def test_fixed_input_gives_exact_fields(self):
        r = row(body(pincode="670141", location="Ezham mile-Vadakkanchery"))
        self.assertEqual(got(r), {"pincode": "670141", "location": "Ezham mile-Vadakkanchery", "worksite_read": True})
        self.assertEqual(r.unknown, ())

    def test_the_pin_grammar_table(self):
        accept = {"110043": "110043", " 110043 ": "110043", 400001: "400001", "999999": "999999", "100000": "100000"}
        for value, want in accept.items():
            with self.subTest(value=value):
                r = row(body(pincode=value))
                self.assertEqual((r.pincode, r.unknown), (want, ()))
        malformed = ["011004", "11004", "1100431", "110 043", "11OO43", "١١٠٠٤٣", "110043a", "0", "000000", -110043, 1100431]
        for value in malformed:
            with self.subTest(value=value):
                r = row(body(pincode=value))
                self.assertEqual((r.pincode, r.unknown, r.worksite_read), (None, (("pincode", "malformed"),), True))
        for value in (True, False, 110043.0, [], {}):
            with self.subTest(value=value):
                r = row(body(pincode=value))
                self.assertEqual((r.pincode, r.unknown), (None, (("pincode", "not-text"),)))

    def test_blank_or_na_or_absent_is_none_and_not_unknown(self):
        for value in ("", "   ", "NA", "N/A", "-", None, l2.DROP):
            with self.subTest(value=value):
                r = row(body(pincode=value, location=value))
                self.assertEqual((got(r), r.unknown), ({"pincode": None, "location": None, "worksite_read": True}, ()))

    def test_the_location_grammar(self):
        r = row(body(location="  CWC,\tCO   New\nDelhi "))
        self.assertEqual((r.location, r.unknown), ("CWC, CO New Delhi", ()))
        self.assertEqual(row(body(location="x" * g.LOCATION_LIMIT)).location, "x" * g.LOCATION_LIMIT)
        for value, reason in (("x" * (g.LOCATION_LIMIT + 1), "too-long"), ("Ward\x07 9", "control-character"),
                              (5, "not-text"), (["a"], "not-text")):
            with self.subTest(value=value):
                r = row(body(location=value))
                self.assertEqual((r.location, r.unknown), (None, (("location", reason),)))

    def test_a_bad_field_leaves_the_other_and_every_older_field(self):
        good, bad = row(body(pincode="110016")), row(body(pincode="110016", location="\x00"))
        self.assertEqual(bad.unknown, (("location", "control-character"),))
        self.assertEqual({k: v for k, v in good.to_dict().items() if k not in ("unknown", "body_sha256")},
                         {k: v for k, v in bad.to_dict().items() if k not in ("unknown", "body_sha256")})

    def test_a_missing_or_odd_section_still_marks_the_detail_read(self):
        for drop in (True, "text", [1], None, {}, 0):
            with self.subTest(drop=drop):
                raw = body(drop=drop)
                self.assertEqual((got(row(raw)), row(raw).unknown), ({"pincode": None, "location": None, "worksite_read": True}, ()))

    def test_replay_reads_the_same_row(self):
        raw = body(pincode="231222", location="NCL KHADIA PROJECT, SHAKTINAGAR")
        self.assertEqual(read(raw).to_dict(), read(raw).to_dict())

    def test_other_routes_never_carry_the_fields(self):
        feed = g.read_feed(g.plan(g.Pace(), SERVICE, "feed", now=0.0), 200,
                           l2.feed([l2.feed_row(1), l2.feed_row(2, pincode="110001", location="X")]), **KEYS)
        self.assertTrue(feed.rows and all(got(r) == dict.fromkeys(WORKSITE) for r in feed.rows))
        page = g.read_page(s.request("orgwise", l2.ORIGIN, limit=10, offset=0, isCountRequest=True, org=s.ORG), 200,
                           l2.org_page([l2.org_row(1, pincode="110001", location="X")], 1), **KEYS)
        self.assertTrue(page.rows and all(got(r) == dict.fromkeys(WORKSITE) for r in page.rows))


class Store(s.Offline):
    def put(self, raw):
        return st.put({}, read(raw), "2026-12-15T10:00:00Z")

    def test_the_fields_are_stored_with_the_detail(self):
        store = self.put(body(pincode="825102", location="PE EnM dhori khas"))
        fields = store[l2.TENANT][l2.tender_id(1)]["fields"]["detail"]
        self.assertEqual({k: fields.get(k) for k in WORKSITE}, {"pincode": "825102", "location": "PE EnM dhori khas", "worksite_read": True})

    def test_a_detail_without_them_stores_only_the_mark(self):
        fields = self.put(body(pincode="NA", location=l2.DROP))[l2.TENANT][l2.tender_id(1)]["fields"]["detail"]
        self.assertEqual({k: fields.get(k) for k in WORKSITE}, {"pincode": None, "location": None, "worksite_read": True})
        self.assertNotIn("pincode", fields)
        self.assertNotIn("location", fields)

    def test_the_stored_fields_survive_a_save_and_load(self):
        store = self.put(body(pincode="110063", location="Horticulture Division"))
        st.save(self.dir / "store.json", "store", store)
        self.assertEqual(st.load(self.dir / "store.json", "store"), store)

    def test_a_bad_stored_field_is_corrupt_not_reset(self):
        good = self.put(body(pincode="110063", location="Horticulture Division"))
        bad_values = {"pincode": ["011006", 110063, "11006", ""],
                      "location": ["two  spaces", " lead", "x" * (g.LOCATION_LIMIT + 1), "", 5, "a\x07"],
                      "worksite_read": [False, None, 1, "true"]}
        for key, values in bad_values.items():
            for value in values:
                with self.subTest(key=key, value=value):
                    bad = copy.deepcopy(good)
                    bad[l2.TENANT][l2.tender_id(1)]["fields"]["detail"][key] = value
                    path = self.dir / "bad.json"
                    st.save(path, "store", bad)
                    with self.assertRaises(st.Corrupt):
                        st.load(path, "store")

    def test_an_old_store_loads_and_exports_exactly_as_before(self):
        old = self.put(body(pincode="110063"))
        for entry in old[l2.TENANT].values():
            for key in WORKSITE:
                entry["fields"]["detail"].pop(key, None)
        new = self.put(body(pincode="110063", location="Horticulture Division"))
        # L10.13 uses the PIN (110063 is Delhi, West Delhi): the only differences are state, district and their notes
        one = ex.to_tender(l2.TENANT, l2.ORIGIN, l2.tender_id(1), old[l2.TENANT][l2.tender_id(1)])
        two = ex.to_tender(l2.TENANT, l2.ORIGIN, l2.tender_id(1), new[l2.TENANT][l2.tender_id(1)])
        self.assertEqual((two["lots"][0].pop("state"), two["lots"][0].pop("district")), ("Delhi", "West Delhi"))
        self.assertEqual(len(two["lots"][0]["notes"]), len(one["lots"][0]["notes"]) + 2)
        del two["lots"][0]["notes"][1:3]
        self.assertEqual(one, two)
        st.save(self.dir / "old.json", "store", old)
        self.assertEqual(st.load(self.dir / "old.json", "store"), old)


class Harness(s.Offline):
    """Helpers only: a stored portal, one run of it, and what it asked."""
    CLOSE = "2027-02-01T05:30:00Z"  # after the fake clock (2027-01-15T08:00Z)

    def entry(self, k, published="2027-01-10T05:30:00Z", detail=None, absent=None):
        page = f.fields(100000 + k, work_item_id=l2.work_id(k), published=published, closing=self.CLOSE,
                        org_chain=[s.ORG, "North Circle", "Works Division"])
        stored = None
        if detail:
            stored = f.detail(100000 + k, work_item_id=l2.work_id(k), closing=self.CLOSE,
                              **({"worksite_read": True, "detail_version": 4, "pincode": "400001"} if detail == "read" else {}))
        return f.entry(page, stored, seen="2027-01-14T08:00:00Z", absent=absent)

    def portal(self, clock=None):
        return s.Fabric({s.ORIGIN: s.portal(orgs={s.ORG: list(range(1, 13))}, feed=[1])}, clock)

    def setup_store(self, rows):
        r = s.make_run(self.dir, self.portal(), s.Clock(), details=0)
        r.store = {"demo": {l2.tender_id(k): self.entry(k, **kw) for k, kw in rows.items()}}
        r.save()

    def go(self, more, *, budget=None, backfill=0):
        """One run whose second reads come from --backfill-more `more` (L10.08), the only phase that asks them."""
        clock = s.Clock()
        fabric = self.portal(clock)
        r = run.Run(self.dir, run.Executor(fabric, clock, clock.sleep, clock),
                    budget=4 + backfill + more if budget is None else budget, wall=3600.0, details=0, backfill=backfill,
                    backfill_more=more)
        r.stopped = None
        try:
            run.run_portal(r, "demo", s.ORIGIN, "/")
        except run.Stop as stop:
            r.stopped = stop.args[0]
        finally:
            r.save()
        return r, fabric

    def numbers(self, fabric):
        return [int(json.loads(b)["workItemId"][-10:]) for _, u, b in fabric.log if u.endswith("tender-details")]

    def stored(self):
        return st.load(self.dir / "store.json", "store")["demo"]



class SecondRead(Harness):
    """Rows whose stored detail predates L10.12 are read again after every row without a detail."""

    def test_rows_without_a_detail_first_then_old_details_each_newest_first(self):
        self.setup_store({
            1: dict(detail="old", published="2027-01-12T00:00:00Z"), 2: dict(published="2027-01-05T00:00:00Z"),
            3: dict(detail="old", published="2027-01-03T00:00:00Z"), 4: dict(detail="read"),
            5: dict(published="2027-01-11T00:00:00Z"), 6: dict(detail="old", published=None),
            7: dict(detail="old", absent="2027-01-14T08:00:00Z")})
        r, fabric = self.go(10, budget=100)
        self.assertEqual(self.numbers(fabric)[:5], [5, 2, 1, 3, 6])
        self.assertEqual(r.report["demo"]["backfilled"], 5)

    def test_the_second_read_stores_the_fields_and_the_replay_asks_for_nothing(self):
        self.setup_store({1: dict(detail="old"), 2: dict(detail="old")})
        before = self.stored()
        r, fabric = self.go(2)
        self.assertEqual(sorted(self.numbers(fabric)), [1, 2])
        after = self.stored()
        for t in after:
            self.assertEqual({k: after[t]["fields"]["detail"].get(k) for k in WORKSITE},
                             {"pincode": "400001", "location": None, "worksite_read": True})
            self.assertEqual(after[t]["first_seen"], before[t]["first_seen"])
        snapshot = (self.dir / "store.json").read_bytes()
        r, fabric = self.go(2, budget=4)
        self.assertEqual((self.numbers(fabric), r.report["demo"]["backfilled"]), ([], 0))
        self.assertEqual((self.dir / "store.json").read_bytes(), snapshot)

    def test_a_refused_second_read_is_held_as_a_miss_and_keeps_the_old_detail(self):
        self.setup_store({1: dict(detail="old")})
        old = self.stored()[l2.tender_id(1)]

        class Down(s.Fabric):
            def __call__(self, method, url, headers, body_, timeout=None):
                if url.endswith("tender-details"):
                    self.log.append((method, url, body_))
                    return 200, b'{"tenderDetails": null}', {}
                return super().__call__(method, url, headers, body_, timeout)
        clock = s.Clock()
        fabric = Down({s.ORIGIN: s.portal(orgs={s.ORG: list(range(1, 13))}, feed=[1])}, clock)
        r = run.Run(self.dir, run.Executor(fabric, clock, clock.sleep, clock), budget=5, wall=3600.0, details=0, backfill=0,
                    backfill_more=1)
        try:
            run.run_portal(r, "demo", s.ORIGIN, "/")
        except run.Stop:
            pass
        finally:
            r.save()
        self.assertEqual(self.numbers(fabric), [1])
        self.assertEqual(self.stored()[l2.tender_id(1)], old)
        self.assertIn(l2.tender_id(1), st.load(self.dir / "misses.json", "misses")["demo"])
        r, fabric = self.go(1, budget=5)  # held for MISS_HOLD: nothing is asked
        self.assertEqual(self.numbers(fabric), [])

    def test_backfill_candidates_without_a_stub_store(self):
        class Stub:
            store = {"demo": {l2.tender_id(k): self.entry(k, **kw) for k, kw in (
                (1, dict(detail="read")), (2, dict(detail="old")), (3, {}))}}
            now = lambda self: "2027-01-15T08:00:00Z"  # noqa: E731
            misses = {}
        self.assertEqual(run._backfill(Stub(), "demo", again=True), [(l2.tender_id(3), l2.work_id(3)), (l2.tender_id(2), l2.work_id(2))])
        self.assertEqual(run._backfill(Stub(), "demo"), [(l2.tender_id(3), l2.work_id(3))])  # the first phase: no second reads

    def test_the_first_backfill_phase_never_asks_a_second_read(self):
        self.setup_store({1: dict(detail="old"), 2: {}})
        r, fabric = self.go(0, backfill=5, budget=100)
        self.assertEqual(self.numbers(fabric)[:1], [2])
        self.assertNotIn(1, self.numbers(fabric))
        self.assertEqual(r.report["demo"]["backfilled"], 1)

    def test_a_held_second_read_stays_held_through_the_first_phase(self):
        self.setup_store({1: dict(detail="old")})
        st.save(self.dir / "misses.json", "misses", {"demo": {l2.tender_id(1): "2027-01-15T07:00:00Z"}})
        r, fabric = self.go(3, backfill=3)
        self.assertEqual(self.numbers(fabric), [])
        self.assertEqual(st.load(self.dir / "misses.json", "misses"), {"demo": {l2.tender_id(1): "2027-01-15T07:00:00Z"}})


class FirstSight(s.Offline):
    """L10.12 review: gaining the worksite fields is not a change of the tender."""
    T1 = "2026-12-01T10:00:00Z"
    T2 = "2026-12-15T10:00:00Z"

    def old_store(self, raw):
        store = st.put({}, read(raw), self.T1)
        entry = store[l2.TENANT][l2.tender_id(1)]
        for key in WORKSITE + ("documents", "documents_blocked", "detail_version"):
            entry["fields"]["detail"].pop(key, None)
        return store

    def test_a_second_read_that_only_adds_the_fields_keeps_previous_and_last_changed(self):
        old = self.old_store(body(pincode="110063"))
        raw = body(pincode="110063", location="Horticulture Division")
        new = st.put(old, read(raw), self.T2)
        before, after = old[l2.TENANT][l2.tender_id(1)], new[l2.TENANT][l2.tender_id(1)]
        self.assertEqual((after["previous"], after["last_changed"], after["first_seen"]),
                         (before["previous"], before["last_changed"], before["first_seen"]))
        self.assertEqual(after["last_seen"], self.T2)
        self.assertEqual(after["digest"]["detail"], read(raw).body_sha256)
        self.assertEqual({k: after["fields"]["detail"].get(k) for k in WORKSITE},
                         {"pincode": "110063", "location": "Horticulture Division", "worksite_read": True})

    def test_a_second_read_with_a_real_change_is_still_a_change(self):
        old = self.old_store(body(pincode="110063"))
        doc = json.loads(body(pincode="110063"))
        doc["tenderDetails"]["tenderTitle"] = "Resurfacing of Lakeview Link Road Section 1, revised"
        new = st.put(old, read(l2.encode(doc)), self.T2)
        before, after = old[l2.TENANT][l2.tender_id(1)], new[l2.TENANT][l2.tender_id(1)]
        self.assertEqual(after["previous"], before["previous"] + [before["digest"]["detail"]])
        self.assertEqual(after["last_changed"], self.T2)

    def test_a_later_change_of_the_fields_themselves_is_a_change(self):
        first = st.put({}, read(body(pincode="110063")), self.T1)
        second = st.put(first, read(body(pincode="110064")), self.T2)
        self.assertEqual(second[l2.TENANT][l2.tender_id(1)]["last_changed"], self.T2)
        self.assertEqual(len(second[l2.TENANT][l2.tender_id(1)]["previous"]), 1)


class Misdirected(Harness):
    """L10.12 review: a detail stored under another tender id (or none) does not count as this row's read."""

    def run_with(self, change):
        class Odd(s.Fabric):
            def __call__(self, method, url, headers, body_, timeout=None):
                if url.endswith("tender-details"):
                    self.log.append((method, url, body_))
                    n = int(json.loads(body_)["workItemId"][-10:])
                    return 200, l2.detail(n, details=change(n)), {}
                return super().__call__(method, url, headers, body_, timeout)
        clock = s.Clock()
        fabric = Odd({s.ORIGIN: s.portal(orgs={s.ORG: list(range(1, 13))}, feed=[1])}, clock)
        r = run.Run(self.dir, run.Executor(fabric, clock, clock.sleep, clock), budget=5, wall=3600.0, details=0, backfill=0,
                    backfill_more=1)
        try:
            run.run_portal(r, "demo", s.ORIGIN, "/")
        except run.Stop:
            pass
        finally:
            r.save()
        return fabric

    def test_an_answer_for_another_tender_id_is_held_as_a_miss(self):
        self.setup_store({1: dict(detail="old")})
        fabric = self.run_with(lambda n: {"tenderId": l2.tender_id(n + 40)})
        self.assertEqual(self.numbers(fabric), [1])
        self.assertIn(l2.tender_id(1), st.load(self.dir / "misses.json", "misses")["demo"])
        self.assertNotIn("detail_version", self.stored()[l2.tender_id(1)]["fields"]["detail"])
        r, fabric = self.go(1, budget=5)  # held: not asked again in this run
        self.assertEqual(self.numbers(fabric), [])

    def test_an_answer_without_a_tender_id_is_held_as_a_miss(self):
        self.setup_store({1: {}})
        fabric = self.run_with(lambda n: {"tenderId": l2.DROP})
        self.assertEqual(self.numbers(fabric), [1])
        self.assertIn(l2.tender_id(1), st.load(self.dir / "misses.json", "misses")["demo"])
