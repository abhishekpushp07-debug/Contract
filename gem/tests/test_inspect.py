"""Behavior on observations outside the regression catalog."""
from base64 import b64encode
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from gem import inspect
from gem.fixtures import bid, source, document, LATER, NUMBER


def review(**changes):
    return {"url": "https://board.example/notice%20east.pdf", "source_id": "board", "tenant": "east",
            "reference": "R/017/W", "number": "GEM/2027/B/000812", "page": 7, "pages": 9,
            "sha256": "c"*64, "observed_at": "2027-02-02T19:35:25Z", **changes}


class InspectionTests(unittest.TestCase):
    def test_issuer_has_no_portal_or_file_proof(self):
        citation = review()
        panel = dict(issuer_reviews=[citation],
                     sample=dict(evidence="Register 12", numbers=[citation["number"]]))
        before = deepcopy(panel)
        with patch("socket.getaddrinfo", side_effect=AssertionError), patch("socket.socket", side_effect=AssertionError):
            report = inspect(panel)
        self.assertEqual(panel, before)
        item, = report["opportunities"]
        row, = item["history"]
        self.assertEqual(row["issuer_reference"], "R/017/W")
        self.assertEqual(row["evidence"]["url"], citation["url"])
        self.assertEqual(row["evidence"]["page"], 7)
        self.assertEqual(row["number"], item["number"])
        self.assertIs(row["details_verified"], False)
        self.assertIs(item["gem_observed"], False)
        self.assertIs(item["documents_verified"], False)
        self.assertEqual(item["outstanding"], ["gem_listing", "attachments", "amendments"])
        self.assertEqual(item["views"], [])
        self.assertEqual(report["sample"]["fraction"], "0/1")
        self.assertIsNone(report["sources"][0]["permission_ref"])
        self.assertFalse(report["fetch_allowed"])

    def test_issuer_review_is_closed_and_bounded(self):
        for change in (dict(page=10), dict(page=True), dict(sha256="c"*63), dict(details_verified=True),
                       dict(url="https://board.example/notice.pdf?signature=1"), dict(reference=""),
                       dict(url="https://board.example/%2e%2e/notice.pdf"), dict(tenant="")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                inspect(dict(issuer_reviews=[review(**change)]))

    def test_one_issuer_page_can_cite_two_numbers_but_one_digest(self):
        panel = dict(issuer_reviews=[review(), review(number=NUMBER)])
        self.assertEqual(inspect(panel)["opportunity_count"], 2)
        panel["issuer_reviews"][1]["sha256"] = "d"*64
        with self.assertRaises(ValueError):
            inspect(panel)

    def test_three_channels_share_exact_number_only(self):
        panel = dict(sources=[source(bid(), channel="cppp"), source(bid(), channel="licensed"),
                              source(bid(number="GEM/2026/B/012345"), bid())],
                     issuer_reviews=[review(number=NUMBER)])
        result = inspect(panel)
        self.assertEqual(result["opportunity_count"], 2)
        item = result["opportunities"][0]
        self.assertEqual(item["views"], ["domestic"])
        self.assertEqual(len(item["history"]), 4)
        self.assertIs(item["history"][-1]["details_verified"], False)
        self.assertEqual(item["comparisons"], [])
        self.assertEqual([result["sources"][r["source"]]["channel"] for r in item["history"]],
                         ["cppp", "licensed", "gem", "issuer"])

    def test_licensed_and_mirror_do_not_measure_direct_capture(self):
        report = inspect(dict(sources=[source(bid(), channel="licensed"), source(bid(), channel="cppp")],
                              sample=dict(evidence="Monthly export", numbers=[NUMBER])))
        self.assertEqual(report["sample"]["fraction"], "0/1")
        self.assertFalse(report["opportunities"][0]["gem_observed"])
        self.assertIsNone(report["coverage"]["live"])

    def test_unrelated_arbitrary_register(self):
        row = bid(number="GEM/2032/RA/000099", title="पानी", listing_class="all",
                  department="Planning", status="Reopened",
                  consignees=[dict(location="Central depot"), dict(location="River depot", quantity=4),
                               dict(location="Lake depot", quantity=9, unit="box")])
        panel = source(row, tenant="north", url="https://bidplus.gem.gov.in/register")
        panel["request"].update(operation="detail", official_id=row["number"])
        result = inspect(dict(sources=[panel]))
        item, = result["opportunities"]
        self.assertEqual(item["kind"], "reverse_auction")
        self.assertEqual(item["tenant"], "north")
        facts, = item["history"]
        for name, value in row.items():
            self.assertEqual(facts[name], value)
            self.assertIn(name, facts["evidence"])
        panel["request"]["official_id"] = NUMBER
        with self.assertRaises(ValueError):
            inspect(dict(sources=[panel]))

    def test_bad_identity_and_acquisition_metadata(self):
        for key, value in (("source_key", "changed"), ("sha256", "0"*64), ("mime", "text/html"),
                           ("observed_at", None), ("processed_at", "2000-01-01T00:00:00Z")):
            entry = source(bid())
            entry["capture"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                inspect(dict(sources=[entry]))
        for entry in (dict(source(bid()), permission_ref=""), dict(source(bid()), max_bytes=32),
                      source(bid(), url="https://gem.gov.in.example/bids"),
                      dict(source(bid()), channel="cppp")):
            with self.assertRaises(ValueError):
                inspect(dict(sources=[entry]))
        entry = source(bid())
        entry["identity"]["links"] = []
        with self.assertRaises(ValueError):
            inspect(dict(sources=[entry]))

    def test_mixed_scope_and_duplicates(self):
        for extras in (dict(sources=[source(bid()), source(bid(), tenant="north")]),
                       dict(sources=[source(bid())], issuer_reviews=[review(tenant="north")]),
                       dict(sources=[source(bid()), source(bid())]),
                       dict(sources=[source(bid()), source(bid(status="Closed"))]),
                       dict(sources=[source(bid())], sample=dict(evidence="Test", numbers=[NUMBER, NUMBER]))):
            with self.assertRaises(ValueError):
                inspect(extras)

    def test_reject_ambiguous_registers(self):
        for bad in ("GEM2026B12", "GEM/2026/B/12/3", "GEM/2026/B/१२", "gem/2026/b/12", "GEM/2026/Z/12"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                inspect(dict(sources=[source(bid(number=bad))]))
        for row in (bid(unsupported=True), bid(consignees=[dict(location="North", quantity=True)]),
                    bid(consignees=[dict(location="North", quantity=-1)]), bid(listing_class=""),
                    bid(opens_at="2027-08-09T12:00:00"), bid(closes_at="2026-02-29T00:00:00Z")):
            with self.assertRaises(ValueError):
                inspect(dict(sources=[source(row)]))
        for raw in (b'{"rows":[],"rows":[]}', b'{"rows":[]}', b'<html>Login</html>', b'{"rows":[NaN]}'):
            entry = source(bid())
            entry["capture"].pop("sha256")
            entry["capture"]["body_b64"] = b64encode(raw).decode()
            with self.assertRaises(ValueError):
                inspect(dict(sources=[entry]))
        with self.assertRaises(ValueError):
            inspect(dict(sources=[source(*[bid()] * 257)]))

    def test_untrusted_and_restricted_destinations_are_withheld(self):
        docs = [dict(document(), url="https://gem.example/file?key=unsafe"),
                document(path="hidden", access="bidder_only"), document(path="unconfirmed", access="unknown"),
                dict(document(), url="https://docs.example/file.pdf"), document()]
        result = inspect(dict(sources=[source(bid(documents=docs))]))
        seen = result["opportunities"][0]["history"][0]["documents"]
        self.assertEqual([d["url"] for d in seen], [None]*4+["https://gem.example/bid.pdf"])
        self.assertEqual(seen[1]["visibility"], "restricted")
        self.assertFalse(any(d["fetch_allowed"] for d in seen))
        for item in docs[:4]:
            self.assertNotIn(item["url"], json.dumps(result))

    def test_pdf_claim_needs_exact_public_page_evidence(self):
        proof = dict(document=1, page=2, pages=2, sha256="a"*64, closes_at="2027-01-03T11:00:00Z")
        for docs, changes in (([], {}), ([document(access="bidder_only")], {}),
                              ([document()], {"document": True}), ([document()], {"page": 3}),
                              ([document()], {"sha256": ""}), ([document(kind="annexure")], {})):
            with self.assertRaises(ValueError):
                inspect(dict(sources=[source(bid(documents=docs, pdf_closing=dict(proof, **changes)))]))
        result = inspect(dict(sources=[source(bid(documents=[document()], pdf_closing=proof,
                                                  closes_at="2027-01-04T11:00:00Z"))]))
        self.assertIn("conflicting_closing_clocks", [w["code"] for w in result["warnings"]])

    def test_two_fields_on_one_pdf_must_agree_on_digest_and_page_count(self):
        citation = dict(document=1, page=1, pages=6, sha256="d"*64)
        minimum = dict(citation, version="C", minimum="8 kg")

        def panel(**changes):
            closing = dict(citation, page=4, closes_at="2027-02-10T17:00:00+05:30")
            closing.update(changes)
            row = bid(documents=[document()], specification=minimum, pdf_closing=closing)
            return dict(sources=[source(row)])

        facts = inspect(panel())["opportunities"][0]["history"][0]
        self.assertEqual(facts["specification"]["evidence"]["page"], 1)
        self.assertEqual(facts["pdf_closing"]["evidence"]["page"], 4)
        for changes in (dict(sha256="e"*64), dict(pages=5), dict(sha256="e"*64, pages=5)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                inspect(panel(**changes))

    def test_consignee_comparison_preserves_quantities_and_multiplicity(self):
        a = dict(location="Canal", name="Office A", quantity=2, unit="kit")
        b = dict(location="Dam", name="Office B", quantity=3, unit="kit")
        first = source(bid(consignees=[a, b, a]))
        for sites, changed in (([b, a, a], False), ([b, a], True),
                               ([b, b, a], True), ([b, a, dict(a, quantity=4)], True)):
            with self.subTest(sites=sites):
                later = source(bid(consignees=sites), at=LATER)
                item, = inspect(dict(sources=[first, later]))["opportunities"]
                self.assertEqual(item["history"][0]["consignees"], [a, b, a])
                self.assertEqual(item["history"][1]["consignees"], sites)
                self.assertEqual(item["comparisons"][0]["changed"], ["consignees"] if changed else [])
                self.assertEqual(len(item["material_revisions"]), int(changed))

    def test_all_bid_clocks_use_instants_across_calendar_days(self):
        def snapshot(close, opening):
            return bid(closes_at=close, opens_at=opening, documents=[document()],
                       pdf_closing=dict(document=1, page=3, pages=8, sha256="d"*64, closes_at=close))

        first = source(snapshot("2026-05-12T00:30:00+05:30", "2026-05-12T01:00:00+05:30"))
        later = source(snapshot("2026-05-11T19:00:00Z", "2026-05-11T19:30:00Z"), at=LATER)
        item, = inspect(dict(sources=[first, later]))["opportunities"]
        self.assertEqual(item["comparisons"][0]["outcome"], "unchanged")
        self.assertEqual(item["material_revisions"], [])

    def test_publication_is_not_amendment_time(self):
        notices = [document("amendment", "Notice", number=NUMBER),
                   document("amendment", "Later", number=NUMBER, effective_at="2026-05-02T11:00:00Z")]
        result = inspect(dict(sources=[source(bid(listed_at="2026-05-02T08:00:00Z", documents=notices))]))
        docs = result["opportunities"][0]["history"][0]["documents"]
        self.assertIsNone(docs[0]["effective_at"])
        self.assertEqual(docs[1]["effective_at"], "2026-05-02T11:00:00Z")
        notices[1]["number"] = "GEM/2026/R/12345"
        with self.assertRaises(ValueError):
            inspect(dict(sources=[source(bid(documents=notices))]))

    def test_compare_in_observation_order_only_on_direct_stream(self):
        first = source(bid(closes_at="2026-05-07T14:30:00+05:30", status="Open"))
        next_page = source(bid(closes_at="2026-05-07T09:00:00Z", status="Extended",
                               listed_at="2026-05-01T06:00:00Z"), at=LATER)
        mirror = source(bid(status="Closed"), channel="cppp")
        result = inspect(dict(sources=[next_page, mirror, first]))
        item, = result["opportunities"]
        self.assertEqual(len(item["material_revisions"]), 1)
        self.assertEqual(item["material_revisions"][0]["fields"], ["status"])
        self.assertEqual(item["comparisons"][0]["after"], item["history"][-1]["reference"])
        self.assertEqual(item["material_revisions"][0]["observed_at"], LATER)

    def test_partial_evidence_does_not_infer_loss(self):
        report = inspect(dict(sources=[source(bid(status="Open")), source(bid(), at=LATER)]))
        item, = report["opportunities"]
        self.assertEqual(item["material_revisions"], [])
        self.assertEqual(item["comparisons"][0]["outcome"], "incomplete")
        self.assertEqual(report["withdrawals"], [])
        self.assertIsNone(report["sample"])

    def test_search_delay_does_not_use_processing(self):
        for row in (bid(search_visible_at="2026-05-03T05:00:00Z"),
                    bid(issuer_published_at="2026-05-03T05:20:00Z", search_visible_at="2026-05-03T05:00:00Z")):
            result = inspect(dict(sources=[source(row)]))
            self.assertIsNone(result["opportunities"][0]["history"][0]["search_lag_seconds"])
        with self.assertRaises(ValueError):
            inspect(dict(sources=[source(bid(search_visible_at=LATER))]))
