"""L06.01 Parse: the Bihar eproc2 listing page, organisation tree and tender list. Pure functions: a
refusal returns nothing and leaves its input untouched."""
import json

import _l06_support as f
from live import eproc2 as p

ROW1 = p.Row(900001, "DWD/DEMO/001/2026-27", "Supply of water pipeline fittings for Demo town", 2,
             1797309000000, 1798111800000, 3, False)
IDS = [900001, 900002, 900003, 900004, 900005, 900006, 900007, 900008]
NAMES = {1: ("Government of Bihar", 0), 2: ("Demo Water Department", 1), 3: ("Demo Roads Department", 1),
         4: ("Demo Roads Division North", 3), 6: ("Demo Health Department", 1)}


def reason(call, *args):
    try:
        call(*args)
    except p.Refused as refused:
        return refused.args[0]
    raise AssertionError("not refused")


class Fixed(f.Offline):
    """A fixed input and its exact output."""
    def test_the_fixture_tender_list_parses_to_exact_rows(self):
        rows, refused = p.tenders(f.TENDERS)
        self.assertEqual((refused, [r.id for r in rows]), ({}, IDS))
        self.assertEqual(rows[0], ROW1)  # the stray spaces of the title are collapsed
        self.assertEqual(rows[1], p.Row(900002, "DRD/DEMO/NIT-07/2026", "Construction of road at Demo Ward 4", 4,
                                        1797399000000, 1797933600000, 3, False))
        self.assertEqual([(r.id, r.cancelled, r.status) for r in rows[2:5]],
                         [(900003, True, 3), (900004, False, 3), (900005, False, 4)])

    def test_a_row_keeps_only_its_needed_fields_and_is_frozen(self):
        row, = p.tenders(f.dump([f.rows()[0]]))[0]
        self.assertEqual(sorted(row.__slots__), sorted(["id", "ref", "title", "dept", "published", "end",
                                                        "status", "cancelled"]))
        with self.assertRaises(AttributeError):
            row.id = 1

    def test_the_tree_parses_and_drops_every_contact_field(self):
        depts, lost = p.departments(f.DEPARTMENTS)
        self.assertEqual(lost, {})
        self.assertEqual(depts, NAMES)
        self.assertNotIn("x-contact", repr(depts))
        self.assertEqual(p.chain(depts, 4), ["Government of Bihar", "Demo Roads Department", "Demo Roads Division North"])
        self.assertEqual(p.chain(depts, 2), ["Government of Bihar", "Demo Water Department"])
        self.assertEqual(p.chain(depts, 1), ["Government of Bihar"])

    def test_the_listing_page_gives_its_token_and_organisation(self):
        html = f.LISTING.decode()
        self.assertEqual((p.token(html), p.org_id(html)), (f.TOKEN, "538"))


class Refusals(f.Offline):
    """A domain mutation is refused and changes nothing."""
    def test_a_duplicate_tender_id_refuses_the_whole_response(self):
        data = f.rows()
        data[3]["currenttenderid"] = data[0]["currenttenderid"]
        raw = f.dump(data)
        before = bytes(raw)
        self.assertEqual(reason(p.tenders, raw), "duplicate-id")
        self.assertEqual(raw, before)

    def test_a_duplicate_id_counts_even_when_one_of_the_rows_is_otherwise_malformed(self):
        data = f.rows()
        data[3]["currenttenderid"], data[3]["currentdescription"] = 900001, None
        self.assertEqual(reason(p.tenders, f.dump(data)), "duplicate-id")

    def test_one_malformed_row_is_refused_alone_and_counted(self):
        data = f.rows()
        data[4]["currentdescription"] = "   "
        rows, refused = p.tenders(f.dump(data))
        self.assertEqual(([r.id for r in rows], refused), ([i for i in IDS if i != 900005], {"bad-title": 1}))

    def test_each_wrong_field_is_refused_under_its_reason(self):
        cases = (
            ("bad-id", "currenttenderid", True), ("bad-id", "currenttenderid", 0), ("bad-id", "currenttenderid", -5),
            ("bad-id", "currenttenderid", "900001"), ("bad-id", "currenttenderid", 1.5), ("bad-id", "currenttenderid", None),
            ("bad-ref", "currenttenderrefno", 7), ("bad-ref", "currenttenderrefno", " "), ("bad-ref", "currenttenderrefno", None),
            ("bad-ref", "currenttenderrefno", "R" * 257), ("bad-ref", "currenttenderrefno", "R\x00"),
            ("bad-title", "currentdescription", ""), ("bad-title", "currentdescription", 3),
            ("bad-title", "currentdescription", "a\x07b"), ("bad-title", "currentdescription", "a\x1fb"),
            ("bad-title", "currentdescription", "a\x7fb"), ("bad-title", "currentdescription", "a\x85b"),
            ("bad-title", "currentdescription", "a\ud800b"), ("bad-title", "currentdescription", "T" * 2001),
            ("bad-dept", "currentdeptid", True), ("bad-dept", "currentdeptid", 0), ("bad-dept", "currentdeptid", "2"),
            ("bad-published", "currentTenderPublishDate", "2026"), ("bad-published", "currentTenderPublishDate", True),
            ("bad-published", "currentTenderPublishDate", 0), ("bad-published", "currentTenderPublishDate", None),
            ("bad-published", "currentTenderPublishDate", 1.5e12), ("bad-published", "currentTenderPublishDate", p.MAX_MS + 1),
            ("bad-end", "currentbidEndDate", False), ("bad-end", "currentbidEndDate", -1), ("bad-end", "currentbidEndDate", None),
            ("bad-end", "currentbidEndDate", p.MAX_MS + 1),
            ("bad-status", "currentstatus", True), ("bad-status", "currentstatus", 3.0), ("bad-status", "currentstatus", None),
            )
        for want, key, value in cases:
            with self.subTest(key=key, value=value):
                data = f.rows()
                data[0][key] = value
                rows, refused = p.tenders(f.dump(data))
                self.assertEqual((len(rows), refused), (7, {want: 1}))
        for key in ("currenttenderid", "currenttenderrefno", "currentdescription", "currentdeptid",
                    "currentTenderPublishDate", "currentbidEndDate", "currentstatus"):
            with self.subTest(missing=key):
                data = f.rows()
                del data[0][key]
                self.assertEqual(p.tenders(f.dump(data))[0][0].id, 900002)

    def test_any_non_null_cancel_field_marks_the_row_cancelled(self):
        for key, value in (("currentTenderCancelDate", 1797564600000), ("currentTenderCancelReason", "demo"),
                           ("currentTenderCancelReason", ""), ("currentTenderCancelAttachment", "a.pdf"),
                           ("currentTenderCancelAttachmentPath", "/x"), ("currentTenderCancelDate", "yesterday"),
                           ("currentTenderCancelAttachment", 7), ("currentTenderCancelDate", 0)):
            with self.subTest(key=key, value=value):
                data = f.rows()
                data[0][key] = value
                rows, refused = p.tenders(f.dump(data))
                self.assertEqual((len(rows), refused, rows[0].cancelled), (8, {}, True))
                self.assertEqual(sum(r.cancelled for r in rows), 2)

    def test_the_earlier_valid_document_end_is_the_deadline(self):
        for docs, want in ((1798111800000 - 1000, 1798111800000 - 1000), (1798111800000 + 1000, 1798111800000),
                           (1798111800000, 1798111800000), (None, 1798111800000), ("x", 1798111800000), (0, 1798111800000),
                           (True, 1798111800000), (-5, 1798111800000)):
            with self.subTest(docs=docs):
                data = f.rows()
                data[0]["currentDocSubmissionEndDate"] = docs
                rows, refused = p.tenders(f.dump(data))
                self.assertEqual((rows[0].end, refused), (want, {}))

    def test_the_type_of_a_tender_is_not_needed(self):
        data = f.rows()
        for row in data:
            del row["currenttendertypeid"]
        self.assertEqual(p.tenders(f.dump(data))[1], {})

    def test_nan_in_a_row_is_refused_alone(self):
        text = f.TENDERS.decode().replace('"currentbidEndDate":1798111800000', '"currentbidEndDate":NaN', 1)
        rows, refused = p.tenders(text.encode())
        self.assertEqual((len(rows), refused), (7, {"bad-end": 1}))
        text = f.TENDERS.decode().replace('"currentstatus":4', '"currentstatus":-Infinity', 1)
        self.assertEqual(p.tenders(text.encode())[1], {"bad-status": 1})

    def test_a_non_object_element_is_refused_alone(self):
        data = f.rows() + [5, None, "x", []]
        rows, refused = p.tenders(f.dump(data))
        self.assertEqual((len(rows), refused), (8, {"not-object": 4}))

    def test_a_response_that_is_not_an_array_of_json_is_refused_whole(self):
        for raw in (b"{}", b'"x"', b"7", b"null"):
            self.assertEqual(reason(p.tenders, raw), "not-array")
        for raw in (b"", b"[", b"<html></html>", b"\xff\xfe[]", b'[{"a":1,"a":2}]'):
            self.assertIn(reason(p.tenders, raw), ("not-json", "duplicate-key"))
        self.assertEqual(reason(p.tenders, b'[{"a":1,"a":2}]'), "duplicate-key")
        self.assertEqual(reason(p.tenders, "[]"), "not-json")  # text, not bytes
        self.assertEqual(reason(p.tenders, b"[" * 100000), "not-json")  # too deep to parse

    def test_the_size_cap_is_exact(self):
        pad = b"[" + b" " * (p.TENDERS_LIMIT - 2) + b"]"
        self.assertEqual(len(pad), p.TENDERS_LIMIT)
        self.assertEqual(p.tenders(pad), ([], {}))
        self.assertEqual(reason(p.tenders, pad + b" "), "too-large")
        self.assertEqual(reason(p.departments, b" " * (p.DEPARTMENTS_LIMIT + 1)), "too-large")

    def test_an_empty_array_is_no_rows_and_no_refusal(self):
        self.assertEqual(p.tenders(b"[]"), ([], {}))

    def test_title_whitespace_collapses(self):
        data = f.rows()
        data[0]["currentdescription"] = "  Supply \t of\n pipes  　 now "
        self.assertEqual(p.tenders(f.dump(data))[0][0].title, "Supply of pipes now")


class Tree(f.Offline):
    def broken(self, index, **change):
        data = f.tree()
        data[index].update(change)
        return f.dump(data)

    def test_a_response_that_is_not_a_usable_tree_is_refused_whole(self):
        for raw in (b"{}", b"[]", b"null", b'"x"'):
            self.assertEqual(reason(p.departments, raw), "not-array")
        self.assertEqual(reason(p.departments, self.broken(2, organizationId=2)), "duplicate-id")
        self.assertEqual(reason(p.departments, b'[{"organizationId":1,"organizationId":2}]'), "duplicate-key")
        self.assertEqual(reason(p.departments, b"nope"), "not-json")
        self.assertEqual(reason(p.departments, b'[1,{"organizationId":0}]'), "no-valid-department")

    def test_one_malformed_organisation_is_refused_alone_and_counted(self):
        cases = (("dept-bad-id", dict(organizationId=True)), ("dept-bad-id", dict(organizationId=0)),
                 ("dept-bad-id", dict(organizationId="2")), ("dept-bad-id", dict(organizationId=None)),
                 ("dept-bad-parent", dict(parentId=-1)), ("dept-bad-parent", dict(parentId="1")),
                 ("dept-bad-parent", dict(parentId=None)), ("dept-bad-parent", dict(parentId=True)),
                 ("dept-bad-name", dict(organizationName="")), ("dept-bad-name", dict(organizationName=None)),
                 ("dept-bad-name", dict(organizationName=4)), ("dept-bad-name", dict(organizationName="a\x00b")),
                 ("dept-bad-name", dict(organizationName="a\x96b")), ("dept-bad-name", dict(organizationName="N" * 513)))
        for want, change in cases:
            with self.subTest(change=change):
                depts, lost = p.departments(self.broken(3, **change))
                self.assertEqual((lost, sorted(depts)), ({want: 1}, [1, 2, 3, 6]))
        depts, lost = p.departments(f.dump(f.tree() + [5, None]))
        self.assertEqual((lost, len(depts)), ({"dept-not-object": 2}, 5))

    def test_a_tender_of_a_lost_department_has_no_chain_but_the_others_do(self):
        depts, _ = p.departments(self.broken(3, organizationName=None))
        self.assertEqual(reason(p.chain, depts, 4), "bad-chain")
        self.assertEqual(p.chain(depts, 2), ["Government of Bihar", "Demo Water Department"])

    def test_names_collapse_and_extra_keys_are_ignored(self):
        data = f.tree()
        data[1]["organizationName"] = " Demo   Water\nDepartment "
        self.assertEqual(p.departments(f.dump(data))[0][2], ("Demo Water Department", 1))

    def test_chain_refuses_a_cycle_a_gap_and_a_long_chain(self):
        for depts, start in (({1: ("A", 2), 2: ("B", 1)}, 1), ({1: ("A", 1)}, 1), ({2: ("B", 1)}, 2),
                             ({1: ("A", 0)}, 7), ({1: ("A", 0)}, 0), ({1: ("A", 0)}, True)):
            with self.subTest(start=start):
                self.assertEqual(reason(p.chain, depts, start), "bad-chain")

    def test_chain_depth_is_at_most_eight(self):
        depts = {i: (f"L{i}", i - 1) for i in range(1, 10)}
        self.assertEqual(p.chain(depts, 8), [f"L{i}" for i in range(1, 9)])
        self.assertEqual(reason(p.chain, depts, 9), "bad-chain")


class Page(f.Offline):
    HTML = f.LISTING.decode()

    def swap(self, old, new):
        self.assertIn(old, self.HTML)
        return self.HTML.replace(old, new)

    def test_the_home_page_with_an_empty_value_has_no_token(self):
        self.assertEqual(reason(p.token, self.swap(f.TOKEN, "")), "no-guest-token")

    def test_a_token_that_does_not_look_like_a_jwt_is_refused(self):
        body = f.TOKEN.removeprefix("Bearer ")
        head, middle, tail = body.split(".")
        for value in ("eyJ.x.y", body, "Bearer " + head + "." + middle, "Bearer " + body + ".extra", "Bearer a.b.c",
                      "Bearer " + "bm90anNvbg" + "." + middle + "." + tail, "Bearer " + head + "." + "WzFd" + "." + tail,
                      "Bearer " + head + "." + middle + ".", "Bearer " + head + "." + middle + ".x y",
                      "bearer " + body, f.TOKEN + "A" * 5000):
            with self.subTest(value=value[:40]):
                self.assertEqual(reason(p.token, self.swap(f.TOKEN, value)), "no-guest-token")

    def test_no_input_or_a_different_name_has_no_token(self):
        for html in ("", "<html></html>", self.swap('name="Authorization"', 'name="Other"'), None, b"x"):
            self.assertEqual(reason(p.token, html), "no-guest-token")

    def test_two_different_tokens_are_ambiguous_but_a_repeat_is_fine(self):
        other = f.TOKEN[:-3] + "AAA"
        two = self.HTML + f'<input type="hidden" name="Authorization" value="{other}"/>'
        self.assertEqual(reason(p.token, two), "no-guest-token")
        self.assertEqual(p.token(self.HTML + self.HTML), f.TOKEN)

    def test_attribute_order_and_quotes_do_not_matter(self):
        html = f"<INPUT value='{f.TOKEN}' type=\"hidden\" NAME='Authorization' />"
        self.assertEqual(p.token(html), f.TOKEN)

    def test_a_login_or_captcha_page_is_a_wall(self):
        for page in ('<form><input type="password" name="pwd"></form>', "<img src=captcha.png> Enter the captcha",
                     "<input type='PASSWORD'>"):
            self.assertEqual(reason(p.token, page), "login-wall")
            self.assertEqual(reason(p.token, page + f'<input name="Authorization" value="{f.TOKEN}">'), "login-wall")
        self.assertEqual(p.token(self.HTML + "<input type='password'> captcha"), f.TOKEN)  # the listing script is there

    def test_the_organisation_is_read_from_the_script(self):
        self.assertEqual(reason(p.org_id, "<html></html>"), "no-org-id")
        self.assertEqual(reason(p.org_id, "var orgId = '';"), "no-org-id")
        self.assertEqual(reason(p.org_id, None), "no-org-id")
        self.assertEqual(p.org_id("x orgId='12';"), "12")
        self.assertEqual(reason(p.org_id, "var myorgId = '1';"), "no-org-id")

    def test_a_refusal_never_names_the_token(self):
        for html in (self.swap(f.TOKEN, f.TOKEN[:-1] + " "), self.swap(f.TOKEN, "Bearer a.b.c")):
            try:
                p.token(html)
            except p.Refused as refused:
                self.assertEqual(str(refused), "no-guest-token")
                self.assertNotIn("eyJ", repr(refused) + str(refused.__cause__))


class Replay(f.Offline):
    def test_the_same_input_gives_the_same_output_and_is_never_changed(self):
        raw, tree, html = bytearray(f.TENDERS), bytearray(f.DEPARTMENTS), f.LISTING.decode()
        first = (p.tenders(raw), p.departments(tree), p.token(html), p.org_id(html))
        second = (p.tenders(raw), p.departments(tree), p.token(html), p.org_id(html))
        self.assertEqual(first, second)
        self.assertEqual((bytes(raw), bytes(tree)), (f.TENDERS, f.DEPARTMENTS))
        self.assertEqual(json.loads(f.TENDERS), f.rows())
