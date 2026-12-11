"""Tiny synthetic registers exercise the parser without external files or services."""

from contextlib import redirect_stdout
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import tempfile
import unittest

from collector.__main__ import main, replay_manifest, summarize
from collector.district import parse_page


SITE = "https://district.example"
URL = SITE + "/notice_category/tenders/"
TIME = "2026-04-01T12:00:00+05:30"


def table(*bodies, columns=("Title", "Start Date", "End Date", "File")):
    head = "".join(f"<th>{label}</th>" for label in columns)
    return f"<table><tr>{head}</tr>{''.join(bodies)}</table>"


def row(files, title="Pump &amp; pipe", start="1/4/2026", end="15/04/2026"):
    return f"<tr><td>{title}</td><td>{start}</td><td>{end}</td><td>{files}</td></tr>"


class DistrictTest(unittest.TestCase):
    def test_same_title_same_dates_different_files(self):
        data = table(row('<a href="/a.pdf">A</a>'), row('<a href="/b.pdf">B</a>')).encode()
        result = parse_page(data, URL, TIME)
        self.assertEqual(result, parse_page(data, URL, TIME))
        a, b = result["rows"]
        self.assertEqual((a["title"], b["title"]), ("Pump & pipe", "Pump & pipe"))
        self.assertNotEqual(a["row"], b["row"])
        self.assertNotEqual(a["files"], b["files"])
        self.assertEqual(a["listing_dates"]["end date"]["iso"], "2026-04-15")
        self.assertIsNone(a["bid_deadline"])

    def test_only_file_cell_links_are_declarations(self):
        files = ('<a href="one.pdf"><span>Part A</span><svg><title>Art</title></svg></a>'
                 '<a href="https://cdn.s3waas.gov.in/two.pdf">Part B</a>')
        html = table(row(files, title='<a href="/detail">Work</a>'))
        page = parse_page(html.encode(), URL)
        first, second = page["rows"][0]["files"]
        self.assertEqual((first["url"], first["label"]), (URL + "one.pdf", "Part A"))
        self.assertEqual(second["status"], "pointer_only")
        self.assertEqual(page["navigation"], [])

    def test_rejected_declarations_survive_as_private_evidence(self):
        hrefs = ["", "#", "https:odd", "https://district.example.evil.example/a",
                 "https://user@district.example/file", "//district.example:80/document",
                 "javascript:void(0)", "http://district.example/file", "//[bad/"]
        files = "".join(f'<a href="{href}">View</a>' for href in hrefs)
        result = parse_page(table(row(files)).encode(), URL)["rows"][0]
        self.assertEqual(len(result["files"]), len(hrefs))
        self.assertTrue(all(f["url"] is None for f in result["files"]))
        self.assertIn("unresolved_files", result["flags"])

    def test_malformed_and_reversed_dates_stay_visible(self):
        data = table(row("Pending", end="31/02/2026"), row("", end="01/01/2026")).encode()
        a, b = parse_page(data, URL)["rows"]
        self.assertEqual(a["listing_dates"]["end date"], dict(printed="31/02/2026", iso=None))
        self.assertIn("unresolved_end_date", a["flags"])
        self.assertIn("reversed_range", b["flags"])
        self.assertEqual(a["file_text"], "Pending")

    def test_single_date_mixed_register(self):
        html = table(
            "<tr><td>Quotation for desks</td><td>08/04/2026</td><td>Pending</td></tr>",
            "<tr><td>Exam results</td><td>01/04/2026</td><td>Pending</td></tr>",
            columns=("Title", "Date", "File"),
        )
        page = parse_page(html.encode(), SITE + "/en/document-category/general-projects/")
        self.assertEqual(page["excluded_mixed_rows"], 1)
        self.assertEqual(list(page["rows"][0]["listing_dates"]), ["date"])
        self.assertIsNone(page["rows"][0]["bid_deadline"])

    def test_discovery_uses_only_declared_links_on_the_publisher_host(self):
        html = b"""
        <head>
          <link rel="alternate" hreflang="en-IN" href="/en/">
          <link rel="alternate" hreflang="hi" href="/hi/">
        </head>
        <a href="page/2/">More</a>
        <a href="/past-notices/tenders">Old</a>
        <a href="page/2/">More</a>
        <a href="//cdn.s3waas.gov.in/past-notices/tenders">Outside</a>
        <a href="/other/page/3/">Other</a>
        <a href="/notice_category/tenders/">Self</a>
        <link rel="alternate" hreflang="en" href="/en/notice_category/tenders/">
        """
        queue = parse_page(html, URL)["navigation"]
        self.assertEqual([link["url"] for link in queue],
                         [SITE + "/past-notices/tenders", SITE + "/en/", URL + "page/2/"])
        self.assertEqual(parse_page(b"<head></head>", SITE)["navigation"], [])

    def test_malformed_and_empty_pages_are_distinct(self):
        empty = b"<p>No notice matched this category.</p>"
        self.assertEqual(parse_page(empty, URL)["status"], "explicit_empty")
        self.assertEqual(parse_page(b"<p>Check later</p>", URL)["status"], "unrecognized_layout")
        page = parse_page(table("<tr><td>incomplete</td></tr>").encode(), URL)
        self.assertEqual(page["rows"], [])
        self.assertTrue(page["warnings"])

    def test_external_base_cannot_turn_relative_links_into_local_ones(self):
        html = ('<head><base href="https://other.example/"></head>'
                '<a href="/past-notices/tenders/">Archive</a>'
                + table(row('<a href="notice.pdf">File</a>')))
        page = parse_page(html.encode(), URL)
        self.assertEqual(page["navigation"], [])
        self.assertEqual(page["rows"][0]["files"][0]["status"], "outside_hosts")

    def test_invalid_source_and_unqualified_capture_clock(self):
        with self.assertRaises(ValueError):
            parse_page(b"", "http://district.example/")
        with self.assertRaises(ValueError):
            parse_page(b"", URL, "2026-04-01T00:00:00")


class ReplayTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name)
        self.manifest = self.base / "records.json"
        self.data = table(row('<a href="/a.pdf">View</a>')).encode()
        self.sha = sha256(self.data).hexdigest()

    def test_raw_body_with_later_outage(self):
        (self.base / (self.sha + ".html.gz")).write_bytes(gzip.compress(self.data))
        item = dict(listing=dict(status=200, url=URL, at=TIME, sha256=self.sha, bytes=len(self.data)),
                    later_attempt=dict(status=503, url=URL, at="2026-04-02T00:00:00Z"))
        self.manifest.write_text(json.dumps([item, dict(listing=dict(url=SITE + "/other/"))]))
        pages, skipped = replay_manifest(self.manifest)
        result = summarize(pages, skipped)
        self.assertEqual(result["appearances"], 1)
        self.assertEqual(result["unsupported_routes"], 1)
        self.assertEqual(result["later_failed_attempts"], 1)
        self.assertEqual(pages[0]["observed_at"], TIME)
        item["later_attempt"]["status"] = None
        self.manifest.write_text(json.dumps([item]))
        pages, skipped = replay_manifest(self.manifest)
        self.assertEqual(summarize(pages, skipped)["later_failed_attempts"], 1)

    def test_projection_checks_content_and_rejects_path_traversal(self):
        view = self.base / (self.sha + ".html")
        view.write_bytes(self.data)
        item = dict(projected_sha256=self.sha, view=view.name, raw_sha256="a" * 64,
                    observed_at=TIME, url=URL)
        self.manifest.write_text(json.dumps([item]))
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(["--manifest", str(self.manifest), "--summary"]), 0)
        self.assertEqual(json.loads(output.getvalue())["appearances"], 1)
        self.assertNotIn(URL, output.getvalue())
        view.write_bytes(self.data + b" ")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            replay_manifest(self.manifest)
        self.manifest.write_text(json.dumps([dict(item, view="../" + view.name)]))
        with self.assertRaisesRegex(ValueError, "filename"):
            replay_manifest(self.manifest)
