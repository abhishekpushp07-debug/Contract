"""A printed buyer number may recur across tender years and bid rounds."""
import unittest

from identity.fixtures import delivery
from lots import scope
from manifest import discover
from manifest.fixtures import BASE, REF, detail, invitation, listing, notice, page, review


YEAR = ("Financial Year", "2026-27")
ROUND = ("Round", "02")


def _invitation(**facts):
    panel = invitation()
    panel["delivery"] = delivery(title="Harbour lights", reference=REF, **facts)
    panel["events"][0]["scope"] = scope(panel["delivery"])
    return panel


def _listing(columns, *entries):
    titles = ["Reference", "Title", *columns, "Lot", "Documents"]
    header = "".join(f"<th>{label}</th>" for label in titles)
    rows = []
    for ref, qualifiers, lot, filename, *extra in entries:
        label, title = extra or ("NIT", "Harbour lights")
        values = [ref, title, *qualifiers, lot, f'<a href="{filename}">{label}</a>']
        row = "".join(f"<td>{value}</td>" for value in values)
        rows.append(f"<tr>{row}</tr>")
    return page(f"<table><tr>{header}</tr>{''.join(rows)}</table>", "index.html", "listing")


def _sources(*fields):
    return dict(
        listings=[_listing([name for name, _ in fields],
                           (REF, [value for _, value in fields], "Group 1", "notice.pdf"))],
        details=[detail(*fields, ("BOQ", "Group 1 | url=" + BASE + "rates.xls"))],
        notices=[notice(*(f"{name}: {value}" for name, value in fields),
                        "Group 1 | Paragraph 2 | Drawing")],
    )


class InvitationScope(unittest.TestCase):
    def test_matching_qualifiers(self):
        for expected, fields in ((dict(financial_year="2026-27"), [YEAR]),
                                 (dict(round="02"), [ROUND]),
                                 (dict(round="02", financial_year="2026-27"), [ROUND, YEAR])):
            with self.subTest(expected=expected):
                panel = dict(invitation=_invitation(**expected), **_sources(*fields))
                result = discover(panel)
                self.assertEqual(result["qualifiers"], expected)
                self.assertEqual([d["role"] for d in result["documents"]], ["nit", "boq", "drawing"])
                for src in result["sources"].values():
                    self.assertEqual(src["qualifiers"], expected)
                location = result["documents"][2]["references"][0]["evidence"]
                self.assertEqual(location["line"], len(fields) + 3)

    def test_explicit_year_mismatch(self):
        panel = dict(invitation=_invitation(financial_year=YEAR[1]),
                     listings=[_listing(["Financial Year"],
                                        (REF, ["2025-26"], "Group 1", "previous.pdf"))])
        with self.assertRaisesRegex(ValueError, "invitation qualifiers"):
            discover(panel)

    def test_partial_extra_or_conflicting_scope(self):
        for inputs in ([], [YEAR], [ROUND], [YEAR, ("Call No.", "2")],
                       [("FY", "2025-26"), ROUND], [YEAR, ("Round", "")]):
            for family, panels in _sources(*inputs).items():
                with self.subTest(family=family, fields=inputs):
                    parent = _invitation(financial_year=YEAR[1], round=ROUND[1])
                    with self.assertRaisesRegex(ValueError, "invitation qualifiers"):
                        discover(dict(invitation=parent, **{family: panels}))
        for family, panels in _sources(YEAR).items():
            with self.subTest(family=family), self.assertRaisesRegex(ValueError, "qualifiers"):
                discover(dict(invitation=invitation(), **{family: panels}))

    def test_duplicate_qualifiers(self):
        for family, panels in _sources(YEAR, ("FY", YEAR[1])).items():
            with self.subTest(family=family), self.assertRaisesRegex(ValueError, "Repeated"):
                discover(dict(invitation=_invitation(financial_year=YEAR[1]), **{family: panels}))

    def test_repeated_ids_in_listing(self):
        columns = ["Financial Year"]
        first = (REF, [YEAR[1]], "Group 1", "first.pdf")
        next_lot = (REF, [YEAR[1]], "Group 2", "next.pdf")
        old = (REF, ["2025-26"], "Group 2", "early.pdf")
        parent = _invitation(financial_year=YEAR[1])
        for rows in ((first, old), (old, first)):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                discover(dict(invitation=parent, listings=[_listing(columns, *rows)]), select="1")
        page = _listing(columns, first, next_lot, ("OTHER", ["2025-26"], "Group 1", "other.pdf"))
        result = discover(dict(invitation=parent, listings=[page]))
        self.assertEqual([d["lot"] for d in result["documents"]], ["1", "2"])
        duplicate = discover(dict(invitation=parent, listings=[_listing(columns, first, first)]))
        doc, = duplicate["documents"]
        self.assertEqual([r["evidence"]["cell"]["row"] for r in doc["references"]], [2, 3])

    def test_multiple_files_for_the_same_lot(self):
        columns = ["Financial Year", "Round"]
        parent = _invitation(financial_year=YEAR[1], round=ROUND[1])
        first = (REF, [YEAR[1], ROUND[1]], "Group 1", "plan.pdf", "Drawing 4", "Harbour lights")
        second = (REF, [YEAR[1], ROUND[1]], "Group 1", "bid.pdf", "Form 3", "Harbour lights")
        result = discover(dict(invitation=parent, listings=[_listing(columns, first, second)]))
        docs = result["documents"]
        self.assertEqual([d["role"] for d in docs], ["drawing", "form"])
        self.assertEqual([d["lot"] for d in docs], ["1", "1"])
        refs = [d["references"][0] for d in docs]
        self.assertEqual([r["filename"] for r in refs], ["plan.pdf", "bid.pdf"])
        self.assertNotEqual(refs[0]["reference_id"], refs[1]["reference_id"])
        self.assertEqual([(r["evidence"]["cell"]["row"], r["evidence"]["anchor"])
                          for r in refs], [(2, 1), (3, 2)])
        for changed in (["2025-26", ROUND[1]], [YEAR[1], "01"], [YEAR[1], ""]):
            conflict = (REF, changed, *second[2:])
            with self.subTest(changed=changed), self.assertRaisesRegex(ValueError, "qualifiers"):
                discover(dict(invitation=parent, listings=[_listing(columns, first, conflict)]))

    def test_repeated_rows_with_conflicting_identity(self):
        for columns, left, right, title in (
                ([], [], [], "Pier replacement"),
                (["Portal ID"], ["A-092"], ["A-093"], "Harbour lights")):
            page = _listing(columns, (REF, left, "Group 1", "a.pdf"),
                            (REF, right, "Group 1", "b.pdf", "BOQ", title))
            with self.subTest(columns=columns), self.assertRaisesRegex(ValueError, "Conflicting listing"):
                discover(dict(invitation=invitation(), listings=[page]))

    def test_detail_file_labels_are_not_scope_headings(self):
        parent = _invitation(financial_year=YEAR[1], round=ROUND[1])
        label = "Form for second round"
        descriptor = (label, "Group 1 | file=offer.pdf")
        panel = dict(invitation=parent, details=[detail(YEAR, ROUND, descriptor)])
        doc, = discover(panel)["documents"]
        self.assertEqual((doc["role"], doc["state"]), ("form", "expected_unlocated"))
        ref, = doc["references"]
        self.assertEqual((ref["label"], ref["filename"]), (label, "offer.pdf"))
        self.assertEqual(ref["evidence"]["cell"]["row"], 5)
        for scope_rows in ([YEAR], [YEAR, ("Round", "01")], [YEAR, ("Round", descriptor[1])]):
            panel["details"] = [detail(*scope_rows, descriptor)]
            with self.subTest(scope=scope_rows), self.assertRaisesRegex(ValueError, "qualifiers"):
                discover(panel)
        panel["details"] = [detail(YEAR, ROUND, (label, "Group 3 | file=offer.pdf"))]
        with self.assertRaisesRegex(ValueError, "printed lot"):
            discover(panel)

    def test_every_notice_page_checked(self):
        parent = _invitation(round=ROUND[1])
        for heading in ("Notice Inviting Tender", "Corrigendum", "Pre-bid responses"):
            header = f"{heading}\nTender ID: {REF}\n"
            first = header + "Round: 02\nGroup 1 | A | Drawing 1"
            for scope_line in ("Round: 01\n", ""):
                second = header + scope_line + "Group 1 | B | Drawing 2"
                with self.subTest(heading=heading, second=second), self.assertRaisesRegex(
                        ValueError, "invitation qualifiers"):
                    discover(dict(invitation=parent, notices=[page(first + "\f" + second)]))
            result = discover(dict(invitation=parent, notices=[page(first + "\f" + first)]))
            self.assertEqual(len(result["documents"]), 2)

    def test_founding_qualifiers_bind_lot_events_and_reviews(self):
        parent = _invitation(financial_year=YEAR[1])
        documents = [dict(id="rates", role="boq", lot="1", citation="Table, line 1",
                          access="official_link_only", url=BASE + "prices.xls")]
        parent["events"][0]["documents"] = documents
        result = discover(dict(invitation=parent))
        self.assertEqual(next(iter(result["sources"].values()))["qualifiers"], dict(financial_year=YEAR[1]))
        parent["delivery"] = delivery(reference=REF, financial_year="2025-26")
        with self.assertRaisesRegex(ValueError, "Different invitation scope"):
            discover(dict(invitation=parent))
        source = dict(invitation=invitation(), listings=[listing()])
        prior = review(discover(source)["documents"][0])
        current = dict(invitation=_invitation(financial_year=YEAR[1]), reviews=[prior],
                       listings=[_listing(["FY"], (REF, [YEAR[1]], "Group 1", "NIT.pdf"))])
        with self.assertRaisesRegex(ValueError, "Unbound"):
            discover(current)
