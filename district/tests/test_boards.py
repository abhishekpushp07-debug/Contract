from base64 import b64decode, b64encode
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from district import inspect
from district.examples import BASE, CDN, TITLE, VIEW, capture, table
from district.fixtures import fixture
from district.proofs import prove, verify, Mismatch
from district.checks import mutate


def read(panel):
    return inspect(panel)["boards"][0]


def board(*pages):
    return read(dict(boards=[dict(channel="district", pages=list(pages))]))


def row(result, index=0):
    return result["notices"][index]["appearances"][0]


def codes(result):
    return {w["code"] for w in result["warnings"]}


def change(page, before, after):
    capture = page["capture"]
    original = b64decode(capture["body_b64"]).decode()
    assert before in original
    capture["body_b64"] = b64encode(original.replace(before, after).encode()).decode()


class Tables(unittest.TestCase):
    def test_independent_controls_and_no_transport(self):
        with patch("socket.getaddrinfo", side_effect=AssertionError("network")), \
             patch("socket.socket", side_effect=AssertionError("network")):
            for n in range(4, 27):
                with self.subTest(n=n):
                    case = prove(n)
                    self.assertEqual(case["pocket"], f"C026.{n-int(n>6):02}")
                    self.assertEqual(case["decision"], inspect(fixture(n)))
                    self.assertEqual(case, prove(n))
                    damaged, action = mutate(n, case["fixture"], case["decision"])
                    self.assertEqual(action, case["mutation_detected"])
                    with self.assertRaises(Mismatch) as error:
                        verify(n, damaged)
                    self.assertEqual(str(error.exception), case["rejected_field"])
                    self.assertIsNone(case["decision"]["coverage"])
                    self.assertFalse(case["decision"]["fetch_allowed"] or case["decision"]["publish_allowed"])
                    self.assertNotIn("body_b64", json.dumps(case["decision"]))

    def test_literal_hindi_punctuation(self):
        panel = fixture(6)
        expected = "दरभंगा अल्पकालीन निविदा."
        original = b64decode(panel["boards"][0]["pages"][0]["capture"]["body_b64"]).decode()
        self.assertIn("<td>" + expected + "</td>", original)
        report = inspect(panel)
        record = row(report["boards"][0])
        self.assertEqual(record["titles"][0]["raw"], expected)
        record["titles"][0]["raw"] = expected[:-1]
        with self.assertRaisesRegex(Mismatch, r"titles\.0\.raw$"):
            verify(6, report)

    def test_archive_control_preserves_sources_and_both_appearances(self):
        panel = fixture(22)
        baseline = inspect(panel)
        altered, _ = mutate(22, panel, baseline)
        self.assertEqual(panel, fixture(22))
        self.assertEqual(baseline, inspect(panel))
        notices = altered["boards"][0]["notices"]
        self.assertEqual(len({notice["id"] for notice in notices}), 2)
        self.assertEqual([notice["appearances"][0] for notice in notices],
                         baseline["boards"][0]["notices"][0]["appearances"])
        self.assertEqual([notice["appearances"][0]["files"][0]["sha256"] for notice in notices],
                         [doc["sha256"] for doc in panel["boards"][0]["documents"]])
        with self.assertRaisesRegex(Mismatch, r"notices\.length$"):
            verify(22, altered)

    def test_detached_citations_retain_the_claim(self):
        for n, target in ((5, "files"), (14, "details")):
            panel = fixture(n)
            baseline = inspect(panel)
            altered, _ = mutate(n, panel, baseline)
            before = row(baseline["boards"][0])[target][0]
            after = row(altered["boards"][0])[target][0]
            self.assertEqual(after["url"], before["url"])
            self.assertNotIn("citation", after)
            with self.assertRaisesRegex(Mismatch, r"citation$"):
                verify(n, altered)

    def test_scope_protection(self):
        panel = fixture(4)
        person, city = panel["boards"]
        person["pages"].extend(city["pages"])
        with self.assertRaises(ValueError):
            inspect(panel)
        with self.assertRaises(ValueError):
            inspect(dict(boards=[city, dict(city, channel="district")]))
        for key in ("source_id", "tenant", "buyer", "selector"):
            altered = fixture(5)
            altered["boards"][0]["pages"][0]["identity"]["links"][1][key] += "-foreign"
            result = read(altered)
            self.assertFalse(row(result)["files"])
            self.assertIn("unresolved_link", codes(result))

    def test_restricted_and_bound_limits(self):
        for changes in [dict(access="private"), dict(max_bytes=1), dict(access=None)]:
            panel = fixture(25)
            panel["boards"][0]["pages"][0].update(changes)
            result = read(panel)
            self.assertEqual(result["status"], "held")
            self.assertEqual(result["notices"], [])
            self.assertEqual(result["audit"][0]["state"], "unassessed")
            self.assertNotIn("road repair", json.dumps(result))
        with self.assertRaises(ValueError):
            inspect(dict(boards=[fixture(4)["boards"][0]]*9))
        with self.assertRaises(ValueError):
            board(*([fixture(6)["boards"][0]["pages"][0]]*17))
        html = table(["Title"], *[[TITLE]]*257)
        self.assertEqual(board(capture(html))["status"], "held")

    def test_unsafe_targets_and_visibility(self):
        for href in ("https://cdn.s3waas.gov.in.invalid/path.pdf", "https://other.example/printed.pdf",
                     "http://valley.example/a.pdf", "//valley.example/a.pdf", "bad.pdf?token=secret",
                     "../plan.pdf", "./plan.pdf", "https://secret@valley.example/doc.pdf",
                     "/north/../doc.pdf", "javascript:secret", "plan.pdf#new", "bad%2e.pdf"):
            with self.subTest(href=href):
                anchor = f'<a href="{href}">View</a>'
                result = board(capture(table(["Title", "File"], [TITLE, anchor])))
                self.assertFalse(row(result)["files"])
                self.assertEqual(row(result)["file_state"], "pending")
                self.assertIn("unresolved_link", codes(result))
                self.assertNotIn("secret", json.dumps(result))
        html = table(["Title", "File"], [TITLE, f"<span hidden>{VIEW}</span>"])
        self.assertFalse(row(board(capture(html)))["files"])
        for prefix in ('<input type="password">', '<h1>Access denied</h1>', '<base href="/other/">'):
            self.assertFalse(board(capture(prefix + html))["notices"])

    def test_official_citation_must_be_exact(self):
        for href in [CDN + ".pdf", CDN.replace(".gov.in", ".gov.in.example"), CDN.replace("/uploads/", "/tmp/")]:
            candidate = capture(table(["Title", "File"], [TITLE, f'<a href="{href}">File</a>']), CDN)
            self.assertFalse(row(board(candidate))["files"])
        third_party = fixture(5)
        third_party["boards"][0]["pages"][0]["identity"]["links"][1]["evidence"]["kind"] = "third_party"
        self.assertNotIn(CDN, json.dumps(inspect(third_party)))

    def test_unrelated_detail_and_shared_page(self):
        panel = fixture(23)
        index, detail = panel["boards"][0]["pages"]
        self.assertFalse(row(board(index, dict(detail, access="private")))["files"])
        self.assertNotIn("annex.pdf", json.dumps(board(index, dict(detail, access="private"))))
        change(index, "</table>", '<tr><td>Tender notice two</td><td><a href="/north/notice/46/">More</a></td></tr></table>')
        result = board(index, detail)
        self.assertIn("detail_ambiguous", codes(result))
        self.assertTrue(all(not row(result, i)["files"] for i in (0, 1)))
        unrelated = capture(table(["Title"], [TITLE]))
        self.assertNotIn("annex.pdf", json.dumps(board(unrelated, detail)))

    def test_detail_row_role_and_incomplete_lookup(self):
        index, detail = fixture(23)["boards"][0]["pages"]
        change(detail, "<th>Document</th><th>Annexure</th>", "<th>Title</th><th>File</th>")
        change(detail, VIEW, "Annexure B")
        result = row(board(index, detail))
        self.assertEqual(result["files"][0]["role"], "annexure")
        self.assertEqual(result["details"][0]["rows"][0]["fields"][0]["raw"], "Annexure B")
        self.assertEqual(result["files"][0]["page"], 2)

    def test_retained_metadata_and_unknown_class(self):
        title = "  अन्य कागज  &  अनुवाद "
        html = table(["शीर्षक", "विवरण", "अंतिम तिथि", "अन्य"],
                     [title.replace("&", "&amp;"), "भाग ३", "२९ जून", "मूल"])
        result = board(capture(html))
        record = row(result)
        self.assertEqual(record["titles"][0]["raw"], title)
        self.assertIsNone(record["titles"][0]["language"])
        self.assertEqual(record["end"], "२९ जून")
        self.assertIsNone(record["deadline"])
        self.assertEqual(record["fields"][3]["raw"], "मूल")
        self.assertIn("unknown_column", codes(result))
        self.assertEqual(result["confidence"]["pending"], 1)
        self.assertEqual(result["invitations"], [])

    def test_exclusion_overrides_invitation(self):
        html = table(["Title", "Status"], ["Tender notice for buses", "Cancelled"],
                     ["आपूर्ति के लिए अल्प कालीन निविदा", ""], ["Auction and tender notice", ""],
                     ["Recruitment by tender notice", ""], ["Award of sealed quotations", ""])
        result = board(capture(html))
        self.assertEqual([row(result, i)["classification"]["kind"] for i in range(5)],
                         ["revision", "short_term_tender", "disposal", "recruitment", "result"])
        self.assertEqual(result["invitations"], [result["notices"][1]["id"]])

    def test_identical_labels_distinct_pdf_urls(self):
        html = table(["Title", "Start Date", "End Date", "File"],
                     *[[TITLE, "01/05/2026", "15/05/2026", f'<a href="{i}.pdf">View</a>'] for i in (1, 2)])
        result = board(capture(html))
        self.assertEqual(len(result["notices"]), 2)
        self.assertNotEqual(row(result)["reference"], row(result, 1)["reference"])
        self.assertNotEqual(row(result)["files"][0]["url"], row(result, 1)["files"][0]["url"])

    def test_identity_needs_confirmed_bytes_and_consistent_roles(self):
        for index in (21, 22):
            for mode in ("missing", "private", "different"):
                panel = fixture(index)
                docs = panel["boards"][0]["documents"]
                if mode == "missing":
                    docs.pop()
                if mode == "private":
                    docs[1]["access"] = "private"
                if mode == "different":
                    data = b64decode(docs[1]["body_b64"]).replace(b"Social", b"Public")
                    docs[1].update(body_b64=b64encode(data).decode(), sha256=sha256(data).hexdigest())
                self.assertEqual(len(read(panel)["notices"]), 2)
        panel = fixture(21)
        change(panel["boards"][0]["pages"][1], "Darbhanga short-term tender", "Tender result")
        self.assertEqual(len(read(panel)["notices"]), 2)
        panel = fixture(22)
        pages = panel["boards"][0]["pages"]
        pages[1]["capture"]["observed_at"] = pages[0]["capture"]["observed_at"]
        self.assertIsNone(read(panel)["notices"][0]["movement"])

    def test_scan_and_cover_must_be_pinned_and_unambiguous(self):
        for changes in [dict(url=BASE+"other.pdf"), dict(page=7), dict(sha256="d"*64),
                        dict(body_b64="not bytes"), dict(transcripts=[dict(page=0, kind="scan", text="ab")])]:
            panel = fixture(20)
            panel["boards"][0]["documents"][0].update(changes)
            with self.assertRaises(ValueError):
                inspect(panel)
        panel = fixture(20)
        scan = panel["boards"][0]["documents"][0]["transcripts"][0]
        scan["text"] = "N.I.T. No. 007/24-A."
        self.assertEqual(row(read(panel))["nit"]["value"], "007/24-A")
        scan["text"] += "\nNIT 19/22"
        self.assertIsNone(row(read(panel))["nit"])
        self.assertIn("conflicting_nit", codes(read(panel)))
        panel["boards"][0]["documents"][0]["access"] = "private"
        self.assertNotIn("007/24", json.dumps(read(panel)))
        self.assertIn("public_document_required", codes(read(panel)))

    def test_ambiguous_pdf_and_transcription_limits(self):
        panel = fixture(20)
        page = panel["boards"][0]["pages"][0]
        change(page, VIEW, VIEW * 2)
        with self.assertRaises(ValueError):
            inspect(panel)
        panel = fixture(20)
        panel["boards"][0]["documents"][0]["transcripts"][0]["text"] = "NIT 004 " * 65 + "NIT 006"
        with self.assertRaises(ValueError):
            inspect(panel)

    def test_sample_is_one_to_one(self):
        panel = fixture(25)
        sample = panel["boards"][0]["sample"]
        sample[1] = dict(sample[0], id="second")
        result = read(panel)["audit"]
        self.assertEqual([x["state"] for x in result], ["ambiguous"]*2)
        self.assertTrue(all(x["reference"] is None for x in result))
        sample[1]["id"] = sample[0]["id"]
        with self.assertRaises(ValueError):
            inspect(panel)
