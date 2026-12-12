"""Synthetic issuer pages. Never connect to or request a public page."""

from base64 import b64encode
from hashlib import sha256
from itertools import count
import json
import unittest
from unittest.mock import patch

from sources.onboarding import evaluate
from state_portals import inspect
from state_portals.listings import inspect_listing


def issuer(layout, html, *, url=None):
    scope = dict(buyer="sample", source_id=layout, tenant=layout, selector="tenders")
    endpoint = dict(scope, url=url or f"https://{layout}.gov.in/tenders")
    when = "2026-07-02T12:00:00Z"
    proof = dict(kind="official", source="Synthetic directory", observed_at=when)
    identity = dict(candidates=[dict(endpoint, display_name="Synthetic register")],
                    links=[dict(endpoint, evidence=proof)])
    profile, = evaluate(identity)["profiles"]
    capture = dict(source_key=profile["source_key"], url=profile["url"], mime="text/html",
                   observed_at=when, fetched_at=when, processed_at=when,
                   body_b64=b64encode(html.encode()).decode(), sha256=sha256(html.encode()).hexdigest())
    return dict(layout=layout, identity=identity, request=dict(scope, operation="listing"), capture=capture)


def table(headers, records):
    labels = "".join(f"<th>{label}</th>" for label in headers)
    rows = "".join("<tr>" + "".join(f"<td>{v}</td>" for v in row) + "</tr>" for row in records)
    return f"<table><tr>{labels}</tr>{rows}</table>"


def meghalaya(*titles):
    return table(["Sl. No", "Title", "Department", "Date Released", "Last Date"],
                 [(i, f'<a href="/tenders/content/{i}">{t}</a>', "Gardens", "28 Feb 2026", "11 Mar 2026")
                  for i, t in enumerate(titles, 50)])


def tripura(href="/sites/default/files/sample%20%282%29.pdf"):
    return table(["Sr. No.", "Title", "Document", "End Date"],
                 [(3, "Tender regarding <!-- layout --> work &amp; maintenance",
                   f'<a href="{href}">Open</a>', '<time>29-02-2028</time>')])


class Listings(unittest.TestCase):
    def test_issuer_classification_and_evidence(self):
        html = meghalaya("Corrigendum to a Request for Proposal", "Notice Inviting Tender for benches",
                         "Response to pre-bid queries on a Tender Notice", "Tender for disposal of chairs",
                         "Notice without category", "Request for proposal for indoor lighting")
        html += '<a href="?page=1" rel="next"><span aria-hidden="true">→</span>More</a>'
        panel = issuer("meghalaya", html)
        with patch("socket.socket", side_effect=AssertionError), patch("socket.getaddrinfo", side_effect=AssertionError):
            report = inspect(panel)
        self.assertEqual(report["status"], "parsed")
        self.assertEqual([i["row"] for i in report["invitations"]], [2, 6])
        self.assertEqual([i["category"] for i in report["other_publications"]],
                         ["lifecycle", "lifecycle", "outside_scope", "unclassified"])
        first = report["invitations"][0]
        self.assertEqual(first["url"], "https://meghalaya.gov.in/tenders/content/51")
        self.assertEqual(first["department"], "Gardens")
        self.assertEqual(first["date_released"], "2026-02-28")
        self.assertEqual(first["listing_end"], "2026-03-11")
        self.assertIsNone(first["deadline"])
        self.assertIsNone(first["official_id"])
        self.assertEqual(first["fields"][1]["label"], "Title")
        self.assertEqual(report["source"]["sha256"], sha256(html.encode()).hexdigest())
        self.assertEqual(report["next_page"]["page"], 1)
        self.assertFalse(report["fetch_allowed"])
        self.assertNotIn("body_b64", json.dumps(report))

    def test_procurement_subjects_can_mention_disposal_notifications_awards_or_results(self):
        titles = ["Notice Inviting Tender for collection and disposal of biomedical waste from hospitals",
                  "Request for Proposal for a citizen notification system",
                  "Request for proposal for a state examination results portal",
                  "Tender for supply of medals for the annual award ceremony",
                  "Request for proposal for an auction management application"]
        result = inspect(issuer("meghalaya", meghalaya(*titles)))
        self.assertEqual([r["title"] for r in result["invitations"]], titles)
        self.assertFalse(result["other_publications"])

    def test_sales_and_lifecycle_announcements_are_not_invitations(self):
        excluded = ["Sealed tenders are invited for disposal of the damaged vehicles",
                    "Sale notice of surplus assets", "Notification regarding formation of a committee",
                    "Notice inviting tender for auction of obsolete equipment"]
        changes = ["Declaration of tender results for a park", "Contract award for gate repairs",
                   "Corrigendum to notice inviting tender for a results portal",
                   "Response to pre-bid queries for a notification service",
                   "Tender for pool maintenance - Cancellation notice",
                   "Notice Inviting Tender for pool maintenance has been withdrawn"]
        result = inspect(issuer("meghalaya", meghalaya(*excluded, *changes)))
        self.assertFalse(result["invitations"])
        self.assertEqual([r["category"] for r in result["other_publications"]],
                         ["outside_scope"] * len(excluded) + ["lifecycle"] * len(changes))

    def test_tripura_document_and_unknown_pagination(self):
        panel = issuer("tripura", tripura() + '<a href="?page=4" rel="next">Next</a>')
        report = inspect(panel)
        row, = report["invitations"]
        self.assertEqual(row["title"], "Tender regarding work & maintenance")
        self.assertEqual(row["listing_end"], "2028-02-29")
        self.assertEqual(row["url"], "https://tripura.gov.in/tenders")
        self.assertEqual(row["documents"][0]["url"],
                         "https://tripura.gov.in/sites/default/files/sample%20%282%29.pdf")
        self.assertFalse(row["documents"][0]["fetch_allowed"])
        self.assertIsNone(row["official_id"])
        self.assertIsNone(report["next_page"])
        self.assertIn("unsupported_navigation", [w["code"] for w in report["warnings"]])

    def test_unsafe_links_are_never_propagated(self):
        for href in ("//outside.example/opaque", "javascript:opaque", "/sites/default/files/x.pdf?token=opaque",
                     "/sites/default/files/%2e%2e/opaque.pdf", "/sites/default/files/%252Fopaque.pdf",
                     "https://tripura.gov.in.invalid/sites/default/files/opaque.pdf"):
            with self.subTest(href=href):
                report = inspect(issuer("tripura", tripura(href)))
                self.assertFalse(report["invitations"][0]["documents"])
                self.assertNotIn("opaque", json.dumps(report))
                self.assertIn("unsupported_link", [w["code"] for w in report["warnings"]])

    def test_layout_change_or_broken_page_cannot_confirm_a_listing(self):
        for html in [tripura().replace("End Date", "Offer Date"), tripura().replace("</tr>", "", 1),
                     tripura().replace("<time>", "<time hidden>"), tripura() * 2,
                     '<base href="https://elsewhere.example/">' + tripura(), "<p>No results</p>",
                     "<div hidden>" + tripura() + "</div>"]:
            report = inspect(issuer("tripura", html))
            self.assertEqual(report["status"], "unparseable")
            self.assertFalse(report["invitations"])
            self.assertFalse(report["withdrawals"])

    def test_distinct_failure_reasons(self):
        self.assertEqual(inspect(issuer("tripura", '<input type="password">' + tripura()))["status"],
                         "unexpected_content")
        panel = issuer("tripura", tripura())
        self.assertEqual(inspect(dict(panel, max_bytes=16))["status"], "input_limit")
        clock = count(0, 1000000)
        timed = inspect_listing(dict(panel, budget_ms=2), clock_ns=clock.__next__)
        self.assertEqual(timed["status"], "timeout")
        self.assertFalse(timed["invitations"])
        del panel["capture"]["observed_at"]
        self.assertEqual(inspect(panel)["status"], "missing_provenance")

    def test_no_imputed_deadline_or_identifier(self):
        report = inspect(issuer("tripura", tripura().replace("2028", "2027")))
        row, = report["invitations"]
        self.assertIsNone(row["listing_end"])
        self.assertIsNone(row["deadline"])
        self.assertIsNone(row["official_id"])
        self.assertIn("invalid_or_missing_date", [w["code"] for w in report["warnings"]])

    def test_scope_binding_and_digest(self):
        panel = issuer("tripura", tripura())
        failed = [
            issuer("tripura", tripura(), url="https://test.tripura.gov.in/tenders"),
            dict(panel, request=dict(panel["request"], tenant="other")),
            dict(panel, capture=dict(panel["capture"], source_key="other")),
            dict(panel, capture=dict(panel["capture"], sha256="0" * 64)),
            dict(panel, layout="meghalaya"),
            dict(panel, max_bytes=524289),
            dict(panel, identity=dict(panel["identity"], links=[])),
        ]
        for bad in failed:
            with self.assertRaises(ValueError):
                inspect(bad)

    def test_repeated_identical_titles_remain_independent(self):
        title = "Notice Inviting Tender for plant care"
        first, second = inspect(issuer("meghalaya", meghalaya(title, title)))["invitations"]
        self.assertNotEqual(first["reference"], second["reference"])
        self.assertNotEqual(first["url"], second["url"])
