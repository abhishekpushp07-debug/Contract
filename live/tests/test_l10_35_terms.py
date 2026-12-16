"""L10.35 The coded terms a GePNIC tender detail prints (tender type, covers, payment mode, period of work, bid
validity, contractor class, pre-bid meeting, corrigenda count), stored with the detail, a second read of the details
stored at version 3, and the one "Terms as published on the portal" note an export carries. Synthetic values only;
every test is offline (the tripwire in the support modules proves it)."""
import json

import _l02_support as l2
import _l03_support as s
import _l04_support as f
import test_l10_12_worksite as w
from live import gepnic as g
from live import gepnic_export as ex
from live import gepnic_store as st

TERMS = ("tender_type", "covers", "payment_mode", "work_days", "bid_validity_days", "contractor_class",
         "prebid_meeting", "corrigenda")
NONE = dict.fromkeys(TERMS)
D = l2.DROP
PRIVATE = ("Officer Name", "12 Hidden Street", "Secret Hall", "private remark")


def body(basic=None, work=None, critical=None, corrigenda=D, n=1, drop=()):
    """home/tender-details with `basic`, `work` and `critical` merged over tenderBasicDetails,
    tenderWorkItemDetails and tenderCriticalDates (a value of l2.DROP removes the key); `drop` removes whole sections.
    The personal keys the portal prints are always there, to prove they are never read."""
    doc = json.loads(l2.detail(n))
    info = doc["tenderOtherInfo"]
    info["tenderBasicDetails"] |= {"tenderType": D, "noOfCovers": D}
    info["tenderWorkItemDetails"] |= {"invitingOfficer": PRIVATE[0], "prebidMeetingAddress": PRIVATE[1],
                                      "bidOpeningPlace": PRIVATE[2], "remarks": PRIVATE[3]}
    for name, extra in (("tenderBasicDetails", basic), ("tenderWorkItemDetails", work), ("tenderCriticalDates", critical)):
        info[name] = {k: v for k, v in (info[name] | (extra or {})).items() if v is not D}
    if corrigenda is D:
        info.pop("tenderCorrigendums")
    else:
        info["tenderCorrigendums"] = corrigenda
    for name in drop:
        info.pop(name, None)
    return l2.encode(doc)


UP = dict(basic={"tenderType": "Open Tender", "noOfCovers": 2, "paymentMode": "Offline"},
          work={"periodOfWork": "90", "bidValidity": 90, "tenderClass": "OTHERS", "preBidMeetingDate": "NA"}, corrigenda=[])


def got(raw):
    r = w.row(raw)
    return {k: getattr(r, k) for k in TERMS}, r.unknown


def one(key, value, **kw):
    """The reading of one value placed where the portal prints `key`."""
    place = {"tender_type": ("basic", "tenderType"), "payment_mode": ("basic", "paymentMode"), "covers": ("basic", "noOfCovers"),
             "work_days": ("work", "periodOfWork"), "bid_validity_days": ("work", "bidValidity"),
             "contractor_class": ("work", "tenderClass")}[key]
    out, unknown = got(body(**{place[0]: {place[1]: value}}, **kw))
    return out[key], unknown


class Read(s.Offline):
    def test_the_up_example(self):
        self.assertEqual(got(body(**UP)), ({"tender_type": "Open Tender", "covers": 2, "payment_mode": "Offline", "work_days": 90,
                                             "bid_validity_days": 90, "contractor_class": "OTHERS", "prebid_meeting": None,
                                             "corrigenda": 0}, ()))

    def test_all_eight_from_a_full_detail(self):
        raw = body(basic={"tenderType": " Limited  Tender ", "noOfCovers": "1", "paymentMode": "Online"},
                   work={"periodOfWork": 365, "bidValidity": "60", "tenderClass": "Class-V", "preBidMeetingDate": "22-Dec-2026 11:00 AM"},
                   corrigenda=[{"a": 1}, {"a": 2}, {"a": 3}])
        self.assertEqual(got(raw), ({"tender_type": "Limited Tender", "covers": 1, "payment_mode": "Online", "work_days": 365,
                                      "bid_validity_days": 60, "contractor_class": "Class-V", "prebid_meeting": "2026-12-22T05:30:00Z",
                                      "corrigenda": 3}, ()))

    def test_the_version_and_the_limits(self):
        self.assertEqual(g.DETAIL_VERSION, 4)
        self.assertEqual(w.row(body()).detail_version, 4)
        self.assertEqual((g.TERMS_LIMIT, g.MAX_COVERS, g.MAX_DAYS, g.MAX_CORRIGENDA), (60, 9, 3650, 999))

    def test_the_critical_dates_prebid_is_the_fallback(self):
        critical = {"preBidMeetingDate": "22-Dec-2026 11:00 AM"}
        for work in ({"preBidMeetingDate": D}, {"preBidMeetingDate": None}, {"preBidMeetingDate": "NA"}, {"preBidMeetingDate": ""},
                     {"preBidMeetingDate": "None"}):
            with self.subTest(work=work):
                self.assertEqual(got(body(work=work, critical=critical))[0]["prebid_meeting"], "2026-12-22T05:30:00Z")
        self.assertEqual(got(body(work={"preBidMeetingDate": "23-Dec-2026 10:00 AM"}, critical=critical))[0]["prebid_meeting"],
                         "2026-12-23T04:30:00Z")
        self.assertEqual(got(body(work={"preBidMeetingDate": "NA"}, critical={"preBidMeetingDate": "NA"})), (NONE | {"corrigenda": None}, ()))

    def test_a_bad_prebid_date_is_unknown(self):
        self.assertEqual(got(body(work={"preBidMeetingDate": "soon"}))[1], (("prebid_meeting", "date-format"),))
        self.assertEqual(got(body(work={"preBidMeetingDate": 5}))[1], (("prebid_meeting", "date-not-text"),))
        self.assertEqual(got(body(work={"preBidMeetingDate": "31-Feb-2026 10:00 AM"}))[1], (("prebid_meeting", "date-range"),))
        self.assertEqual(got(body(critical={"preBidMeetingDate": "soon"}))[1], (("prebid_meeting", "date-format"),))
        self.assertIsNone(got(body(work={"preBidMeetingDate": "soon"}))[0]["prebid_meeting"])

    def test_every_none_class_value_is_none_and_not_unknown(self):
        for value in ("", "   ", "NA", "N/A", "-", "None", None, D):
            with self.subTest(value=value):
                for key in ("tender_type", "payment_mode", "contractor_class", "covers", "work_days", "bid_validity_days"):
                    self.assertEqual(one(key, value), (None, ()), key)

    def test_text_is_collapsed(self):
        self.assertEqual(one("tender_type", "  Open \t Tender \n"), ("Open Tender", ()))
        self.assertEqual(one("contractor_class", "Unemployed   Engineers"), ("Unemployed Engineers", ()))

    def test_bad_text_is_unknown(self):
        for value, reason in ((5, "not-text"), (True, "not-text"), ([], "not-text"), ("a" * 61, "too-long"), ("bad\x07text", "control-character")):
            for key in ("tender_type", "payment_mode", "contractor_class"):
                with self.subTest(key=key, value=value):
                    self.assertEqual(one(key, value), (None, ((key, reason),)))
        self.assertEqual(one("tender_type", "a" * 60), ("a" * 60, ()))
        self.assertEqual(one("tender_type", "a b " * 15 + "c"), (None, (("tender_type", "too-long"),)))  # 61 after collapsing

    def test_counts_as_ints_and_digit_strings(self):
        self.assertEqual(one("covers", 1), (1, ()))
        self.assertEqual(one("covers", "9"), (9, ()))
        self.assertEqual(one("work_days", 3650), (3650, ()))
        self.assertEqual(one("work_days", "1"), (1, ()))
        self.assertEqual(one("work_days", "090"), (90, ()))
        self.assertEqual(one("bid_validity_days", "3650"), (3650, ()))

    def test_a_bool_is_refused(self):
        for key in ("covers", "work_days", "bid_validity_days"):
            for value in (True, False):
                with self.subTest(key=key, value=value):
                    self.assertEqual(one(key, value), (None, ((key, "malformed"),)))

    def test_malformed_counts(self):
        for value in (0, "0", -1, "-1", "+5", 10, "10", 3651, "3651", 1.0, 2.5, "1.5", "90 days", " 90", "9 0", "٣", "1e2", [], {}):
            with self.subTest(value=value):
                self.assertEqual(one("covers", value)[1], (("covers", "malformed"),) if value not in (3651, "3651") else (("covers", "malformed"),))
                self.assertEqual(one("covers", value)[0], None)
        for value in (0, "0", -1, "-1", "+5", 3651, "3651", 10 ** 30, "9" * 30, 90.0, "1.5", "90 days", " 90", "9 0", "٩٠", [], {}):
            for key in ("work_days", "bid_validity_days"):
                with self.subTest(key=key, value=value):
                    self.assertEqual(one(key, value), (None, ((key, "malformed"),)))

    def test_corrigenda(self):
        self.assertEqual(got(body(corrigenda=[]))[0]["corrigenda"], 0)
        self.assertEqual(got(body(corrigenda=[1, "x", None]))[0]["corrigenda"], 3)  # nothing inside is read
        self.assertEqual(got(body(corrigenda=[0] * 999))[0]["corrigenda"], 999)
        self.assertEqual(got(body(corrigenda=[0] * 1000)), (NONE, (("corrigenda", "too-many"),)))
        for value in ("x", 5, {}, True, {"a": 1}):
            with self.subTest(value=value):
                self.assertEqual(got(body(corrigenda=value)), (NONE, (("corrigenda", "not-list"),)))
        self.assertEqual(got(body(corrigenda=None)), (NONE, ()))
        self.assertEqual(got(body()), (NONE, ()))

    def test_missing_sections_are_none_and_not_unknown(self):
        raw = body(**UP, drop=("tenderBasicDetails",))
        self.assertEqual(got(raw), (NONE | {"work_days": 90, "bid_validity_days": 90, "contractor_class": "OTHERS", "corrigenda": 0}, ()))
        raw = body(**UP, drop=("tenderCorrigendums",))
        self.assertEqual(got(raw), (NONE | {"tender_type": "Open Tender", "covers": 2, "payment_mode": "Offline", "work_days": 90,
                                            "bid_validity_days": 90, "contractor_class": "OTHERS"}, ()))
        raw = body(basic={"tenderType": "Open Tender"}, work={"tenderClass": "Class-V"}, drop=("tenderCorrigendums",))
        self.assertEqual(got(raw), (NONE | {"tender_type": "Open Tender", "contractor_class": "Class-V"}, ()))
        self.assertEqual(got(body(drop=("tenderBasicDetails", "tenderCorrigendums"))), (NONE, ()))

    def test_no_personal_key_is_read(self):
        raw = body(**(UP | {"basic": UP["basic"] | {"inviting": PRIVATE[0]}, "work": UP["work"] | {"prebidMeetingPlace": PRIVATE[2], "preQualDetails": PRIVATE[3]}}))
        r = w.row(raw)
        self.assertIn(PRIVATE[0].encode(), raw)  # the fixture does print them
        text = json.dumps(r.to_dict())
        for word in PRIVATE:
            self.assertNotIn(word, text)
        self.assertEqual(r.unknown, ())


class Store(s.Offline):
    T = "2026-12-01T10:00:00Z"
    FULL = dict(basic={"tenderType": "Open Tender", "noOfCovers": 2, "paymentMode": "Offline"},
                work={"periodOfWork": "90", "bidValidity": 60, "tenderClass": "Class-V", "preBidMeetingDate": "22-Dec-2026 11:00 AM"},
                corrigenda=[{}, {}])

    def put(self, raw=None):
        return st.put({}, w.read(body(**self.FULL) if raw is None else raw), self.T)

    def detail(self, store):
        return store[l2.TENANT][l2.tender_id(1)]["fields"]["detail"]

    def test_round_trip(self):
        store = self.put()
        self.assertEqual({k: self.detail(store)[k] for k in TERMS},
                         {"tender_type": "Open Tender", "covers": 2, "payment_mode": "Offline", "work_days": 90, "bid_validity_days": 60,
                          "contractor_class": "Class-V", "prebid_meeting": "2026-12-22T05:30:00Z", "corrigenda": 2})
        st.save(self.dir / "store.json", "store", store)
        self.assertEqual(st.load(self.dir / "store.json", "store"), store)
        self.assertEqual(st.TERMS, TERMS)
        self.assertEqual(st.FIELDS[-8:], TERMS)

    def test_zero_corrigenda_and_the_limit_values_are_stored_and_load(self):
        for key, value in (("corrigenda", 0), ("corrigenda", 999), ("covers", 9), ("covers", 1), ("work_days", 3650), ("bid_validity_days", 1),
                           ("tender_type", "a" * 60)):
            with self.subTest(key=key, value=value):
                store = self.put()
                self.detail(store)[key] = value
                st.save(self.dir / "ok.json", "store", store)
                self.assertEqual(st.load(self.dir / "ok.json", "store"), store)

    def test_a_bad_stored_value_is_corrupt(self):
        bad = {"covers": [True, False, 0, 10, -1, "2", 2.0, None],
               "work_days": [True, 0, 3651, "90", -1, 90.0, None], "bid_validity_days": [True, 0, 3651, "90", -1, None],
               "prebid_meeting": ["2026-12-22 05:30", "22-Dec-2026 11:00 AM", 5, "", None, "2026-12-22T05:30:00"],
               "corrigenda": [-1, 1000, True, "1", 1.0, None],
               "tender_type": ["Open  Tender", "x" * 61, "", " Open", "Open ", "bad\x07", 5, None],
               "payment_mode": ["Off  line", "x" * 61, "", 5, None],
               "contractor_class": ["Class  V", "x" * 61, "bad\x07", "", 5, None]}
        for key, values in bad.items():
            for value in values:
                with self.subTest(key=key, value=value):
                    store = self.put()
                    self.detail(store)[key] = value
                    st.save(self.dir / "bad.json", "store", store)
                    with self.assertRaises(st.Corrupt):
                        st.load(self.dir / "bad.json", "store")

    def test_an_entry_written_before_l10_35_loads(self):
        store = self.put()
        for key in TERMS:
            self.detail(store).pop(key)
        self.detail(store)["detail_version"] = 3
        st.save(self.dir / "old.json", "store", store)
        self.assertEqual(st.load(self.dir / "old.json", "store"), store)


class SecondRead(s.Offline):
    T1, T2 = "2026-12-01T10:00:00Z", "2026-12-15T10:00:00Z"
    RAW = body(**UP)

    def old_store(self, raw, version):
        store = st.put({}, w.read(raw), self.T1)
        fields = store[l2.TENANT][l2.tender_id(1)]["fields"]["detail"]
        for key in TERMS + (st.CLASSIFICATION if version < 3 else ()) + (st.DOCUMENTS if version < 2 else ()):
            fields.pop(key, None)
        fields["detail_version"] = version
        return store

    def check(self, version):
        old = self.old_store(self.RAW, version)
        new = st.put(old, w.read(self.RAW), self.T2)
        before, after = old[l2.TENANT][l2.tender_id(1)], new[l2.TENANT][l2.tender_id(1)]
        self.assertEqual((after["previous"], after["last_changed"], after["first_seen"]),
                         (before["previous"], before["last_changed"], before["first_seen"]))
        detail = after["fields"]["detail"]
        self.assertEqual((detail["detail_version"], detail["tender_type"], detail["covers"], detail["corrigenda"]), (4, "Open Tender", 2, 0))
        self.assertEqual(after["last_seen"], self.T2)

    def test_a_version_three_detail_gaining_only_the_terms_is_not_a_change(self):
        self.check(3)

    def test_a_version_two_detail_still_keeps_its_history(self):
        self.check(2)

    def test_a_version_one_detail_still_keeps_its_history(self):
        self.check(1)

    def test_the_same_with_a_changed_title_is_a_change(self):
        old = self.old_store(self.RAW, 3)
        doc = json.loads(self.RAW)
        doc["tenderDetails"]["tenderTitle"] = "Resurfacing of Lakeview Link Road Section 1, revised"
        new = st.put(old, w.read(l2.encode(doc)), self.T2)
        before, after = old[l2.TENANT][l2.tender_id(1)], new[l2.TENANT][l2.tender_id(1)]
        self.assertEqual(after["previous"], before["previous"] + [before["digest"]["detail"]])
        self.assertEqual(after["last_changed"], self.T2)

    def test_a_later_change_of_a_term_is_a_change(self):
        first = st.put({}, w.read(body(**UP)), self.T1)
        up = dict(UP, work=UP["work"] | {"bidValidity": 60})
        second = st.put(first, w.read(body(**up)), self.T2)
        self.assertEqual(second[l2.TENANT][l2.tender_id(1)]["last_changed"], self.T2)

    def test_a_version_four_detail_is_not_asked_again(self):
        entry = st.put({}, w.read(self.RAW), self.T1)[l2.TENANT][l2.tender_id(1)]
        self.assertEqual(entry["fields"]["detail"]["detail_version"], g.DETAIL_VERSION)


NOTE = ex.TERMS_NOTE
UP_STORED = {"tender_type": "Open Tender", "covers": 2, "payment_mode": "Offline", "work_days": 90, "bid_validity_days": 90,
             "contractor_class": "OTHERS", "corrigenda": 0}


def lot(**stored):
    entry = f.entry(f.fields(100001), f.detail(100001, **stored))
    return ex.to_tender("demo", "https://eproc.example.gov.in", f.A, entry)["lots"][0]


def note(**stored):
    found = [n for n in lot(**stored)["notes"] if n.startswith("Terms as published")]
    assert len(found) <= 1
    return found[0] if found else None


class Export(f.Offline):
    def test_the_exact_note_for_the_up_example(self):
        self.assertEqual(note(**UP_STORED),
                         "Terms as published on the portal: Open Tender; 2 covers; Offline payment of fees; work period 90 days; bid validity 90 days.")
        self.assertEqual(NOTE, "Terms as published on the portal: {}.")

    def test_singulars(self):
        self.assertEqual(note(covers=1, work_days=1, bid_validity_days=1, corrigenda=1),
                         "Terms as published on the portal: 1 cover; work period 1 day; bid validity 1 day; 1 corrigendum issued.")

    def test_the_hidden_classes(self):
        for value in ("OTHERS", "Others", "others", "Other", "GENERAL", "General", "All", "all"):
            with self.subTest(value=value):
                self.assertIsNone(note(contractor_class=value))
                self.assertEqual(note(tender_type="Open Tender", contractor_class=value), "Terms as published on the portal: Open Tender.")

    def test_a_class_shown(self):
        self.assertEqual(note(contractor_class="Class-V"), "Terms as published on the portal: contractor class Class-V.")
        self.assertEqual(note(contractor_class="Unemployed Engineers", covers=2),
                         "Terms as published on the portal: 2 covers; contractor class Unemployed Engineers.")

    def test_the_prebid_meeting_in_ist(self):
        for stamp, want in (("2026-12-22T05:30:00Z", "22 Dec 2026, 11:00 AM IST"), ("2026-12-22T18:29:00Z", "22 Dec 2026, 11:59 PM IST"),
                            ("2026-12-22T18:30:00Z", "23 Dec 2026, 12:00 AM IST"), ("2026-12-22T06:30:00Z", "22 Dec 2026, 12:00 PM IST"),
                            ("2026-01-05T03:35:00Z", "5 Jan 2026, 9:05 AM IST")):
            with self.subTest(stamp=stamp):
                self.assertEqual(note(prebid_meeting=stamp), f"Terms as published on the portal: pre-bid meeting {want}.")

    def test_corrigenda(self):
        self.assertIsNone(note(corrigenda=0))
        self.assertEqual(note(corrigenda=1), "Terms as published on the portal: 1 corrigendum issued.")
        self.assertEqual(note(corrigenda=3), "Terms as published on the portal: 3 corrigenda issued.")

    def test_every_part_in_order(self):
        self.assertEqual(note(tender_type="Limited", covers=2, payment_mode="Online", work_days=120, bid_validity_days=60,
                              contractor_class="Class-V", prebid_meeting="2026-12-22T05:30:00Z", corrigenda=2),
                         "Terms as published on the portal: Limited; 2 covers; Online payment of fees; work period 120 days; bid validity 60 days; "
                         "contractor class Class-V; pre-bid meeting 22 Dec 2026, 11:00 AM IST; 2 corrigenda issued.")

    def test_work_period_and_bid_validity_are_not_swapped(self):
        self.assertEqual(note(work_days=15, bid_validity_days=90), "Terms as published on the portal: work period 15 days; bid validity 90 days.")

    def test_no_terms_no_note(self):
        self.assertIsNone(note())
        self.assertEqual(lot(), lot(corrigenda=0, contractor_class="OTHERS"))

    def test_the_terms_note_comes_before_the_documents_note_which_stays_last(self):
        docs = [["NIT", "NIT", "Tendernotice_1.pdf", 5182.75]]
        notes = lot(**UP_STORED, documents=docs, detail_version=4, estimate=100, fee=50)["notes"]
        self.assertEqual(notes[0], ex.NOTE.format(f.A))
        kinds = [n.split(":")[0] for n in notes]
        self.assertTrue(notes[-1].startswith("Documents published"), notes[-1])
        self.assertTrue(notes[-2].startswith("Terms as published"), notes[-2])
        self.assertEqual(notes[-4:-2], [ex.ESTIMATE_NOTE, ex.FEES_NOTE.format("Tender fee ₹50")])
        self.assertEqual(sum(k == "Terms as published on the portal" for k in kinds), 1)

    def test_the_export_json_carries_the_note_and_nothing_private(self):
        data = f.store()
        raw = body(**(UP | {"work": UP["work"] | {"preBidMeetingDate": "22-Dec-2026 11:00 AM"}}))
        stored = st.put({}, w.read(raw), f.STAMP)[l2.TENANT][l2.tender_id(1)]["fields"]["detail"]
        data["demo"][f.A]["fields"]["detail"] = f.detail(100001, **{k: v for k, v in stored.items() if k in st.FIELDS and k not in f.fields(100001)})
        state = f.write_state(self.dir / "s", data)
        (self.dir / "e").mkdir()
        ex.export(state, self.dir / "e", f.NOW)
        out = (self.dir / "e" / json.loads((self.dir / "e" / "current.json").read_text())["file"]).read_text()
        self.assertIn("Terms as published on the portal: Open Tender; 2 covers; Offline payment of fees; work period 90 days; "
                      "bid validity 90 days; pre-bid meeting 22 Dec 2026, 11:00 AM IST.", out)
        for word in PRIVATE:
            self.assertNotIn(word, out)
