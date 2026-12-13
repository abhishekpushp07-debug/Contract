"""Exercise independent synthetic transfers, source reopening and adverse inputs."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from clauses import extract_sections, open_section, validate
from clauses.cli import CASES, REPORT, main
from clauses.fixtures import fixture, sample
from identity.model import MAX_INPUT, encode
from pdftext import Reader
from pdftext.fixtures import pdf, request, source


class ExtractionTests(unittest.TestCase):
    def test_scoped_terms_and_reopening(self):
        data = sample(["Walkway contract conditions", "9 Document fee payable by NEFT.",
                       "Clause 10. The successful bidder shall submit a performance guarantee",
                       "of 10% of the contract price.", "11 EMD is ₹2500."])
        report = extract_sections(data)
        heading, fee, term, deposit = report["sections"]
        self.assertEqual(report["scope"]["route"]["role"], "sbd")
        self.assertIsNone(heading["number"])
        self.assertEqual(fee["fields"]["payment"]["role"], "Document fee")
        self.assertEqual(term["number"], "10")
        self.assertEqual(term["fields"]["performance_guarantee"]["rate"], "10%")
        self.assertEqual(term["fields"]["performance_guarantee"]["basis"], "contract price")
        self.assertIsNone(term["fields"]["pre_bid_deposit"])
        self.assertIsNone(deposit["fields"]["performance_guarantee"])
        self.assertEqual(deposit["fields"]["pre_bid_deposit"]["amount"], "2500")
        self.assertNotIn("payment", deposit["fields"])
        self.assertEqual(open_section(data, term["id"]), term)
        self.assertEqual(len(term["citations"]), 2)
        self.assertFalse(report["network_started"] or report["publication_allowed"] or report["download_allowed"])
        for citation in term["citations"]:
            a, b = citation["range"]
            self.assertEqual(citation["locator"]["text"], term["raw"][a:b])
        self.assertTrue(validate(data, report))
        report["sections"][2]["citations"][1]["locator"]["rectangles"][0]["box"][2] += 1
        with self.assertRaises(ValueError):
            validate(data, report)

    def test_grouped_rupees_and_paise_stay_local(self):
        data = sample(["4 Conditions", "4.9 Performance guarantee of 7% of contract value.",
                       "4.10 EMD of ₹25,000.",
                       "4.11 Pre-bid deposit: INR 1,25,000.", "4.12 Earnest money deposit ₹12,34,567.80.",
                       "4.13 Minimum turnover ₹1,00,000.", "4.14 Minimum turnover INR 100000.00.",
                       "4.15 Annual value USD 125,000.55."])
        report = extract_sections(data)
        _, guarantee, emd, deposit, cash, _, _, annual = report["sections"]
        self.assertEqual(guarantee["fields"]["performance_guarantee"]["rate"], "7%")
        self.assertIsNone(guarantee["fields"]["pre_bid_deposit"])
        self.assertEqual(emd["number"], "4.10")
        self.assertEqual(emd["fields"]["pre_bid_deposit"]["amount"], "25,000")
        self.assertEqual(deposit["fields"]["pre_bid_deposit"]["amount"], "1,25,000")
        self.assertEqual(cash["fields"]["pre_bid_deposit"]["wording"], "Earnest money deposit ₹12,34,567.80.")
        self.assertEqual(annual["fields"]["annual_value"]["amount"], "125,000.55")
        self.assertFalse(report["conflicts"])
        bad = sample(["1 EMD of ₹12,34.", "2 EMD of ₹1,25,00.", "3 EMD ₹1,,000.",
                      "4 EMD of ₹1,234,56.75.", "5 EMD of ₹25,000 except for small firms.",
                      "6 EMD of ₹25,000.125.", "7 EMD of ₹25,000 subject to review.",
                      "8 EMD of ₹00,000.", "9 EMD of ₹1,25,000 if applicable."])
        for section in extract_sections(bad)["sections"]:
            self.assertIsNone(section["fields"]["pre_bid_deposit"])

    def test_no_cross_role_or_polarity_inference(self):
        data = sample(["1 A 7.5% performance guarantee is required.",
                       "2 Performance guarantee shall not be 10%.",
                       "3 Performance guarantee waived. EMD: 1%.",
                       "4 Performance guarantee may be 8% or 10%.",
                       "5 Performance guarantee is 5% subject to approval.",
                       "6 Estimated turnover ₹4 cr.",
                       "7 Performance guarantee 6%. Document fee is 4%.",
                       "8 Performance guarantee -6%.", "9 No performance guarantee of 10%.",
                       "10 Turnover is ₹2 cr or ₹3 cr."])
        first, *others = extract_sections(data)["sections"]
        self.assertEqual(first["fields"]["performance_guarantee"]["rate"], "7.5%")
        for section in others:
            self.assertTrue(all(v is None for v in section["fields"].values()), section["number"])

    def test_definition_scope_causality_and_ambiguity(self):
        data = sample(["1 Give similar works.", "2 ‘similar works’ refers to bridges.",
                       "3 List dissimilar works.", "4 Submit similar works.",
                       "5 ‘similar works’ means flyovers.", "6 Update similar works."])
        a, b, c, d, _, f = extract_sections(data)["sections"]
        self.assertFalse(a["definitions"] or c["definitions"])
        self.assertEqual(d["definitions"][0]["section_id"], b["id"])
        self.assertIsNone(f["definitions"][0]["section_id"])
        self.assertIn("ambiguous_reference", f["warnings"])

    def test_exact_schedule_and_annexure_or_unresolved(self):
        data = sample(["1 See Schedule IV and Annexure C and Schedule IX.",
                       "2 Specify Schedule IV-A.", "Schedule IV-A: Price list.",
                       "Annexure C: Drawing.", "Annexure C: Map.", "Schedule IX: Certificates."])
        a, b, price, _, _, proof = extract_sections(data)["sections"]
        self.assertEqual([r["section_id"] for r in a["references"]], [None, None, proof["id"]])
        self.assertEqual(b["references"][0]["section_id"], price["id"])
        self.assertIn("ambiguous_reference", a["warnings"])
        self.assertIn("unresolved_reference", a["warnings"])

    def test_nested_numbers_and_nonexistent_parents(self):
        data = sample(["Section 04. Items", "04.10 Work samples", "04.10(a) Timber",
                       "04.10(a)(iii) Pine", "04.10(b)(ii) Steel"])
        a, b, c, d, e = extract_sections(data)["sections"]
        self.assertEqual(b["parent_id"], a["id"])
        self.assertEqual(d["parent_id"], c["id"])
        self.assertEqual(d["ancestry"], ["04", "04.10", "04.10(a)", "04.10(a)(iii)"])
        self.assertEqual(e["parent"], "04.10(b)")
        self.assertIsNone(e["parent_id"])
        self.assertIn("parent_unresolved", e["warnings"])

    def test_wrapped_amounts_and_eligibility_paths(self):
        data = sample(["5 Bid validity from submission", "120 days.",
                       "6 One similar work of 70% OR two at 45% OR three at 35%.",
                       "7 One work at 80% AND two at 50%.", "8 turnOver ₹2 cr", "except repairs.",
                       "9 They may not subcontract. Firms must sign."])
        duration, route, combined, exception, modal = extract_sections(data)["sections"]
        self.assertEqual(duration["fields"]["validity"]["duration"], "120 days")
        self.assertEqual([r["threshold"] for r in route["alternatives"]["routes"]], ["70%", "45%", "35%"])
        self.assertIsNone(combined["alternatives"])
        self.assertIsNone(exception["fields"]["turnover"])
        self.assertIn("except repairs.", exception["raw"])
        self.assertEqual([m["meaning"] for m in modal["modalities"]], ["review", "obligation"])

    def test_cross_page_qualifier_and_gap(self):
        first = ["1 Performance guarantee 5% subject to"]
        last = ["a valid bank letter.", "2 Every road qualifies.", "except maintenance contracts."]
        data = sample(first, last, queries=["subject to a valid"], excerpt_limit=25)
        report = extract_sections(data)
        left, right = report["sections"]
        self.assertFalse(left["incomplete"])
        self.assertEqual(left["continuation"]["section_id"], left["id"])
        self.assertEqual([c["locator"]["page"] for c in left["citations"]], [1, 2])
        self.assertEqual(report["searches"][0]["hits"][0]["citations"], [0, 1])
        self.assertEqual(right["qualifiers"][0]["text"], "except")
        self.assertIsNone(left["fields"]["performance_guarantee"])
        data = sample(first, [], last)
        report = extract_sections(data)
        self.assertTrue(report["sections"][0]["incomplete"])
        self.assertEqual(len(report["sections"][0]["citations"]), 1)
        self.assertIsNone(report["sections"][1]["number"])
        self.assertIn("unindexed_pages", report["warnings"])

    def test_no_parent_or_reference_across_page_gap(self):
        data = sample(["1 ‘local works’ means new paving.", "2 See Schedule V.", "3 Drawings."],
                      [], ["3.1 Provide local works.", "Schedule V: Proposed layout."])
        _, before, _, after, _ = extract_sections(data)["sections"]
        self.assertIsNone(before["references"][0]["section_id"])
        self.assertIsNone(after["parent_id"])
        self.assertFalse(after["definitions"])
        self.assertIn("parent_unresolved", after["warnings"])

    def test_unlabelled_paragraph_cannot_confirm_prior_clause(self):
        data = request([dict(runs=[(40, 665, "10 EMD ₹2,000."),
                                   (40, 625, "Category B bidders pay no deposit.")])])
        fee, unknown = extract_sections(data)["sections"]
        self.assertTrue(fee["incomplete"])
        self.assertIsNone(fee["fields"]["pre_bid_deposit"])
        self.assertIsNone(unknown["number"])

    def test_clipped_or_hidden_page_blocks_terms(self):
        data = request([dict(runs=[(45, 600, "5 EMD ₹500."), (565, 540, "Except renewals.")]),
                        dict(runs=[(45, 600, "6 Minimum turnover INR 25000."),
                                   dict(x=45, y=584, text="except works", hidden=True)])])
        report = extract_sections(data)
        self.assertFalse(report["sections"])
        self.assertTrue(all(not page["indexed"] for page in report["pages"]))
        self.assertIn("no_numbered_clauses", report["warnings"])

    def test_repeat_line_has_distinct_reopenable_locations(self):
        data = request([dict(runs=[(45, 630, "5 Sums are payable."), (45, 602, "5 Sums are payable.")])])
        a, b = extract_sections(data)["sections"]
        self.assertNotEqual(a["id"], b["id"])
        self.assertIn("duplicate_heading", b["warnings"])
        loc = b["citations"][0]["locator"]
        self.assertEqual(loc["occurrence"], 2)
        self.assertEqual(Reader(data["source"], "A").reopen(loc)["rectangles"][0]["box"][1], 600)

    def test_scope_and_parser_immutable(self):
        raw = pdf([dict(runs=[(30, 520, "9 Minimum turnover INR 2 crore.")])])
        a = dict(source=source(raw), hash=sha256(raw).hexdigest())
        b = dict(a, source=source(raw, name="Other.pdf"))
        prior = extract_sections(dict(a, parser="V4"))
        current = extract_sections(dict(a, previous=prior))
        self.assertEqual(current["previous"], prior)
        self.assertNotEqual(current["sections"][0]["id"], prior["sections"][0]["id"])
        for data in [dict(b, previous=prior), dict(a, hash="0"*64), dict(a, parser="V3"),
                     dict(a, parser="V4", previous=prior)]:
            with self.assertRaises(ValueError):
                extract_sections(data)
        with self.assertRaises(ValueError):
            open_section(b, current["sections"][0]["id"])
        prior["sections"][0]["raw"] = "altered"
        with self.assertRaises(ValueError):
            extract_sections(dict(a, previous=prior))

    def test_only_like_minima_conflict(self):
        data = sample(["1 Segment A", "1.1 Minimum turnover ₹3 cr.",
                       "1.2 Minimum turnover INR 3.00 crore.", "1.3 Minimum turnover USD 250.",
                       "2 Segment B", "2.1 Minimum turnover ₹4 cr.", "2.2 Minimum turnover INR 5 crores.",
                       "2.3 Minimum average turnover INR 6 crore in 3 FY."])
        report = extract_sections(data)
        conflict, = report["conflicts"]
        self.assertEqual(conflict["evidence"], [s["id"] for s in report["sections"][5:7]])
        self.assertIsNone(conflict["value"])
        self.assertTrue(all(not s["conflicts"] for s in report["sections"][:5]))

    def test_reviewer_chain_is_separate_and_bound(self):
        data = fixture(25)
        note = data["annotations"][0]
        correction = note["corrections"][0]
        for changes in [dict(reason=" "), dict(previous="lead JV"), dict(corrected="invented"),
                        dict(at="2026-04-07T14:00:00Z"), dict(reviewer="")]:
            altered = dict(note, corrections=[dict(correction, **changes)])
            with self.assertRaises(ValueError):
                extract_sections(dict(data, annotations=[altered]))
        later = dict(correction, previous="lead JV partner", corrected="The lead JV partner",
                     reason="Include the article.", at="2026-04-07T12:51:00Z")
        note["corrections"].append(later)
        item, = extract_sections(data)["sections"]
        self.assertEqual(item["review"]["reading"], "The lead JV partner")
        self.assertEqual(item["fields"]["joint_venture"]["partner"], "lead JV partner")
        note["section_id"] = "unknown"
        with self.assertRaises(ValueError):
            extract_sections(data)

    def test_exception_in_descendant_is_visible_from_parent_and_search(self):
        for heading in ("9(a)", "9(b)(ii)", "Section 9.1"):
            first = "Section 9" if heading.startswith("Section") else "9"
            data = sample([first+" EMD of ₹25,000."],
                          [heading+" Except registered micro businesses.", "10 EMD ₹200."],
                          queries=["EMD", "registered"])
            item, child, other = extract_sections(data)["sections"]
            self.assertIsNone(item["fields"]["pre_bid_deposit"])
            self.assertEqual(other["fields"]["pre_bid_deposit"]["amount"], "200")
            context, = open_section(data, item["id"])["context"]
            self.assertEqual(context["section_id"], child["id"])
            self.assertIn("Except registered", context["excerpt"])
            self.assertEqual(open_section(data, context["section_id"]), child)
            fee, exception = extract_sections(data)["searches"]
            self.assertEqual(fee["hits"][0]["context_ids"], [exception["hits"][0]["section_id"]])
            self.assertIn("review_subclauses", fee["hits"][0]["warnings"])

    def test_qualifying_parent_or_sibling_reopens_with_quoted_amount(self):
        for relation, lines, target in [
                ("ancestor", ["9 Bid security, except for registered micro businesses:",
                              "9(a) EMD of ₹25,000.", "10 Performance guarantee of 10%."], 0),
                ("sibling", ["9 Bid security.", "9(a) EMD of ₹25,000.",
                             "9(b) Except registered micro businesses, which pay no EMD."], 2)]:
            data = sample(lines, queries=["₹25,000"])
            report = extract_sections(data)
            other = report["sections"][target]
            hit, = report["searches"][0]["hits"]
            section = open_section(data, hit["section_id"])
            self.assertEqual(section["number"], "9(a)")
            self.assertIsNone(section["fields"]["pre_bid_deposit"])
            self.assertIn("review_qualifying_"+relation, hit["warnings"])
            self.assertEqual(hit["context_ids"], [other["id"]])
            context, = section["context"]
            self.assertIn("registered micro businesses", context["excerpt"])
            self.assertEqual(open_section(data, context["section_id"]), other)
            if target == 0:
                self.assertEqual(report["sections"][2]["fields"]["performance_guarantee"]["rate"], "10%")
            hit["context_ids"].clear()
            with self.assertRaises(ValueError):
                validate(data, report)

    def test_qualifying_branches_in_any_order_without_crossing_schedules(self):
        data = sample(["Schedule A: Local contracts",
                       "9(b)(i) Registered firms are exempt.", "9(c) The amount may be waived."],
                      ["9(a)(ii) EMD ₹500.", "9(d) No deposit for partnerships.",
                       "Schedule B: Regional contracts", "9(a)(ii) EMD ₹750."],
                      queries=["EMD"], excerpt_limit=20)
        result = extract_sections(data)
        first, second = result["searches"][0]["hits"]
        held = open_section(data, first["section_id"])
        self.assertIsNone(held["fields"]["pre_bid_deposit"])
        self.assertEqual([item["number"] for item in held["context"]], ["9(b)(i)", "9(c)", "9(d)"])
        self.assertTrue(all(item["continuation"] for item in held["context"]))
        self.assertEqual(len(set(first["context_ids"])), 3)
        self.assertEqual(second["context_ids"], [])
        other = open_section(data, second["section_id"])
        self.assertEqual(other["fields"]["pre_bid_deposit"]["amount"], "750")

    def test_scope_heading_and_deep_qualifier_keep_distinct_links(self):
        data = sample(["Annexure B: Supplies, except local purchases.",
                       "8 Firms other than registered suppliers", "8(a) Performance guarantee 8%.",
                       "8(a)(i) Subject to final approval.", "8(b) Exemption for small firms."],
                      queries=["guarantee"])
        report = extract_sections(data)
        section = report["sections"][2]
        self.assertIsNone(section["fields"]["performance_guarantee"])
        linked = [entry["section_id"] for entry in section["context"]]
        self.assertCountEqual(linked, [r["id"] for r in report["sections"] if r != section])
        self.assertEqual(report["searches"][0]["hits"][0]["context_ids"], linked)
        self.assertIn("review_subclauses", section["warnings"])
        self.assertIn("review_qualifying_ancestor", section["warnings"])
        self.assertIn("review_qualifying_sibling", section["warnings"])

    def test_family_links_never_cross_an_unavailable_page(self):
        data = sample(["3 EMD waived for rural firms."], [], ["3(a) EMD of INR 2,000."])
        _, row = extract_sections(data)["sections"]
        self.assertEqual(row["context"], [])
        self.assertIn("parent_unresolved", row["warnings"])

    def test_repeated_footer_and_header_reopen_as_separate_evidence(self):
        exception = "Except registered micro businesses."
        for y, role in [(25, "repeated_footer"), (765, "repeated_header")]:
            data = request([dict(runs=[(30, 660, line), (30, y, exception), (400, 30, f"{n}/3")])
                            for n, line in enumerate(("9 EMD of ₹25,000.", "10 Validity.", "11 Terms."), 1)],
                           queries=["EMD", "registered micro businesses"])
            report = extract_sections(data)
            self.assertIn("review_repeated_margins", report["warnings"])
            fee, exceptions = report["searches"]
            self.assertEqual(len(exceptions["hits"]), 3)
            hit, = fee["hits"]
            parent = open_section(data, hit["section_id"])
            self.assertIsNone(parent["fields"]["pre_bid_deposit"])
            self.assertIn("review_repeated_margin", hit["warnings"])
            self.assertEqual(hit["context_ids"], [exceptions["hits"][0]["section_id"]])
            context, = parent["context"]
            self.assertEqual(context["excerpt"], exception)
            margin = open_section(data, context["section_id"])
            self.assertEqual(margin["kind"], "margin")
            evidence = margin["citations"][0]["margin"]
            self.assertEqual((evidence["page"], evidence["role"]), (1, role))
            self.assertEqual(evidence["text"], exception)
            report["sections"][3]["citations"][0]["margin"]["page"] = 2
            with self.assertRaises(ValueError):
                validate(data, report)

    def test_schedule_and_division_boundaries_preserve_real_local_conflicts(self):
        for title in ("Schedule", "Annexure", "Section", "Part", "Chapter"):
            data = sample([title+" A: Building contractors", "1 Minimum turnover ₹2 cr.",
                           title+" B: Road contractors", "2 Minimum turnover ₹3 cr."])
            result = extract_sections(data)
            self.assertEqual(result["conflicts"], [])
            left, a, right, b = result["sections"]
            self.assertEqual([a["container_id"], b["container_id"]], [left["id"], right["id"]])
            self.assertEqual([row["fields"]["turnover"]["amount"] for row in (a, b)], ["2", "3"])
        data = sample(["Section 1: Building contractors", "3 Minimum turnover ₹2 cr.",
                       "Section 2: Road contractors", "3 Minimum turnover ₹3 cr.",
                       "4 Minimum turnover INR 4 crore."])
        report = extract_sections(data)
        conflict, = report["conflicts"]
        self.assertEqual(conflict["evidence"], [s["id"] for s in report["sections"][-2:]])
        self.assertNotIn("duplicate_heading", report["sections"][1]["warnings"])

    def test_reused_numbers_do_not_link_across_schedules(self):
        data = sample(["Schedule A: Works", "1 ‘repairs’ means paving.", "2 EMD ₹250.",
                       "Schedule B: Supply", "2 EMD ₹750.", "2(a) Except local firms.",
                       "3 List repairs."])
        _, _, a, _, b, child, last = extract_sections(data)["sections"]
        self.assertEqual(a["fields"]["pre_bid_deposit"]["amount"], "250")
        self.assertEqual(a["context"], [])
        self.assertIsNone(b["fields"]["pre_bid_deposit"])
        self.assertEqual(child["parent_id"], b["id"])
        self.assertEqual(last["definitions"], [])

    def test_untrusted_document_failures(self):
        data = sample(["5 Annual value USD 900."])
        for changes in [dict(excerpt_limit=0), dict(excerpt_limit=True), dict(queries=[""]*17),
                        dict(queries=[dict(mode="raw", text="\n")]), dict(estimates=dict(EMD="1")),
                        dict(raw="5 Annual value USD 8."), dict(source={}), dict(queries="a"*MAX_INPUT)]:
            with self.assertRaises(ValueError):
                extract_sections(dict(data, **changes))
        for changes in [dict(readers=["review"]), dict(expires="2026-04-07T12:29:59Z"),
                        dict(sha256="3"*64), dict(binding="another-tenant")]:
            edited = deepcopy(data)
            edited["source"]["manifest"]["grants"][0].update(changes)
            with self.assertRaises(ValueError):
                extract_sections(edited)
        data["source"]["file"]["transfer"]["steps"][0]["response"]["chunks"][0]["data_b64"] = "XA=="
        with self.assertRaises(ValueError):
            extract_sections(data)


class CommandTests(unittest.TestCase):
    def test_all_decisions_replay_with_reversed_keys(self):
        self.assertEqual(CASES["C057.09"], (9, 10))
        self.assertEqual(CASES["C057.25"], (26,))
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()):
            args = ["clauses", "extract-sections", "--out", folder]
            self.assertEqual(main(args+["--case", "all"]), 0)
            self.assertEqual(len(list(Path(folder).iterdir())), 26)
            for n in range(1, 27):
                path = Path(folder)/f"P057.{n:02}"/REPORT
                record = json.loads(path.read_bytes(), object_pairs_hook=lambda p: dict(reversed(p)))
                self.assertEqual(record["pocket"], f"C057.{n-int(n>9):02}")
                self.assertEqual(record["result"], "pass")
                self.assertEqual(record["replay"], "pass")
                self.assertTrue(record["mutation_detected"].startswith("Mismatch at report."))
                self.assertEqual(sha256(encode(record["fixture"]).encode()).hexdigest(), record["input_sha256"])
                self.assertTrue(validate(record["fixture"], record["decision"]))

    def test_no_overwrite_or_input_leak(self):
        log = StringIO()
        with TemporaryDirectory() as folder, redirect_stdout(log), redirect_stderr(log):
            path = Path(folder)/"source.json"
            output = Path(folder)/"out"
            data = sample(["7 Site visit is voluntary."])
            path.write_text(encode(data))
            args = ["clauses", "extract-sections", "--input", str(path), "--out", str(output)]
            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertEqual(sorted(pool.map(main, [args, args])), [0, 1])
            self.assertTrue(validate(data, json.loads((output/REPORT).read_bytes())))
            self.assertNotIn("Site visit", log.getvalue())
            for content in ['{"hash":"x","hash":"private"}', "x"*(MAX_INPUT+1)]:
                path.write_text(content)
                self.assertEqual(main(args[:-1]+[str(output/"reject")]), 1)
                self.assertFalse((output/"reject").exists())
