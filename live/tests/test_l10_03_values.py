"""L10.03 The estimate, the EMD and the fees a GePNIC tender detail publishes, and a detail backfill for
stored rows that were never read in detail. Synthetic values only; every test is offline (the tripwire in
the support modules proves it)."""
import contextlib
import copy
import io
import json
from pathlib import Path

import _l02_support as l2
import _l03_support as s
import _l04_support as f
from live import gepnic as g
from live import gepnic_export as ex
from live import gepnic_run as run
from live import gepnic_store as st

SERVICE = g.Service(l2.ORIGIN, l2.SERVICE)
KEYS = dict(source_key=l2.SOURCE_KEY, tenant=l2.TENANT)
NOTE = "Portal tender ID {}. Search this ID on the portal; it has no stable public link to one tender."
ESTIMATE = "Estimated value as published on the portal."
EXEMPT = " EMD exemption is allowed for eligible bidders; check the NIT."
VALUES = dict(estimate=1317157, emd=13172, emd_exempt=False, fee=4712, processing=500)
ALL = ("estimate", "emd", "emd_exempt", "fee", "processing")


def other(work=None, emd=None, fees=None):
    """The three sections of a synthetic detail, as the portal prints them (strings)."""
    return {"tenderWorkItemDetails": {"showTenderValue": "true", "tenderValue": "13,17,157"} | (work or {}),
            "emdfeeDetails": {"emdAmount": "13,172", "emdExemptionAllowed": "No", "emdFeeType": "fixed",
                              "emdPercentage": "NA"} | (emd or {}),
            "tenderFeeDetails": {"tenderFee": "4,712", "processingFee": "500", "totalTenderFee": "5,212",
                                 "exemptionAllowed": "No"} | (fees or {})}


def body(n=1, drop=(), **sections):
    """home/tender-details for tender n, with the L10.03 sections merged over the support detail's own."""
    doc = json.loads(l2.detail(n))
    info = doc["tenderOtherInfo"]
    for name, part in other(**sections).items():
        info[name] = part | {k: v for k, v in info.get(name, {}).items() if k not in part}
    for name in drop:
        info.pop(name, None)
    return l2.encode(doc)


def read(raw, n=1):
    request = g.plan(g.Pace(), SERVICE, "detail", now=0.0, workItemId=l2.work_id(n))
    return g.read_detail(request, 200, raw, **KEYS)


def row(raw=None, n=1):
    out = read(body(n) if raw is None else raw, n)
    assert out.coverage == "rows", out.reasons
    return out.rows[0]


def got(row_):
    return {k: getattr(row_, k) for k in ALL}


class Grammar(s.Offline):
    ACCEPT = {"1,00,000": 100000, "100,000": 100000, "100000": 100000, "4,712": 4712, "4,712.00": 4712,
              "4,712.0": 4712, "12,34,567": 1234567, "1,234,567": 1234567, "13,17,157": 1317157, "0": 0,
              "0.00": 0, "999": 999, "10000000000000": 10 ** 13}
    REFUSE = ["4,712.50", "4.5", "NA", "", None, "-5", "1,0,0", " 500", "500 ", "5e3", "١٢٣", "1,2345", "12,34,56",
              "1,00,00", "10000000000001", "500\n", "0500", "1.000", "Rs 500", "٥٠٠", 500, 4.5, True, [], {}]

    def test_fixed_input_gives_exact_values(self):
        self.assertEqual(got(row()), VALUES)
        self.assertEqual(row().unknown, ())

    def test_the_amount_grammar_table(self):
        for text, value in self.ACCEPT.items():
            with self.subTest(text):
                self.assertEqual(g.rupees(text), (value, None))
        for text in self.REFUSE:
            with self.subTest(repr(text)):
                value, reason = g.rupees(text)
                self.assertEqual((value, bool(reason)), (None, True))

    def test_a_refused_amount_is_none_and_named_unknown_in_each_field(self):
        for text in ("4,712.50", "NA", None, "-5", "1,0,0", " 500", "5e3", "١٢٣", "10000000000001"):
            with self.subTest(repr(text)):
                r = row(body(work={"tenderValue": text}, emd={"emdAmount": text},
                             fees={"tenderFee": text, "processingFee": text}))
                self.assertEqual((r.estimate, r.emd, r.fee, r.processing), (None,) * 4)
                self.assertEqual(sorted(dict(r.unknown)), ["emd", "estimate", "fee", "processing"])
                self.assertEqual(r.emd_exempt, False)

    def test_a_refused_amount_leaves_the_stored_row_as_if_it_was_absent_and_changes_no_other_field(self):
        good = st.put({}, read(body()), "2027-01-15T08:00:00Z")
        bad = st.put({}, read(body(emd={"emdAmount": "13,172.50"})), "2027-01-15T08:00:00Z")
        stored = bad["demo"][l2.tender_id(1)]["fields"]["detail"]
        self.assertNotIn("emd", stored)
        want = copy.deepcopy(good["demo"][l2.tender_id(1)]["fields"]["detail"])
        del want["emd"]
        self.assertEqual(stored, want)

    def test_absent_is_none_and_not_unknown(self):
        r = row(body(drop=("tenderWorkItemDetails", "emdfeeDetails", "tenderFeeDetails")))
        self.assertEqual((got(r), r.unknown), (dict.fromkeys(ALL), ()))
        self.assertEqual(row(l2.detail(1)).unknown, ())  # the support detail has none of the sections

    def test_a_section_that_is_not_an_object_is_absent(self):
        raw = json.loads(body())
        raw["tenderOtherInfo"]["emdfeeDetails"] = "oops"
        raw["tenderOtherInfo"]["tenderFeeDetails"] = None
        r = row(l2.encode(raw))
        self.assertEqual((r.emd, r.emd_exempt, r.fee, r.processing, r.estimate), (None, None, None, None, 1317157))

    def test_the_total_is_never_used_to_derive_a_fee(self):
        r = row(body(fees={"tenderFee": None, "processingFee": "NA", "totalTenderFee": "5,212"}))
        self.assertEqual((r.fee, r.processing), (None, None))
        r = row(body(drop=("tenderFeeDetails",)))
        self.assertEqual((r.fee, r.processing), (None, None))

    def test_replay_of_the_same_detail_writes_nothing_new(self):
        out = read(body())
        state = g.commit(g.EMPTY, out)
        self.assertEqual(g.commit(state, read(body())), state)
        store = st.put({}, out, "2027-01-15T08:00:00Z")
        self.assertEqual(st.put(store, read(body()), "2027-01-16T08:00:00Z")["demo"][l2.tender_id(1)]["previous"], [])


class Gating(s.Offline):
    def test_the_estimate_needs_showtendervalue_exactly_true(self):
        for shown in ("false", "True", "TRUE", "yes", "", None, True, 1, "true "):
            with self.subTest(repr(shown)):
                r = row(body(work={"showTenderValue": shown}))
                self.assertEqual((r.estimate, r.unknown), (None, ()))
        r = row(body(drop=()))
        self.assertEqual(r.estimate, 1317157)
        raw = json.loads(body())
        del raw["tenderOtherInfo"]["tenderWorkItemDetails"]["showTenderValue"]
        self.assertEqual(row(l2.encode(raw)).estimate, None)

    def test_a_hidden_value_is_ignored_even_when_malformed(self):
        r = row(body(work={"showTenderValue": "false", "tenderValue": "garbage"}))
        self.assertEqual((r.estimate, r.unknown), (None, ()))

    def test_a_zero_or_missing_estimate_is_not_shown(self):
        for text in ("0", "0.00", "0.0"):
            with self.subTest(text):
                r = row(body(work={"tenderValue": text}))
                self.assertEqual((r.estimate, r.unknown), (None, ()))
        raw = json.loads(body())
        del raw["tenderOtherInfo"]["tenderWorkItemDetails"]["tenderValue"]
        self.assertEqual((row(l2.encode(raw)).estimate, row(l2.encode(raw)).unknown), (None, ()))
        for text in ("NA", None):
            r = row(body(work={"tenderValue": text}))
            self.assertEqual((r.estimate, dict(r.unknown)), (None, {"estimate": "null" if text is None else "malformed"}))

    def test_a_zero_emd_and_zero_fees_are_kept_as_zero(self):
        r = row(body(emd={"emdAmount": "0"}, fees={"tenderFee": "0.00", "processingFee": "0"}))
        self.assertEqual((r.emd, r.fee, r.processing, r.unknown), (0, 0, 0, ()))

    def test_exemption_is_yes_or_no_only(self):
        for word, want, unknown in (("Yes", True, {}), ("No", False, {}), ("yes", None, {"emd_exempt": "malformed"}),
                                    ("NA", None, {"emd_exempt": "malformed"}), (None, None, {"emd_exempt": "malformed"}),
                                    (True, None, {"emd_exempt": "malformed"}), ("", None, {"emd_exempt": "malformed"})):
            with self.subTest(repr(word)):
                r = row(body(emd={"emdExemptionAllowed": word}))
                self.assertEqual((r.emd_exempt, dict(r.unknown)), (want, unknown))
        raw = json.loads(body())
        del raw["tenderOtherInfo"]["emdfeeDetails"]["emdExemptionAllowed"]
        self.assertEqual((row(l2.encode(raw)).emd_exempt, row(l2.encode(raw)).unknown), (None, ()))

    def test_the_fee_exemption_flag_of_the_tender_fee_is_not_the_emd_exemption(self):
        r = row(body(fees={"exemptionAllowed": "Yes"}))
        self.assertEqual(r.emd_exempt, False)

    def test_other_routes_never_carry_the_values(self):
        out = g.read_page(s.request("orgwise", l2.ORIGIN, limit=10, offset=0, isCountRequest=True, org=s.ORG), 200,
                          l2.org_page([l2.org_row(1)], 1), **KEYS)
        self.assertEqual(got(out.rows[0]), dict.fromkeys(ALL))


def old_shape(store):
    """A store as it was written before L10.03: no detail has any of the new keys."""
    store = copy.deepcopy(store)
    for entries in store.values():
        for entry in entries.values():
            for fields in entry["fields"].values():
                for key in ALL:
                    fields.pop(key, None)
    return store


class OldStore(s.Offline):
    def test_a_store_written_in_the_old_shape_loads_and_exports_exactly_as_before(self):
        old = f.store()
        self.assertTrue(all(key not in fields for entries in old.values() for e in entries.values()
                            for fields in e["fields"].values() for key in ALL))
        path = self.dir / "store.json"
        st.save(path, "store", old)
        loaded = st.load(path, "store")
        self.assertEqual(loaded, old)
        before = ex.select(loaded, f.ORIGINS, f.NOW)
        self.assertEqual(before, ex.select(old_shape(loaded), f.ORIGINS, f.NOW))
        record = ex.to_tender("demo", f.ORIGIN, f.A, loaded["demo"][f.A])
        lot = record["lots"][0]
        self.assertEqual((lot["notes"], "estimate" in lot, "emd" in lot), ([NOTE.format(f.A)], False, False))
        self.assertTrue(ex.valid(record))

    def test_a_new_detail_added_to_an_old_store_adds_the_fields_once(self):
        old = f.store()
        out = g.read_detail(g.plan(g.Pace(), SERVICE, "detail", now=0.0, workItemId=l2.work_id(100001)), 200,
                            body(100001), **KEYS)
        self.assertEqual(out.coverage, "rows")
        # tender id 2026_DEMO_200001_1 differs from the stored one, so build the row by hand on the stored id
        stored = copy.deepcopy(old)
        stored["demo"][f.A]["fields"]["detail"] |= VALUES
        path = self.dir / "store.json"
        self.assertTrue(st.save(path, "store", stored))
        self.assertEqual(st.load(path, "store")["demo"][f.A]["fields"]["detail"]["estimate"], 1317157)
        self.assertFalse(st.save(path, "store", stored))  # the replay writes nothing

    def test_a_bad_new_field_in_a_sealed_store_is_corrupt_not_reset(self):
        for key, value in (("estimate", "13,17,157"), ("emd", -1), ("fee", True), ("processing", 1.5),
                           ("emd_exempt", 1), ("emd_exempt", "No"), ("estimate", 10 ** 13 + 1), ("other", 1)):
            with self.subTest(f"{key}={value!r}"):
                bad = f.store()
                bad["demo"][f.A]["fields"]["detail"][key] = value
                path = self.dir / "bad.json"
                st.save(path, "store", bad)
                with self.assertRaises(st.Corrupt):
                    st.load(path, "store")

    def test_the_values_are_stored_with_the_detail_and_a_replay_adds_no_change(self):
        out = read(body())
        store = st.put({}, out, "2027-01-15T08:00:00Z")
        detail = store["demo"][l2.tender_id(1)]["fields"]["detail"]
        self.assertEqual({k: detail[k] for k in ALL}, VALUES)
        self.assertEqual(st.put(store, read(body()), "2027-01-15T08:00:00Z"), store)
        path = self.dir / "store.json"
        st.save(path, "store", store)
        self.assertEqual(st.load(path, "store"), store)
        self.assertFalse(st.save(path, "store", store))

    def test_a_detail_with_no_values_writes_no_value_keys(self):
        store = st.put({}, read(l2.detail(1)), "2027-01-15T08:00:00Z")
        self.assertTrue(all(k not in store["demo"][l2.tender_id(1)]["fields"]["detail"] for k in ALL))


def stored(**detail):
    """The edition-test store with tender A carrying these detail values."""
    data = f.store()
    data["demo"][f.A]["fields"]["detail"] |= detail
    return data["demo"][f.A]


def notes(**detail):
    return ex.to_tender("demo", f.ORIGIN, f.A, stored(**detail))["lots"][0]


class Export(s.Offline):
    def test_full_values_give_the_exact_lot(self):
        lot = notes(**VALUES)
        self.assertEqual((lot["estimate"], lot["emd"]), (1317157, 13172))
        self.assertEqual(lot["notes"], [NOTE.format(f.A), ESTIMATE,
                                        "Tender fee ₹4,712 + processing fee ₹500, as published on the portal."])
        self.assertTrue(ex.valid(ex.to_tender("demo", f.ORIGIN, f.A, stored(**VALUES))))

    def test_partial_values(self):
        lot = notes(fee=4712)
        self.assertEqual((lot["notes"], "estimate" in lot, "emd" in lot),
                         ([NOTE.format(f.A), "Tender fee ₹4,712, as published on the portal."], False, False))
        self.assertEqual(notes(processing=500)["notes"][1], "Processing fee ₹500, as published on the portal.")
        self.assertEqual(notes(processing=1234567)["notes"][1], "Processing fee ₹12,34,567, as published on the portal.")
        lot = notes(estimate=999)
        self.assertEqual((lot["estimate"], lot["notes"][1:], "emd" in lot), (999, [ESTIMATE], False))
        lot = notes(emd=250000)
        self.assertEqual((lot["emd"], lot["notes"]), (250000, [NOTE.format(f.A)]))

    def test_none_changes_nothing(self):
        for detail in ({}, {"emd_exempt": False}):
            with self.subTest(detail):
                self.assertEqual(ex.to_tender("demo", f.ORIGIN, f.A, stored(**detail)),
                                 ex.to_tender("demo", f.ORIGIN, f.A, f.store()["demo"][f.A]))

    def test_the_exemption_sentence_is_appended_once(self):
        lot = notes(fee=4712, processing=500, emd_exempt=True, emd=0)
        self.assertEqual((lot["emd"], lot["notes"][1:]),
                         (0, ["Tender fee ₹4,712 + processing fee ₹500, as published on the portal." + EXEMPT]))
        self.assertEqual(notes(emd_exempt=True, fee=100)["notes"][1:],
                         ["Tender fee ₹100, as published on the portal." + EXEMPT])
        self.assertEqual(notes(emd_exempt=True, processing=100)["notes"][1:],
                         ["Processing fee ₹100, as published on the portal." + EXEMPT])
        lot = notes(emd_exempt=True)  # no fee: its own note
        self.assertEqual(lot["notes"][1:], [EXEMPT.strip()])
        self.assertEqual(sum(EXEMPT.strip() in n for n in notes(**VALUES | {"emd_exempt": True})["notes"]), 1)
        self.assertEqual(notes(emd_exempt=False, fee=1)["notes"][1:], ["Tender fee ₹1, as published on the portal."])

    def test_the_notes_follow_the_state_note_in_order(self):
        origin = "https://mahatenders.gov.in/nicgep/app"
        lot = ex.to_tender("demo", origin, f.A, stored(**VALUES | {"emd_exempt": True}))["lots"][0]
        self.assertEqual(lot["notes"][0], NOTE.format(f.A))
        self.assertTrue(lot["notes"][1].startswith("Listed under Maharashtra"))
        self.assertEqual(lot["notes"][2:], [ESTIMATE, "Tender fee ₹4,712 + processing fee ₹500, as published on the portal." + EXEMPT])

    def test_a_value_the_site_would_refuse_is_left_out_and_the_edition_stays_valid(self):
        record = ex.to_tender("demo", f.ORIGIN, f.A, stored(estimate=10 ** 12 + 1, emd=10 ** 13, fee=7))
        lot = record["lots"][0]
        self.assertEqual((("estimate" in lot), ("emd" in lot), lot["notes"][1:]),
                         (False, False, ["Tender fee ₹7, as published on the portal."]))
        self.assertTrue(ex.valid(record))
        self.assertEqual(notes(estimate=10 ** 12)["estimate"], 10 ** 12)

    def test_the_page_fields_still_win(self):
        data = f.store()
        data["demo"][f.A]["fields"]["detail"] |= dict(VALUES, title="Detail title", closing="2026-12-30T03:30:00Z")
        record = ex.to_tender("demo", f.ORIGIN, f.A, data["demo"][f.A])
        self.assertEqual((record["title"], record["lots"][0]["deadline"]),
                         ("Desilting of Storm Water Drain Reach 1", "2026-12-22T09:00"))

    def test_a_row_without_a_detail_gets_no_values_even_if_a_page_carried_them(self):
        data = f.store()
        data["demo"][f.B]["fields"]["page"] |= VALUES
        self.assertEqual(ex.to_tender("demo", f.ORIGIN, f.B, data["demo"][f.B]),
                         ex.to_tender("demo", f.ORIGIN, f.B, f.store()["demo"][f.B]))

    def test_the_whole_export_replays_to_the_same_edition_and_only_the_detail_row_changes(self):
        state = f.write_state(self.dir / "state")
        editions = self.dir / "editions"
        editions.mkdir()
        self.assertEqual(ex.export(state, editions, f.NOW)[0], 0)
        plain = (editions / "current.json").read_bytes()
        data = f.store()
        data["demo"][f.A]["fields"]["detail"] |= VALUES
        f.write_state(self.dir / "state", data)
        code, first = ex.export(state, editions, f.NOW)
        self.assertEqual((code, first["status"], first["changed"]), (0, "written", True))
        self.assertNotEqual((editions / "current.json").read_bytes(), plain)
        before = f.files(editions)
        code, again = ex.export(state, editions, f.NOW)
        self.assertEqual((code, again["status"], again["changed"], f.files(editions)), (0, "unchanged", False, before))
        recs, _ = ex.select(data, f.ORIGINS, f.NOW)
        with_values = [r for r in recs if "estimate" in r["lots"][0]]
        self.assertEqual([r["id"] for r in with_values], [f"gepnic-demo-{f.A}"])


class Backfill(s.Offline):
    """Stored rows without a detail, read on a later run in the order the brief names. The fabric lists the
    same rows, so the organisation listings that follow the backfill are cut off by the budget."""
    CLOSE = "2027-02-01T05:30:00Z"  # after the fake clock (2027-01-15T08:00Z)

    def entry(self, k, published="2027-01-10T05:30:00Z", closing=CLOSE, detail=False, absent=None, org=s.ORG):
        page = f.fields(100000 + k, work_item_id=l2.work_id(k), published=published, closing=closing,
                        org_chain=[org, "North Circle", "Works Division"])
        return f.entry(page, f.detail(100000 + k, work_item_id=l2.work_id(k), closing=closing) if detail else None,
                       seen="2027-01-14T08:00:00Z", absent=absent)

    def portal(self, clock=None, fabric=None):
        return s.Fabric({s.ORIGIN: s.portal(orgs={s.ORG: list(range(1, 13))}, feed=[1])}, clock)

    def setup_store(self, rows):
        r = s.make_run(self.dir, self.portal(), s.Clock(), details=0)
        r.store = {"demo": {l2.tender_id(k): self.entry(k, **kw) for k, kw in rows.items()}}
        r.save()

    def go(self, backfill, *, budget=None, wall=3600.0, fabric=None, clock=None, directory=None):
        """One run of the portal; the default budget is the four opening requests and `backfill` details."""
        clock = clock or s.Clock()
        fabric = fabric or self.portal(clock)
        r = run.Run(directory or self.dir, run.Executor(fabric, clock, clock.sleep, clock),
                    budget=4 + backfill if budget is None else budget, wall=wall, details=0, backfill=backfill)
        r.stopped = None
        try:
            run.run_portal(r, "demo", s.ORIGIN, "/")
        except run.Stop as stop:
            r.stopped = stop.args[0]
        finally:
            r.save()
        return r, fabric

    def asked(self, fabric):
        return [json.loads(b)["workItemId"] for _, u, b in fabric.log if u.endswith("tender-details")]

    def numbers(self, fabric):
        return [int(w[-10:]) for w in self.asked(fabric)]

    def stored(self):
        return st.load(self.dir / "store.json", "store")["demo"]

    def test_newest_published_first_ties_by_tender_id_and_undated_last(self):
        self.setup_store({
            1: dict(published="2027-01-05T00:00:00Z"), 2: dict(published="2027-01-12T00:00:00Z"),
            3: dict(published=None), 4: dict(published="2027-01-12T00:00:00Z"), 5: dict(published="2027-01-09T00:00:00Z"),
            6: dict(published=None), 7: dict(published="2027-01-12T00:00:00Z")})
        r, fabric = self.go(5)
        self.assertEqual(self.numbers(fabric), [2, 4, 7, 5, 1])
        self.assertEqual((r.report["demo"]["backfilled"], r.stopped), (5, "budget"))
        r, fabric = self.go(2)
        self.assertEqual(self.numbers(fabric), [3, 6])  # then the undated ones, by tender id
        self.assertEqual(r.report["demo"]["backfilled"], 2)

    def test_at_most_n_rows_are_read_whatever_the_budget(self):
        self.setup_store({k: dict(published=f"2027-01-0{k}T00:00:00Z") for k in range(1, 6)})
        r, fabric = self.go(2, budget=100)
        self.assertEqual((self.numbers(fabric), r.report["demo"]["backfilled"]), ([5, 4], 2))

    def test_the_order_is_by_the_instant_not_the_row_number(self):
        self.setup_store({1: dict(published="2027-01-01T00:00:00Z"), 2: dict(published="2027-01-03T00:00:00Z"),
                          3: dict(published="2027-01-02T00:00:00Z")})
        self.assertEqual(self.numbers(self.go(3)[1]), [2, 3, 1])

    def test_open_listed_and_undetailed_rows_only(self):
        self.setup_store({
            1: {}, 2: dict(detail=True), 3: dict(closing="2027-01-15T07:00:00Z"), 4: dict(absent="2027-01-14T08:00:00Z"),
            5: dict(closing="2027-01-15T07:59:59Z"), 6: dict(closing="2027-01-15T09:00:00Z"), 7: {}})
        r, fabric = self.go(10, budget=100)
        self.assertEqual(sorted(self.numbers(fabric)[:3]), [1, 6, 7])
        # L10.12 row 2's detail was stored before L10.12 (no worksite_read): it is read again, after the rows without one
        self.assertEqual(self.numbers(fabric)[3:4], [2])
        self.assertEqual(r.report["demo"]["backfilled"], 4)

    def test_a_row_is_open_only_while_its_closing_is_after_now(self):
        class Stub:
            store = {"demo": {l2.tender_id(k): self.entry(k, closing=c) for k, c in (
                (1, "2027-01-15T07:59:59Z"), (2, "2027-01-15T08:00:00Z"), (3, "2027-01-15T08:00:01Z"))}}
            now = lambda self: "2027-01-15T08:00:00Z"  # noqa: E731
            misses = {}  # L10.05
        self.assertEqual(run._backfill(Stub(), "demo"), [(l2.tender_id(3), l2.work_id(3))])
        Stub.store["demo"][l2.tender_id(3)]["fields"]["page"].pop("closing")
        self.assertEqual(run._backfill(Stub(), "demo"), [])  # no closing: not known to be open
        self.assertEqual(run._backfill(Stub(), "elsewhere"), [])

    def test_each_row_is_backfilled_once_then_the_replay_asks_for_nothing(self):
        self.setup_store({1: {}, 2: {}})
        r, fabric = self.go(2)
        self.assertEqual(sorted(self.numbers(fabric)), [1, 2])
        store = self.stored()
        self.assertTrue(all("detail" in e["fields"] for e in store.values()))
        before = {p.name: p.read_bytes() for p in self.dir.iterdir() if p.name == "store.json"}
        r, fabric = self.go(2, budget=4)  # the opening requests only, so no listing rewrites the rows
        self.assertEqual((self.asked(fabric), r.report["demo"]["backfilled"]), ([], 0))
        self.assertEqual({p.name: p.read_bytes() for p in self.dir.iterdir() if p.name == "store.json"}, before)

    def test_the_stored_detail_carries_the_new_values_and_the_organisation_is_learned(self):
        class Rich(s.Fabric):
            def __call__(self, method, url, headers, body_, timeout=None):
                status, raw = super().__call__(method, url, headers, body_, timeout)
                if url.endswith("tender-details"):
                    raw = body(int(json.loads(body_)["workItemId"][-10:]))
                return status, raw
        self.setup_store({1: {}})
        clock = s.Clock()
        r, _ = self.go(1, fabric=Rich({s.ORIGIN: s.portal(orgs={s.ORG: [1]}, feed=[1])}, clock), clock=clock)
        detail = self.stored()[l2.tender_id(1)]["fields"]["detail"]
        self.assertEqual({k: detail[k] for k in ALL}, VALUES)
        self.assertIn(s.ORG, r.registry["demo"])

    def test_a_refused_detail_counts_a_reason_and_the_loop_goes_on(self):
        self.setup_store({1: {}, 2: {}, 3: {}})
        clock = s.Clock()
        base, calls = self.portal(clock), []

        def fabric(method, url, headers, body_, timeout=None):
            if url.endswith("tender-details"):
                calls.append(json.loads(body_)["workItemId"])
                if len(calls) == 1:
                    return 200, b"not json"
            return base(method, url, headers, body_, timeout)
        fabric.log = base.log
        r, _ = self.go(3, fabric=fabric, clock=clock)
        rep = r.report["demo"]
        self.assertEqual((len(calls), rep["backfilled"], rep["reasons"].count("detail-unread")), (3, 2, 1))
        fields = {k: "detail" in e["fields"] for k, e in self.stored().items()}
        self.assertEqual(fields, {l2.tender_id(1): False, l2.tender_id(2): True, l2.tender_id(3): True})

    def test_the_budget_stops_the_run_cleanly(self):
        self.setup_store({k: {} for k in range(1, 7)})
        r, fabric = self.go(6, budget=7)  # robots, home, portal, feed, then three details
        self.assertEqual((r.stopped, r.ex.count, len(self.asked(fabric))), ("budget", 7, 3))
        self.assertEqual(r.report["demo"]["backfilled"], 3)
        self.assertEqual(sum("detail" in e["fields"] for e in self.stored().values()), 3)

    def test_the_wall_time_stops_the_run_cleanly(self):
        self.setup_store({k: {} for k in range(1, 7)})
        r, fabric = self.go(6, wall=40.0, budget=100)
        asked = len(self.asked(fabric))
        self.assertEqual((r.stopped, r.report["demo"]["backfilled"], r.report["demo"]["pages"]), ("wall", asked, 0))
        self.assertTrue(0 < asked < 6)
        self.assertEqual(sum("detail" in e["fields"] for e in self.stored().values()), asked)

    def test_spacing_is_kept_between_backfilled_details(self):
        self.setup_store({k: {} for k in range(1, 4)})
        r, fabric = self.go(3)
        times = [at for request, at in r.ex.pace.sent if request.endpoint == "detail"]
        self.assertEqual(len(times), 3)
        self.assertTrue(all(b - a >= 8 for a, b in zip(times, times[1:])))

    def test_backfill_comes_before_the_organisation_listings(self):
        self.setup_store({1: {}, 2: {}})
        r, fabric = self.go(2, budget=100)
        kinds = [u.rsplit("/", 1)[1] for _, u, _ in fabric.log]
        last_detail = max(i for i, k in enumerate(kinds) if k == "tender-details")
        first_page = min(i for i, k in enumerate(kinds) if k.endswith("orgwise"))
        self.assertLess(last_detail, first_page)

    def test_only_the_rows_of_this_portal_are_read(self):
        self.setup_store({1: {}})  # stored under "demo"
        other = s.Fabric({s.ORIGIN: s.portal(orgs={s.ORG: [1]}, feed=[1], code="other")})
        r = s.make_run(self.dir, other, s.Clock(), details=0)
        r.backfill = 5
        run.run_portal(r, "demo", s.ORIGIN, "/")
        self.assertEqual(self.asked(other), [])

    def test_backfill_zero_sends_exactly_the_requests_of_before(self):
        import shutil
        self.setup_store({1: {}, 2: {}})
        shutil.copytree(self.dir, self.dir / "copy")
        zero, fz = self.go(0, budget=100)
        clock = s.Clock()
        legacy = self.portal(clock)
        r = run.Run(self.dir / "copy", run.Executor(legacy, clock, clock.sleep, clock), budget=100, wall=3600.0,
                    details=0)  # the constructor as it was: no backfill argument
        try:
            run.run_portal(r, "demo", s.ORIGIN, "/")
        finally:
            r.save()
        self.assertEqual((r.backfill, fz.log, self.asked(fz)), (0, legacy.log, []))
        names = ("store.json", "registry.json", "cursor.json", "portals.json", "hosts.json")
        self.assertEqual({n: (self.dir / n).read_bytes() for n in names},
                         {n: (self.dir / "copy" / n).read_bytes() for n in names})
        self.assertEqual({k: v for k, v in r.report["demo"].items()}, zero.report["demo"])


class Entry(s.Offline):
    def call(self, *flags):
        (self.dir / "state").mkdir(exist_ok=True)
        (self.dir / "portals.json").write_text(json.dumps({"demo": s.ORIGIN + "/"}))
        out, clock = io.StringIO(), s.Clock()
        fabric = s.Fabric({s.ORIGIN: s.portal()}, clock)
        with contextlib.redirect_stdout(out):
            code = run.main(["--state-dir", str(self.dir / "state"), "--portals", str(self.dir / "portals.json"), *flags],
                            transport=fabric, clock=clock, sleep=clock.sleep)
        return code, json.loads(out.getvalue()), fabric

    def test_backfill_must_not_be_negative_and_nothing_is_sent_or_written(self):
        for flags in (("--backfill", "-1"), ("--backfill", "x"), ("--backfill", "1.5")):
            with self.subTest(flags), self.assertRaises(SystemExit) as stop, contextlib.redirect_stderr(io.StringIO()):
                self.call(*flags)
            self.assertEqual(stop.exception.code, 2)
        self.assertEqual(list((self.dir / "state").glob("*")) if (self.dir / "state").exists() else [], [])

    def test_the_default_is_zero_and_the_summary_reports_backfilled(self):
        code, doc, fabric = self.call()
        self.assertEqual((code, doc["portals"]["demo"]["backfilled"], doc["portals"]["demo"]["details"]), (0, 0, 3))

    def test_main_backfills_a_stored_open_row_and_reports_the_count(self):
        (self.dir / "state").mkdir()
        fabric = s.Fabric({s.ORIGIN: s.portal()}, s.Clock())
        r = s.make_run(self.dir / "state", fabric, s.Clock(), details=0)
        r.store = {"demo": {l2.tender_id(1): f.entry(
            f.fields(100001, work_item_id=l2.work_id(1), closing="2027-02-01T05:30:00Z"), seen="2027-01-14T08:00:00Z")}}
        r.save()
        code, doc, fabric = self.call("--details", "0", "--backfill", "1", "--budget", "5")
        asked = [json.loads(b)["workItemId"] for _, u, b in fabric.log if u.endswith("tender-details")]
        self.assertEqual((code, asked, doc["portals"]["demo"]["backfilled"], doc["stopped"]), (0, [l2.work_id(1)], 1, "budget"))


del Path
