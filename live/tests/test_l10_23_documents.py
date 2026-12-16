"""L10.23 The documents (names, kinds, sizes) that a GePNIC tender detail lists, stored with the detail, the second read of
details stored by an older reader (DETAIL_VERSION), and the documents note of the export. Synthetic values only; every test is
offline (the tripwire in the support modules proves it)."""
import copy
import json

import _l02_support as l2
import _l03_support as s
import _l04_support as f
import test_l10_12_worksite as w
from live import gepnic as g
from live import gepnic_export as ex
from live import gepnic_store as st

NOTE = ("Documents published with this tender on the portal: {}. Download them from the tender's page on the portal.")
PRIVATE = ("signedBy", "signedDate", "docCode", "zipDocumentName", "SIGNER-PERSON", "2026-12-01 SIGNED", "CODE-77", "secret.zip")


def doc(description="NIT", name="Tendernotice_1.pdf", size="5182.75", **more):
    return {"description": description, "docSize": size, "documentName": name, "id": "DocId0001",
            "signedBy": "SIGNER-PERSON", "signedDate": "2026-12-01 SIGNED", "docCode": "CODE-77",
            "zipDocumentName": "secret.zip"} | more


def work(description="Item rate BoQ", name="BOQ_350600.xls", size="395.5", kind="BOQ", **more):
    return doc(description, name, size, documentType=kind, **more)


def body(nit=l2.DROP, items=l2.DROP, block=l2.DROP, n=1):
    raw = json.loads(l2.detail(n))
    info = raw["tenderOtherInfo"]
    for key, value in (("nitDocuments", nit), ("workItemDocuments", items), ("docDownBlock", block)):
        if value is l2.DROP:
            info.pop(key, None) if key != "nitDocuments" else None
        else:
            info[key] = value
    return l2.encode(raw)


def row(raw):
    return w.row(raw)


def docs(raw):
    return row(raw).documents


class Read(s.Offline):
    def test_both_lists_in_order_with_kinds_and_sizes(self):
        r = row(body([doc()], [work(), work("Terms", "terms.docx", "12", "Tender Documents"), work("x", "a.zip", "7", None)], block=True))
        self.assertEqual(r.documents, (("NIT", "NIT", "Tendernotice_1.pdf", 5182.75), ("BOQ", "Item rate BoQ", "BOQ_350600.xls", 395.5),
                                       ("Tender Documents", "Terms", "terms.docx", 12.0), ("Document", "x", "a.zip", 7.0)))
        self.assertEqual((r.documents_blocked, r.detail_version, r.unknown), (True, 4, ()))

    def test_the_cap_is_twenty_with_the_nit_first(self):
        r = row(body([doc(name=f"n{i}.pdf") for i in range(3)], [work(name=f"w{i}.xls") for i in range(30)]))
        self.assertEqual(len(r.documents), 20)
        self.assertEqual([d[2] for d in r.documents[:4]], ["n0.pdf", "n1.pdf", "n2.pdf", "w0.xls"])
        self.assertEqual(r.documents[-1][2], "w16.xls")
        self.assertEqual(len(docs(body([doc(name=f"n{i}.pdf") for i in range(25)], [work()]))), 20)

    def test_cutting_one_spacing_and_control_characters(self):
        r = row(body([doc("  a \t b\n\nc\x00d\x07  " + "z" * 200, "na\x1fme  x.pdf")]))
        kind, description, name, size = r.documents[0]
        self.assertEqual(name, "name x.pdf")
        self.assertEqual(description, ("a b cd " + "z" * 200)[:120].rstrip())
        self.assertEqual(len(description), 120)
        self.assertEqual(len(docs(body([doc(name="n" * 300 + ".pdf")]))[0][2]), 120)
        self.assertEqual(docs(body([], [work(kind="  T\x00ype  ")]))[0][0], "Type")

    def test_bad_sizes_leave_the_size_out_not_the_document(self):
        for value in ("abc", "", "-1", "nan", "inf", "1e999", "1_0", None, True, [], {}, -0.5, "1,5", "٣"):
            with self.subTest(size=value):
                r = row(body([doc(size=value)]))
                self.assertEqual(r.documents, (("NIT", "NIT", "Tendernotice_1.pdf", None),))
        for value, want in (("0", 0.0), (0, 0), ("12.5", 12.5), (3, 3), (2.5, 2.5), (" 7 ", 7.0)):
            with self.subTest(size=value):
                self.assertEqual(docs(body([doc(size=value)]))[0][3], want)

    def test_a_non_list_section_or_a_bad_entry_gives_no_documents(self):
        for value in (None, "x", 5, {}, {"a": 1}, True):
            with self.subTest(section=value):
                r = row(body(value, value))
                self.assertEqual((r.documents, r.documents_blocked, r.detail_version), (None, None, 4))
        r = row(body([None, "x", 5, [], {"description": "no name"}, {"documentName": 5}, {"documentName": "  "}, doc(name="ok.pdf")]))
        self.assertEqual([d[2] for d in r.documents], ["ok.pdf"])
        self.assertEqual(row(body(l2.DROP)).documents, None)

    def test_the_private_fields_are_nowhere_in_the_row_or_the_store(self):
        r = row(body([doc()], [work()]))
        text = json.dumps(r.to_dict())
        store = st.put({}, w.read(body([doc()], [work()])), "2026-12-01T10:00:00Z")
        for blob in (text, json.dumps(store)):
            for word in PRIVATE + ("DocId0001",):
                self.assertNotIn(word, blob)

    def test_the_block_flag_is_only_for_exactly_true(self):
        for value in (True,):
            self.assertIs(row(body(block=value)).documents_blocked, True)
        for value in (False, None, "True", "true", 1, "Yes", [True], 1.0):
            with self.subTest(value=value):
                self.assertIsNone(row(body(block=value)).documents_blocked)
        self.assertIsNone(row(body()).documents_blocked)


class Store(s.Offline):
    T = "2026-12-01T10:00:00Z"

    def put(self, raw):
        return st.put({}, w.read(raw), self.T)

    def test_round_trip_and_the_stored_shape(self):
        store = self.put(body([doc()], [work()], block=True))
        fields = store[l2.TENANT][l2.tender_id(1)]["fields"]["detail"]
        self.assertEqual(fields["documents"], [["NIT", "NIT", "Tendernotice_1.pdf", 5182.75], ["BOQ", "Item rate BoQ", "BOQ_350600.xls", 395.5]])
        self.assertEqual((fields["documents_blocked"], fields["detail_version"], fields["worksite_read"]), (True, 4, True))
        st.save(self.dir / "store.json", "store", store)
        self.assertEqual(st.load(self.dir / "store.json", "store"), store)
        plain = self.put(body())[l2.TENANT][l2.tender_id(1)]["fields"]["detail"]
        self.assertEqual((plain.get("documents", 0), plain.get("documents_blocked", 0), plain["detail_version"]), (0, 0, 4))

    def test_a_bad_stored_value_is_corrupt_not_reset(self):
        good = ["NIT", "NIT", "a.pdf", 1.5]
        bad = {"documents": ["x", [], {}, [good] * 21, [["NIT", "NIT", "a.pdf"]], [good + [1]], [["", "NIT", "a.pdf", 1]],
                             [["NIT", "NIT", "", 1]], [["NIT", "NIT", "a.pdf", -1]], [["NIT", "NIT", "a.pdf", True]],
                             [["NIT", "NIT", "a.pdf", "5"]], [["NIT", "NIT", "a.pdf", float("inf")]], [["NIT", 5, "a.pdf", 1]],
                             [["NIT", "two  spaces", "a.pdf", 1]], [["NIT", "NIT", "a.pdf\x07", 1]], [["NIT", "x" * 121, "a.pdf", 1]],
                             [["NIT", "NIT", "a.pdf", 1]] + [None], [("NIT", "NIT", "a.pdf", 1)] if False else "NIT"],
               "documents_blocked": [False, None, 1, "true"], "detail_version": [0, 5, True, "2", None, 2.0, -1]}
        for key, values in bad.items():
            for value in values:
                with self.subTest(key=key, value=value):
                    store = self.put(body([doc()]))
                    store[l2.TENANT][l2.tender_id(1)]["fields"]["detail"][key] = value
                    try:
                        st.save(self.dir / "bad.json", "store", store)
                    except (ValueError, TypeError):
                        continue  # not even serialisable (inf): refused as well
                    with self.assertRaises(st.Corrupt):
                        st.load(self.dir / "bad.json", "store")
        ok = self.put(body([doc()]))
        ok[l2.TENANT][l2.tender_id(1)]["fields"]["detail"]["documents"] = [["NIT", "", "a.pdf", None], good]
        st.save(self.dir / "ok.json", "store", ok)
        self.assertEqual(st.load(self.dir / "ok.json", "store"), ok)

    def test_a_version_one_detail_gaining_documents_is_not_a_change(self):
        old = self.put(body())
        entry = old[l2.TENANT][l2.tender_id(1)]
        for key in ("documents", "documents_blocked", "detail_version"):
            entry["fields"]["detail"].pop(key, None)
        raw = body([doc()])
        new = st.put(old, w.read(raw), "2026-12-15T10:00:00Z")[l2.TENANT][l2.tender_id(1)]
        self.assertEqual((new["previous"], new["last_changed"]), (entry["previous"], entry["last_changed"]))
        self.assertEqual(new["fields"]["detail"]["detail_version"], 4)  # L10.31: the reader's version was 3; 4 since L10.35
        again = st.put({l2.TENANT: {l2.tender_id(1): new}}, w.read(body([doc(name="b.pdf")])), "2026-12-16T10:00:00Z")
        self.assertEqual(len(again[l2.TENANT][l2.tender_id(1)]["previous"]), 1)


class Versions(w.Harness):
    """A detail stored with worksite_read only (version 1), version 2 (before L10.31) or none is read once more; version 4 is not (3 since L10.35 is read again as well)."""

    def entry(self, k, published="2027-01-10T05:30:00Z", detail=None, absent=None):
        extra = {"old": {}, "v1": {"worksite_read": True, "pincode": "400001"},
                 "v2": {"worksite_read": True, "detail_version": 2, "pincode": "400001"},  # L10.31: now older than the reader
                 "v3": {"worksite_read": True, "detail_version": 3, "pincode": "400001"},  # L10.35: now older than the reader
                 "v4": {"worksite_read": True, "detail_version": 4, "pincode": "400001"}}.get(detail)
        page = f.fields(100000 + k, work_item_id=l2.work_id(k), published=published, closing=self.CLOSE,
                        org_chain=[s.ORG, "North Circle", "Works Division"])
        stored = None if extra is None else f.detail(100000 + k, work_item_id=l2.work_id(k), closing=self.CLOSE, **extra)
        return f.entry(page, stored, seen="2027-01-14T08:00:00Z", absent=absent)

    def test_version_one_or_absent_are_candidates_after_the_rows_without_a_detail(self):
        self.setup_store({1: dict(detail="v1", published="2027-01-12T00:00:00Z"), 2: dict(published="2027-01-05T00:00:00Z"),
                          3: dict(detail="old", published="2027-01-03T00:00:00Z"), 4: dict(detail="v4"),
                          6: dict(detail="v2", published="2027-01-02T00:00:00Z"),
                          5: dict(published="2027-01-11T00:00:00Z")})
        r, fabric = self.go(10, budget=100)
        self.assertEqual(self.numbers(fabric)[:5], [5, 2, 1, 3, 6])  # L10.31: version 2 is read again, after the rest
        self.assertEqual(r.report["demo"]["backfilled"], 5)
        self.assertNotIn(4, self.numbers(fabric)[:5])

    def test_a_current_version_row_is_not_asked_and_a_second_read_stores_it(self):
        self.setup_store({1: dict(detail="v1"), 2: dict(detail="v4")})
        r, fabric = self.go(2)
        self.assertEqual(self.numbers(fabric), [1])
        self.assertEqual(self.stored()[l2.tender_id(1)]["fields"]["detail"]["detail_version"], 4)
        r, fabric = self.go(2, budget=4)
        self.assertEqual(self.numbers(fabric), [])

    def test_backfill_lists_by_version(self):
        self.setup_store({1: dict(detail="v1"), 2: dict(detail="v4"), 3: dict(detail="old"), 4: dict(detail="v2")})
        r = s.make_run(self.dir, self.portal(), s.Clock(), details=0)
        from live import gepnic_run as run
        self.assertEqual([t for t, _ in run._backfill(r, "demo", again=True)],
                         [l2.tender_id(1), l2.tender_id(3), l2.tender_id(4)])  # L10.31: v2 is listed too, in backfill order
        self.assertEqual(run._backfill(r, "demo"), [])


def lot(detail, origin="https://eproc.example.gov.in"):
    return ex.to_tender("demo", origin, f.A, f.entry(f.fields(100001), detail))["lots"][0]


class Export(f.Offline):
    D = [["NIT", "NIT", "Tendernotice_1.pdf", 5182.75], ["BOQ", "Item rate BoQ", "BOQ_350600.xls", 395.5]]

    def test_exact_note_for_two_documents(self):
        notes = lot(f.detail(100001, documents=self.D, detail_version=2))["notes"]
        self.assertEqual(notes[-1], NOTE.format("NIT (Tendernotice_1.pdf, PDF, 5.1 MB); Item rate BoQ (BOQ_350600.xls, XLS, 396 KB)"))
        self.assertEqual(notes[0], ex.NOTE.format(f.A))

    def test_edge_documents(self):
        d = [["Document", "", "noext", None], ["NIT", "Zip", "a.b.ZIP", 0], ["Other", "Big", "x.xlsx", 1024.0]]
        notes = lot(f.detail(100001, documents=d, detail_version=2))["notes"]
        self.assertEqual(notes[-1], NOTE.format("noext, size not stated; Zip (a.b.ZIP, ZIP, 0 KB); Big (x.xlsx, XLSX, 1.0 MB)"))

    def test_the_blocked_sentence_and_the_note_order(self):
        detail = f.detail(100001, documents=self.D[:1], documents_blocked=True, detail_version=2, estimate=100, fee=50)
        notes = lot(detail)["notes"]
        self.assertEqual(notes[-1], NOTE.format("NIT (Tendernotice_1.pdf, PDF, 5.1 MB)") + " The portal restricts downloading these documents.")
        self.assertEqual(notes[-3:-1], [ex.ESTIMATE_NOTE, ex.FEES_NOTE.format("Tender fee ₹50")])

    def test_no_documents_no_note_and_identical_bytes(self):
        base = f.detail(100001, worksite_read=True)
        for extra in ({}, {"detail_version": 2}, {"detail_version": 2, "documents_blocked": True}):
            self.assertEqual(lot(base | extra), lot(base))
        self.assertFalse(any("Documents published" in n for n in lot(base)["notes"]))
        outs = []
        for name, extra in (("a", {}), ("b", {"detail_version": 2})):
            data = f.store()
            data["demo"][f.A]["fields"]["detail"] |= extra
            state = f.write_state(self.dir / f"s{name}", data)
            (self.dir / f"e{name}").mkdir()
            ex.export(state, self.dir / f"e{name}", f.NOW)
            outs.append((self.dir / f"e{name}" / json.loads((self.dir / f"e{name}" / "current.json").read_text())["file"]).read_bytes())
        self.assertEqual(outs[0], outs[1])

    def test_the_export_json_never_holds_the_private_fields(self):
        data = f.store()
        raw = body([doc()], [work()])
        stored = st.put({}, w.read(raw), f.STAMP)[l2.TENANT][l2.tender_id(1)]["fields"]["detail"]
        data["demo"][f.A]["fields"]["detail"] = f.detail(100001, **{k: v for k, v in stored.items() if k in st.FIELDS and k not in f.fields(100001)})
        state = f.write_state(self.dir / "s", data)
        (self.dir / "e").mkdir()
        ex.export(state, self.dir / "e", f.NOW)
        out = (self.dir / "e" / json.loads((self.dir / "e" / "current.json").read_text())["file"]).read_text()
        self.assertIn("Item rate BoQ (BOQ_350600.xls, XLS, 396 KB)", out)
        for word in PRIVATE + ("DocId0001",):
            self.assertNotIn(word, out)
