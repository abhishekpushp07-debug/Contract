"""L10.31 The portal's own classification (tender category, product category, form of contract) that a GePNIC tender
detail prints, stored with the detail, a second read of the details stored at version 2, and the category an export
takes from it when the title names nothing. Synthetic values only; every test is offline (the tripwire in the support
modules proves it)."""
import json

import _l02_support as l2
import _l03_support as s
import _l04_support as f
import test_l10_12_worksite as w
from live import gepnic as g
from live import gepnic_export as ex
from live import gepnic_store as st

CLASS = ("tender_category", "product_category", "contract_form")


def body(category=l2.DROP, product=l2.DROP, form=l2.DROP, basic=True, work=True, n=1):
    """home/tender-details with the three values set (l2.DROP removes the key; basic/work False remove the section)."""
    doc = json.loads(l2.detail(n))
    info = doc["tenderOtherInfo"]
    for section, drop, values in (("tenderBasicDetails", not basic, {"tenderCategory": category, "formOfContract": form}),
                                  ("tenderWorkItemDetails", not work, {"productCategory": product})):
        if drop:
            info.pop(section)
        else:
            info[section] = {k: v for k, v in (info[section] | values).items() if v is not l2.DROP}
    if category is l2.DROP and basic:
        info["tenderBasicDetails"].pop("tenderCategory", None)
    return l2.encode(doc)


def got(raw):
    r = w.row(raw)
    return {k: getattr(r, k) for k in CLASS}, r.unknown


class Read(s.Offline):
    def test_all_three_are_read(self):
        self.assertEqual(got(body("Services", "Miscellaneous Services", "Percentage")),
                         ({"tender_category": "Services", "product_category": "Miscellaneous Services",
                           "contract_form": "Percentage"}, ()))
        self.assertEqual(w.row(body("Works")).detail_version, 4)  # L10.35: 4
        self.assertEqual(g.DETAIL_VERSION, 4)

    def test_the_category_is_stripped_and_exact(self):
        self.assertEqual(got(body(" Goods "))[0]["tender_category"], "Goods")
        for value in ("Work", "goods", "WORKS", "Works and Goods", "Services."):
            with self.subTest(value=value):
                self.assertEqual(got(body(value)), ({"tender_category": None, "product_category": None, "contract_form": None},
                                                    (("tender_category", "malformed"),)))
        for value in (5, True, ["Works"], {}):
            with self.subTest(value=value):
                self.assertEqual(got(body(value))[1], (("tender_category", "not-text"),))

    def test_blank_none_and_absent_values_are_none_and_not_unknown(self):
        for value in ("", "   ", "NA", "N/A", "-", "None", None, l2.DROP):
            with self.subTest(value=value):
                self.assertEqual(got(body(value, value, value)),
                                 ({"tender_category": None, "product_category": None, "contract_form": None}, ()))

    def test_text_values_are_collapsed(self):
        self.assertEqual(got(body("Works", "  Civil\tWorks -   Roads ", " Item \n Rate "))[0],
                         {"tender_category": "Works", "product_category": "Civil Works - Roads", "contract_form": "Item Rate"})

    def test_a_bad_product_or_form_is_unknown(self):
        for value, reason in ((5, "not-text"), (True, "not-text"), ([], "not-text"), ("a" * 81, "too-long"),
                              ("bad\x07text", "control-character")):
            with self.subTest(value=value):
                self.assertEqual(got(body("Works", value, value)),
                                 ({"tender_category": "Works", "product_category": None, "contract_form": None},
                                  (("product_category", reason), ("contract_form", reason))))

    def test_the_limit_is_eighty_characters(self):
        self.assertEqual(g.CLASS_LIMIT, 80)
        self.assertEqual(got(body("Works", "a" * 80, "b" * 80))[1], ())
        self.assertEqual(got(body("Works", "a b " * 26 + "c"))[1], (("product_category", "too-long"),))  # 79 + collapsed

    def test_missing_sections_are_none_and_not_unknown(self):
        none = {"tender_category": None, "product_category": None, "contract_form": None}
        self.assertEqual(got(body(basic=False)), (none, ()))
        self.assertEqual(got(body(work=False, category="Goods", form="Supply")),
                         ({"tender_category": "Goods", "product_category": None, "contract_form": "Supply"}, ()))
        self.assertEqual(got(body(basic=False, product="Civil Works"))[0]["product_category"], "Civil Works")


class Store(s.Offline):
    T = "2026-12-01T10:00:00Z"

    def put(self, raw):
        return st.put({}, w.read(raw), self.T)

    def test_round_trip(self):
        store = self.put(body("Works", "Civil Works - Roads", "Item Rate"))
        fields = store[l2.TENANT][l2.tender_id(1)]["fields"]["detail"]
        self.assertEqual({k: fields[k] for k in CLASS}, {"tender_category": "Works", "product_category": "Civil Works - Roads",
                                                         "contract_form": "Item Rate"})
        st.save(self.dir / "store.json", "store", store)
        self.assertEqual(st.load(self.dir / "store.json", "store"), store)
        self.assertEqual(st.CLASSIFICATION, CLASS)

    def test_a_bad_stored_value_is_corrupt(self):
        bad = {"tender_category": ["Work", "goods", "", None, 5, "Works "],
               "product_category": ["x" * 81, "two  spaces", "bad\x07", "", 5, " lead", None],
               "contract_form": ["x" * 81, "two  spaces", "bad\x07", "", 5, "trail ", None]}
        for key, values in bad.items():
            for value in values:
                with self.subTest(key=key, value=value):
                    store = self.put(body("Works", "Civil Works", "Item Rate"))
                    store[l2.TENANT][l2.tender_id(1)]["fields"]["detail"][key] = value
                    st.save(self.dir / "bad.json", "store", store)
                    with self.assertRaises(st.Corrupt):
                        st.load(self.dir / "bad.json", "store")

    def test_the_limit_value_is_stored_and_loads(self):
        store = self.put(body("Works", "a" * 80, "b" * 80))
        st.save(self.dir / "ok.json", "store", store)
        self.assertEqual(st.load(self.dir / "ok.json", "store"), store)

    def test_an_entry_written_before_l10_31_loads(self):
        store = self.put(body("Works", "Civil Works", "Item Rate"))
        fields = store[l2.TENANT][l2.tender_id(1)]["fields"]["detail"]
        for key in CLASS:
            fields.pop(key)
        fields["detail_version"] = 2
        st.save(self.dir / "old.json", "store", store)
        self.assertEqual(st.load(self.dir / "old.json", "store"), store)


class SecondRead(s.Offline):
    T1, T2 = "2026-12-01T10:00:00Z", "2026-12-15T10:00:00Z"

    def old_store(self, raw):
        store = st.put({}, w.read(raw), self.T1)
        fields = store[l2.TENANT][l2.tender_id(1)]["fields"]["detail"]
        for key in CLASS:
            fields.pop(key, None)
        fields["detail_version"] = 2
        return store

    def test_a_version_two_detail_gaining_only_the_new_fields_is_not_a_change(self):
        old = self.old_store(body("Works", "Civil Works", "Item Rate"))
        raw = body("Works", "Civil Works", "Item Rate")
        new = st.put(old, w.read(raw), self.T2)
        before, after = old[l2.TENANT][l2.tender_id(1)], new[l2.TENANT][l2.tender_id(1)]
        self.assertEqual((after["previous"], after["last_changed"], after["first_seen"]),
                         (before["previous"], before["last_changed"], before["first_seen"]))
        detail = after["fields"]["detail"]
        self.assertEqual((detail["detail_version"], detail["tender_category"]), (4, "Works"))  # L10.35: the reader is at version 4
        self.assertEqual(after["last_seen"], self.T2)

    def test_the_same_with_a_changed_title_is_a_change(self):
        old = self.old_store(body("Works", "Civil Works", "Item Rate"))
        doc = json.loads(body("Works", "Civil Works", "Item Rate"))
        doc["tenderDetails"]["tenderTitle"] = "Resurfacing of Lakeview Link Road Section 1, revised"
        new = st.put(old, w.read(l2.encode(doc)), self.T2)
        before, after = old[l2.TENANT][l2.tender_id(1)], new[l2.TENANT][l2.tender_id(1)]
        self.assertEqual(after["previous"], before["previous"] + [before["digest"]["detail"]])
        self.assertEqual(after["last_changed"], self.T2)

    def test_a_later_change_of_a_classification_field_is_a_change(self):
        first = st.put({}, w.read(body("Works", "Civil Works")), self.T1)
        second = st.put(first, w.read(body("Works", "Electrical Works")), self.T2)
        self.assertEqual(second[l2.TENANT][l2.tender_id(1)]["last_changed"], self.T2)


def category(title, **detail):
    stored = None if detail is None else f.detail(100001, title=title, **detail)
    entry = f.entry(f.fields(100001, title=title), stored)
    return ex.to_tender("demo", "https://eproc.example.gov.in", f.A, entry)["category"]


def by(tender_category=None, product=None, form=None):
    return {k: v for k, v in zip(CLASS, (tender_category, product, form)) if v is not None}


NOTHING = "18/2026-27 (2nd Call)"


class Export(f.Offline):
    def test_the_title_wins(self):
        self.assertEqual(category("Construction of CC road at Ward 5", **by("Services", "Miscellaneous Services")), "Road works")
        self.assertEqual(category("Supply of laptops for district offices", **by("Works", "Civil Works")), "Goods supply")

    def test_auction_beats_goods_and_works(self):
        for kw in (by("Goods", "Sale of Open Plot", "Tender cum Auction"), by("Goods", "Sale of Open Plot"),
                   by("Goods", None, "Tender cum Auction"), by("Works", "Electrical Works", "Tender cum Auction"),
                   by("Services", "Miscellaneous Services", "Tender cum Auction")):
            with self.subTest(kw=kw):
                self.assertEqual(category(NOTHING, **kw), "Auction and fee collection")

    def test_goods(self):
        self.assertEqual(category(NOTHING, **by("Goods", "Machinery and Machining Tools", "Supply")), "Goods supply")
        self.assertEqual(category(NOTHING, **by("Goods")), "Goods supply")

    def test_works(self):
        for product, want in (("Electrical Works", "Electrical works"), ("Solar Street Lights", "Electrical works"),
                              ("Civil Works - Roads", "Road works"), ("Civil Works - Bridges", ex.OTHER_WORKS),
                              ("Water Supply Works", "Water systems"), ("Miscellaneous Works", ex.OTHER_WORKS),
                              (None, ex.OTHER_WORKS)):
            with self.subTest(product=product):
                self.assertEqual(category(NOTHING, **by("Works", product)), want)

    def test_electrical_beats_roads_and_water(self):
        self.assertEqual(category(NOTHING, **by("Works", "Electrical Works - Water pumps")), "Electrical works")

    def test_services(self):
        self.assertEqual(category(NOTHING, **by("Services", "Support/Maintenance Service")), "Repair and maintenance")
        self.assertEqual(category(NOTHING, **by("Services", "Miscellaneous Services", "Percentage")), "Other services")
        self.assertEqual(category(NOTHING, **by("Services")), "Other services")
        self.assertEqual((ex.OTHER_WORKS, ex.OTHER_SERVICES), ("Other works", "Other services"))

    def test_a_services_product_that_names_works_stays_a_service(self):
        self.assertEqual(category(NOTHING, **by("Services", "Electrical Works")), "Other services")

    def test_no_detail_or_no_fields_stays_other(self):
        self.assertEqual(category(NOTHING), ex.OTHER)
        self.assertEqual(category(NOTHING, **by(None, "Civil Works - Roads", "Item Rate")), ex.OTHER)
        entry = f.entry(f.fields(100001, title=NOTHING))
        self.assertEqual(ex.to_tender("demo", "https://eproc.example.gov.in", f.A, entry)["category"], ex.OTHER)
        self.assertIsNone(ex.classify({}))

    def test_stored_case_does_not_matter(self):
        self.assertEqual(category(NOTHING, **by("Works", "CIVIL WORKS - ROADS")), "Road works")
        self.assertEqual(category(NOTHING, **by("Goods", None, "TENDER CUM auction")), "Auction and fee collection")
        self.assertEqual(category(NOTHING, **by("Works", "solar Street Lights")), "Electrical works")
        self.assertEqual(category(NOTHING, **by("Services", "support/maintenance SERVICE")), "Repair and maintenance")

    def test_the_ndmc_example(self):
        self.assertEqual(category("18/2026-27 (2nd Call)", **by("Services", "Miscellaneous Services", "Percentage")), "Other services")

    def test_a_classified_row_carries_no_note_for_it(self):
        def lot(**kw):
            entry = f.entry(f.fields(100001, title=NOTHING), f.detail(100001, title=NOTHING, **kw))
            return ex.to_tender("demo", "https://eproc.example.gov.in", f.A, entry)["lots"][0]
        self.assertEqual(lot(**by("Services", "Miscellaneous Services")), lot())
